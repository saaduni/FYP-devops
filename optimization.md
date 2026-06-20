# Platform Optimization Roadmap

> **Scope:** Everything outside of the AI recommendation engine that should be hardened or optimized across the deployment pipeline. These are platform-level defaults and infrastructure enforcements — not AI decisions.

---

## 1. Container Hardening

Applies to: `backend/agents/build_agent.py`, `infrastructure_agent.py`

| # | Item | Current State | Target |
|---|------|--------------|--------|
| 1.1 | Base images | Full `node:18`, `python:3.12`, Ubuntu/Amazon Linux | **Distroless or slim** (`gcr.io/distroless/nodejs20`, `python:3.12-slim`, `alpine` where compatible) |
| 1.2 | Container user | `root` (default) | **Non-root** (`USER 1000:1000` in Dockerfile, mapped in task definition) |
| 1.3 | Root filesystem | Writable | **Read-only** (`readonlyRootFilesystem: true` in ECS task definition) |
| 1.4 | Secrets in images | Environment variables baked into image | **Runtime injection only** via Secrets Manager / SSM; never commit secrets to Dockerfile or env during build |
| 1.5 | Multi-arch builds | AMD64 only | **BuildKit multi-platform** (`linux/amd64,linux/arm64`) so ARM64 tasks actually run |
| 1.6 | Layer caching | Reinstalls `node_modules` every build | **ECR + CodeBuild layer cache**; mount `node_modules` and `pip cache` as build cache |

---

## 2. Health Checks & Graceful Shutdown

Applies to: `backend/agents/infrastructure_agent.py`, `deployment_service.py`

| # | Item | Current State | Target |
|---|------|--------------|--------|
| 2.1 | Health check `startPeriod` | Not set; tasks killed during boot | **60s `startPeriod`** in task definition health check so slow-starting apps survive |
| 2.2 | `stopTimeout` | Default 5s | **30s** for graceful SIGTERM handling (flush connections, finish requests) |
| 2.3 | ALB deregistration delay | Default 300s | **Match container drain time** (e.g., 30s deregistration + 30s stopTimeout = 60s max) |
| 2.4 | Health check path | Framework-specific fallback | **Framework-aware + user-overridable** with sensible defaults (`/health`, `/api/health`, `/healthz`) |

---

## 3. Observability

Applies to: `build_agent.py`, `infrastructure_agent.py`, task definitions

| # | Item | Current State | Target |
|---|------|--------------|--------|
| 3.1 | Log format | Plain text / console.log | **Structured JSON** (Winston for Node, structlog for Python, zerolog for Go) |
| 3.2 | Request tracing | None | **AWS X-Ray** SDK or sidecar for ALB → ECS → external DB trace propagation |
| 3.3 | Custom metrics | None | **CloudWatch Embedded Metric Format (EMF)** for business KPIs (signups, checkouts, errors/sec) |
| 3.4 | Latency alarms | None | **P50/P95/P99 alarms** on ALB target group `TargetResponseTime` |
| 3.5 | Error rate alarms | None | **5xx alarm** on ALB + ECS task crash loop detection |
| 3.6 | Log retention | Default / infinite | **30 days** for dev, **90 days** for prod; automated Log Group cleanup |

---

## 4. Auto-Scaling

Applies to: `infrastructure_agent.py` (ECS service creation)

| # | Item | Current State | Target |
|---|------|--------------|--------|
| 4.1 | Scaling policy | None; fixed desired count | **Target tracking** on ALB `RequestCountPerTarget` (target: 1000) AND CPU > 70% |
| 4.2 | Scale-out cooldown | Not configured | **60s** (react quickly to traffic spikes) |
| 4.3 | Scale-in cooldown | Not configured | **300s** (prevent flapping) |
| 4.4 | Minimum tasks | 1 everywhere | **Dev = 1**, **Prod = 2** (across AZs for HA) |
| 4.5 | Maximum tasks | Not configured | **User-configurable**, default 10 for dev, 50 for prod |

---

## 5. Secret Management

Applies to: `deployment_service.py`, `infrastructure_agent.py`, Firestore data model

| # | Item | Current State | Target |
|---|------|--------------|--------|
| 5.1 | Secret classification | All env vars stored in Firestore plaintext | **Pattern-based classification**: keys matching `*SECRET*`, `*PASSWORD*`, `*KEY*`, `*TOKEN*`, `*PRIVATE*` → SSM SecureString or Secrets Manager |
| 5.2 | Task definition injection | Inline env values | **ARN references** (`secrets` field in task definition, not `environment`) |
| 5.3 | Secret rotation | None | **Automated rotation** for DB credentials via Secrets Manager rotation Lambda |
| 5.4 | Firestore storage | Both config and secrets | **Config only** in Firestore; secrets never touch Firestore |
| 5.5 | Preview env secrets | Shared with prod | **Isolated per-PR** secret scope (or no secrets in preview) |

---

## 6. CI/CD Efficiency

Applies to: `build_agent.py`, CodeBuild buildspec generation

| # | Item | Current State | Target |
|---|------|--------------|--------|
| 6.1 | BuildKit | Not enabled | **Enable BuildKit** for parallel Dockerfile stages and better layer caching |
| 6.2 | Dependency caching | Reinstalled every build | **CodeBuild local cache** for `node_modules`, `pip cache`, `apt cache` |
| 6.3 | Image rebuilds | Every push rebuilds everything | **Layer diff**; only rebuild changed stages |
| 6.4 | Parallel builds | Sequential | **Parallel frontend + backend builds** in monorepos via matrix/CodeBuild batch |

---

## 7. Runtime Optimizations

Applies to: ECS task definitions, ALB config, application defaults

| # | Item | Current State | Target |
|---|------|--------------|--------|
| 7.1 | DB connection pooling | None / app-level default | **PgBouncer sidecar** or **app-level pool** (max 20 connections per task) |
| 7.2 | HTTP keep-alive | Not enforced | **ALB HTTP/2** + **keep-alive** on container app for connection reuse |
| 7.3 | Compression | None | **Brotli or gzip** at ALB or CDN level |
| 7.4 | Cache-Control | Missing | **Immutable hashed assets = 1 year**, `index.html = no-cache` for SPAs |
| 7.5 | SSR / ISR cache | None | **CloudFront / CDN caching** for Next.js ISR and static renders |

---

## 8. Security Posture

Applies to: `infrastructure_agent.py`, ALB, CloudFront

| # | Item | Current State | Target |
|---|------|--------------|--------|
| 8.1 | WAF | None | **AWS WAF** on ALB / CloudFront with OWASP Top 10 rule set |
| 8.2 | Security headers | None enforced | **CloudFront Functions or ALB rules** for `Strict-Transport-Security`, `Content-Security-Policy`, `X-Frame-Options`, `X-Content-Type-Options` |
| 8.3 | VPC Flow Logs | Mentioned in architecture | **Actually enabled** on all tenant VPCs with 30-day retention |
| 8.4 | ECR scanning | `scanOnPush: true` | Good as-is; add **vulnerability threshold** (block deployment on CRITICAL) |
| 8.5 | ECS task ENI | Public subnet possible | **Private subnets only**; no public IPs on tasks |
| 8.6 | IAM roles | Wildcard policies (`ecs:*`, `ecr:*`) | **Scoped actions** per service (see Recommendation Fix #6 in comparison) |

---

## 9. Cost Controls

Applies to: `cost_optimizer_agent.py`, `aws_pricing.py`, `infrastructure_agent.py`

| # | Item | Current State | Target |
|---|------|--------------|--------|
| 9.1 | Budget alerts | None | **AWS Budgets** at 80% of estimated monthly cost per app |
| 9.2 | S3 lifecycle | Glacier recommended for SPAs | **S3 Intelligent-Tiering** for build artifacts; **no Glacier** on static site buckets |
| 9.3 | NAT Gateway optimization | Public endpoints used for ECR, CloudWatch | **VPC Endpoints** for `ecr.api`, `ecr.dkr`, `logs`, `ssm`, `secretsmanager` |
| 9.4 | ARM64 default | x86_64 hardcoded | **ARM64 by default** in task definition; cost-optimal |
| 9.5 | Fargate Spot | Recommended but never applied | **Applied by default for dev/test**; production opt-in |
| 9.6 | Lambda INIT billing | Pre-2025 formula | **Include INIT duration** in cost estimates (post-Aug 2025 pricing) |
| 9.7 | ECR lifecycle | None | **Expire untagged images after 1 day**; keep last 30 tagged images |

---

## 10. Developer Experience

Applies to: Frontend, deployment pipeline, notification system

| # | Item | Current State | Target |
|---|------|--------------|--------|
| 10.1 | Preview deployments | None | **Per-PR ECS service** + ALB listener rule (isolated, auto-destroyed on merge) |
| 10.2 | Rollback on failure | Broken tasks stay running | **Auto-rollback** if health check fails after deployment; old task definition kept |
| 10.3 | Deployment notifications | None | **Slack/Discord/webhook** with: cost estimate, deployment URL, CloudWatch link, rollback button |
| 10.4 | Build logs | CodeBuild console only | **Inline in platform UI** with real-time streaming |
| 10.5 | Deployment history | Not tracked | **Firestore collection** with: timestamp, commit SHA, cost, status, rollback target |

---

## Priority Order

### P0 (Do First — Security & Correctness)
1. Security group lockdown (ALB SG only, no `0.0.0.0/0` on container port)
2. IAM wildcard replacement with scoped actions
3. Secret classification (pattern-match → SSM/Secrets Manager)
4. ARM64 default in ECS task definitions

### P1 (Do Next — Cost & Reliability)
5. ECR lifecycle policy on repo creation
6. Replace CloudFront OAI with OAC
7. Add VPC endpoints (ECR, CloudWatch, SSM)
8. Graceful shutdown (`stopTimeout`, `startPeriod`, deregistration delay)

### P2 (Do After — Observability & DX)
9. Structured JSON logging + X-Ray tracing
10. Auto-scaling policies (target tracking)
11. Preview deployments + per-PR isolation
12. WAF + security headers

---

*Last updated: 2026-05-26*
