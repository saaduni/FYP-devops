# Azure Production Deployment — DevOps AI Agent

Complete guide to deploy **frontend (Next.js)**, **backend (FastAPI)**, **Celery workers**, and **Redis** on Azure for production.

This document is tailored to this repository’s layout and environment variables. It follows current Azure guidance (Container Apps, Azure Cache for Redis, Private Link, Key Vault, KEDA scaling).

---

## Table of contents

1. [Architecture overview](#1-architecture-overview)
2. [How this app uses Redis and Celery](#2-how-this-app-uses-redis-and-celery)
3. [Azure services (recommended)](#3-azure-services-recommended)
4. [Prerequisites](#4-prerequisites) (includes [URLs without a custom domain](#urls-without-a-custom-domain))
5. [Production topology](#5-production-topology)
6. [Docker images](#6-docker-images)
7. [Environment variables](#7-environment-variables)
8. [Step-by-step deployment (Azure CLI)](#8-step-by-step-deployment-azure-cli)
9. [Scaling and reliability](#9-scaling-and-reliability)
10. [Security checklist](#10-security-checklist)
11. [CI/CD (GitHub Actions outline)](#11-cicd-github-actions-outline)
12. [Verification](#12-verification)
13. [Troubleshooting](#13-troubleshooting)
14. [Cost and operations notes](#14-cost-and-operations-notes)

---

## 1. Architecture overview

```mermaid
flowchart TB
  subgraph Internet
    Users[Users / Browsers]
  end

  subgraph Azure["Azure (Production)"]
    FD[Azure Front Door + WAF<br/>optional]
    FE[Container App: frontend<br/>Next.js :3000]
    API[Container App: backend<br/>FastAPI :8000]
    CW[Container App: celery-worker<br/>prefork pool]
    CB[Container App: celery-beat<br/>optional scheduler]

  subgraph Data["Managed services"]
      Redis[(Azure Cache for Redis<br/>broker + cache + WS fanout)]
      KV[Azure Key Vault<br/>secrets]
      ACR[Azure Container Registry]
      LA[Log Analytics / App Insights]
    end
  end

  subgraph External["External (existing)"]
    FB[(Firebase Firestore)]
    AWS[AWS APIs<br/>deploy target]
    OR[OpenRouter / LLM]
    GH[GitHub OAuth / App]
  end

  Users --> FE
  Users --> API
  FE -->|HTTPS REST + WS| API
  FD -.->|optional custom domain| FE
  FD -.->|optional| API
  API --> Redis
  CW --> Redis
  CB --> Redis
  API --> FB
  API --> AWS
  API --> OR
  API --> GH
  CW --> FB
  CW --> AWS
  API -.-> KV
  CW -.-> KV
  FE -.-> KV
  API --> LA
  CW --> LA
  FE --> LA
```

**Traffic flow**

| Path | Description |
|------|-------------|
| Browser → Frontend | Static/UI from Next.js Container App |
| Browser → Backend API | `NEXT_PUBLIC_API_URL` → FastAPI `/api/*` |
| Browser → WebSocket | `NEXT_PUBLIC_WS_URL` → FastAPI `/api/ws/*` |
| API → Celery | Enqueues tasks via Redis broker (`CELERY_BROKER_URL`) |
| Celery → API | Pushes deployment events to Redis LISTs; API WebSocket handlers poll and relay to clients |
| All apps → Firebase | Primary application database (not hosted on Azure) |

---

## 2. How this app uses Redis and Celery

From `backend/celery_app.py`, `backend/api/.env.example`, and WebSocket/deployment services:

| Concern | Env vars | Behavior |
|---------|----------|----------|
| Feature flags | `ENABLE_REDIS=true`, `ENABLE_CELERY=true` | Required in production; otherwise in-process fallbacks run |
| Redis URL | `REDIS_URL` or `REDIS_HOST`/`REDIS_PORT`/`REDIS_PASSWORD` | Cache, Celery broker/backend, WebSocket cross-replica fanout |
| Celery broker | `CELERY_BROKER_URL` (defaults to `redis://localhost:6379/0`) | Same Redis instance as broker and result backend in current code |
| Worker pool | `CELERY_WORKER_POOL=prefork`, `CELERY_WORKER_CONCURRENCY=4` | Use **prefork** on Linux containers (not `solo`, which is for Windows dev) |

**Registered Celery tasks** (`backend/tasks/`):

- Deployments: `run_deployment_pipeline`, `run_fullstack_deployment`, `run_env_vars_redeploy`
- Admin: tenant scan/cleanup, suspend/activate
- Billing: `sync_monthly_costs` (comment suggests daily beat schedule)
- Deletion: application AWS cleanup, CloudFront teardown

**WebSockets:** Workers `RPUSH` to Redis lists; API replicas `LPOP` and forward to connected clients. Multiple API replicas are supported when Redis is enabled.

---

## 3. Azure services (recommended)

| Component | Azure service | Why |
|-----------|---------------|-----|
| Frontend | **Azure Container Apps** | Serverless containers, HTTPS ingress, scale-to-zero option |
| Backend API | **Azure Container Apps** | Same environment, HTTP scaling, secrets integration |
| Celery worker | **Azure Container Apps** (separate app) | Independent CPU/memory scaling from API |
| Redis | **Azure Cache for Redis** (Standard C1+ prod) | Managed HA, TLS, Private Link; not App Service sidecar |
| Images | **Azure Container Registry (ACR)** | Private images, `az acr build` |
| Secrets | **Azure Key Vault** + ACA secret refs | No secrets in image or git |
| Logs/metrics | **Log Analytics** + **Application Insights** | ACA built-in integration |
| Public ingress (prod) | **Container Apps default HTTPS FQDN** | No custom domain required; Azure issues `*.azurecontainerapps.io` |
| Public ingress (later) | **Azure Front Door** + WAF (optional) | Only if you add a custom domain later |

**Azure best practices applied**

- Run **four logical workloads** as separate Container Apps: `frontend`, `backend`, `celery-worker`, optional `celery-beat`.
- Use **Azure Cache for Redis** with TLS (`rediss://`, port **6380**), not a containerized Redis in production.
- Put Redis and ACA in a **VNet** with **Private Link**; disable public access on Redis when possible.
- Store connection strings and API keys in **Key Vault**; reference via Container Apps secrets.
- Set API `minReplicas` ≥ **1** if you rely on WebSockets and want no cold-start on WS connect.
- Use **KEDA** (built into ACA) for HTTP (API/frontend) and Redis list length (workers).
- Enable **managed identity** for ACR pull and Key Vault access.
- Use **revision labels** / multiple revisions for blue-green style rollouts.

References:

- [Deploy FastAPI to Container Apps](https://learn.microsoft.com/en-us/azure/developer/python/tutorial-containerize-simple-web-app)
- [Container Apps scaling (KEDA)](https://learn.microsoft.com/en-us/azure/container-apps/scale-app)
- [Azure Cache for Redis + Private Link](https://learn.microsoft.com/en-us/azure/azure-cache-for-redis/cache-private-link)
- [Container Apps networking (CAF)](https://learn.microsoft.com/en-us/azure/cloud-adoption-framework/scenarios/app-platform/container-apps/networking)

---

## 4. Prerequisites

### Tools

```bash
# Azure CLI 2.50+
az version

# Docker
docker version

# Optional
az extension add --name containerapp --upgrade
```

### Azure subscription

- Contributor (or equivalent) on subscription/resource group
- Quota for Container Apps and Azure Cache for Redis in target region

### External accounts (unchanged)

- **Firebase** project + service account (backend `FIREBASE_*`)
- **AWS** IAM credentials for deployment automation (`AWS_*`)
- **OpenRouter** API key (`OPENROUTER_API_KEY`)
- **GitHub App / OAuth** (`GITHUB_*`)

### Naming variables (used below)

```bash
# Customize these
export AZURE_LOCATION=eastus
export AZURE_RG=rg-devops-ai-agent-prod
export AZURE_PREFIX=devopsai
export AZURE_ACR_NAME="${AZURE_PREFIX}acr"   # must be globally unique, alphanumeric only
export AZURE_KV_NAME="${AZURE_PREFIX}-kv-prod"
export AZURE_REDIS_NAME="${AZURE_PREFIX}-redis-prod"
export AZURE_CA_ENV="${AZURE_PREFIX}-cae-prod"
export AZURE_LOG_WS="${AZURE_PREFIX}-logs-prod"
```

### URLs without a custom domain

You do **not** need your own domain for production on Azure. Each Container App with external ingress gets a free HTTPS URL:

```text
https://<app-name>.<random-id>.<region>.azurecontainerapps.io
```

Example after deploy:

| App | Example FQDN |
|-----|----------------|
| Frontend | `https://devopsai-frontend.nicegrass-abc123.eastus.azurecontainerapps.io` |
| Backend API | `https://devopsai-backend.nicegrass-abc123.eastus.azurecontainerapps.io` |

**How to read them:**

```bash
export BACKEND_FQDN=$(az containerapp show \
  --name "${AZURE_PREFIX}-backend" \
  --resource-group "$AZURE_RG" \
  --query properties.configuration.ingress.fqdn -o tsv)

export FRONTEND_FQDN=$(az containerapp show \
  --name "${AZURE_PREFIX}-frontend" \
  --resource-group "$AZURE_RG" \
  --query properties.configuration.ingress.fqdn -o tsv)

echo "Backend:  https://${BACKEND_FQDN}"
echo "Frontend: https://${FRONTEND_FQDN}"
```

Use those values everywhere the doc says `${BACKEND_FQDN}` or `${FRONTEND_FQDN}`:

| Setting | Value |
|---------|--------|
| `NEXT_PUBLIC_API_URL` | `https://${BACKEND_FQDN}/api` |
| `NEXT_PUBLIC_WS_URL` | `wss://${BACKEND_FQDN}` |
| `API_URL` (frontend server-side) | `https://${BACKEND_FQDN}/api` |
| `ALLOWED_ORIGINS` | `https://${FRONTEND_FQDN}` |
| `WEBHOOK_BASE_URL` | `https://${BACKEND_FQDN}` |
| GitHub OAuth callback | `https://${BACKEND_FQDN}/api/auth/github/callback` (and other routes you use) |

**Deploy order:** backend first → read `BACKEND_FQDN` → build frontend image with that URL → deploy frontend → set `ALLOWED_ORIGINS` on backend to `FRONTEND_FQDN`.

Custom domains (`api.yourcompany.com`) are optional and covered in [§8.10 Optional: custom domain later](#810-optional-custom-domain-later).

---

## 5. Production topology

### Minimal production (single region)

```
Resource group: rg-devops-ai-agent-prod
├── Log Analytics workspace
├── Application Insights (linked)
├── Azure Container Registry
├── Azure Cache for Redis (Standard, TLS, non-cluster unless needed)
├── Container Apps Environment (VNet-injected recommended)
│   ├── ca-frontend   (ingress: external)
│   ├── ca-backend    (ingress: external, minReplicas: 1)
│   ├── ca-celery     (ingress: none)
│   └── ca-celery-beat (ingress: none, replicas: 1)  # optional
└── Key Vault (secrets)
```

### Hardened production

- VNet with subnets: `/23` delegated (ACA), `/24` private endpoints (Redis)
- Redis: `publicNetworkAccess=Disabled`, Private Link only
- ACA environment: internal ingress + **Azure Front Door** with Private Link origin
- **Azure Front Door WAF** policy on public endpoints

---

## 6. Docker images

The repo does not commit production Dockerfiles under `backend/` and `frontend/`; deployment logs show generated patterns. Use these production-oriented definitions.

### 6.1 Backend API — `backend/Dockerfile`

```dockerfile
FROM python:3.12-slim

WORKDIR /app

# Install production dependencies
COPY requirements-prod.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Application code (api must be importable as "main" from api dir)
COPY api ./api
COPY agents ./agents
COPY aws ./aws
COPY core ./core
COPY models ./models
COPY services ./services
COPY tasks ./tasks
COPY celery_app.py ./

ENV PYTHONPATH=/app/api:/app
ENV PORT=8000
EXPOSE 8000

# Health check target: GET /health
CMD ["sh", "-c", "cd /app/api && uvicorn main:app --host 0.0.0.0 --port ${PORT}"]
```

Build:

```bash
cd backend
docker build -t devops-ai-backend:latest .
```

### 6.2 Celery worker — no separate Dockerfile required (explained)

This is the part that causes confusion: **the Celery worker does not need its own Dockerfile** for most deployments.

#### Mental model: one image, two processes

| | Backend API Container App | Celery worker Container App |
|--|---------------------------|-----------------------------|
| **Docker image** | `devops-ai-backend:v1` | **Same** `devops-ai-backend:v1` |
| **What runs** | `uvicorn main:app` | `celery -A celery_app:celery_app worker ...` |
| **HTTP ingress** | External (port 8000) | **None** (workers are not web servers) |
| **Env vars** | Same Redis, Firebase, AWS, etc. | Same (worker runs deployment tasks) |

Both containers need the **full backend tree** (`api/`, `agents/`, `tasks/`, `celery_app.py`, …) because Celery tasks import deployment agents and AWS code.

```text
backend/
├── Dockerfile          ← ONE file builds ONE image
├── celery_app.py       ← Celery entry (-A celery_app:celery_app)
├── api/main.py         ← FastAPI entry (uvicorn main:app)
├── tasks/              ← task modules registered on import
└── ...
```

#### Why `-A celery_app:celery_app`?

- **Module** `celery_app` → file `backend/celery_app.py`
- **App instance** `celery_app` → variable inside that file
- **Working directory** must be `backend/` (or `PYTHONPATH` must include `/app` where `celery_app.py` lives)

`celery_app.py` already mirrors local dev:

- Inserts `backend/api`, `backend`, repo root on `sys.path`
- Loads `backend/api/.env` via `load_dotenv`
- Sets `broker` from `CELERY_BROKER_URL` / Redis
- `import tasks` registers all tasks

#### Option A (recommended): one Dockerfile, override command in Azure

Keep `backend/Dockerfile` with the **API** `CMD` (uvicorn). Push **one** image to ACR.

For the worker Container App, **do not change the Dockerfile** — override the process at deploy time:

```bash
# Container Apps: replace uvicorn with celery
--command "celery" \
--args "-A" "celery_app:celery_app" "worker" \
       "--pool" "prefork" "--concurrency" "4" \
       "--loglevel" "info" "--queues" "celery"
```

Also set in the worker app (not in the API app unless you want both):

```bash
ENABLE_CELERY=true
ENABLE_REDIS=true
CELERY_WORKER_POOL=prefork
CELERY_WORKER_CONCURRENCY=4
CELERY_ENABLE_REMOTE_CONTROL=false
CELERY_SEND_EVENTS=false
```

**Pros:** Single build pipeline, API and worker always on the same code version.  
**Cons:** You must remember to pass `--command` / `--args` when creating the worker app.

#### Option B: second image tag, same Dockerfile + build-arg (optional)

If you prefer the worker image to “default” to Celery without ACA overrides, add a build target or a tiny variant file.

**`backend/Dockerfile.worker`** (only changes `CMD`; everything else identical):

```dockerfile
# Same content as backend/Dockerfile through COPY steps, then:
ENV PYTHONPATH=/app/api:/app
WORKDIR /app

CMD ["celery", "-A", "celery_app:celery_app", "worker", \
     "--pool", "prefork", "--concurrency", "4", \
     "--loglevel", "info", "--queues", "celery"]
```

Build and tag separately:

```bash
cd backend
docker build -f Dockerfile -t devops-ai-backend:v1 .
docker build -f Dockerfile.worker -t devops-ai-celery:v1 .
```

In ACR:

```bash
az acr build -r "$AZURE_ACR_NAME" -t devops-ai-backend:v1 -f Dockerfile .
az acr build -r "$AZURE_ACR_NAME" -t devops-ai-celery:v1 -f Dockerfile.worker .
```

Point `${AZURE_PREFIX}-celery` at `devops-ai-celery:v1` and you can omit `--command` / `--args` on create.

**Pros:** Clear separation in ACR; `docker run` locally matches production.  
**Cons:** Two tags to build and keep in sync (use the same git SHA for both).

#### Option C: one Dockerfile, multi-stage targets (advanced)

```dockerfile
FROM python:3.12-slim AS base
WORKDIR /app
COPY requirements-prod.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY api ./api
COPY agents ./agents
COPY aws ./aws
COPY core ./core
COPY models ./models
COPY services ./services
COPY tasks ./tasks
COPY celery_app.py ./
ENV PYTHONPATH=/app/api:/app

FROM base AS api
EXPOSE 8000
CMD ["sh", "-c", "cd /app/api && uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]

FROM base AS worker
CMD ["celery", "-A", "celery_app:celery_app", "worker", \
     "--pool", "prefork", "--concurrency", "4", "--loglevel", "info"]
```

```bash
docker build --target api -t devops-ai-backend:v1 .
docker build --target worker -t devops-ai-celery:v1 .
```

#### Option D: entrypoint script (if `--command` is painful)

**`backend/docker-entrypoint.sh`:**

```sh
#!/bin/sh
set -e
if [ "$RUN_MODE" = "worker" ]; then
  exec celery -A celery_app:celery_app worker \
    --pool "${CELERY_WORKER_POOL:-prefork}" \
    --concurrency "${CELERY_WORKER_CONCURRENCY:-4}" \
    --loglevel info --queues celery
else
  exec sh -c "cd /app/api && uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"
fi
```

Dockerfile:

```dockerfile
COPY docker-entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh
ENTRYPOINT ["/entrypoint.sh"]
```

- API Container App: `RUN_MODE=api` (or unset)
- Worker Container App: `RUN_MODE=worker`

#### What the worker container must NOT do

- Do **not** expose port 8000 or enable external ingress on the worker app.
- Do **not** run `uvicorn` and `celery` in the **same** Container App replica (use two apps).
- Do **not** use `CELERY_WORKER_POOL=solo` in Linux production (that is for Windows local dev).

#### Verify worker image locally (before Azure)

```bash
cd backend
docker build -t devops-ai-backend:test .

# Terminal 1 — Redis (local only)
docker run -d --name redis -p 6379:6379 redis:7-alpine

# Terminal 2 — worker
docker run --rm --env-file api/.env \
  -e ENABLE_CELERY=true -e ENABLE_REDIS=true \
  -e CELERY_BROKER_URL=redis://host.docker.internal:6379/0 \
  -e REDIS_URL=redis://host.docker.internal:6379/0 \
  devops-ai-backend:test \
  celery -A celery_app:celery_app worker --pool prefork --concurrency 2 --loglevel info
```

You should see: `Celery enabled via ENABLE_CELERY=true` and `celery@... ready`.

#### Worker Container App settings (Azure)

| Setting | Value |
|---------|--------|
| Ingress | **Off** (no HTTP) — workers only talk to Redis + Firebase + AWS |
| `minReplicas` | `1` (deployments run in background; scale up under load) |
| CPU / memory | Higher than API (e.g. 2 CPU, 4 GiB) — build/deploy tasks are heavy |
| Image | Same as backend **or** `devops-ai-celery` tag if using Option B/C |
| Secrets | Same `REDIS_URL`, `FIREBASE_*`, `AWS_*` as API |

#### Common mistakes

| Mistake | Symptom | Fix |
|---------|---------|-----|
| Worker uses API image but no command override | Container listens on 8000, no tasks run | Add celery `--command` / `--args` or `Dockerfile.worker` |
| `WORKDIR` is `/app/api` | `celery_app` module not found | `WORKDIR /app`, `PYTHONPATH=/app/api:/app` |
| `ENABLE_CELERY=false` on worker | Tasks run inline in API only | Set `ENABLE_CELERY=true` on **both** API and worker |
| Missing `api/.env` secrets in worker | Firebase/AWS errors in worker logs | Copy same secret refs as backend |
| Built frontend before backend FQDN exists | Browser calls `localhost` | Rebuild frontend with `NEXT_PUBLIC_*` pointing at `${BACKEND_FQDN}` |

### 6.3 Celery Beat (optional) — billing cron

`billing_tasks.py` notes daily `sync_monthly_costs`. Add beat only if you configure a schedule in `celery_app.py`:

```bash
celery -A celery_app:celery_app beat --loglevel=info
```

Run **exactly one** beat replica.

### 6.4 Frontend — `frontend/Dockerfile`

```dockerfile
FROM node:20-alpine AS base

FROM base AS deps
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm ci

FROM base AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .

# Build-time public env (baked into client bundle)
ARG NEXT_PUBLIC_API_URL
ARG NEXT_PUBLIC_WS_URL
ARG NEXT_PUBLIC_FIREBASE_API_KEY
ARG NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN
ARG NEXT_PUBLIC_FIREBASE_PROJECT_ID
ARG NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET
ARG NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID
ARG NEXT_PUBLIC_FIREBASE_APP_ID

ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
ENV NEXT_PUBLIC_WS_URL=$NEXT_PUBLIC_WS_URL
ENV NEXT_PUBLIC_FIREBASE_API_KEY=$NEXT_PUBLIC_FIREBASE_API_KEY
ENV NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN=$NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN
ENV NEXT_PUBLIC_FIREBASE_PROJECT_ID=$NEXT_PUBLIC_FIREBASE_PROJECT_ID
ENV NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET=$NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET
ENV NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID=$NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID
ENV NEXT_PUBLIC_FIREBASE_APP_ID=$NEXT_PUBLIC_FIREBASE_APP_ID

# Enable standalone output for smaller runtime image
RUN node -e "const fs=require('fs');const f=['next.config.ts','next.config.mjs','next.config.js'].find(n=>fs.existsSync(n));if(f){let c=fs.readFileSync(f,'utf8');if(!c.includes('standalone')){fs.writeFileSync(f,c.replace(/export default nextConfig/, 'const nextConfigWithStandalone = { ...nextConfig, output: \"standalone\" };\nexport default nextConfigWithStandalone'));}}" 2>/dev/null || true

RUN npm run build

FROM base AS runner
WORKDIR /app
ENV NODE_ENV=production
ENV PORT=3000

RUN addgroup --system --gid 1001 nodejs && adduser --system --uid 1001 nextjs
COPY --from=builder /app/public ./public
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static

USER nextjs
EXPOSE 3000
CMD ["node", "server.js"]
```

Build **after** the backend Container App exists and you know `BACKEND_FQDN`:

```bash
cd frontend
docker build \
  --build-arg NEXT_PUBLIC_API_URL="https://${BACKEND_FQDN}/api" \
  --build-arg NEXT_PUBLIC_WS_URL="wss://${BACKEND_FQDN}" \
  -t devops-ai-frontend:latest .
```

---

## 7. Environment variables

### 7.1 Backend + Celery (shared)

| Variable | Production example | Required |
|----------|-------------------|----------|
| `ENVIRONMENT` | `production` | Yes |
| `ENABLE_REDIS` | `true` | Yes |
| `ENABLE_CELERY` | `true` | Yes |
| `REDIS_URL` | `rediss://:KEY@mycache.redis.cache.windows.net:6380/0` | Yes |
| `CELERY_BROKER_URL` | same as `REDIS_URL` | Yes |
| `CELERY_RESULT_BACKEND` | same as `REDIS_URL` (or `/1` DB index) | Yes |
| `CELERY_WORKER_POOL` | `prefork` | Worker |
| `CELERY_WORKER_CONCURRENCY` | `4` (tune to CPU) | Worker |
| `ALLOWED_ORIGINS` | `https://${FRONTEND_FQDN}` | Yes |
| `SECRET_KEY` / `JWT_SECRET_KEY` | from Key Vault | Yes |
| `FIREBASE_*` | service account fields | Yes |
| `OPENROUTER_API_KEY` | from Key Vault | Yes |
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | from Key Vault | Yes (for deploy features) |
| `GITHUB_*` | OAuth/App settings | If using GitHub |
| `WEBHOOK_BASE_URL` | `https://${BACKEND_FQDN}` | Webhooks |

**Azure Redis TLS note:** Use `rediss://` (double s) and port **6380**. Celery 5.x accepts `rediss://` URLs. If SSL verification issues appear, use the cache hostname from Azure Portal (not `.privatelink.redis.cache.windows.net` in app config).

### 7.2 Frontend only

| Variable | Example |
|----------|---------|
| `NEXT_PUBLIC_API_URL` | `https://${BACKEND_FQDN}/api` |
| `NEXT_PUBLIC_WS_URL` | `wss://${BACKEND_FQDN}` |
| `API_URL` | same as above (server-side actions) |
| `NEXT_PUBLIC_FIREBASE_*` | Firebase web config |
| `NEXT_PUBLIC_DEV_MODE` | `false` |

### 7.3 Feature flags (backend)

From `backend/core/feature_flags.py`:

```bash
ENABLE_MULTI_TENANCY=true          # if using tenant isolation
ENABLE_STS_ASSUME_ROLE=true        # if using AWS STS for tenants
ENABLE_ENHANCED_MONITORING=true
```

---

## 8. Step-by-step deployment (Azure CLI)

All commands assume bash. On Windows, use Git Bash or WSL.

### 8.1 Login and resource group

```bash
az login
az account set --subscription "<YOUR_SUBSCRIPTION_ID>"

az group create \
  --name "$AZURE_RG" \
  --location "$AZURE_LOCATION"
```

### 8.2 Log Analytics + Container Apps environment

```bash
az monitor log-analytics workspace create \
  --resource-group "$AZURE_RG" \
  --workspace-name "$AZURE_LOG_WS"

export LOG_ANALYTICS_ID=$(az monitor log-analytics workspace show \
  --resource-group "$AZURE_RG" \
  --workspace-name "$AZURE_LOG_WS" \
  --query customerId -o tsv)

export LOG_ANALYTICS_KEY=$(az monitor log-analytics workspace get-shared-keys \
  --resource-group "$AZURE_RG" \
  --workspace-name "$AZURE_LOG_WS" \
  --query primarySharedKey -o tsv)

az containerapp env create \
  --name "$AZURE_CA_ENV" \
  --resource-group "$AZURE_RG" \
  --location "$AZURE_LOCATION" \
  --logs-workspace-id "$LOG_ANALYTICS_ID" \
  --logs-workspace-key "$LOG_ANALYTICS_KEY"
```

### 8.3 Azure Container Registry

```bash
az acr create \
  --resource-group "$AZURE_RG" \
  --name "$AZURE_ACR_NAME" \
  --sku Standard \
  --admin-enabled false

export ACR_LOGIN_SERVER=$(az acr show \
  --name "$AZURE_ACR_NAME" \
  --resource-group "$AZURE_RG" \
  --query loginServer -o tsv)

# Build backend first (Celery worker uses the same image)
az acr build --registry "$AZURE_ACR_NAME" \
  --image devops-ai-backend:v1 \
  --file backend/Dockerfile backend

# Optional: separate worker tag (only if using backend/Dockerfile.worker)
# az acr build --registry "$AZURE_ACR_NAME" \
#   --image devops-ai-celery:v1 \
#   --file backend/Dockerfile.worker backend

# Frontend image: build AFTER backend is deployed and BACKEND_FQDN is known (see §8.9)
```

### 8.4 Azure Cache for Redis

```bash
az redis create \
  --location "$AZURE_LOCATION" \
  --resource-group "$AZURE_RG" \
  --name "$AZURE_REDIS_NAME" \
  --sku Standard \
  --vm-size C1 \
  --enable-non-ssl-port false \
  --minimum-tls-version 1.2

export REDIS_HOST=$(az redis show \
  --resource-group "$AZURE_RG" \
  --name "$AZURE_REDIS_NAME" \
  --query hostName -o tsv)

export REDIS_KEY=$(az redis list-keys \
  --resource-group "$AZURE_RG" \
  --name "$AZURE_REDIS_NAME" \
  --query primaryKey -o tsv)

# URL-encode key if it contains special characters, or use Key Vault reference
export REDIS_URL="rediss://:${REDIS_KEY}@${REDIS_HOST}:6380/0"
```

For Private Link, follow [cache-private-link](https://learn.microsoft.com/en-us/azure/azure-cache-for-redis/cache-private-link) and deploy ACA into the same VNet.

### 8.5 Key Vault (secrets)

```bash
az keyvault create \
  --name "$AZURE_KV_NAME" \
  --resource-group "$AZURE_RG" \
  --location "$AZURE_LOCATION" \
  --enable-rbac-authorization true

# Store secrets (examples)
az keyvault secret set --vault-name "$AZURE_KV_NAME" --name redis-url --value "$REDIS_URL"
az keyvault secret set --vault-name "$AZURE_KV_NAME" --name jwt-secret --value "<GENERATE_STRONG_SECRET>"
az keyvault secret set --vault-name "$AZURE_KV_NAME" --name openrouter-api-key --value "<KEY>"
# ... firebase, aws, github secrets
```

Wire secrets into Container Apps via `az containerapp secret set` and `secretref:` env vars (see Microsoft docs for Key Vault reference integration).

### 8.6 Enable ACR admin / managed identity for ACA

```bash
# Create user-assigned identity for container apps
az identity create \
  --name "${AZURE_PREFIX}-aca-identity" \
  --resource-group "$AZURE_RG"

export ACA_IDENTITY_ID=$(az identity show \
  --name "${AZURE_PREFIX}-aca-identity" \
  --resource-group "$AZURE_RG" \
  --query id -o tsv)

# Grant AcrPull on ACR
export ACR_ID=$(az acr show --name "$AZURE_ACR_NAME" --resource-group "$AZURE_RG" --query id -o tsv)
az role assignment create \
  --assignee-object-id $(az identity show --name "${AZURE_PREFIX}-aca-identity" --resource-group "$AZURE_RG" --query principalId -o tsv) \
  --assignee-principal-type ServicePrincipal \
  --role AcrPull \
  --scope "$ACR_ID"
```

### 8.7 Deploy backend API Container App

```bash
az containerapp create \
  --name "${AZURE_PREFIX}-backend" \
  --resource-group "$AZURE_RG" \
  --environment "$AZURE_CA_ENV" \
  --image "${ACR_LOGIN_SERVER}/devops-ai-backend:v1" \
  --registry-server "$ACR_LOGIN_SERVER" \
  --registry-identity "$ACA_IDENTITY_ID" \
  --user-assigned "$ACA_IDENTITY_ID" \
  --target-port 8000 \
  --ingress external \
  --min-replicas 1 \
  --max-replicas 10 \
  --cpu 1.0 \
  --memory 2.0Gi \
  --env-vars \
    ENVIRONMENT=production \
    ENABLE_REDIS=true \
    ENABLE_CELERY=true \
    PORT=8000 \
    ALLOWED_ORIGINS=placeholder \
  --secrets \
    redis-url="$REDIS_URL" \
  --env-vars \
    REDIS_URL=secretref:redis-url \
    CELERY_BROKER_URL=secretref:redis-url \
    CELERY_RESULT_BACKEND=secretref:redis-url

export BACKEND_FQDN=$(az containerapp show \
  --name "${AZURE_PREFIX}-backend" \
  --resource-group "$AZURE_RG" \
  --query properties.configuration.ingress.fqdn -o tsv)

echo "Backend URL: https://${BACKEND_FQDN}"
```

Add remaining secrets (`JWT_SECRET_KEY`, `FIREBASE_*`, `AWS_*`, etc.) the same way.

Set `WEBHOOK_BASE_URL=https://${BACKEND_FQDN}` and configure GitHub OAuth/App callback URLs to use `https://${BACKEND_FQDN}/api/...` (not localhost).

### 8.8 Deploy Celery worker Container App

Uses the **same image** as the API; only the start command differs. See [§6.2](#62-celery-worker--no-separate-dockerfile-required-explained).

```bash
az containerapp create \
  --name "${AZURE_PREFIX}-celery" \
  --resource-group "$AZURE_RG" \
  --environment "$AZURE_CA_ENV" \
  --image "${ACR_LOGIN_SERVER}/devops-ai-backend:v1" \
  --registry-server "$ACR_LOGIN_SERVER" \
  --registry-identity "$ACA_IDENTITY_ID" \
  --user-assigned "$ACA_IDENTITY_ID" \
  --ingress disabled \
  --min-replicas 1 \
  --max-replicas 20 \
  --cpu 2.0 \
  --memory 4.0Gi \
  --command "celery" \
  --args "-A" "celery_app:celery_app" "worker" "--pool" "prefork" "--concurrency" "4" "--loglevel" "info" "--queues" "celery" \
  --secrets redis-url="$REDIS_URL" \
  --env-vars \
    ENVIRONMENT=production \
    ENABLE_REDIS=true \
    ENABLE_CELERY=true \
    CELERY_WORKER_POOL=prefork \
    CELERY_WORKER_CONCURRENCY=4 \
    CELERY_ENABLE_REMOTE_CONTROL=false \
    CELERY_SEND_EVENTS=false \
    REDIS_URL=secretref:redis-url \
    CELERY_BROKER_URL=secretref:redis-url \
    CELERY_RESULT_BACKEND=secretref:redis-url
```

If you built `devops-ai-celery:v1` with `Dockerfile.worker`, use that image here and omit `--command` / `--args`.

Mirror **all** backend secrets the worker needs (`FIREBASE_*`, `AWS_*`, `OPENROUTER_API_KEY`, etc.) — deployment tasks call the same code paths as the API.

### 8.9 Deploy frontend Container App

**Step 1 — Build frontend image** (needs `BACKEND_FQDN` from §8.7):

```bash
az acr build --registry "$AZURE_ACR_NAME" \
  --image devops-ai-frontend:v1 \
  --file frontend/Dockerfile \
  --build-arg NEXT_PUBLIC_API_URL="https://${BACKEND_FQDN}/api" \
  --build-arg NEXT_PUBLIC_WS_URL="wss://${BACKEND_FQDN}" \
  frontend
```

**Step 2 — Create frontend app:**

```bash
az containerapp create \
  --name "${AZURE_PREFIX}-frontend" \
  --resource-group "$AZURE_RG" \
  --environment "$AZURE_CA_ENV" \
  --image "${ACR_LOGIN_SERVER}/devops-ai-frontend:v1" \
  --registry-server "$ACR_LOGIN_SERVER" \
  --registry-identity "$ACA_IDENTITY_ID" \
  --user-assigned "$ACA_IDENTITY_ID" \
  --target-port 3000 \
  --ingress external \
  --min-replicas 1 \
  --max-replicas 5 \
  --cpu 0.5 \
  --memory 1.0Gi \
  --env-vars \
    NODE_ENV=production \
    PORT=3000 \
    API_URL="https://${BACKEND_FQDN}/api"

export FRONTEND_FQDN=$(az containerapp show \
  --name "${AZURE_PREFIX}-frontend" \
  --resource-group "$AZURE_RG" \
  --query properties.configuration.ingress.fqdn -o tsv)

echo "Frontend URL: https://${FRONTEND_FQDN}"
```

**Step 3 — Fix CORS on backend** (now that frontend FQDN exists):

```bash
az containerapp update \
  --name "${AZURE_PREFIX}-backend" \
  --resource-group "$AZURE_RG" \
  --set-env-vars ALLOWED_ORIGINS="https://${FRONTEND_FQDN}"
```

Open the app at `https://${FRONTEND_FQDN}`.

### 8.10 Optional: custom domain later

Skip this section if you are using only `*.azurecontainerapps.io` URLs.

When you buy a domain later:

1. Add hostname to each Container App (`az containerapp hostname add`).
2. Validate DNS (`az containerapp hostname bind`).
3. Rebuild frontend with new `NEXT_PUBLIC_API_URL` / `NEXT_PUBLIC_WS_URL`.
4. Update `ALLOWED_ORIGINS`, `WEBHOOK_BASE_URL`, and GitHub callback URLs.

Until then, share the Azure FQDNs with your team and register them in GitHub/Firebase console as authorized redirect origins.

### 8.11 Update deployment (new revision)

```bash
az acr build --registry "$AZURE_ACR_NAME" --image devops-ai-backend:v2 --file backend/Dockerfile backend

az containerapp update \
  --name "${AZURE_PREFIX}-backend" \
  --resource-group "$AZURE_RG" \
  --image "${ACR_LOGIN_SERVER}/devops-ai-backend:v2"

az containerapp update \
  --name "${AZURE_PREFIX}-celery" \
  --resource-group "$AZURE_RG" \
  --image "${ACR_LOGIN_SERVER}/devops-ai-backend:v2"
```

---

## 9. Scaling and reliability

### 9.1 HTTP scaling (backend & frontend)

```bash
az containerapp update \
  --name "${AZURE_PREFIX}-backend" \
  --resource-group "$AZURE_RG" \
  --scale-rule-name http-scale \
  --scale-rule-type http \
  --scale-rule-metadata concurrentRequests=50 \
  --scale-rule-auth triggerParameter=ignore
```

### 9.2 Redis queue scaling (Celery workers)

Container Apps supports [KEDA Redis scaler](https://keda.sh/docs/latest/scalers/redis-lists/). Example rule on list length (adjust list name to match your deployment queues):

```bash
az containerapp update \
  --name "${AZURE_PREFIX}-celery" \
  --resource-group "$AZURE_RG" \
  --scale-rule-name redis-deployment-queue \
  --scale-rule-type redis \
  --scale-rule-metadata \
    addressFromEnv=REDIS_HOST \
    passwordFromEnv=REDIS_PASSWORD \
    listName=deployment \
    listLength=5 \
  --scale-rule-auth triggerParameter=connection
```

Alternatively scale on CPU for workers:

```bash
az containerapp update \
  --name "${AZURE_PREFIX}-celery" \
  --resource-group "$AZURE_RG" \
  --scale-rule-name cpu-workers \
  --scale-rule-type cpu \
  --scale-rule-metadata type=Utilization value=70
```

### 9.3 Celery production settings (recommended additions)

Consider extending `backend/celery_app.py` for production:

```python
celery_app.conf.update(
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    result_expires=3600,
    broker_connection_retry_on_startup=True,
)
```

### 9.4 Health probes

| App | Path | Port |
|-----|------|------|
| Backend | `/health` or `/healthz` | 8000 |
| Frontend | `/` | 3000 |
| Celery | TCP only / exec probe | n/a |

```bash
az containerapp update \
  --name "${AZURE_PREFIX}-backend" \
  --resource-group "$AZURE_RG" \
  --probe-type liveness \
  --probe-http-path /healthz \
  --probe-port 8000
```

---

## 10. Security checklist

- [ ] Redis: TLS only, `publicNetworkAccess=Disabled`, Private Link in prod
- [ ] No secrets in git; use Key Vault + ACA `secretref`
- [ ] `ENABLE_REDIS=true` / `ENABLE_CELERY=true` only in prod-like environments
- [ ] `ALLOWED_ORIGINS` lists exact frontend origins (no `*`)
- [ ] `NEXT_PUBLIC_DEV_MODE=false`
- [ ] AWS credentials are **IAM user/role**, not root (per `.env.example`)
- [ ] Webhook URLs use HTTPS public API hostname
- [ ] Front Door WAF enabled for public-facing apps (optional but recommended)
- [ ] Managed identity for ACR; disable ACR admin user
- [ ] Separate Redis DB indexes: `/0` broker, `/1` results (optional hardening)

---

## 11. CI/CD (GitHub Actions outline)

```yaml
# .github/workflows/azure-deploy.yml (outline)
name: Deploy to Azure Container Apps

on:
  push:
    branches: [main]

env:
  AZURE_RG: rg-devops-ai-agent-prod
  ACR_NAME: devopsaiacr

jobs:
  build-and-deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - uses: azure/login@v2
        with:
          creds: ${{ secrets.AZURE_CREDENTIALS }}

      - name: Build backend
        run: |
          az acr build -r $ACR_NAME -t devops-ai-backend:${{ github.sha }} -f backend/Dockerfile backend

      - name: Build frontend
        run: |
          az acr build -r $ACR_NAME -t devops-ai-frontend:${{ github.sha }} -f frontend/Dockerfile \
            --build-arg NEXT_PUBLIC_API_URL=${{ vars.NEXT_PUBLIC_API_URL }} \
            --build-arg NEXT_PUBLIC_WS_URL=${{ vars.NEXT_PUBLIC_WS_URL }} \
            frontend

      - name: Update Container Apps
        run: |
          az containerapp update -g $AZURE_RG -n devopsai-backend \
            --image $ACR_NAME.azurecr.io/devops-ai-backend:${{ github.sha }}
          az containerapp update -g $AZURE_RG -n devopsai-celery \
            --image $ACR_NAME.azurecr.io/devops-ai-backend:${{ github.sha }}
          az containerapp update -g $AZURE_RG -n devopsai-frontend \
            --image $ACR_NAME.azurecr.io/devops-ai-frontend:${{ github.sha }}
```

Use **OIDC federation** (`azure/login` with federated credentials) instead of long-lived client secrets when possible.

---

## 12. Verification

### 12.1 Backend health

```bash
curl -s "https://${BACKEND_FQDN}/health" | jq .
# Expect: features.redis=true, features.celery=true
```

### 12.2 Redis connectivity (from backend logs)

```bash
az containerapp logs show \
  --name "${AZURE_PREFIX}-backend" \
  --resource-group "$AZURE_RG" \
  --follow
# Look for: "Redis support is enabled"
```

### 12.3 Celery worker

```bash
az containerapp logs show \
  --name "${AZURE_PREFIX}-celery" \
  --resource-group "$AZURE_RG" \
  --follow
# Look for: "Celery enabled via ENABLE_CELERY=true"
```

### 12.4 End-to-end deployment job

1. Open frontend → start a deployment.
2. Confirm WebSocket updates in UI (Redis LIST → API → browser).
3. Confirm worker logs show task execution (`run_deployment_pipeline`, etc.).

### 12.5 Frontend

```bash
curl -I "https://${FRONTEND_FQDN}"
# Open in browser: https://${FRONTEND_FQDN}
```

---

## 13. Troubleshooting

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| WebSocket works on one replica only | `ENABLE_REDIS=false` | Set `ENABLE_REDIS=true`, verify `REDIS_URL` |
| Tasks never run | `ENABLE_CELERY=false` or worker down | Enable flag; check celery Container App logs |
| `solo` pool / `kill_job` errors | Windows pool in Linux container | Set `CELERY_WORKER_POOL=prefork` |
| Redis SSL errors | Wrong URL scheme/port | Use `rediss://` and port `6380` |
| CORS errors | `ALLOWED_ORIGINS` mismatch | Set to `https://${FRONTEND_FQDN}` (azurecontainerapps.io URL) |
| GitHub OAuth redirect mismatch | Callback still points to localhost | Use `https://${BACKEND_FQDN}/api/auth/...` in GitHub App settings |
| Firebase init failure | Missing `FIREBASE_*` in worker/API | Same secrets on both apps |
| Frontend calls `localhost` | Build-time `NEXT_PUBLIC_*` not set | Rebuild image with correct build-args |
| ACA scales to zero, WS drops | `minReplicas=0` on API | Set `minReplicas=1` for API |
| Celery can't import `main` | Wrong `PYTHONPATH` | Use `PYTHONPATH=/app/api:/app` as in Dockerfiles |
| Worker container exits immediately | Still running uvicorn CMD | Override with celery `--command` / `--args` (§6.2 Option A) |
| "Do I need Dockerfile for Celery?" | — | **No** — same backend image; different start command (§6.2) |

---

## 14. Cost and operations notes

| Resource | Cost driver | Tip |
|----------|-------------|-----|
| Container Apps | vCPU-seconds, replicas | API `minReplicas=1`; workers scale on queue |
| Azure Cache for Redis | SKU (C0–C6) | Start Standard C1; monitor memory |
| ACR | Storage + build minutes | `az acr build` in CI; retention policies |
| Log Analytics | Ingestion GB | Sample debug logs in prod |
| Front Door | Requests + WAF | Add only when you need global/WAF |

**Monitoring:** Enable Application Insights on the Container Apps environment for request traces, dependency calls, and exceptions.

**Backups:** Firebase/Firestore and AWS state are outside Azure—follow your existing backup policies for those systems.

---

## Quick reference — component map

| Repo path | Azure workload | Process |
|-----------|----------------|---------|
| `frontend/` | `ca-frontend` | `node server.js` :3000 |
| `backend/api/main.py` | `ca-backend` | `uvicorn main:app` :8000 |
| `backend/celery_app.py` | `ca-celery` | `celery worker` |
| Azure Cache for Redis | Managed Redis | Broker + cache + WS fanout |
| Firebase | External | Primary database |
| AWS APIs | External | Deployment automation target |

---

*Last updated: 2026-06-01 — default Azure FQDNs (no custom domain), expanded Celery worker image guidance, aligned with `backend/celery_app.py`, `backend/api/.env.example`, `frontend/.env.example`.*
