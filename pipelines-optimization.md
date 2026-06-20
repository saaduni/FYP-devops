# Pipeline Optimization Report

## AWS CodeBuild

### `backend/codebuild/analysis-buildspec.yml`
- No test step before or after analysis
- No linting or static analysis
- Hardcoded S3 paths for script download and result upload
- No rollback or cleanup on failure
- No security scanning (SAST, secrets, dependencies)
- No notifications on pipeline failure
- `pip install --upgrade pip` run every time — no pip caching beyond default

### `backend/api/scripts/buildspec-analyze.yml`
- References `$CODEBUILD_SRC_DIR_SCRIPTS` — may not be set or exist
- No test or linting phase
- No failure notifications
- No security scanning
- No rollback strategy
- Timestamped S3 uploads are good but accumulate without lifecycle policy

## Dockerfiles

### `backend/Dockerfile` (Backend API)
- Single-stage build — dev dependencies and build tooling remain in production image
- Runs as root — no non-root user created
- No `HEALTHCHECK` instruction in the Dockerfile itself
- All files copied in one flat layer — no `.dockerignore` for exclusions
- `requirements-prod.txt` copied as `requirements.txt` — confusing naming

### `backend/Dockerfile.worker` (Celery Worker)
- Same single-stage and root-user issues as backend Dockerfile
- No port exposed, no health check possible
- Hardcoded concurrency (4) and pool (prefork) — not environment-configurable
- No `.dockerignore`

### `frontend/Dockerfile` (Frontend Next.js)
- Build args accepted for Firebase secrets — ARG values visible in image history via `docker history`
- No `.dockerignore`
- `package-lock.json*` glob could match unexpected files

## Azure Deployment Scripts

### `scripts/deploy-azure.ps1`
- Registry password passed inline as CLI argument — exposed in process list
- No deployment slots or staging environment
- No rollback strategy — if deploy fails mid-way, state is inconsistent
- Hardcoded naming convention with prefix — no validation of name availability
- CORS/`ALLOWED_ORIGINS` set only after backend deploy — frontend deploy uses old value
- No health check verification after container creation
- No canary or blue-green deployment
- Single-region only
- No retry logic on Azure API calls

### `scripts/deploy-containerapps.ps1`
- Duplicate logic with `deploy-azure.ps1` — maintenance burden, drift risk
- Hardcoded image tag (`v2`) — no environment-aware tagging
- No health check verification after update
- No canary or staged rollout
- Secrets chunked in batches of 3 — arbitrary limit, fragile if ordering matters
- Backend URL retrieved and then container updated with derived URLs — potential race condition
- Celery image tag hardcoded as `v1` while backend uses `v2` — mismatch risk

## Terraform — Production Infrastructure

### `infrastructure/production/`
- No ECS/Fargate or EKS compute module — only ALB, VPC, CloudFront exist without compute targets
- No auto-scaling policies or scheduled scaling
- No remote state backend configured inline (requires `-backend-config` flags)
- CloudFront `geo_restriction` set to `"none"` — no restriction applied
- CloudFront `viewer_protocol_policy` not configurable per cache behavior
- No WAF rules defined (only ARN passthrough)
- No S3 bucket definitions for ALB access logs or CloudFront logs

### `infrastructure/modules/cloudfront/main.tf`
- Hardcoded cache policy ID (`658327ea-f89d-4fab-a63d-7e88639e58f6`) — fragile, tied to AWS managed policy version
- Hardcoded origin request policy ID — same fragility
- No `forwarded_values` block (legacy) but uses cache policy — mixed approach
- No custom error responses configured

### `infrastructure/modules/alb/main.tf`
- ALB name truncated to 32 chars via `substr` — may cause collision on long names
- HTTP listener redirects to HTTPS only when `enable_https` is true — no mixed-mode option
- Health check `matcher` defaults to "200" via variable but no explicit default shown

### `infrastructure/modules/vpc/main.tf`
- No S3 endpoint or DynamoDB endpoint for private subnets
- NAT gateway EIPs created even when `enable_nat_gateway` is false — wasted resources
- Flow log retention uses variable but no default set in module

## Terraform — Free-Tier

### `backend/aws/terraform/free-tier/main.tf`
- Security group opens ports 22, 80, 443, and 8000 to `0.0.0.0/0` — SSH exposed to the internet
- No VPC flow logs enabled
- Single-AZ deployment — no high availability
- No remote backend configured — state stored locally by default (risk of loss)
- IAM instance profile referenced by name (`DevOpsAI-Backend-Profile`) but not created in Terraform
- SSH key pair (`devops-ai-key`) assumed to exist — no validation, no creation step
- Elastic IP allocated even if instance creation fails — orphaned resource
- No `depends_on` between EIP and instance for clean teardown ordering

### `backend/aws/terraform/free-tier/variables.tf`
- `allowed_ssh_cidr` defaults to `0.0.0.0/0` with a comment to change it — easy to miss

## Local Development Scripts

### `backend/start_backend.ps1`
- Assumes `.venv` exists at a fixed relative path — no fallback
- No check if virtual environment was successfully activated
- Calls `uvicorn` directly without verifying it exists in PATH

### `backend/start-celery.ps1`
- Hardcodes multiple venv search paths that may not match actual setup
- No fallback if no venv found — just continues with system Python
- Loads `.env` manually instead of using a library — parsing may break on complex values
- No validation that Redis/Celery broker is reachable before starting

## Other Scripts

### `backend/scripts/view_opsynth_user_resources.ps1`
- **Hardcoded AWS IAM credentials** (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`) committed to the repository
- No error handling on `aws` CLI calls beyond exit code check
- No cleanup of environment variables after execution — credentials leak to shell session
- No `gitignore` protection for this file

### `backend/scripts/cleanup_resources.ps1`
- Empty file — no cleanup logic implemented

### `backend/scripts/inventory_account.ps1`
- Switches `AWS_DEFAULT_REGION` via environment variable in a loop — may interfere with other concurrent operations
- `$ErrorActionPreference = 'SilentlyContinue'` globally — suppresses all errors, making debugging difficult
- No pagination handling for APIs that return truncated results (S3, SNS, SQS, etc.)
- No output format standardization — mixed text and structured data
