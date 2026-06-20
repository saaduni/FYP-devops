# DevOps AI Agent — Complete CodeMap

> Generated codebase navigation guide for `Icecubesaad/devops-ai-agent`.

---

## 1. Project Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                    DevOps AI Agent Platform                     │
│          AI-powered AWS deployment & infrastructure             │
│              automation with multi-agent orchestration            │
└─────────────────────────────────────────────────────────────────┘
```

| Tier | Technology | Role |
|------|-----------|------|
| **Frontend** | Next.js 14+ (App Router), TypeScript, Tailwind | User dashboard, chat, deployment UI |
| **Backend API** | Python FastAPI | Gateway, auth, business logic |
| **Orchestration** | LangGraph + custom agents | Multi-agent deployment pipeline |
| **AI Services** | OpenRouter / LLM | Code analysis, Dockerfile generation, planning |
| **Cloud Infra** | AWS (ECS, Lambda, EC2, S3, RDS, ALB) | Target deployment platform |
| **Data** | Firebase Firestore | Application state, users, deployments |
| **Queue** | Celery + Redis (optional) | Background job processing |
| **IaC** | Terraform | Production infrastructure modules |

---

## 2. Repository Structure

```
devops-ai-agent/
├── frontend/                    # Next.js 14+ application
│   ├── src/
│   │   ├── app/                 # App Router (Next.js 14)
│   │   │   ├── (app)/           # Authenticated routes
│   │   │   │   ├── admin/
│   │   │   │   ├── applications/
│   │   │   │   ├── billing/
│   │   │   │   ├── chat/
│   │   │   │   ├── dashboard/
│   │   │   │   ├── deployments/
│   │   │   │   ├── monitoring/
│   │   │   │   ├── plans/
│   │   │   │   └── settings/
│   │   │   ├── (auth)/          # Unauthenticated routes
│   │   │   │   ├── login/
│   │   │   │   ├── register/
│   │   │   │   └── github/
│   │   │   └── api/             # Frontend API routes (BFF/proxy)
│   │   ├── components/          # React components by domain
│   │   │   ├── applications/
│   │   │   ├── chat/
│   │   │   ├── dashboard/
│   │   │   ├── deployments/
│   │   │   ├── infrastructure/
│   │   │   ├── landing/
│   │   │   ├── layout/
│   │   │   ├── monitoring/
│   │   │   ├── plans/
│   │   │   ├── ui/              # Shared UI primitives
│   │   │   └── websocket/
│   │   ├── contexts/            # React context providers
│   │   ├── hooks/               # Custom React hooks
│   │   ├── lib/                 # Utilities, actions, API client
│   │   │   ├── actions/         # Server actions
│   │   │   ├── api-client.ts    # HTTP client
│   │   │   ├── websocket.ts     # WebSocket client
│   │   │   ├── validation.ts    # Zod schemas
│   │   │   └── config/          # App config
│   │   └── types/               # Shared TypeScript types
│   ├── e2e/                     # Playwright E2E tests
│   └── package.json
│
├── backend/                     # Python FastAPI application
│   ├── api/
│   │   ├── main.py              # FastAPI entry point (routers, middleware)
│   │   ├── app.py               # Secondary app factory
│   │   ├── core/
│   │   │   ├── database/        # Firebase initialization
│   │   │   ├── dependencies.py  # FastAPI dependencies
│   │   │   ├── gateway.py       # API gateway logic
│   │   │   ├── middleware/      # Tenant, rate limiting middleware
│   │   │   ├── models.py        # Pydantic request/response models
│   │   │   ├── rate_limiter.py  # Throttling logic
│   │   │   ├── security/        # Auth, JWT, RBAC
│   │   │   ├── services/        # Business logic services
│   │   │   ├── routes/          # FastAPI route modules
│   │   │   ├── websocket_manager.py     # WS connection mgmt
│   │   │   └── websocket_protocol.py    # WS message protocol
│   │   └── run_server.py        # Uvicorn runner
│   ├── agents/                  # LangGraph deployment agents
│   │   ├── deployment_planner_agent.py
│   │   ├── security_agent.py
│   │   ├── cost_optimizer_agent.py
│   │   ├── infrastructure_agent.py
│   │   ├── build_agent.py
│   │   └── monitoring_agent.py
│   ├── core/
│   │   ├── orchestration_engine.py   # LangGraph workflow engine
│   │   ├── intent_parser.py
│   │   ├── feature_flags.py
│   │   └── models.py            # GraphState, Specs, AgentType
│   ├── services/                # Standalone backend services
│   │   ├── deployment_service.py
│   │   ├── deployment_job_service.py
│   │   ├── github_integration_service.py
│   │   ├── llm_service.py
│   │   ├── notification_service.py
│   │   ├── rollback_service.py
│   │   ├── template_generator.py
│   │   ├── cloudwatch_service.py
│   │   └── cost_tracking_service.py
│   ├── aws/                     # AWS resource modules
│   │   ├── integration_layer.py
│   │   ├── session_manager.py
│   │   ├── cloudformation_module.py
│   │   ├── ec2_module.py
│   │   ├── lambda_module.py
│   │   ├── s3_module.py
│   │   ├── rds_module.py
│   │   └── terraform/           # Terraform wrappers
│   ├── models/                  # SQLAlchemy / data models
│   │   ├── base.py
│   │   ├── tenant.py
│   │   └── subscription.py
│   ├── tasks/                   # Celery background tasks
│   ├── tests/                   # Pytest suites
│   ├── scripts/                 # Dev/ops scripts
│   ├── run_actual_deployment_pipeline.py   # CLI pipeline runner
│   ├── run_fullstack_pipeline.py           # Fullstack CLI runner
│   └── celery_app.py            # Celery worker entry
│
├── infrastructure/              # Terraform IaC
│   ├── modules/
│   │   ├── alb/                 # Application Load Balancer
│   │   ├── cloudfront/          # CDN distribution
│   │   └── vpc/                 # VPC networking
│   └── production/
│       ├── main.tf
│       ├── variables.tf
│       └── outputs.tf
│
├── DTS-diagrams/               # Architecture documentation
├── _archive/                   # Legacy code
└── repo-for-testing/           # Test repositories
```

---

## 3. High-Level Architecture

```mermaid
flowchart TB
    subgraph FE["Frontend (Next.js 14)"]
        A["App Router<br/>(app) / (auth)"]
        C["Components<br/>(Domain-organized)"]
        H["Hooks / Contexts"]
        WS_FE["WebSocket Client"]
    end

    subgraph BE["Backend API (FastAPI)"]
        API["main.py<br/>Router Registry"]
        MW["Middleware<br/>CORS / Tenant / RateLimit"]
        RT["Routes<br/>Auth / Deploy / Chat / Admin"]
        SV["Core Services<br/>Deployment / AI / GitHub"]
        FB["Firebase<br/>Firestore"]
    end

    subgraph ORCH["Orchestration Layer"]
        OE["OrchestrationEngine<br/>(LangGraph)"]
        AGENTS["Agents"]
        MEM["MemorySaver<br/>(State)"]
    end

    subgraph AWS["AWS Cloud"]
        ECS["ECS / EC2 / Lambda"]
        S3["S3"]
        RDS["RDS"]
        CF["CloudFront / ALB"]
    end

    FE <-->|"HTTP / WebSocket"| BE
    BE -->|"Dispatch"| ORCH
    ORCH -->|"Provision & Deploy"| AWS
    BE -->|"Read/Write"| FB
    ORCH -->|"Store Logs/State"| FB
```

---

## 4. Frontend CodeMap

### 4.1 App Router Structure

| Route Group | Path | Purpose |
|-------------|------|---------|
| `(app)` | `/dashboard` | Main dashboard |
| `(app)` | `/applications` | App management |
| `(app)` | `/deployments` | Deployment history |
| `(app)` | `/chat` | AI chat interface |
| `(app)` | `/monitoring` | CloudWatch metrics |
| `(app)` | `/billing` | Cost & subscriptions |
| `(app)` | `/settings` | User/org settings |
| `(app)` | `/admin` | Admin panel |
| `(auth)` | `/login` | Authentication |
| `(auth)` | `/register` | Registration |
| `(auth)` | `/github` | GitHub OAuth |
| `api` | `/api/*` | Next.js API routes (BFF) |

### 4.2 Component Domains

```
components/
├── accessibility/     # A11y helpers
├── applications/      # App cards, forms, lists
├── chat/              # Chat UI, message bubbles, input
├── dashboard/         # Widgets, stat cards
├── deployments/       # Status badges, logs viewer
├── error/             # Error boundaries
├── form/              # Reusable form elements
├── infrastructure/    # Infra diagram previews
├── landing/           # Marketing page sections
├── layout/            # Navbar, sidebar, footer
├── monitoring/        # Metric charts, alarms
├── plans/             # Pricing cards
├── shared/            # Truly generic components
├── toast/             # Notification system
├── ui/                # Button, Input, Card, Dialog...
└── websocket/         # Connection status indicator
```

### 4.3 Key Frontend Files

```
src/
├── lib/
│   ├── api-client.ts           # Axios/Fetch wrapper with auth headers
│   ├── websocket.ts            # WebSocket connection + reconnection logic
│   ├── websocket-validator.ts  # Zod schema validation for WS payloads
│   ├── validation.ts           # Form/input Zod schemas
│   ├── query-client.tsx        # TanStack Query provider
│   └── actions/                # Next.js server actions
├── hooks/
│   ├── useAuth.ts
│   ├── useDeployments.ts
│   ├── useWebSocket.ts
│   └── ...
└── contexts/
    ├── AuthContext.tsx
    ├── ThemeContext.tsx
    └── ...
```

---

## 5. Backend CodeMap

### 5.1 API Layer (`backend/api/`)

```mermaid
flowchart LR
    subgraph API_GATEWAY["FastAPI Gateway (main.py)"]
        M["main.py"]
        CORS["CORSMiddleware"]
        TENANT["TenantMiddleware"]
        RQ["RequestTiming<br/>Middleware"]
    end

    M --> AUTH["/api/auth"]
    M --> GH["/api/github-app"]
    M --> DEP["/api/deploy"]
    M --> CHAT["/api/chat"]
    M --> MON["/api/monitoring"]
    M --> APP["/api/applications"]
    M --> BILL["/api/billing"]
    M --> ANAL["/api/analysis"]
    M --> WS["/api/websocket"]
    M --> WH["/api/webhooks"]
```

#### Route Modules (`backend/api/core/routes/`)

| Router | File | Purpose |
|--------|------|---------|
| `auth` | `auth/routes.py` | JWT login, register, OAuth |
| `github_app` | `github_app/routes.py` | GitHub App installation, webhooks |
| `deploy` | `deploy/routes.py` | Trigger deployments, status |
| `chat` | `chat/routes.py` | AI chat streaming endpoint |
| `monitoring` | `monitoring/routes.py` | CloudWatch metrics, alarms |
| `applications` | `applications/routes.py` | CRUD for app records + env vars |
| `deployments` | `deployments/routes.py` | Deployment history & logs |
| `billing` | `billing/routes.py` | Cost tracking, thresholds |
| `analysis` | `analysis/routes.py` | Repo analysis results |
| `websocket` | `websocket/routes.py` | WS endpoint registration |
| `webhooks` | `webhooks/routes.py` | External webhook handlers |
| `admin` | `admin/routes.py` | Admin operations |

### 5.2 Core Services (`backend/api/core/services/`)

```mermaid
flowchart TB
    subgraph CORE_SV["Core Business Services"]
        DS["deployment_service.py<br/>Main deployment orchestrator"]
        DPL["deployment_policy_service.py<br/>Policy enforcement"]
        DINF["deployment_inference.py<br/>Auto-service detection"]
        FSO["fullstack_orchestrator.py<br/>Frontend+Backend together"]
        ACA["ai_code_analyzer.py<br/>LLM-powered code analysis"]
        CA["code_analyzer.py<br/>Static repo analysis"]
        RC["repo_classifier.py<br/>Framework detection"]
        RAS["repo_analysis_service.py<br/>Analysis pipeline"]
        GH["github_service.py<br/>GitHub API wrapper"]
        GHA["github_app_service.py<br/>GitHub App logic"]
        GHWH["webhook_build_service.py<br/>Build on push"]
        CB["codebuild_service.py<br/>AWS CodeBuild driver"]
        CC["cost_calculator.py<br/>Cost estimation"]
        CT["cost_tracking_service.py<br/>Spend tracking"]
        CS["cleanup_service.py<br/>Resource cleanup"]
        RS["resource_scanner.py<br/>AWS resource discovery"]
    end
```

### 5.3 Multi-Agent Orchestration (`backend/core/` + `backend/agents/`)

```mermaid
flowchart LR
    START(["START"]) --> PL["Planner<br/>deployment_planner_agent.py"]
    PL --> SEC["Security<br/>security_agent.py"]
    SEC --> CO["Cost Optimizer<br/>cost_optimizer_agent.py"]
    CO --> AG["Approval Gate"]
    AG -->|Proceed| INF["Infrastructure<br/>infrastructure_agent.py"]
    AG -->|Reject| END1(["END"])
    INF --> BL["Build<br/>build_agent.py"]
    BL --> MON["Monitoring<br/>monitoring_agent.py"]
    MON --> END2(["END"])
    INF -->|Error| RB["Rollback"]
    BL -->|Error| RB
    RB --> END3(["END"])

    style AG fill:#f9f,stroke:#333
    style RB fill:#faa,stroke:#333
```

#### Agent Responsibilities

| Agent | File | Role |
|-------|------|------|
| **Planner** | `deployment_planner_agent.py` | Creates deployment specification from user intent |
| **Security** | `security_agent.py` | IAM policies, security groups, least-privilege review |
| **Cost Optimizer** | `cost_optimizer_agent.py` | Right-sizing, reserved instance recommendations |
| **Infrastructure** | `infrastructure_agent.py` | VPC, ALB, ECS/EC2/Lambda provisioning |
| **Build** | `build_agent.py` | Dockerfile generation, ECR push, ECS task registration |
| **Monitoring** | `monitoring_agent.py` | CloudWatch alarms, dashboards, log groups |

### 5.4 AWS Integration (`backend/aws/`)

```mermaid
flowchart TB
    IL["integration_layer.py<br/>Unified AWS dispatcher"]
    SM["session_manager.py<br/>Boto3 session + STS"]

    IL --> CF["cloudformation_module.py"]
    IL --> EC2["ec2_module.py"]
    IL --> LM["lambda_module.py"]
    IL --> S3["s3_module.py"]
    IL --> RDS["rds_module.py"]
    IL --> TF["terraform/..."]
```

### 5.5 Standalone Services (`backend/services/`)

These are lower-level shared services used by both API and agents:

| Service | Purpose |
|---------|---------|
| `deployment_integration_service.py` | Bridge between old/new deployment flows |
| `deployment_job_service.py` | Async job lifecycle management |
| `github_integration_service.py` | GitHub repo parsing, cloning, zip handling |
| `llm_service.py` | LLM client (OpenRouter, prompt templates) |
| `notification_service.py` | Email/Slack alerts |
| `rollback_service.py` | Automated rollback triggers |
| `template_generator.py` | CloudFormation / Terraform template generation |
| `cloudwatch_service.py` | Metrics & log retrieval |
| `cache_service.py` | Redis / in-memory caching |
| `redis_service.py` | Redis connection management |
| `metrics_service.py` | Internal app metrics |

---

## 6. Data Flow Maps

### 6.1 Deployment Pipeline Flow

```mermaid
sequenceDiagram
    actor U as User
    participant FE as Frontend
    participant API as FastAPI
    participant DS as DeploymentService
    participant ACA as AICodeAnalyzer
    participant RC as RepoClassifier
    participant OE as OrchestrationEngine
    participant AG as BuildAgent
    participant AWS as AWS ECS

    U->>FE: Submit GitHub URL
    FE->>API: POST /api/deploy
    API->>DS: deploy_application()
    DS->>ACA: analyze_repository()
    ACA->>RC: classify_framework()
    ACA-->>DS: codeAnalysis + components
    DS->>DS: Store in Firestore
    DS->>OE: start_deployment(spec)
    OE->>AG: build_and_deploy()
    AG->>AG: Generate Dockerfile (AI)
    AG->>AG: ECR build & push
    AG->>AWS: Register ECS task / deploy
    AWS-->>AG: Service stable
    AG-->>OE: success
    OE-->>DS: deployment complete
    DS-->>API: result
    API-->>FE: SSE / WS update
    FE-->>U: Deployment done
```

### 6.2 Fullstack Pipeline (`run_fullstack_pipeline.py`)

```mermaid
flowchart TB
    INPUT["GitHub URL<br/>+ User ID"] --> ANALYSIS["AI Analysis<br/>(framework, ports, Dockerfile)"]
    ANALYSIS --> CLASSIFY["Repo Classification<br/>(frontend + backend components)"]
    CLASSIFY --> FS["FullstackOrchestrator"]
    FS --> FE_BUILD["Frontend Build<br/>(Next.js → S3/CloudFront)"]
    FS --> BE_BUILD["Backend Build<br/>(ECS/Lambda)"]
    FE_BUILD --> DEPLOY_FE["Deploy Frontend"]
    BE_BUILD --> DEPLOY_BE["Deploy Backend"]
    DEPLOY_FE --> OUTPUT["Return URLs"]
    DEPLOY_BE --> OUTPUT
```

---

## 7. Infrastructure CodeMap

```mermaid
flowchart TB
    subgraph PROD["Production (Terraform)"]
        PM["main.tf"]
        PV["variables.tf"]
        PO["outputs.tf"]
    end

    subgraph MOD["Modules"]
        ALB["alb/<br/>Load Balancer + Target Group"]
        CF["cloudfront/<br/>CDN + OAI"]
        VPC["vpc/<br/>Subnets + NAT + IGW"]
    end

    PM --> ALB
    PM --> CF
    PM --> VPC
```

---

## 8. Key Entry Points & Scripts

| File | Purpose | How to Run |
|------|---------|-----------|
| `frontend/package.json` | Next.js dev server | `npm run dev` |
| `backend/api/main.py` | FastAPI server | `uvicorn api.main:app` |
| `backend/celery_app.py` | Celery worker | `celery -A celery_app worker` |
| `backend/run_actual_deployment_pipeline.py` | CLI deployment runner | `python run_actual_deployment_pipeline.py <repo-url>` |
| `backend/run_fullstack_pipeline.py` | Fullstack CLI runner | `python run_fullstack_pipeline.py <repo-url>` |
| `backend/start_backend.ps1` | PowerShell backend starter | `.\start_backend.ps1` |
| `backend/start-celery.ps1` | PowerShell Celery starter | `.\start-celery.ps1` |
| `infrastructure/production/` | Terraform root | `terraform init && terraform apply` |

---

## 9. Configuration & Environment

```mermaid
flowchart LR
    subgraph ENV["Environment Variables"]
        FE_ENV["frontend/.env<br/>NEXT_PUBLIC_API_URL"]
        BE_ENV["backend/api/.env<br/>DATABASE_URL, OPENROUTER_API_KEY"]
        AWS_ENV["AWS Credentials<br/>AWS_ACCESS_KEY_ID, etc."]
    end

    subgraph FF["Feature Flags"]
        F1["enable_redis"]
        F2["enable_celery"]
        F3["enable_multi_tenancy"]
        F4["enable_sts_assume_role"]
        F5["enable_enhanced_monitoring"]
    end

    BE_ENV --> FF
```

---

## 10. Testing Structure

```
backend/tests/
├── integration/
│   └── test_end_to_end_deployment.py
├── test_build_service_specific_prompt.py
├── test_component_selection_fix.py
└── test_determine_aws_service.py

frontend/src/lib/__tests__/
└── (frontend unit tests)

frontend/e2e/
└── (Playwright tests)
```

---

## 11. Notable Patterns & Conventions

- **AI-First Build**: `build_agent.py` uses an LLM Build Planner to generate Dockerfiles; validation rejects non-HTTP-serving runtimes.
- **ECS Hardening**: Post-build stabilization checks ECR image availability, ECS events, ALB target health before marking success.
- **Port Detection**: `deployment_service.py` → `infrastructure_agent.py` passes detected `container_port` + `health_check_path` dynamically.
- **Multi-Framework Support**: Auto-detection for Node.js, Python (Django/Flask/FastAPI), Go, Rust, PHP/Laravel, Ruby/Rails, Java, .NET.
- **LangGraph Memory**: `MemorySaver` enables resumable deployment conversations.
- **Tenant Isolation**: `TenantMiddleware` injects tenant context; Firestore paths are tenant-scoped.
- **Cost Gates**: Approval gate in orchestration can pause deployment for manual cost review.

---

*This CodeMap is a living document. Regenerate when major architectural changes occur.*
