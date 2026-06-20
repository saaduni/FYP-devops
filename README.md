# DevOps AI Agent — Pipeline Flows

> A detailed reference for **every pipeline / flow** in this repository: entry point, step-by-step execution, files & functions touched, AWS / third-party tools used, and side effects.

---

## Table of Contents

1. [High-Level Architecture](#1-high-level-architecture)
2. [The 7-Agent LangGraph Workflow (canonical happy path)](#2-the-7-agent-langgraph-workflow-canonical-happy-path)
3. [Pipeline A — `POST /api/deploy` (Full AI Deployment)](#3-pipeline-a--post-apideploy-full-ai-deployment)
4. [Pipeline B — `POST /api/fullstack-deploy` (Frontend + Backend)](#4-pipeline-b--post-apifullstack-deploy-frontend--backend)
5. [Pipeline C — GitHub Push → Webhook Auto-Build (rebuild only)](#5-pipeline-c--github-push--webhook-auto-build-rebuild-only)
6. [Pipeline D — GitHub App install + auto-install webhook](#6-pipeline-d--github-app-install--auto-install-webhook)
7. [Pipeline E — Repo Analysis via CodeBuild (`opsynth-repo-analyzer`)](#7-pipeline-e--repo-analysis-via-codebuild-opsynth-repo-analyzer)
8. [Pipeline F — Two-Phase Analysis (Structure → AI Code)](#8-pipeline-f--two-phase-analysis-structure--ai-code)
9. [Pipeline G — Env-Vars Redeploy (Smart / Full / Rebuild)](#9-pipeline-g--env-vars-redeploy-smart--full--rebuild)
10. [Pipeline H — Code-Only Redeploy (`POST /api/applications/{id}/redeploy`)](#10-pipeline-h--code-only-redeploy-post-apiapplicationsidredeploy)
11. [Pipeline I — Chat → LLM Intent → Legacy `DeploymentIntegrationService`](#11-pipeline-i--chat--llm-intent--legacy-deploymentintegrationservice)
12. [Pipeline J — Rollback (automatic + manual)](#12-pipeline-j--rollback-automatic--manual)
13. [Pipeline K — ZIP Upload (manual `POST /upload-zip`)](#13-pipeline-k--zip-upload-manual-post-upload-zip)
14. [Pipeline L — Application Deletion (`DELETE /api/applications/{id}`)](#14-pipeline-l--application-deletion-delete-apiapplicationsid)
15. [Pipeline M — Admin Pipelines (suspend / activate / scan)](#15-pipeline-m--admin-pipelines-suspend--activate--scan)
16. [Pipeline N — Daily Cost Sync (Celery Beat cron)](#16-pipeline-n--daily-cost-sync-celery-beat-cron)
17. [CLI Entrypoints (standalone)](#17-cli-entrypoints-standalone)
18. [TaskDispatcher — Celery vs asyncio (feature flag)](#18-taskdispatcher--celery-vs-asyncio-feature-flag)
19. [AWS / Third-Party Tools Reference](#19-aws--third-party-tools-reference)
20. [Firestore State Schema](#20-firestore-state-schema)
21. [End-to-End Visual Flow](#21-end-to-end-visual-flow)

---

## 1. High-Level Architecture

The system has two deployment layers that share a common 7-agent LangGraph workflow:

| Layer | Code | Style |
|---|---|---|
| **Modern / Firestore-native** | `backend/api/core/services/` | Async, used by FastAPI routes, dispatches CodeBuild, runs LLM |
| **Legacy / Imported by `OrchestrationEngine`** | `backend/services/` | Mostly async coroutines, called from inside agents (esp. `infrastructure_agent`, `build_agent`, `monitoring_agent`) |

### Top-level call graph (single deployment)

```
FastAPI route  ─┬─►  DeploymentService.deploy_application()
                │       │
                │       └─► DeploymentService._run_agent_pipeline()
                │              │
                │              └─► OrchestrationEngine.run()
                │                     │
                │                     └─► LangGraph 7-agent graph
                │                            │
                │                            ├─► InfrastructureAgent ─► DeploymentIntegrationService
                │                            ├─► BuildAgent            ─► Build via AWS CodeBuild
                │                            └─► MonitoringAgent       ─► CloudWatch
                │
                └─► TaskDispatcher.dispatch()   (Celery OR asyncio.create_task)
                       │
                       └─► run_deployment_pipeline_job   (Celery)
                              └─► DeploymentService.deploy_application() ...
```

---

## 2. The 7-Agent LangGraph Workflow (canonical happy path)

**Source:** `backend/core/orchestration_engine.py:120` (`build_graph`), `backend/core/models.py:161+` (`GraphState`).

```
            ┌─────────────────┐
            │   START         │
            └────────┬────────┘
                     ▼
        ┌────────────────────────┐
        │ deployment_planner     │  (planner)
        └────────────┬───────────┘
                     ▼
        ┌────────────────────────┐
        │ security_agent         │  (parallel with cost)
        └────────────┬───────────┘
                     ▼
        ┌────────────────────────┐
        │ cost_optimizer_agent   │  (parallel with security)
        └────────────┬───────────┘
                     ▼
        ┌────────────────────────┐
        │ approval_gate          │  (interrupt; user approves or rejects)
        └────────────┬───────────┘
                     ▼
        ┌────────────────────────┐
        │ infrastructure_agent   │  (CloudFormation/Terraform; ALB, ECS, RDS, S3, CloudFront)
        └────────────┬───────────┘
                     ▼
        ┌────────────────────────┐
        │ build_agent            │  (CodeBuild → ECR push)
        └────────────┬───────────┘
                     ▼
        ┌────────────────────────┐
        │ monitoring_agent       │  (CloudWatch alarms + dashboard)
        └────────────┬───────────┘
                     ▼
                ┌────────┐
                │  END   │
                └────────┘
```

- **Memory**: `MemorySaver` checkpointer (`orchestration_engine.py:53`) — survives interrupt at `approval_gate`.
- **Failure**: any node raises → `detect_and_trigger_rollback()` in `services/rollback_service.py:43-144`.

### Agent responsibilities & tools

| Agent | File | Tools Used | Output into `GraphState` |
|---|---|---|---|
| **deployment_planner_agent** | `backend/agents/deployment_planner_agent.py` | `openrouter.ChatOpenAI` (LLM via OpenRouter), `pydantic` `DeploymentPlan` | `plan: DeploymentPlan` |
| **security_agent** | `backend/agents/security_agent.py` | LLM + IAM policy templates (`backend/aws/aws-policies/`) | `security_report: SecurityReport` |
| **cost_optimizer_agent** | `backend/agents/cost_optimizer_agent.py` | LLM + AWS Pricing API (boto3 `pricing`) | `cost_estimate: CostEstimate` |
| **infrastructure_agent** | `backend/agents/infrastructure_agent.py` | `DeploymentIntegrationService` → CloudFormation/Terraform modules in `backend/aws/`, `infrastructure/modules/` | `infra_plan: InfraPlan`, `deployed_resources: Dict` |
| **build_agent** | `backend/agents/build_agent.py` | AWS CodeBuild, ECR, `boto3` | `image_uri: str`, `ecr_repo: str` |
| **monitoring_agent** | `backend/agents/monitoring_agent.py` | CloudWatch `boto3` (`put_metric_alarm`, `put_dashboard`) | `alarms: List[str]`, `dashboard_url: str` |
| **approval_gate** | in-line node | (none — pure logic; reads cost threshold) | routes to `END` (rejected) or `infrastructure_agent` (approved) |

---

## 3. Pipeline A — `POST /api/deploy` (Full AI Deployment)

**Trigger:** `POST /api/deploy` (FastAPI)
**File:** `backend/api/core/routes/deploy/routes.py`
**Service:** `backend/api/core/services/deployment_service.py`
**Task:** `run_deployment_pipeline_job` in `backend/tasks/deployment_tasks.py` (when `enable_celery=true`)

### Tools Used
- FastAPI, `pydantic` request models
- `firebase_admin.firestore` (collections: `users`, `applications`, `deployments`)
- `openrouter` LLM (via `core.llm.get_llm()`)
- LangGraph (`langgraph.graph.StateGraph`, `langgraph.checkpoint.memory.MemorySaver`)
- `boto3` (ECS, ECR, CodeBuild, CloudFormation, S3, CloudWatch, IAM, ELBv2)
- `asyncio` (for live WebSocket progress)

### Step-by-Step Flow

1. **Receive request** — `routes.py:deploy(...)` validates `DeployRequest` (repo URL, framework hint, region, env vars, instance type, etc.).
2. **Persist `application` doc** in Firestore (status `pending`).
3. **Dispatch background job**:
   - If `flags.enable_celery && task_dispatcher`: `task_dispatcher.dispatch(coroutine, task_name="run_deployment_pipeline_job", **kwargs)`
   - Else: `asyncio.create_task(...)` (TaskDispatcher falls back automatically — see §18).
4. **`run_deployment_pipeline_job` (Celery)** wraps `deployment_job_service.run_deployment_pipeline(**kwargs)` coroutine factory.
5. **`DeploymentService.deploy_application()`** (`deployment_service.py`) is called.
6. **Auth + Firestore user lookup**, increment deploy counter.
7. **Repo validation** — clone metadata via `RepoClassifier` (single-component vs fullstack).
8. **Optional: CodeBuild analysis** (Pipeline E) to detect framework, build command, ports.
9. **`_run_agent_pipeline()`** (`deployment_service.py:2154-2297`):
   - Acquires orchestration state.
   - Calls `OrchestrationEngine.run(state)` which traverses the 7-agent graph.
   - Streams progress events over WebSocket.
10. **On success** — mark `application.status = "running"`, store `service_url`, `image_uri`, write `deployments` history doc.
11. **On exception** — `detect_and_trigger_rollback()` (§12).

### Outputs / Side Effects
- AWS resources created (ALB target group, ECS service, ECR repo, IAM role, CloudWatch alarms, S3 bucket for app data, optional RDS).
- Firestore: `applications/{id}`, `deployments/{id}`, updated `users` counter.
- WebSocket events on `/ws/deploy/{deploy_id}`.
- Notification to user (in-app).

---

## 4. Pipeline B — `POST /api/fullstack-deploy` (Frontend + Backend)

**Trigger:** `POST /api/fullstack-deploy` (FastAPI)
**File:** `backend/api/core/routes/deployments/routes.py` (or `deploy/routes.py` for the alt entry — `fullstack_orchestrator.py` is the runner)
**Service:** `backend/api/core/services/fullstack_orchestrator.py`
**Task:** `run_fullstack_deployment_job` in `tasks/deployment_tasks.py`

### Tools Used
- `FullStackOrchestrator` (orchestrates two `DeploymentService` runs)
- AWS S3 (frontend static assets), CloudFront (CDN), ECS (backend)
- `boto3` S3 sync, CloudFront invalidation
- Same 7-agent graph per component (sequentially: backend first, then frontend)

### Step-by-Step Flow

1. **Receive `FullStackDeployRequest`** with `frontend_repo`, `backend_repo`, and shared env.
2. **`RepoClassifier`** detects both components are fullstack.
3. **`FullStackOrchestrator.run()`**:
   1. Pre-flight: `CodeBuild` analysis on BOTH repos (sequential; results cached).
   2. Run backend deployment via `DeploymentService` (Pipeline A steps 5-11).
   3. Run frontend deployment via `DeploymentService` (modified: build → S3 + CloudFront instead of ECS).
   4. **Wire cross-component env vars** (e.g. `BACKEND_URL` injected into frontend build args).
4. **Outputs** — frontend URL (CloudFront), backend URL (ALB).
5. **Firestore** — single `application` doc with `components.{frontend,backend}` sub-docs.

---

## 5. Pipeline C — GitHub Push → Webhook Auto-Build (rebuild only)

**Trigger:** GitHub `push` event on a tracked repo (HMAC-verified webhook)
**File:** `backend/api/core/routes/webhooks/routes.py` (FastAPI)
**Service:** `backend/api/core/services/webhook_build_service.py`

### Tools Used
- `hmac` + `hashlib` (`sha256`) for GitHub webhook signature verification (`webhook_build_service.py:_verify_signature`)
- `boto3` CodeBuild (start build on `opsynth-codebuild` project)
- ECR push (via CodeBuild)
- ECS service update (force new deployment)
- `firebase_admin.firestore`

### Step-by-Step Flow

1. **GitHub sends `push` event** to `/api/webhooks/github` (HMAC `X-Hub-Signature-256`).
2. **Verify HMAC** with per-app `webhook_secret` stored in Firestore.
3. **Resolve app** from repo URL (`payload.repository.full_name` → `applications` query).
4. **Skip agents** — directly trigger rebuild:
   - `codebuild.start_build(projectName=APP_CODEBUILD_PROJECT, environmentVariablesOverride=[...])`
   - Or, if no `codebuild` project exists, fall back to `ECS.update_service(forceNewDeployment=True)` after rebuilding image locally.
5. **Stream build logs** to `deployments/{id}.logs` (live).
6. **Update ECS service** with new task definition revision.
7. **Write `deployments` doc** with `trigger_source = "webhook"`.

### Outputs
- New ECR image tag (commit SHA).
- ECS service redeployed.
- No new AWS resources (uses already-provisioned ALB, ECS cluster, IAM).

---

## 6. Pipeline D — GitHub App install + auto-install webhook

**Files:**
- `backend/api/core/routes/github_app/routes.py` (FastAPI)
- `backend/api/core/services/github_app_service.py`
- `backend/api/core/services/github_app_auth.py`
- `backend/api/core/services/github_webhook_installer.py`
- `backend/services/github_integration_service.py` (legacy)

### Tools Used
- GitHub App JWT auth (RS256 via `PyJWT`)
- GitHub REST API (`requests`)
- HMAC for webhook secret generation

### Step-by-Step Flow

1. **User clicks "Install GitHub App"** → `GET /api/github-app/install` redirects to GitHub install URL.
2. **GitHub redirects back** to `/api/github-app/callback?installation_id=...&code=...`.
3. **`github_app_auth.exchange_code_for_token`** (OAuth code → installation token, cached).
4. **`github_webhook_installer.install_webhook(installation_id, repo_full_name, webhook_url)`**:
   - POSTs to `https://api.github.com/repos/{owner}/{repo}/hooks` with random secret.
   - Stores `{repo → secret}` in Firestore `applications/{id}.webhook_secret`.
5. **Returns success** to frontend.

### Outputs
- GitHub App installed for the org/repo.
- Webhook registered on the repo (events: `push`, `pull_request`).

---

## 7. Pipeline E — Repo Analysis via CodeBuild (`opsynth-repo-analyzer`)

**Trigger:** Called by `DeploymentService` / `RepoAnalysisService` before provisioning.
**File:** `backend/api/core/services/repo_analysis_service.py`
**Buildspec:** `backend/codebuild/analysis-buildspec.yml`
**CodeBuild project:** `opsynth-repo-analyzer` (pre-created; not per-app)

### Tools Used
- AWS CodeBuild (Linux, `STANDARD2_0` image or similar)
- `requests`, `PyYAML` (installed in buildspec)
- `analyze_repo.py` (downloaded from S3)
- S3 (input repo tarball, output `analysis_result.json`)

### Step-by-Step Flow (inside CodeBuild container)

1. **Phase 0 — INIT**: `printenv`, `git init` (not used).
2. **Phase 1 — BUILD**:
   - `pip install --quiet requests PyYAML`
   - Download `analyze_repo.py` from S3 (`s3 cp s3://$ANALYSIS_BUCKET/scripts/analyze_repo.py .`).
   - Run:
     ```bash
     python analyze_repo.py \
       --repo-path $REPO_PATH \
       --component-path $COMPONENT_PATH \
       --app-id $APP_ID
     ```
3. **Phase 2 — POST_BUILD**:
   - Upload `analysis_result.json` to `s3://$ANALYSIS_BUCKET/analyses/$APP_ID/latest.json`.
   - Optionally write `meta.json` with commit SHA.

### Environment variables
- `APP_ID` — Firestore doc id
- `ANALYSIS_BUCKET` — S3 bucket for inputs/outputs
- `COMPONENT_PATH` — subdir within monorepo (for fullstack)

### Output Schema (`analysis_result.json`)
```json
{
  "framework": "fastapi",
  "language": "python",
  "build_command": "pip install -r requirements.txt",
  "start_command": "uvicorn main:app --host 0.0.0.0 --port 8000",
  "port": 8000,
  "env_vars_required": ["DATABASE_URL"],
  "dockerfile_present": false,
  "healthcheck_path": "/health"
}
```

### Calling code path
1. `repo_analysis_service.analyze_repo(app_id, repo_url)` → `codebuild_service.start_analysis_build(...)`.
2. `codebuild_service.start_analysis_build` (`api/core/services/codebuild_service.py`) → `boto3.client("codebuild").start_build(...)` with the pre-defined project.
3. Poll `batch_get_builds` until `SUCCEEDED | FAILED | TIMED_OUT`.
4. Download `s3://$ANALYSIS_BUCKET/analyses/$APP_ID/latest.json`.
5. Cache result in Firestore `applications/{id}.analysis` for next time.

---

## 8. Pipeline F — Two-Phase Analysis (Structure → AI Code)

**File:** `backend/api/core/services/repo_analysis_service.py` + `structure_analyzer.py` + `ai_code_analyzer.py` + `code_analyzer.py` + `repo_classifier.py`

### Why two phases?
Fast structural heuristics first (free, deterministic) — then call the LLM only on the minimal context the heuristics flagged as ambiguous. Saves LLM tokens and time.

### Tools Used
- `pathlib`, regex, `tomli`/`tomllib`, `PyYAML` — phase 1 (free)
- OpenRouter LLM — phase 2 (only when needed)
- Firestore cache

### Step-by-Step Flow

1. **Phase 1 — `StructureAnalyzer.analyze(repo_path)`** (`structure_analyzer.py`):
   - Detects `package.json`, `requirements.txt`, `pyproject.toml`, `go.mod`, `Cargo.toml`, `pom.xml`.
   - Reads framework hint (FastAPI? Express? Next.js?).
   - Identifies Dockerfile, port from `EXPOSE`, `start_command` from scripts.
   - **If confident** (e.g. `requirements.txt` says `fastapi` + `Dockerfile` exists) → return result, **skip phase 2**.
2. **Phase 1.5 — `CodeAnalyzer`**: scans for `app.run(...)`, `app.listen(...)`, `if __name__ == "__main__":` to verify start command.
3. **Phase 2 — `AICodeAnalyzer.analyze(repo_path, structure_result)`** (only if confidence < threshold):
   - Extracts `README.md` + key files (max ~8k tokens).
   - Calls LLM with prompt: "Identify the exact start command, port, and required env vars."
   - LLM returns JSON, validated against `pydantic` `AnalysisResult`.
4. **`RepoClassifier.classify(repo_url, analysis_result)`** returns `single-component | fullstack | unclassifiable`.

### Outputs
- Merged `AnalysisResult` cached in Firestore.
- Used by Pipeline A step 8 and Pipeline B step 3.

> **Note:** `backend/docs/TWO_PHASE_ANALYSIS_PIPELINE.md` exists but is empty — the two-phase logic lives entirely in the code above.

---

## 9. Pipeline G — Env-Vars Redeploy (Smart / Full / Rebuild)

**Trigger:** `POST /api/applications/{id}/env-vars` (or similar `applications/env_vars.py` route)
**Tasks:** 3 Celery tasks in `tasks/deployment_tasks.py`:
- `run_env_vars_redeploy_job` (smart — only restarts tasks if env is consumed at runtime)
- `run_env_vars_full_redeploy_job` (full — re-runs build agent + ECS update)
- `run_env_vars_rebuild_job` (force fresh ECR image with new env baked in)

**Service:** `backend/api/core/services/redeploy_service.py` + `deployment_service.py:redeploy_with_env_vars(...)`

### Tools Used
- `boto3` ECS, ECR, CodeBuild
- Firestore diff (old vs new env vars)
- `DeploymentService._run_agent_pipeline` (only for the **full** and **rebuild** modes; smart mode skips agents)

### Step-by-Step Flow (smart mode)

1. **Diff env vars** in Firestore.
2. **Read app's `build_context.env_consumption_strategy`**:
   - `runtime` (e.g. `os.environ.get` is checked at request time) → just `ecs.update_service(forceNewDeployment=True)`. ~30 s.
   - `buildtime` (env baked into image via `ARG`/`ENV`) → fall through to `full` mode.
3. **Update Firestore** with new env, mark `application.status = "updating"`.
4. **Update ECS task definition** with new env via `boto3 ecs.register_task_definition`.
5. **No LLM, no provisioning changes.**

### Step-by-Step Flow (full mode)
1-3. Same as smart.
4. Re-run `BuildAgent` only (skips planner/security/cost/infrastructure/monitoring — they're idempotent).
5. Push new ECR image, update ECS service.

### Step-by-Step Flow (rebuild mode)
1-3. Same as smart.
4. Re-run `BuildAgent` + force a CodeBuild with `--build-arg` for each new env var.
5. New ECR tag, update ECS service.

> See `backend/docs/ENV_VARS_REDEPLOY_FIX_PLAN.md` for design rationale.

---

## 10. Pipeline H — Code-Only Redeploy (`POST /api/applications/{id}/redeploy`)

**Trigger:** `POST /api/applications/{id}/redeploy`
**File:** `backend/api/core/routes/applications/routes.py`
**Service:** `backend/api/core/services/redeploy_service.py`

### Tools Used
- `boto3` CodeBuild, ECR, ECS
- Firestore read of last successful deployment

### Step-by-Step Flow

1. **Resolve last successful deployment** from `deployments` collection.
2. **Start CodeBuild** with same `REPO_URL` + `BRANCH` (or commit SHA if pinned).
3. **Wait for build** (`SUCCEEDED`).
4. **Force ECS redeploy** with the new image tag.
5. **Write `deployments` doc** with `trigger_source = "manual_redeploy"`.

### When to use vs Pipeline A
- Use this when **only the code changed** (and `webhook_build_service` didn't fire, e.g. branch mismatch).
- Use Pipeline A when **infra or framework** changed.

---

## 11. Pipeline I — Chat → LLM Intent → Legacy `DeploymentIntegrationService`

**Trigger:** `POST /api/chat` (or `WebSocket /ws/chat`)
**File:** `backend/api/core/routes/chat/routes.py`
**Service:** `backend/core/intent_parser.py` + `backend/services/deployment_integration_service.py`

### Tools Used
- OpenRouter LLM (intent parsing)
- `DeploymentIntegrationService.run_full_deployment(...)` (legacy but still wired)
- `firebase_admin` realtime updates
- `websockets` (live progress)

### Step-by-Step Flow

1. **Receive user message** (e.g. "Deploy my Flask app to eu-west-1").
2. **`IntentParser.parse(message, history)`** calls LLM with prompt → `core.models.Intent` pydantic.
3. **Validate Intent** — ensure `repo_url` is present (otherwise ask clarifying question).
4. **Dispatch** — same TaskDispatcher path as Pipeline A, but the coroutine factory is `deployment_integration_service.run_full_deployment(...)` which still implements the **full LLM-driven path** end-to-end.
5. **Stream progress** over WebSocket.

> **Note:** `DeploymentIntegrationService` is **legacy**. The canonical happy path is Pipeline A (`DeploymentService` + 7-agent graph). This pipeline exists for backward compatibility with chat-driven deploys that predate the modern service.

---

## 12. Pipeline J — Rollback (automatic + manual)

**Files:**
- `backend/services/rollback_service.py` (helper)
- `backend/api/core/services/deployment_service.py:rollback_application(...)` (manual API)

### Tools Used
- `boto3` ECS, ECR, CloudFormation, S3
- `RollbackService.rollback_resources(...)` — CloudFormation stack delete (or ECS service scale-to-zero if no stack)
- Firestore status updates

### Step-by-Step Flow (Automatic)

1. **Any exception in `_run_agent_pipeline`** → `except` block in `DeploymentService`.
2. **Call `RollbackService.detect_and_trigger_rollback(state, error)`** (`rollback_service.py:43-144`).
3. **Decide strategy** based on `deployed_resources`:
   - CloudFormation stack exists → `cloudformation.delete_stack(StackName=...)`.
   - Manual resources (degraded mode) → log + write Firestore `rollback_required=true` (operator action).
4. **Mark `application.status = "failed"`** with error message.
5. **Notify user** over WebSocket.

### Step-by-Step Flow (Manual)

1. **User clicks "Rollback"** in UI → `POST /api/applications/{id}/rollback`.
2. **`DeploymentService.rollback_application(id, user_id)`**:
   - Read last successful deployment's `image_uri`.
   - Re-register task definition with that image.
   - Update ECS service to that task definition.
   - **No new provisioning** — only image rollback.

### Outputs
- ECS service running previous version (manual), or
- All resources deleted (automatic, on failure).

---

## 13. Pipeline K — ZIP Upload (manual `POST /upload-zip`)

**File:** `backend/api/core/services/zip_upload_service.py`

### Tools Used
- `python-multipart` (file streaming)
- S3 (staging)
- `boto3` CodeBuild
- ECR

### Step-by-Step Flow

1. **User uploads ZIP** via multipart form.
2. **`zip_upload_service.handle_upload(file, app_id)`**:
   - Stream-upload to S3 `s3://$ANALYSIS_BUCKET/uploads/$APP_ID/source.zip`.
   - Trigger CodeBuild with `SOURCE_LOCATION = s3://...` override.
   - Same downstream as Pipeline H.
3. **Outputs** — same as a webhook-driven rebuild.

---

## 14. Pipeline L — Application Deletion (`DELETE /api/applications/{id}`)

**Trigger:** `DELETE /api/applications/{id}`
**File:** `backend/api/core/routes/applications/routes.py`
**Task:** `delete_application_job` in `backend/tasks/deletion_tasks.py` (Celery) or `task_dispatcher.dispatch(...)` (asyncio)

### Tools Used
- `RollbackService` (same as §12)
- ECR `delete_repository`
- S3 `delete_objects` (BucketPolicy-allowed)
- CloudWatch `delete_alarms` + `delete_dashboards`
- IAM `delete_role_policy` + `delete_role`
- Firestore doc delete (soft → hard)

### Step-by-Step Flow

1. **Soft-delete** `applications/{id}.deleted = true`, set `status = "deleting"`.
2. **Dispatch deletion job**:
   - `RollbackService.rollback_resources(deployed_resources)` (CloudFormation stack delete).
   - ECR + S3 + CloudWatch + IAM cleanup.
   - Hard-delete Firestore doc.
3. **Mark `deleted = true` permanently.**

---

## 15. Pipeline M — Admin Pipelines (suspend / activate / scan)

**File:** `backend/tasks/admin_tasks.py`
**Routes:** `backend/api/core/routes/admin/...`

| Task | Trigger | Tools |
|---|---|---|
| `suspend_application_job` | `POST /api/admin/applications/{id}/suspend` | ECS `update_service(desiredCount=0)`, Firestore `status=suspended` |
| `activate_application_job` | `POST /api/admin/applications/{id}/activate` | ECS `update_service(desiredCount=N)`, Firestore `status=running` |
| `scan_repos_job` | `POST /api/admin/scan` (cron-callable) | Lists all `applications`, runs `StructureAnalyzer` (phase 1 only, no LLM), updates `analysis.stale` flag |

---

## 16. Pipeline N — Daily Cost Sync (Celery Beat cron)

**File:** `backend/tasks/billing_tasks.py:sync_daily_costs`
**Schedule:** `backend/celery_app.py:beat_schedule`

### Tools Used
- `boto3 ce` (Cost Explorer `get_cost_and_usage`)
- Firestore aggregation
- `pandas` (optional, for monthly rollups)

### Step-by-Step Flow

1. **Celery Beat** fires `sync_daily_costs` at `02:00 UTC` daily.
2. **`get_cost_and_usage(TimePeriod={Start, End: yesterday}, Granularity=DAILY, Metrics=[UnblendedCost], GroupBy=[SERVICE, TAG:ApplicationId])`**.
3. **For each `(app_id, cost)` row** — write to `applications/{id}.cost_history[]`.
4. **Emit aggregate** to `users/{id}.month_to_date_cost`.
5. **Trigger cost alerts** if `month_to_date_cost > threshold` (user-defined in Firestore).

---

## 17. CLI Entrypoints (standalone)

| Script | Purpose | Pipeline Used |
|---|---|---|
| `backend/run_actual_deployment_pipeline.py` | Single CLI deploy. Parses args → `DeploymentService.deploy_application()`. Supports `--fullstack` and `--single` modes (auto-detected). | A / B |
| `backend/run_fullstack_pipeline.py` | Explicit fullstack deploy via `FullStackOrchestrator`. | B |
| `backend/deploy_repos.py` | Bulk deploy from a list file. Iterates repos, calls `DeploymentService`. Each deploy is independent. | A |

### Typical CLI invocation
```bash
python -m backend.run_actual_deployment_pipeline \
  --repo https://github.com/me/my-app \
  --region us-east-1 \
  --instance-type t3.small \
  --env KEY=value
```

---

## 18. TaskDispatcher — Celery vs asyncio (feature flag)

**File:** `backend/services/task_dispatcher.py:14`

```python
class TaskDispatcher:
    def __init__(self, *, redis_url, enable_celery):
        self.enable_celery = enable_celery
        ...

    async def dispatch(self, coroutine_factory, *, task_name=None, celery_task=None, **kwargs):
        if self.enable_celery and celery_task is not None:
            try:
                return celery_task.delay(**kwargs)   # returns AsyncResult
            except Exception:
                pass  # fall through
        return asyncio.create_task(coroutine_factory(**kwargs))
```

### Decision matrix
| `enable_celery` | `celery_task` provided | Behavior |
|---|---|---|
| `True`  | `True`  | `celery_task.delay(**kwargs)` (worker picks up) |
| `True`  | `False` | `asyncio.create_task(...)` (in-process) |
| `False` | `True`  | `asyncio.create_task(...)` (Celery ignored) |
| `True`  | `True` but broker down | Falls back to `asyncio.create_task(...)` |

### When to flip the flag
- **Local dev** → `enable_celery=False` (no Redis required).
- **Production** → `enable_celery=True` for survivability across API restarts.

---

## 19. AWS / Third-Party Tools Reference

### AWS Services (per pipeline)

| Service | Used In | Purpose |
|---|---|---|
| **ECS Fargate** | A, B, G, H, I, J, L | Run containerized app |
| **ECR** | A, B, C, G, H, J, L | Store Docker images |
| **ALB** (Application Load Balancer) | A, B, L | Public HTTP ingress |
| **CloudFront** | B (frontend) | CDN for static frontend |
| **S3** | A, B, E, K, L | Static assets, analysis artifacts, source uploads |
| **CloudFormation** | A, B, J, L | Provisioning (via `aws/cloudformation_module.py` + `infrastructure/modules/*`) |
| **CodeBuild** | A, C, E, G, H, K | Run build & analysis |
| **IAM** | A, B, G, L | Per-app roles + policies |
| **CloudWatch** | A, G, J, L, N | Logs, metrics, alarms, dashboards, cost metrics |
| **RDS** (optional) | A, B, I | Managed database for stateful apps |
| **Lambda** (optional) | A, B | Custom IaC hooks |
| **Cost Explorer** (`ce`) | N | Daily cost pulls |
| **Pricing API** | A (security/cost agents) | Cost estimates |
| **Secrets Manager** | A, B, I, L | Store DB passwords, API keys |
| **Route 53** (optional) | A, B | Custom domain mapping |
| **ACM** (optional) | A, B | TLS cert provisioning |

### Third-party Services
- **OpenRouter** (`openrouter.ChatOpenAI`) — LLM inference for all agents.
- **Firebase Firestore** — state store (collections: `users`, `applications`, `deployments`, `analyses`).
- **Firebase Auth** — user identity.
- **Redis** — Celery broker + result backend.
- **GitHub REST API** — webhook setup, repo metadata, OAuth.

### Python libs
- `fastapi`, `uvicorn`
- `pydantic` v2 (request/response models, `GraphState`)
- `langgraph`, `langchain-core`, `langchain-openai`
- `openai` (OpenRouter-compatible endpoint)
- `boto3`, `botocore`
- `firebase-admin`
- `celery`, `redis`
- `PyJWT`, `cryptography` (GitHub App JWT)
- `httpx`, `requests`
- `PyYAML`, `tomllib`
- `python-multipart` (file uploads)

---

## 20. Firestore State Schema

### `users/{user_id}`
```json
{
  "email": "...",
  "github_access_token": "...",
  "month_to_date_cost": 12.34,
  "deploy_count": 5
}
```

### `applications/{app_id}`
```json
{
  "user_id": "...",
  "name": "my-app",
  "repo_url": "https://github.com/me/my-app",
  "branch": "main",
  "framework": "fastapi",
  "status": "pending|running|failed|suspended|deleting|deleted",
  "components": {                     // present for fullstack
    "frontend": { "url": "...", "s3_bucket": "..." },
    "backend":  { "url": "...", "ecs_service": "..." }
  },
  "env_vars": { "KEY": "value" },
  "env_consumption_strategy": "runtime|buildtime",
  "analysis": { "framework": "...", "port": 8000, "stale": false },
  "deployed_resources": {
    "cloudformation_stack": "opsynth-my-app",
    "ecr_repo": "123.dkr.ecr.us-east-1.amazonaws.com/my-app",
    "alb_target_group": "arn:...",
    "ecs_cluster": "opsynth-cluster",
    "ecs_service": "opsynth-my-app",
    "iam_role": "opsynth-my-app-role",
    "cloudwatch_alarms": ["arn:..."],
    "s3_bucket": "opsynth-my-app-assets"
  },
  "service_url": "https://my-app.example.com",
  "webhook_secret": "...",
  "cost_history": [{ "date": "2026-06-04", "amount": 0.42 }],
  "deleted": false
}
```

### `deployments/{deploy_id}`
```json
{
  "app_id": "...",
  "user_id": "...",
  "status": "running|success|failed|rolled_back",
  "trigger_source": "api|webhook|cli|chat|manual_redeploy",
  "started_at": "...",
  "finished_at": "...",
  "image_uri": "...",
  "logs": ["...", "..."],
  "error": null
}
```

### `analyses/{app_id}/latest` (cached analysis result)
- Same as `analysis_result.json` from §7.

---

## 21. End-to-End Visual Flow

```
                        ┌────────────────────────────┐
                        │       User Trigger         │
                        │ (UI / CLI / Webhook /Chat) │
                        └──────────────┬─────────────┘
                                       ▼
                        ┌────────────────────────────┐
                        │   FastAPI Route Handler    │
                        │ (api/core/routes/...)      │
                        └──────────────┬─────────────┘
                                       ▼
                        ┌────────────────────────────┐
                        │      TaskDispatcher        │
                        │ (Celery or asyncio)        │
                        └──────────────┬─────────────┘
                                       ▼
                        ┌────────────────────────────┐
                        │   DeploymentService OR     │
                        │   FullStackOrchestrator    │
                        └──────────────┬─────────────┘
                                       ▼
                        ┌────────────────────────────┐
                        │    CodeBuild Analysis      │  (optional; cached)
                        │   opsynth-repo-analyzer    │
                        └──────────────┬─────────────┘
                                       ▼
                        ┌────────────────────────────┐
                        │   7-Agent LangGraph        │
                        │  Planner → Sec/Cost →      │
                        │  Approval → Infra →        │
                        │  Build → Monitoring        │
                        └──────────────┬─────────────┘
                                       ▼
                  ┌────────────────────┴────────────────────┐
                  ▼                                         ▼
        ┌──────────────────────┐               ┌──────────────────────┐
        │   AWS Provisioning   │               │   AWS Build/Deploy   │
        │  CloudFormation/TF   │               │ CodeBuild + ECR +    │
        │  ALB, ECS, IAM, RDS, │               │ ECS update           │
        │  CloudWatch, S3, CF  │               │                      │
        └──────────┬───────────┘               └──────────┬───────────┘
                   │                                      │
                   └─────────────────┬────────────────────┘
                                     ▼
                        ┌────────────────────────────┐
                        │   Firestore State Update   │
                        │  applications/deployments  │
                        └──────────────┬─────────────┘
                                       ▼
                        ┌────────────────────────────┐
                        │   WebSocket Progress       │
                        │   /ws/deploy/{deploy_id}    │
                        └────────────────────────────┘
```

### Failure path
```
any agent raises  ──►  RollbackService.detect_and_trigger_rollback()
                            │
                            ├─► CloudFormation delete_stack (if stack exists)
                            ├─► ECS scale to 0 (manual resources)
                            └─► Firestore: status=failed, error=...
```

---

## Quick Reference: File → Pipeline

| Pipeline | Primary files |
|---|---|
| A — Full AI Deploy | `api/core/routes/deploy/routes.py`, `api/core/services/deployment_service.py`, `core/orchestration_engine.py`, `agents/*.py`, `services/deployment_integration_service.py` |
| B — Fullstack | `api/core/services/fullstack_orchestrator.py`, `tasks/deployment_tasks.py:run_fullstack_deployment_job` |
| C — Webhook | `api/core/routes/webhooks/routes.py`, `api/core/services/webhook_build_service.py` |
| D — GitHub App | `api/core/routes/github_app/routes.py`, `api/core/services/github_app_service.py`, `github_webhook_installer.py` |
| E — CodeBuild Analysis | `codebuild/analysis-buildspec.yml`, `api/core/services/repo_analysis_service.py`, `api/core/services/codebuild_service.py`, `api/scripts/analyze_repo.py` |
| F — Two-Phase Analysis | `api/core/services/structure_analyzer.py`, `ai_code_analyzer.py`, `code_analyzer.py`, `repo_classifier.py` |
| G — Env-Vars Redeploy | `api/core/routes/applications/env_vars.py`, `api/core/services/redeploy_service.py`, `tasks/deployment_tasks.py:run_env_vars_*` |
| H — Code-Only Redeploy | `api/core/routes/applications/routes.py`, `api/core/services/redeploy_service.py` |
| I — Chat | `api/core/routes/chat/routes.py`, `core/intent_parser.py`, `services/deployment_integration_service.py` |
| J — Rollback | `services/rollback_service.py`, `api/core/services/deployment_service.py:rollback_application` |
| K — ZIP Upload | `api/core/services/zip_upload_service.py` |
| L — Deletion | `api/core/routes/applications/routes.py`, `tasks/deletion_tasks.py`, `services/rollback_service.py` |
| M — Admin | `tasks/admin_tasks.py`, `api/core/routes/admin/...` |
| N — Daily Cost Sync | `tasks/billing_tasks.py:sync_daily_costs`, `celery_app.py:beat_schedule` |
| CLI | `run_actual_deployment_pipeline.py`, `run_fullstack_pipeline.py`, `deploy_repos.py` |
| TaskDispatcher | `services/task_dispatcher.py` |

---

_Last updated to match the state of the codebase as analyzed from `core/`, `agents/`, `api/`, `services/`, `tasks/`, `codebuild/`, `aws/`, and `infrastructure/`._
