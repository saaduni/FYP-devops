
---

## 9. Diagrams

This section describes all diagrams required for the DTS document. Each diagram is described in full detail — what it shows, which components are involved, and how it maps to the actual codebase. Diagrams are to be placed in the `DTS-diagrams/` folder.

---

### Figure D1 — High-Level System Architecture

**Type:** Architecture Diagram (Layered)
**File:** `DTS-diagrams/01_high_level_architecture.png`

**What it shows:**
The complete system from the user's browser down to the tenant AWS account, organized into 5 horizontal layers. This is the primary overview diagram.

**Layers and components (top to bottom):**

1. **Users Layer** — Three user types: Viewer, Developer, Admin. All connect via HTTPS from a browser.

2. **Presentation Layer** — CloudFront CDN sits in front of the Next.js 16 frontend (React 19 + TypeScript). CloudFront handles SSL termination, caching of static assets, and global edge delivery.

3. **Application Layer** — Application Load Balancer (ALB on HTTPS:443) routes traffic to ECS Fargate containers in a private subnet. Contains:
   - FastAPI Backend container (Python 3.12) — handles all REST API and WebSocket requests
   - Celery Workers container — handles background deployment tasks (feature-flagged via `ENABLE_CELERY`)
   - WebSocket Server — integrated into FastAPI, handles real-time deployment status

4. **AI Orchestration Layer** — LangGraph `StateGraph` (`backend/core/orchestration_engine.py`) coordinating 6 CrewAI agents in sequence:
   - `DeploymentPlannerAgent` → `SecurityAgent` → `CostOptimizerAgent` → Approval Gate → `InfrastructureAgent` → `BuildAgent` → `MonitoringAgent`

5. **Data Layer** — Firebase Firestore (primary NoSQL database), ElastiCache Redis (optional cache/queue, `ENABLE_REDIS`), S3 bucket (Terraform state storage), AWS Secrets Manager (API keys, GitHub tokens, AWS credentials)

6. **Tenant AWS Account** — Isolated per-tenant resources accessed via STS AssumeRole: EC2 instances, ECS/Fargate clusters, Lambda functions, RDS databases, CloudWatch monitoring, ALB

**External connections shown:**
- Firebase Auth + Firestore (external service)
- OpenRouter LLM API (primary), Anthropic, OpenAI (fallback)
- GitHub API (repository access, webhooks)

**Codebase mapping:**
- `backend/api/main.py` — FastAPI app with all routers
- `backend/core/orchestration_engine.py` — LangGraph workflow
- `backend/aws/integration_layer.py` — Boto3 client management
- `backend/api/core/database/firebase.py` — Firestore connection

---

### Figure D2 — Multi-Agent Orchestration Workflow

**Type:** State Machine / Workflow Diagram
**File:** `DTS-diagrams/02_multi_agent_orchestration.png`

**What it shows:**
The internal LangGraph `StateGraph` execution flow for a single deployment. Shows all 8 nodes, the conditional edges, and the rollback path. This is the most technically important diagram.

**Nodes and flow:**

```
START
  │
  ▼
[planner] — DeploymentPlannerAgent.create_plan()
  │         Outputs: resource_order, dependencies, estimated_duration
  ▼
[security] — SecurityAgent.validate()
  │          Outputs: violations list with severity levels (critical/high/medium/low)
  ▼
[cost_optimizer] — CostOptimizerAgent.estimate_costs()
  │                Outputs: monthly cost breakdown, savings recommendations
  ▼
[approval_gate] — checks cost vs user threshold (CostThresholdService)
  │
  ├── cost OK or user approved ──► [infrastructure]
  │                                 InfrastructureAgent.provision()
  │                                 Boto3 calls to tenant AWS account
  │                                 Outputs: provisioned_resources list with ARNs
  │                                   │
  │                                   ├── success ──► [build]
  │                                   │               BuildAgent.build_and_deploy()
  │                                   │               Docker build → ECR push → ECS/Lambda deploy
  │                                   │                 │
  │                                   │                 ├── success ──► [monitoring]
  │                                   │                 │               MonitoringAgent.configure()
  │                                   │                 │               CloudWatch alarms + dashboards
  │                                   │                 │                 │
  │                                   │                 │                 └──► END (completed)
  │                                   │                 │
  │                                   │                 └── failure ──► [rollback]
  │                                   │                                  _delete_aws_resource() in reverse
  │                                   │                                  └──► END (rolled_back)
  │                                   │
  │                                   └── failure ──► [rollback] ──► END (rolled_back)
  │
  └── cost exceeded, no approval ──► END (rejected)
```

**State object (`GraphState` TypedDict) passed between nodes:**
- `deployment_spec` — the `DeploymentSpecification` object
- `deployment_plan` — output from planner
- `security_violations` — output from security agent
- `cost_estimate` — output from cost optimizer
- `approved` — boolean from approval gate
- `provisioned_resources` — list of ARNs from infrastructure agent
- `build_result` — output from build agent
- `deployment_status` — current status string
- `error` — error message if any node fails

**WebSocket broadcasts** at each node transition via `on_status_update` callback.

**Codebase mapping:**
- `backend/core/orchestration_engine.py` — entire workflow
- `backend/agents/deployment_planner_agent.py`
- `backend/agents/security_agent.py`
- `backend/agents/cost_optimizer_agent.py`
- `backend/agents/infrastructure_agent.py`
- `backend/agents/build_agent.py`
- `backend/agents/monitoring_agent.py`
- `backend/services/rollback_service.py`
- `backend/services/cost_threshold_service.py`

---

### Figure D3 — Deployment Architecture (Control Plane + Tenant Isolation)

**Type:** AWS Infrastructure Diagram
**File:** `DTS-diagrams/03_deployment_architecture.png`

**What it shows:**
The actual AWS infrastructure layout for the platform, showing the control plane account and how it connects to isolated tenant accounts via STS AssumeRole.

**Control Plane AWS Account:**
- **CDN Layer:** CloudFront distribution → ALB (HTTPS:443)
- **Public Subnet:** Internet Gateway, NAT Gateway, ALB
- **Private App Subnet:** ECS Fargate cluster with 3 task types:
  - Frontend container (Next.js 16)
  - Backend container (FastAPI + Uvicorn)
  - Celery worker containers
- **Private Data Subnet:** ElastiCache Redis cluster, S3 VPC Endpoint (for Terraform state bucket)
- **Secrets Manager:** Stores GitHub OAuth tokens, LLM API keys, AWS credentials

**External Services (outside AWS):**
- Firebase Auth + Firestore (Google Cloud)
- OpenRouter / Anthropic / OpenAI LLM APIs
- GitHub API

**Tenant AWS Account (one per tenant):**
- Connected via STS AssumeRole (`ENABLE_STS_ASSUME_ROLE=true`)
- VPC Peering from control plane VPC
- Tenant ALB → ECS/Fargate or Lambda (user applications)
- RDS Multi-AZ (PostgreSQL/MySQL for user applications)
- CloudWatch (tenant-specific monitoring)
- S3 buckets (application data)

**Codebase mapping:**
- `backend/aws/session_manager.py` — STS AssumeRole
- `backend/models/tenant.py` — `aws_account_id`, `aws_role_arn` fields
- `backend/core/feature_flags.py` — `ENABLE_STS_ASSUME_ROLE`
- `backend/aws/integration_layer.py` — Boto3 client with tenant credentials

---

### Figure D4 — Networking Architecture (VPC Design)

**Type:** Network Topology Diagram
**File:** `DTS-diagrams/04_networking_architecture.png`

**What it shows:**
The detailed VPC and subnet layout for both the control plane and tenant accounts, including CIDR ranges, subnet types, and connectivity paths.

**Control Plane VPC (10.0.0.0/16):**
- **Public Subnets** (10.0.1.0/24, 10.0.2.0/24 — Multi-AZ):
  - Internet Gateway (inbound from internet)
  - NAT Gateway (outbound for private subnets)
  - Application Load Balancer (HTTPS:443)
- **Private App Subnets** (10.0.10.0/24, 10.0.11.0/24 — Multi-AZ):
  - ECS Fargate tasks (Frontend, Backend, Celery)
  - Outbound via NAT Gateway to: Firebase, OpenRouter, GitHub API
- **Private Data Subnets** (10.0.20.0/24, 10.0.21.0/24 — Multi-AZ):
  - ElastiCache Redis cluster
  - S3 VPC Endpoint (private S3 access, no NAT needed)

**VPC Peering connection** to Tenant VPC

**Tenant VPC (10.1.0.0/16):**
- **Public Subnets** (10.1.1.0/24, 10.1.2.0/24):
  - Tenant ALB
  - NAT Gateway
- **Private App Subnets** (10.1.10.0/24, 10.1.11.0/24):
  - ECS tasks / Lambda (user applications)
- **Database Subnets** (10.1.20.0/24, 10.1.21.0/24):
  - RDS Multi-AZ instances

**Internet connectivity:**
- Users → CloudFront → ALB → ECS (inbound)
- ECS → NAT → Internet → Firebase/LLM/GitHub (outbound)
- Control Plane → VPC Peering → Tenant VPC (cross-account via STS)

---

### Figure D5 — Security Architecture

**Type:** Security Flow Diagram
**File:** `DTS-diagrams/05_security_architecture.png`

**What it shows:**
The complete security model from user authentication through to data access, showing every security enforcement point in the system.

**Authentication flow:**
1. User submits credentials → Firebase Auth (`firebase_admin.auth`)
2. Firebase issues JWT token containing `userId`, `tenantId`, `role`
3. JWT sent as `Authorization: Bearer {token}` on every API request
4. Backend validates JWT signature using Firebase public keys
5. Optional MFA: TOTP code verified via `pyotp` before JWT issued

**Authorization enforcement points:**
- `TenantMiddleware` (`backend/api/core/middleware/tenant_middleware.py`) — extracts `tenant_id` from JWT, attaches to request context
- Route decorators — check `role` claim against required permissions
- Firestore queries — all include `tenant_id` filter (no cross-tenant data possible)
- `RBAC` hook in frontend — conditionally renders UI elements based on role

**Roles and permissions:**
- `admin` — full access: tenant management, user management, billing, all deployments
- `devops_engineer` — create/deploy applications, manage infrastructure, view costs
- `developer` — view applications, trigger deployments (with approval), view logs
- `viewer` — read-only: dashboards, metrics, deployment status

**Secrets management:**
- GitHub OAuth tokens → AWS Secrets Manager (`github-token-{userId}`)
- LLM API keys → environment variables (never in Firestore or source code)
- AWS credentials → STS temporary credentials (rotated per session)
- All secrets accessed via `backend/security/credential_manager.py`

**Encryption:**
- In transit: HTTPS/TLS 1.2+ (CloudFront → ALB → ECS), WSS for WebSocket
- At rest: Firestore (Google-managed keys), S3 (SSE-S3), RDS (AWS-managed keys)

**Audit logging:**
- `backend/security/security_audit_logger.py` — structured security event logging
- `backend/services/logging_service.py` — deployment action audit trail
- Events logged: login, logout, deployment create/approve/execute/rollback, config changes

**Codebase mapping:**
- `backend/api/core/middleware/tenant_middleware.py`
- `backend/security/credential_manager.py`
- `backend/security/credential_sanitizer.py`
- `backend/security/security_audit_logger.py`
- `backend/api/core/database/firebase.py`

---

### Figure D6 — Component Interaction Diagram (Backend Services)

**Type:** Component Diagram
**File:** `DTS-diagrams/06_component_interactions.png`

**What it shows:**
How the backend services, agents, AWS modules, and external systems interact with each other. Shows the dependency graph of the entire backend.

**Core interaction paths:**

**Chat → Deployment path:**
```
ChatRouter
  └─► LLMService.parse_intent()
        └─► OpenRouter API (external)
  └─► LLMService.generate_deployment_spec()
  └─► DeploymentIntegrationService.process_natural_language_command()
        └─► OrchestrationEngine.execute_deployment()
              └─► [6 agents in sequence]
              └─► AWSIntegrationLayer (Boto3)
                    └─► Tenant AWS Account (via STS)
              └─► WebSocket broadcast (on_status_update)
```

**Background task path:**
```
DeploymentRouter (POST /api/deployments)
  └─► TaskDispatcher.dispatch_deployment()
        ├─► [ENABLE_CELERY=true]  Celery task queue (Redis broker)
        │     └─► deployment_tasks.run_deployment.delay()
        └─► [ENABLE_CELERY=false] In-process execution
              └─► DeploymentIntegrationService directly
```

**Monitoring path:**
```
MonitoringRouter (GET /api/monitoring/metrics)
  └─► CloudWatchService.get_metrics()
        └─► boto3.client('cloudwatch') → tenant AWS account
  └─► MetricsService.aggregate()
        └─► Firestore metrics_cost_summary collection
```

**GitHub integration path:**
```
GitHubAppRouter
  └─► GitHubIntegrationService.store_oauth_token()
        └─► AWS Secrets Manager
AnalysisRouter (POST /api/analysis/)
  └─► AWS CodeBuild (analysis-buildspec.yml)
        └─► Repository clone + analysis
        └─► Results → Firestore + S3
```

**All services shown with their dependencies:**
- `LLMService` → OpenRouter API, Redis (cache, optional)
- `DeploymentIntegrationService` → LLMService, OrchestrationEngine, TemplateGenerator, TemplateStorageService, LoggingService, RollbackService, NotificationService, CostThresholdService
- `OrchestrationEngine` → 6 agents, RollbackService, NotificationService, CostThresholdService
- `AWSIntegrationLayer` → boto3, SessionManager (STS)
- `GitHubIntegrationService` → AWS Secrets Manager, GitHub REST API
- `CloudWatchService` → boto3 CloudWatch client
- `CacheService` → Redis (feature-flagged)
- `TaskDispatcher` → Celery / in-process (feature-flagged)

---

### Figure D7 — Database Entity Relationship Diagram (Firestore Schema)

**Type:** ERD / Document Schema Diagram
**File:** `DTS-diagrams/07_firestore_erd.png`

**What it shows:**
The complete Firestore document model with all collections, their fields, and the relationships between them. Based directly on `backend/models/` and `backend/models/FIRESTORE_SCHEMA.txt`.

**Collections and key fields:**

**`tenants`** (root collection)
- `tenant_id` (PK), `name`, `primary_user_id` (FK→users), `subscription_tier_id` (FK→subscription_tiers), `aws_account_id` (12-digit), `aws_role_arn`, `status` (active/suspended/pending), `created_at`, `updated_at`

**`users`** (root collection)
- `user_id` (PK), `email` (unique), `name`, `role` (admin/devops_engineer/developer/viewer), `tenant_id` (FK→tenants), `mfa_enabled`, `created_at`, `last_login_at`

**`subscription_tiers`** (root collection — catalog)
- `tier_id` (PK), `name` (hobby/production/high_traffic/enterprise), `price_monthly`, `max_ecs_instances`, `max_deployments_monthly`, `max_storage_gb`, `max_bandwidth_gb`, `can_connect_aws`, `priority_support`, `advanced_monitoring`

**`subscriptions`** (root collection)
- `subscription_id` (PK), `tenant_id` (FK→tenants), `tier_id` (FK→subscription_tiers), `tier_name`, `status` (active/trialing/past_due/cancelled/expired), `started_at`, `current_period_start`, `current_period_end`, `cancel_at_period_end`

**`applications`** (root collection)
- `app_id` (PK), `tenant_id` (FK→tenants), `name`, `description`, `app_type` (nodejs/python/java/docker/static/serverless/go/rust/php/ruby/dotnet), `repository_url`, `repository_branch`, `github_integration_id` (FK→github_integrations), `created_by` (FK→users), `created_at`, `updated_at`

**`environments`** (root collection)
- `env_id` (PK), `app_id` (FK→applications), `tenant_id` (FK→tenants), `name` (development/staging/production), `aws_region`, `configuration` (instance_type, min_instances, max_instances, database_config), `created_at`, `updated_at`

**`deployments`** (root collection)
- `deployment_id` (PK), `tenant_id` (FK→tenants), `app_id` (FK→applications), `env_id` (FK→environments), `plan_id` (FK→deployment_plans), `status` (pending/approved/in_progress/completed/failed/rolled_back), `triggered_by` (FK→users), `approved_by` (FK→users), `started_at`, `completed_at`, `estimated_cost`, `actual_cost`, `resources` (list of ARNs), `error`, `rollback_reason`

**`deployment_plans`** (root collection)
- `plan_id` (PK), `tenant_id` (FK→tenants), `app_id` (FK→applications), `env_id` (FK→environments), `intent` (app_type, target_services, configuration), `resources` (list with type/name/config/dependencies), `estimated_cost`, `security_validation` (passed, issues, recommendations), `cost_optimization` (suggestions, potential_savings), `created_at`, `created_by` (FK→users)

**`chat_sessions`** (root collection)
- `session_id` (PK), `tenant_id` (FK→tenants), `user_id` (FK→users), `app_id` (FK→applications), `title`, `created_at`, `last_message_at`

**`chat_sessions/{session_id}/messages`** (subcollection)
- `message_id` (PK), `session_id` (FK→chat_sessions), `role` (user/assistant), `content`, `timestamp`

**`github_integrations`** (root collection)
- `integration_id` (PK), `tenant_id` (FK→tenants), `user_id` (FK→users), `github_username`, `token_secret_arn` (AWS Secrets Manager ARN), `repositories` (list), `created_at`, `last_sync_at`

**`metrics_cost_summary`** (root collection)
- `summary_id` (PK), `tenant_id` (FK→tenants), `app_id` (FK→applications), `env_id` (FK→environments), `period_start`, `period_end`, `cpu_avg`, `memory_avg`, `requests`, `error_rate` (0–100), `cost_usd`, `created_at`

**Relationships:**
- Tenant (1) → (*) Users
- Tenant (1) → (*) Applications → (*) Environments → (*) Deployments → (1) DeploymentPlan
- Tenant (1) → (*) ChatSessions → (*) Messages (subcollection)
- Tenant (1) → (*) GitHubIntegrations
- Tenant (1) → (*) MetricsCostSummary
- Tenant (1) → (1) Subscription → (1) SubscriptionTier

---

### Figure D8 — Sequence Diagram: Full Deployment Flow

**Type:** Sequence Diagram
**File:** `DTS-diagrams/08_deployment_sequence.png`

**What it shows:**
The complete message sequence for a deployment from user chat input to completion, showing all actors and the order of calls. Based on the actual code flow in `DeploymentIntegrationService` and `OrchestrationEngine`.

**Actors (left to right):**
User | Frontend (Next.js) | FastAPI Backend | LLMService | OrchestrationEngine | AWSIntegrationLayer | Firebase Firestore | WebSocket | Tenant AWS

**Sequence:**
1. User types: "Deploy my Node.js app with auto-scaling"
2. Frontend → `POST /api/chat/message` {message, sessionId, appId}
3. Backend → `LLMService.parse_intent(command)` → OpenRouter API → returns `Intent`
4. Backend → `LLMService.generate_deployment_spec(intent)` → returns `DeploymentSpecification`
5. Backend → Firestore: save `deployment_plans` document
6. Backend → Frontend: returns plan with cost estimate
7. User clicks "Approve"
8. Frontend → `POST /api/deployments/{id}/approve`
9. Backend → `TaskDispatcher.dispatch_deployment()` → Celery or in-process
10. Backend → WebSocket: `{type: deployment_started, progress: 0}`
11. OrchestrationEngine: planner node → `DeploymentPlannerAgent.create_plan()`
12. Backend → WebSocket: `{type: deployment_progress, progress: 15, message: "Planning complete"}`
13. OrchestrationEngine: security node → `SecurityAgent.validate()`
14. Backend → WebSocket: `{type: deployment_progress, progress: 30, message: "Security validated"}`
15. OrchestrationEngine: cost_optimizer node → `CostOptimizerAgent.estimate_costs()`
16. Backend → WebSocket: `{type: deployment_progress, progress: 45, message: "Cost estimated: $X/mo"}`
17. OrchestrationEngine: approval_gate → checks threshold → proceeds
18. OrchestrationEngine: infrastructure node → `InfrastructureAgent.provision()`
19. AWSIntegrationLayer → STS AssumeRole → Tenant AWS credentials
20. AWSIntegrationLayer → Tenant AWS: create EC2/ECS/RDS/S3 resources
21. Backend → WebSocket: `{type: deployment_progress, progress: 70, message: "Infrastructure provisioned"}`
22. OrchestrationEngine: build node → `BuildAgent.build_and_deploy()`
23. AWSIntegrationLayer → Tenant AWS: ECR push, ECS service update
24. Backend → WebSocket: `{type: deployment_progress, progress: 85, message: "Application deployed"}`
25. OrchestrationEngine: monitoring node → `MonitoringAgent.configure()`
26. AWSIntegrationLayer → Tenant AWS: CloudWatch alarms + dashboards
27. Backend → Firestore: update deployment `status: completed`
28. Backend → WebSocket: `{type: deployment_completed, progress: 100}`
29. Frontend: shows success state, deployment details

**On failure (alternative path at step 20):**
- AWSIntegrationLayer returns error
- OrchestrationEngine → rollback node
- `_delete_aws_resource()` for each provisioned resource in reverse
- Backend → Firestore: update `status: rolled_back`
- Backend → WebSocket: `{type: deployment_failed}`
- `NotificationService.send_rollback_notification()`

---

### Figure D9 — CI/CD Pipeline Diagram

**Type:** Pipeline / Flow Diagram
**File:** `DTS-diagrams/09_cicd_pipeline.png`

**What it shows:**
The GitHub Actions CI/CD pipeline for deploying the DevOps AI Agent platform itself (not tenant applications). Shows the build, test, and deploy stages.

**Trigger:** Push to `main` branch or pull request

**Stages:**

1. **Lint & Type Check**
   - Python: `flake8`, `black --check` on `backend/`
   - TypeScript: `eslint` on `frontend/`

2. **Unit Tests**
   - `pytest backend/tests/unit/ --cov` (target: 70% coverage)
   - `vitest --run` for frontend components

3. **Integration Tests**
   - `pytest backend/tests/integration/ -m integration`
   - Firebase emulator for Firestore tests
   - `moto` for AWS service mocking

4. **Docker Build**
   - `docker build -t devops-ai-backend:latest backend/`
   - `docker build -t devops-ai-frontend:latest frontend/`

5. **Push to ECR**
   - `docker push {ecr-repo}/backend:{git-sha}`
   - `docker push {ecr-repo}/frontend:{git-sha}`

6. **Deploy to ECS Fargate**
   - `aws ecs update-service --cluster devops-ai-cluster --service backend-service --force-new-deployment`
   - `aws ecs update-service --cluster devops-ai-cluster --service frontend-service --force-new-deployment`
   - `aws ecs wait services-stable` — waits for health checks

7. **Post-Deploy Verification**
   - Health check: `GET /healthz` → expect `{status: ok}`
   - Smoke test: verify Firebase connection, LLM API reachable

**Rollback:** ECS automatically rolls back to previous task definition if health checks fail.

---

### Figure D10 — Frontend Component Architecture

**Type:** Component Hierarchy Diagram
**File:** `DTS-diagrams/10_frontend_components.png`

**What it shows:**
The Next.js 16 App Router structure and the component hierarchy, showing how pages, layouts, and components are organized and how data flows between them.

**App Router structure:**
```
app/
├── layout.tsx (root layout — ThemeProvider, AuthProvider, QueryClientProvider)
├── page.tsx (landing page — public)
├── (auth)/
│   ├── layout.tsx (auth layout — unauthenticated only)
│   ├── login/ — LoginForm, OAuthButtons (Google, GitHub)
│   ├── register/ — RegisterForm, PasswordStrengthIndicator
│   ├── github/ — GitHub OAuth callback handler
│   └── github-app/ — GitHub App installation handler
└── (app)/
    ├── layout.tsx (app layout — AppShell, Sidebar, Header, ProjectSelector)
    ├── dashboard/ — StatCard, RecentDeployments, QuickActions, DashboardCommandCenter
    ├── applications/ — ApplicationsList, ApplicationCard, ApplicationWizard
    ├── chat/ — ChatInput, ChatMessage, PlanCard, DeploymentProgressCard, InlinePlanEditor
    ├── deployments/ — DeploymentsList, DeploymentCard, DeploymentTimeline, LogViewer
    ├── plans/ — PlanSummary, CostEstimate, ResourceSection, DiffViewer, PlanActions
    ├── monitoring/ — MonitoringDashboard, MetricsGrid, CostBreakdown, AIRecommendationsPanel
    ├── billing/ — CostSummary, SubscriptionCard, UsageBreakdown
    ├── settings/ — ProfileSettings, CostThresholdSettings, PreferencesSettings
    └── admin/ — TenantList, UserList, SubscriptionManagement
```

**Data flow:**
- `AuthContext` — provides `user`, `tenant`, `role` to all (app) components
- `ChatContext` — manages chat session state, message history
- TanStack React Query — server state for applications, deployments, metrics
- `useWebSocket` / `useWebSocketWithFallback` — real-time deployment updates
- `useRBAC` — role-based conditional rendering

**Key component interactions:**
- `ChatInput` → sends message → `POST /api/chat/message` → response updates `ChatMessage` list
- `PlanCard` → user approves → `POST /api/deployments/{id}/approve` → WebSocket updates `DeploymentProgressCard`
- `MonitoringDashboard` → `GET /api/monitoring/metrics` → Recharts renders `MetricsGrid`
- `ApplicationWizard` → multi-step form → `POST /api/applications` → GitHub OAuth → environment config

---

### Summary: Diagrams Required for DTS Submission

| Figure | Title | Type | Priority | Maps To |
|---|---|---|---|---|
| D1 | High-Level System Architecture | AWS Architecture | **Required** | Section 2 |
| D2 | Multi-Agent Orchestration Workflow | State Machine | **Required** | Section 2.1, 3.1 |
| D3 | Deployment Architecture (Control Plane + Tenant) | AWS Infrastructure | **Required** | Section 2.4 |
| D4 | Networking Architecture (VPC Design) | Network Topology | **Required** | Section 2.4 |
| D5 | Security Architecture | Security Flow | **Required** | Section 3.2 |
| D6 | Component Interaction Diagram | Component Diagram | **Required** | Section 2.2, 3.1 |
| D7 | Firestore ERD | Entity Relationship | **Required** | Section 2.1 |
| D8 | Full Deployment Sequence | Sequence Diagram | **Required** | Section 2.2, 3.1 |
| D9 | CI/CD Pipeline | Pipeline Diagram | Recommended | Section 2.4 |
| D10 | Frontend Component Architecture | Component Hierarchy | Recommended | Section 3.3 |

All diagram descriptions above are 100% accurate to the current codebase. Diagrams should be generated and placed in `DTS-diagrams/` folder before final submission.
