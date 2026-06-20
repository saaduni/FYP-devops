# Deployment Pipeline 10x Speed Plan

## Goal

Reduce deployment time from roughly 10-15 minutes to a target of:

- 30-90 seconds for runtime-only env var redeploys
- 2-4 minutes for build-time env var redeploys
- 3-6 minutes for normal new-commit deploys
- under 60 seconds for rollback

The main strategy is to stop treating every deployment as a brand-new full pipeline. The system should reuse everything that is already known and only redo the part that actually changed.

## Current Bottlenecks

From the current pipeline behavior, the slow parts are:

1. AI analysis and Dockerfile generation runs too often.
2. Pre-build validation runs `npm run build`, then CodeBuild runs `npm run build` again.
3. ECS infrastructure is checked or provisioned before the image is built.
4. Docker builds often start cold.
5. CodeBuild project setup/update happens during deployment.
6. ECR tag visibility can delay or break ECS pulls.
7. ECS stabilization waits are long and sometimes not precise.
8. Env-var redeploy sometimes goes through too much of the full pipeline.
9. Rollback may use rebuild-style logic instead of immutable previous artifacts.

## Target Architecture

Split deployments into four execution modes:

| Mode | Trigger | Target Time | What Runs |
| --- | --- | ---: | --- |
| Runtime env redeploy | Secret/runtime-only env changed | 30-90s | SSM update, task/function/process restart |
| Build-time env redeploy | Public/build-time env changed | 2-4m | Cached Dockerfile, CodeBuild image rebuild, service update |
| New commit deploy | Git commit changed | 3-6m | Incremental analysis, build, deploy |
| Infra deploy | Deployment type/port/db/network changed | 6-10m | Full planner + infra + build |

The key idea: **most deploys are not infra deploys**.

## Phase 1: Persist A Deployment Artifact Contract

Every successful deployment should store an artifact contract:

```json
{
  "deployment_id": "...",
  "commit_sha": "...",
  "deployment_type": "ecs_app",
  "component_path": "frontend",
  "framework": "nextjs",
  "port": 3000,
  "build_command": "npm run build",
  "start_command": "node server.js",
  "dockerfile_text": "...",
  "image_uri": "repo@sha256:...",
  "image_tag": "deploy-abc123",
  "image_digest": "sha256:...",
  "task_definition_arn": "...",
  "build_arg_var_names": ["NEXT_PUBLIC_API_URL"],
  "runtime_env_var_names": ["DATABASE_URL"]
}
```

Use this contract for env redeploys, rollback, and same-commit rebuilds.

This removes repeated discovery, path guessing, AI planning, and Dockerfile regeneration.

## Phase 2: Deployment Mode Router

Before doing any expensive work, classify the deployment request.

### Inputs

- Current commit SHA
- Last deployed commit SHA
- Changed env vars
- Last artifact contract
- Deployment type
- Selected component
- Port
- Framework

### Decision Rules

1. If only runtime env vars changed:
   - Do not build.
   - Do not call AI.
   - Do not touch infra.
   - Patch runtime config and restart.

2. If build-time env vars changed but commit is unchanged:
   - Do not call AI.
   - Do not run full deployment planner.
   - Reuse cached Dockerfile and build contract.
   - Rebuild image only.

3. If commit changed but deployment type/component/port did not:
   - Skip infra planning.
   - Run lightweight repo diff and build.
   - Reuse ECS/Lambda/EC2/S3 resources.

4. If deployment type, port, database, VPC, service kind, or component changed:
   - Run full pipeline.

## Phase 3: Make Env Var Redeploy Fast

### Runtime-Only Env Redeploy

ECS:

- Sync env vars to SSM.
- Register new task definition revision.
- Keep same image digest.
- Force ECS deployment.
- Wait for target task definition to become primary.

Lambda:

- Update function configuration.
- Publish new version.
- Move `live` alias.
- Keep `previous` alias for rollback.

EC2:

- Sync SSM params.
- Send SSM command to render env file.
- Restart systemd/pm2/docker process.

Static S3:

- Runtime-only env does not exist.
- Static output always requires rebuild for visible env changes.

### Build-Time Env Redeploy

Use:

- same commit
- cached Dockerfile
- cached build command
- cached component path
- cached runtime contract

Skip:

- AI repo analysis
- AI Dockerfile loop
- security scan unless config changed
- cost estimation
- infra planner
- resource provisioning

Run:

- CodeBuild image build
- ECR push with immutable tag
- ECS/Lambda/EC2/S3 deploy update

## Phase 4: Eliminate Duplicate Builds

Right now pre-build validation can run a full framework build, then CodeBuild builds again.

That is expensive.

Replace full local build probes with cheaper checks:

- package manager detection
- lockfile detection
- `npm ci --dry-run` when useful
- `npm run build -- --help` only if needed
- static file existence checks
- Dockerfile lint
- runtime contract validation

Only run a real build in one place:

- CodeBuild for container deploys
- CodeBuild/local build worker for static deploys

If pre-build must run a real build, cache and upload that artifact instead of rebuilding from scratch.

## Phase 5: Make AI Optional After First Success

AI should be used for unknown projects, not for every deploy.

### First Deploy

AI can decide:

- framework
- component path
- build command
- start command
- Dockerfile
- port
- output directory

### Later Deploys

Skip AI if:

- same repo
- same component
- same framework
- same package manager
- same deployment type
- same or compatible lockfile
- Dockerfile contract exists

Run AI only if:

- build fails with a new error
- component path disappeared
- package manager changed
- framework changed
- no artifact contract exists
- Dockerfile is missing and no cache exists

This alone can save 1-3 minutes.

## Phase 6: Build Cache Strategy

### Docker Layer Cache

Use all of these:

- CodeBuild local Docker layer cache
- `--cache-from repo:latest`
- stable Dockerfile ordering
- copy package files before source
- avoid changing Dockerfile on every env update unless needed

Recommended Dockerfile shape for Node:

```dockerfile
FROM node:20-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

FROM node:20-alpine AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:20-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
EXPOSE 3000
CMD ["node", "server.js"]
```

### Dependency Cache

Use CodeBuild cache for:

- npm cache
- pnpm store
- yarn cache
- pip cache
- cargo registry
- go build cache

Example cache paths:

```yaml
cache:
  paths:
    - '/root/.npm/**/*'
    - '/root/.cache/pip/**/*'
    - '/root/.cargo/registry/**/*'
    - '/root/.cache/go-build/**/*'
```

### BuildKit

Enable BuildKit:

```bash
DOCKER_BUILDKIT=1 docker build ...
```

Use cache mounts where generated Dockerfiles support them:

```dockerfile
RUN --mount=type=cache,target=/root/.npm npm ci
```

## Phase 7: Immutable Image Tags

Do not deploy ECS with mutable `latest`.

Use:

- `deploy-{deployment_id}`
- image digest: `repo@sha256:...`
- optional `latest` for cache/human convenience only
- optional commit tag for first build of commit

Benefits:

- no ECR tag race
- deterministic rollback
- accurate artifact contracts
- no confusion between env rebuild and original commit image

Recommended:

1. CodeBuild pushes `deploy-{deployment_id}`.
2. Backend waits for ECR digest.
3. ECS task definition uses `repo@sha256:digest`.
4. Rollback uses stored digest or task definition ARN.

## Phase 8: Parallelize Safe Steps

Many pipeline stages are independent.

Run in parallel:

- security validation
- cost estimation
- code analysis cache lookup
- AWS account validation
- repo clone
- existing resource lookup

Then join before deployment decision.

Do not wait for:

- full planner before cloning
- cost estimate before cached analysis lookup
- security scan before repo metadata collection

Potential saving: 30-90 seconds.

## Phase 9: Pre-Provision Stable Infrastructure

For ECS, much of the infrastructure can be app-scoped and reused:

- cluster
- ALB
- listener
- security group
- execution role
- task role
- CodeBuild role
- ECR repo
- logs group

Only create these once per app or tenant.

For subsequent deploys:

- verify existence
- update task definition
- update service

Do not recreate:

- ALB
- target group unless port changes
- ECS cluster
- IAM roles
- ECR repository

Potential saving: 1-3 minutes.

## Phase 10: CodeBuild Warm Path

Current flow creates or updates CodeBuild project inside deployment.

Instead:

- create CodeBuild project when app is created
- keep project stable
- pass source location and env as build overrides
- avoid project update unless buildspec materially changed

Use `start_build` overrides:

- source location
- buildspec override
- env vars override
- image tag override

Avoid `update_project` on every deployment.

Potential saving: 10-30 seconds and fewer AWS eventual consistency issues.

## Phase 11: Optimize Source Packaging

Zipping the whole repo can be slow and noisy.

Better options:

1. For GitHub repos, let CodeBuild pull source directly from GitHub.
2. If using S3 upload, zip only the selected component plus required root files.
3. Exclude:
   - `.git`
   - `node_modules`
   - `.next`
   - `dist`
   - `build`
   - test artifacts
   - logs
   - screenshots

Add generated `.dockerignore`:

```dockerignore
.git
node_modules
.next
dist
build
coverage
logs
*.log
.env
.env.*
```

Potential saving: 10-60 seconds.

## Phase 12: Static S3 Fast Path

For static sites:

- No ECS.
- No Docker unless explicitly needed.
- Build static bundle.
- Sync changed files to S3.
- Targeted CloudFront invalidation.

Use:

```bash
aws s3 sync out/ s3://bucket --delete
```

For Next static export:

- detect `output: export`
- run `next build`
- upload `out`

For Vite:

- run `npm run build`
- upload `dist`

Do not create containers for pure static sites.

Target time: 1-3 minutes.

## Phase 13: ECS Stabilization Fast And Correct

Wait only for the target deployment.

Success requires:

- primary task definition equals new task definition
- rollout state is completed
- desired count reached
- pending count is zero
- target group has healthy targets

Fail fast if:

- task stops with image pull error
- task stops with exit code
- ECS rolls back to old task definition
- ALB health check repeatedly fails

This avoids both false success and useless waiting.

## Phase 14: Rollback In Under 60 Seconds

Rollback should never rebuild.

ECS rollback:

1. Use stored previous task definition ARN if active.
2. Else register task definition with previous image digest.
3. Update ECS service.

Lambda rollback:

1. Point `live` alias to `previous`.

Static rollback:

1. Use S3 versioning or previous artifact prefix.
2. Flip CloudFront origin path or resync previous manifest.

EC2 rollback:

1. Restart previous container image or restore previous env file.

Store rollback metadata at deploy time:

```json
{
  "previous_task_definition_arn": "...",
  "previous_image_digest": "...",
  "previous_lambda_version": "...",
  "previous_s3_manifest": "..."
}
```

## Phase 15: Better Progress Logs

Logs should say which mode was selected and why.

Example:

```text
Deployment mode: fast_rebuild
Reason: same commit, build-time env var changed: NEXT_PUBLIC_API_URL
Skipping: AI planner, Dockerfile generator, infra planner
Using artifact contract: deployment=abc123 component=frontend image=repo@sha256:...
```

For normal deploy:

```text
Deployment mode: new_commit_build
Reason: commit changed 2e6a3fc -> 8ac913b
Skipping: infra provisioning, using existing ECS/ALB/ECR
```

For full deploy:

```text
Deployment mode: full_infra
Reason: port changed 3000 -> 8080
Running: planner, infra update, build, deploy
```

## Phase 16: Measurement

Add timers around every stage:

- auth
- repo clone
- analysis
- pre-build validation
- infra
- source zip
- CodeBuild queue
- Docker build
- ECR availability
- ECS update
- ECS stabilization
- post-deploy verification

Persist:

```json
{
  "timings": {
    "repo_clone_ms": 5200,
    "ai_analysis_ms": 0,
    "prebuild_ms": 0,
    "codebuild_ms": 94000,
    "ecs_stabilization_ms": 45000
  }
}
```

Then optimize based on real data.

## Priority Implementation Order

### P0: Stop Doing Full Pipeline For Env Vars

Expected impact: huge.

- runtime-only env: SSM/task config only
- build-time env: cached Dockerfile rebuild only
- static env: rebuild static bundle only

### P1: Skip AI After First Successful Deploy

Expected impact: 1-3 minutes saved.

- use artifact contract
- call AI only on contract miss or build failure

### P2: Remove Duplicate Build Probe

Expected impact: 2-4 minutes saved.

- replace local build probe with cheap validation
- build once in CodeBuild

### P3: Deploy By Digest

Expected impact: reliability and faster stabilization.

- avoid mutable `latest`
- avoid ECR tag race

### P4: Reuse Infrastructure

Expected impact: 1-3 minutes saved.

- only update task definition/service
- do not touch ALB/VPC/IAM unless changed

### P5: CodeBuild Warm Project

Expected impact: 10-30 seconds saved.

- use overrides instead of project update

## Expected Final Flow

### Runtime Env Update On ECS

1. Save env vars.
2. Sync SSM.
3. Register task definition with same image digest.
4. Update ECS service.
5. Wait for target task definition.

Target: 30-90 seconds.

### Build-Time Env Update On ECS

1. Save env vars.
2. Load artifact contract.
3. Clone same commit or use source cache.
4. Write cached Dockerfile.
5. Inject build args.
6. CodeBuild image.
7. Push immutable tag.
8. Update ECS service by digest.

Target: 2-4 minutes.

### New Commit Deploy

1. Fetch commit.
2. Compare repo signals against artifact contract.
3. If compatible, skip AI and infra.
4. Build image.
5. Update service.

Target: 3-6 minutes.

### Full Infra Deploy

1. AI analysis.
2. Planner.
3. Security/cost.
4. Infra create/update.
5. Build.
6. Deploy.

Target: 6-10 minutes.

## What Not To Optimize First

Do not start with micro-optimizing logs, minor API calls, or UI polling.

The biggest wins are:

1. avoid AI when cached contract exists
2. avoid duplicate builds
3. avoid infrastructure work
4. use runtime-only env redeploy path
5. deploy immutable images by digest

## Success Criteria

The deployment system is considered 10x faster when:

- Env-only secret change on ECS completes under 90 seconds.
- Public frontend env change completes under 4 minutes.
- New commit deploy reusing infra completes under 6 minutes.
- Rollback completes under 60 seconds.
- Full pipeline is only used for first deploy or infra-changing deploys.
- Logs clearly show skipped stages.
- No deployment uses mutable `latest` in ECS task definitions.

