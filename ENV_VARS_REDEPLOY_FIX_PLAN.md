# Env Vars Redeploy: One-Shot Fix Plan

## Goal

Make env-var changes reliable, fast, and rollback-safe across the whole deployment lifecycle:

1. Initial deployment
2. Env-var update
3. Env-var redeploy
4. New commit redeploy
5. Rollback

The desired behavior is:

- Runtime-only env changes should not rebuild Docker images.
- Build-time/browser-visible env changes should rebuild only the current artifact using cached deployment intelligence.
- New commits should run the full analysis/build pipeline.
- Rollback should always restore an immutable previously deployed artifact, not a mutable tag.
- Logs should reflect what actually happened.

## Current Status

The existing setup is partially correct:

- Env vars are synced to SSM.
- ECS task definitions can reference SSM parameters through `secrets`.
- Env rebuild can pass non-secret vars into `docker build --build-arg`.
- Cached Dockerfile reuse exists.
- New ECS task definition revisions are created.

But it has correctness gaps:

- Fast env rebuild can still call the AI Build Planner.
- Stale component metadata can produce invalid paths like `frontend-nextjs`.
- ECS stabilization can report success while rollout is still in progress.
- Next.js static pages can freeze env values at build time, making runtime SSM updates appear broken.
- Env redeploy can overwrite the plain commit tag, weakening rollback.
- The system does not persist a complete, versioned deployment artifact contract.

## Target Model

Every deployed version should have a durable deployment artifact contract:

```json
{
  "deployment_id": "...",
  "app_id": "...",
  "commit_sha": "...",
  "branch": "main",
  "deployment_type": "ecs_app",
  "component_path": "",
  "framework": "nextjs",
  "port": 3000,
  "build_command": "npm run build",
  "start_command": "node server.js",
  "output_directory": ".next/standalone",
  "dockerfile_text": "...",
  "dockerfile_source": "ai_generated|user_provided|cached",
  "image_uri": "...:deploy-d073abb0",
  "image_digest": "sha256:...",
  "build_arg_var_names": ["APP_NAME"],
  "runtime_env_var_names": ["DATABASE_URL", "API_KEY"],
  "task_definition_arn": "...",
  "url": "http://..."
}
```

This contract is the source of truth for env redeploy and rollback.

## Decision Matrix

### Env Var Change

Classify changed vars into:

- `runtime_only`: used only at container/process startup.
- `build_time_inlined`: passed to Docker build, bundled into static output, or browser-visible.
- `platform_reserved`: `PORT`, `HOSTNAME`, `NODE_ENV`, AWS/ECS metadata vars.

Decision:

| Change Type | ECS Action |
| --- | --- |
| Runtime-only secret/non-secret | Update SSM, register new task definition, force ECS deployment |
| Build-time non-secret | Rebuild image from same commit using cached Dockerfile/build contract, register new task definition |
| Secret build-time-looking var | Do not bake into image; treat as runtime-only and warn if app expects it at build time |
| `PORT` changed | Full pipeline or targeted infra update, because target group/container port may change |
| No diff | No redeploy |

### New Commit

Always run full deployment analysis/build because the Dockerfile, component path, build command, port, framework, and runtime contract may have changed.

### Rollback

Rollback must use immutable deployment-specific image tags or digests:

- Good: `app_id:deploy-{deployment_id}` or image digest.
- Bad: `latest`.
- Risky: short commit tag if env redeploy mutates it.

## Implementation Plan

### 1. Introduce `DeploymentArtifactContract`

Add a typed contract helper, probably under:

- `backend/api/core/services/deployment_artifact_contract.py`

Responsibilities:

- Build contract from successful deployment output.
- Persist contract to deployment record.
- Persist latest successful contract pointer to application record.
- Load latest contract for env redeploy.
- Load target contract for rollback.

Persist on:

- `deployments/{deployment_id}.artifact_contract`
- `applications/{app_id}.latest_artifact_contract`

Do not rely on scattered fields like `codeAnalysis`, `selected_component`, `last_successful_dockerfile`, and `config` as the primary source once this exists.

### 2. Fix Component Path Normalization

Patch all env rebuild code paths to normalize component paths consistently:

- Treat `""`, `"."`, `"/"`, and `"\\"` as repo root.
- Strip leading slashes before joining with `Path(temp_dir)`.
- Never allow absolute paths from stored metadata.
- Validate that resolved component path exists.
- If stored selected component path does not exist, use the artifact contract path.
- If neither exists, fail clearly or full-pipeline fallback.

Touch points:

- `backend/api/core/services/redeploy_service.py`
- `backend/agents/build_agent.py`

Specific bug:

The prevalidated Dockerfile check currently does:

```python
Path(temp_dir) / (component_path or "") / "Dockerfile"
```

If `component_path == "/"`, this can resolve outside the repo. Normalize before joining.

### 3. Make Fast Env Rebuild Actually Fast

For env rebuild with same commit:

- Load `artifact_contract`.
- Clone same commit.
- Write cached Dockerfile to normalized component path.
- Inject only buildable non-secret env vars into Dockerfile.
- Generate CodeBuild buildspec from the contract.
- Skip AI Build Planner.
- Skip AI Dockerfile loop.
- Skip infrastructure provisioning.

Required config flags should be explicit:

```python
{
  "env_rebuild_mode": True,
  "skip_ai_build_planner": True,
  "skip_ai_dockerfile_generation": True,
  "_prevalidated_dockerfile_ready": True
}
```

If any of these cannot be honored, fail the fast path and fall back to full pipeline with a clear log.

Expected log:

```text
Fast env rebuild: loaded artifact contract from deployment d073abb0
Fast env rebuild: normalized component path: /
Fast env rebuild: using cached Dockerfile; AI planner skipped
Fast env rebuild: building image tag 76aafc0-env-d073abb0
```

### 4. Separate Build-Time Env From Runtime Env

Keep two sources:

- SSM is the runtime env source.
- Docker build args are build-time env source.

Rules:

- Secrets must never be passed as Docker build args.
- Non-secret build-time vars may be passed as Docker build args.
- Runtime task definition should reference SSM for all current vars except protected platform vars.
- Build-time vars can also be present in runtime SSM, but frontend/static output will only reflect the build-time value.

Update:

- `backend/api/core/services/env_var_classifier.py`
- `backend/agents/build_agent.py`
- `backend/api/core/routes/applications/env_vars.py`

For artifact-based targets like Next.js, Vite, static sites:

- If a non-secret env var changed and it was previously passed as build arg, rebuild.
- If no authoritative classification exists, be conservative and rebuild.
- For static Next route/browser-visible vars, document in logs: `value is build-time visible; rebuilding image`.

### 5. Fix ECS Task Definition Update

When registering a new task definition:

- Preserve existing container definition fields.
- Replace only image, environment, secrets, and port mappings when needed.
- Remove duplicate names across `environment` and `secrets`.
- Never let user vars override `PORT`, `HOSTNAME`, `NODE_ENV`.
- Use deployment-specific immutable image tag.

For runtime-only env redeploy:

- No CodeBuild.
- No ECR push.
- New task definition revision references the same immutable image from the latest artifact contract.
- Force ECS deployment.

For build-time env redeploy:

- CodeBuild produces new immutable image tag.
- New task definition revision references that tag/digest.
- Force ECS deployment.

### 6. Fix ECS Stabilization Logic

Current logic can succeed while rollout is still `IN_PROGRESS`.

Replace success condition with:

- ECS PRIMARY deployment task definition equals the newly registered task definition.
- PRIMARY rollout is `COMPLETED` or equivalent stable state.
- `runningCount >= desiredCount`.
- `pendingCount == 0`.
- If target group exists, healthy targets for new deployment are `>= desiredCount`.
- No new stopped task failures for the target task definition.

Fail with diagnostics if:

- ECS rolls back to old task definition.
- PRIMARY task definition changes away from target.
- failed task count increases repeatedly.
- ALB target health stays unhealthy.

Touch points:

- `backend/agents/build_agent.py`
- `backend/api/core/services/redeploy_service.py`

### 7. Fix Image Tagging And Rollback Safety

Stop using mutable tags as rollback identity.

Use tags:

- `latest`: optional convenience only.
- `{short_commit}`: only for the first successful build of that commit; do not overwrite during env redeploy.
- `deploy-{deployment_id}`: immutable deployment artifact tag.
- `{short_commit}-env-{deployment_id}`: okay for env rebuild, but store digest too.

For env rebuild:

- Push `deploy-{deployment_id}`.
- Push `{short_commit}-env-{deployment_id}` if useful.
- Do not overwrite `{short_commit}`.

Rollback should prefer:

1. Stored task definition ARN if active and belongs to target deployment.
2. Stored image digest from target artifact contract.
3. Stored `deploy-{deployment_id}` tag.
4. Commit tag only as last resort.

Touch points:

- `backend/agents/build_agent.py`
- `backend/api/core/services/webhook_build_service.py`
- `backend/api/core/routes/deployments/routes.py`

### 8. Clean Up Stored Stale Component Metadata

When a deployment succeeds:

- Persist normalized component path into artifact contract.
- Update `deployableComponents` only if the component ID matches and the corrected path was verified.
- Do not trust AI-generated component names during env redeploy.

Add a small migration/fallback:

- If app has `selected_component` pointing to a component whose path does not exist in repo, ignore it for env rebuild and use latest artifact contract.

Expected log:

```text
Stored component path 'frontend-nextjs' not found; using artifact contract component path '/'
```

### 9. Improve Next.js Env Semantics

The platform cannot magically make static Next output read runtime env.

Add detection and logging:

- If Next route output is static and env vars are shown in frontend, classify as build-time.
- If user wants runtime env display, app must use dynamic rendering or API route.

For testing `repo-for-testing/env-test-app`, either:

Option A: keep it static and require image rebuild for visible env changes.

Option B: make page dynamic:

```ts
export const dynamic = 'force-dynamic'
```

This allows server runtime env values to be read on request, but client-side bundled `next.config.js env` values still remain build-time.

### 10. Update Deployment Records

On successful deployment or env rebuild, store:

- `artifact_contract`
- `image_uri`
- `image_tag`
- `image_digest`
- `task_definition_arn`
- `build_arg_var_names`
- `runtime_env_var_names`
- `component_path`
- `dockerfile_source`
- `env_vars_snapshot`

On application record, store:

- `latest_successful_deployment_id`
- `latest_artifact_contract`
- `last_commit_sha`
- `deployment_url`

Avoid using `last_successful_dockerfile` as the only cache. Keep it for backward compatibility, but prefer artifact contract.

### 11. Add Tests

Unit tests:

- Component path normalization:
  - `""`, `"."`, `"/"` resolve to repo root.
  - absolute path is rejected.
  - nonexistent stored path falls back to contract path.

- Env classification:
  - build arg vars trigger rebuild.
  - runtime-only vars trigger in-place.
  - secrets never become build args.
  - `PORT` requires full/infra-aware path.

- Dockerfile injection:
  - injects ARG/ENV into builder and runtime stage.
  - idempotent on repeated env redeploy.
  - skips secrets.

- Image tagging:
  - env redeploy does not overwrite short commit tag.
  - deployment-specific tag is produced.

- ECS wait:
  - does not succeed while rollout is `IN_PROGRESS`.
  - fails if PRIMARY reverts to old task definition.

Integration-ish tests:

- Runtime-only env redeploy does not call CodeBuild.
- Build-time env redeploy skips AI and calls CodeBuild once.
- New commit redeploy calls full pipeline.
- Rollback uses stored deployment image/tag.

Suggested files:

- `backend/tests/unit/test_services/test_env_var_classifier.py`
- `backend/tests/unit/test_services/test_redeploy_service_env_rebuild.py`
- `backend/tests/unit/test_agents/test_build_agent_env_rebuild.py`
- `backend/tests/unit/test_services/test_artifact_contract.py`
- `backend/tests/unit/test_services/test_webhook_rollback_image_tags.py`

### 12. Observability And Logs

Add structured logs for:

- selected redeploy mode: `inplace_runtime`, `fast_rebuild`, `full_pipeline`
- reason for mode selection
- changed env vars by category, without values
- artifact contract source deployment
- component path before/after normalization
- Dockerfile cache hit/miss
- AI skipped or AI invoked with reason
- image tag and digest
- task definition ARN
- ECS rollout status

Example:

```text
Env redeploy decision: mode=fast_rebuild reason=build_time_vars_changed vars=[APP_NAME]
Artifact contract loaded: deployment=d073abb0 commit=76aafc0 component=/
AI skipped: using artifact contract and cached Dockerfile
ECS rollout complete: taskDef=opsynth-task:4 image=...:deploy-24488ff1 digest=sha256:...
```

## Rollout Order

1. Add artifact contract read/write while keeping old fields.
2. Normalize component paths and fix fast-path AI skip.
3. Fix image tagging so env redeploy does not overwrite commit tags.
4. Split runtime-only ECS redeploy from build-time fast rebuild.
5. Fix ECS stabilization waiter.
6. Update rollback to prefer artifact contract image/task definition.
7. Add tests.
8. Run existing deployment flow against `repo-for-testing/env-test-app`.
9. Verify:
   - Initial deploy succeeds.
   - Runtime-only secret update restarts ECS without CodeBuild.
   - `APP_NAME` update rebuilds image without AI.
   - New commit runs full pipeline.
   - Rollback returns to previous deployment image.

## Acceptance Criteria

Env redeploy is considered fixed when:

- Runtime-only env update completes without CodeBuild.
- Build-time env update completes without AI Build Planner.
- Same URL is preserved.
- ECS does not report success until new PRIMARY deployment is complete.
- The frontend test app shows changed build-time values after rebuild.
- The task definition contains SSM references for runtime env vars.
- New commit deploy does not reuse stale Dockerfile/build plan.
- Rollback restores the exact previous deployment artifact.
- Logs clearly explain which path ran and why.

## Concrete First Patch List

Implement these in one PR:

1. `deployment_artifact_contract.py`
2. Path normalization helper shared by `RedeployService` and `BuildAgent`
3. Fast env rebuild skip-AI fix
4. Immutable deployment image tags
5. ECS stabilization fix
6. Rollback image selection fix
7. Tests for the above

## Notes For `repo-for-testing/env-test-app`

The app currently logs env vars during `next build` and renders `/` as static. Therefore:

- Seeing the new value in CodeBuild logs means build-time env injection worked.
- Not seeing the new value in the frontend after runtime-only ECS redeploy is expected.
- To test runtime env pickup without rebuild, make the page dynamic or expose an API route that reads `process.env` at request time.

For this app, changing `APP_NAME` should take the build-time fast rebuild path.
