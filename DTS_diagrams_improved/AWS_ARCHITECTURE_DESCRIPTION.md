# AWS Architecture Description (100% Codebase-Accurate)

## Overview
The system has TWO separate AWS accounts:
1. **Control Plane** — The platform's own AWS account (managed by Terraform)
2. **Tenant Account** — The end-user's AWS account (provisioned dynamically via STS AssumeRole)

---

## 1. CONTROL PLANE (Platform's AWS Account)

Managed via Terraform in `infrastructure/` directory.

### 1.1 VPC Module (`infrastructure/modules/vpc/main.tf`)
- **VPC**: CIDR from `var.vpc_cidr` (e.g., 10.0.0.0/16)
- **3-Tier Subnet Architecture**:
  - **Public Subnets**: `var.public_subnet_cidrs` — ALB, NAT Gateway, Bastion
  - **Private App Subnets**: `var.private_app_subnet_cidrs` — ECS Fargate tasks, EC2
  - **Private Data Subnets**: `var.private_data_subnet_cidrs` — RDS, ElastiCache
- **Internet Gateway**: Attached to VPC for public subnet internet access
- **NAT Gateway**: `var.enable_nat_gateway` (single or multi-AZ based on `var.single_nat_gateway`)
  - Public subnet hosts NAT GW, private subnets route 0.0.0.0/0 through NAT GW
- **Route Tables**:
  - Public RT: 0.0.0.0/0 → IGW
  - Private App RT: 0.0.0.0/0 → NAT GW
  - Private Data RT: 0.0.0.0/0 → NAT GW
- **VPC Flow Logs**: Optional, logs to CloudWatch Log Group (`/aws/vpc/{name}/flow-logs`) via IAM role

### 1.2 ALB Module (`infrastructure/modules/alb/main.tf`)
- **ALB Security Group** (`aws_security_group.alb`):
  - Ingress: HTTP (80) + HTTPS (443) from `var.ingress_cidrs`
  - Egress: All traffic
- **Application Load Balancer** (`aws_lb.this`):
  - Internet-facing, application type
  - In public subnets
  - Optional access logs to S3 bucket
- **Target Group** (`aws_lb_target_group.app`):
  - Port: `var.target_port` (container port, NOT hardcoded 3000)
  - Protocol: HTTP
  - Target type: `var.target_type` (ip or instance)
  - Health check: `var.health_check_path` (framework-aware: `/health` for APIs, `/` for static)
  - Matcher: `200-404` for Express/API apps without root route
- **Listeners**:
  - HTTP (80): Redirects to HTTPS if enabled, otherwise forwards
  - HTTPS (443): Forwards to target group, uses ACM certificate `var.certificate_arn`, SSL policy `var.ssl_policy`
- **App Security Group** (`aws_security_group.app`):
  - Ingress: Only from ALB security group on `var.target_port`
  - Egress: All traffic

### 1.3 CloudFront Module (`infrastructure/modules/cloudfront/main.tf`)
- **CloudFront Distribution** (`aws_cloudfront_distribution.this`):
  - Origin: ALB DNS name (`module.alb.alb_dns_name`)
  - Custom origin config: HTTP 80, HTTPS 443, TLS 1.2
  - Cache policy: AWS Managed CachingOptimized (`658327ea-f89d-4fab-a63d-7e88639e58f6`) or custom
  - Origin request policy: Managed CORS-S3Origin (`88a5eaf4-2fd4-4709-b370-b4c650ea3fcf`) or custom
  - Default root object: `index.html`
  - IPv6 enabled
  - Price class: `var.price_class`
  - Aliases: `var.aliases` (custom domains)
  - WAF Web ACL: Optional `var.waf_web_acl_arn`
  - Viewer certificate: ACM cert or CloudFront default
  - Minimum protocol: TLS 1.2_2021 when using ACM
  - Logging: Optional S3 bucket logging

### 1.4 Production Main (`infrastructure/production/main.tf`)
- Composes VPC + ALB + CloudFront modules
- Uses `local.common_tags`: Project, Environment, ManagedBy=Terraform, Stack=production

---

## 2. TENANT ACCOUNT (User's AWS Account)

Provisioned dynamically by `InfrastructureAgent` via Boto3 using STS temporary credentials.

### 2.1 Deployment Types Supported
The system supports 5 deployment types (routed by `deployment_type` in config):
1. `ecs_app` — ECS Fargate + ALB (default for containerizable apps)
2. `ecs_with_db` — ECS Fargate + ALB + RDS PostgreSQL/MySQL
3. `static_site` — S3 + CloudFront (for Next.js/React/Vue static exports)
4. `lambda_api` — Lambda + API Gateway HTTP API (cheapest, ~$0.60-5/mo)
5. `ec2_app` / `ec2_with_db` — Falls back to ECS (not yet implemented)

### 2.2 ECS Fargate Deployment (`_provision_ecs_app`)
Creates the following resources IN ORDER:

1. **ECR Repository** (`ecr.create_repository`):
   - Name: `opsynth-{app_id}`
   - Image scanning on push: Enabled
   - Encryption: AES256
   - URI stored for Build Agent

2. **CloudWatch Log Group** (`logs.create_log_group`):
   - Name: `/ecs/opsynth-{app_id}`
   - Logs from ECS tasks via awslogs driver

3. **ECS Service-Linked Role**:
   - `AWSServiceRoleForECS` — created if missing (required for ECS cluster creation)

4. **ECS Cluster** (`ecs.create_cluster`):
   - Name: `opsynth-cluster-{app_id}`
   - Capacity providers: `FARGATE` (weight 1, base 1) + `FARGATE_SPOT`

5. **IAM Execution Role** (`iam.create_role`):
   - Name: `opsynth-ecs-execution-{md5(app_id)[:12]}`
   - Trust: `ecs-tasks.amazonaws.com`
   - Policy: `AmazonECSTaskExecutionRolePolicy` (managed)
   - Extra inline policy for SSM read access (if env vars use SSM)

6. **IAM Task Role** (`iam.create_role`):
   - Name: `opsynth-ecs-task-{md5(app_id)[:12]}`
   - Trust: `ecs-tasks.amazonaws.com`
   - Used by application code to call AWS APIs

7. **Security Group** (`ec2.create_security_group`):
   - Name: `opsynth-ecs-sg-{app_id}`
   - In default VPC
   - Ingress rules (NOT hardcoded 3000):
     - Ports: {80, 443, container_port} where container_port comes from `config.get('port', 3000)`
     - Source: 0.0.0.0/0
   - Egress: All traffic

8. **Application Load Balancer** (`elbv2.create_load_balancer`):
   - Name: `opsynth-alb-{md5(app_id)[:12]}` (max 32 chars)
   - Type: Application, Internet-facing
   - Subnets: One per AZ from default VPC (at least 2 required)
   - Security group: The ECS SG above

9. **Target Group** (`elbv2.create_target_group`):
   - Name: `opsynth-tg-{md5(app_id)[:12]}`
   - Protocol: HTTP, Port: `container_port`
   - Target type: `ip` (Fargate awsvpc mode)
   - Health check path: From `config.get('health_check_path')` (set by DeploymentService based on framework). Fallback:
     - APIs (FastAPI, Flask, Django, Express, Nest, Laravel, Rails, Go, Rust, Java, .NET): `/health`
     - Static/frontend (Next.js, React, Vue): `/`
   - Matcher: `200-404` (so apps without explicit health endpoint still pass)
   - Interval: 30s, Timeout: 10s, Healthy: 2, Unhealthy: 5
   - **Dynamic port correction**: If existing TG has different port, it DELETEs and RECREATES the TG with correct port

10. **ALB Listener** (`elbv2.create_listener`):
    - HTTP (80) → Forward to target group
    - No HTTPS listener on tenant ALB (CloudFront handles TLS at edge)

11. **ECS Task Definition** (`ecs.register_task_definition`):
    - Family: `opsynth-task-{app_id}`
    - Network mode: `awsvpc`
    - Launch type: `FARGATE`
    - CPU: `config.get('task_cpu', 512)` (0.5 vCPU)
    - Memory: `config.get('task_memory', 1024)` (1 GB)
    - Execution role: The execution role ARN
    - Task role: The task role ARN
    - Container definition:
      - Name: `app`
      - Image: `{repo_uri}:latest`
      - Port mapping: `container_port` TCP
      - Log driver: awslogs → CloudWatch log group
      - Environment variables:
        - `PORT`: container_port
        - `HOSTNAME`: `0.0.0.0` (critical for Next.js standalone — prevents localhost binding)
        - `NODE_ENV`: `production`
        - User-defined env vars from Firestore (non-secret) or SSM Parameter Store (secret)
      - Secrets: SSM-backed env vars (excludes PORT, HOSTNAME, NODE_ENV)

12. **ECS Service** (`ecs.create_service`):
    - Name: `opsynth-service-{app_id}`
    - Cluster: `opsynth-cluster-{app_id}`
    - Task definition: Latest registered
    - Desired count: 1
    - Launch type: `FARGATE`
    - Network: awsvpc with same subnets as ALB, SG above, `assignPublicIp: ENABLED`
    - Load balancer: Target group ARN, container `app`, container port
    - Health check grace period: 120 seconds
    - If service exists: `update_service` with `forceNewDeployment=True`
    - **Stabilization polling**: Polls `describe_services` every 15s for up to 180s waiting for `runningCount >= desiredCount`

### 2.3 Lambda + API Gateway Deployment (`_provision_lambda_api`)
1. **IAM Role** (`iam.create_role`):
   - Name: `opsynth-lambda-{md5(app_id)[:12]}`
   - Trust: `lambda.amazonaws.com`
   - Policy: `AWSLambdaBasicExecutionRole` (managed)

2. **Lambda Function** (`lambda_client.create_function`):
   - Name: `opsynth-{app_id[:16]}`
   - Runtime: Framework-dependent:
     - Python/FastAPI/Flask/Django: `python3.11`
     - Node/Express/Nest: `nodejs18.x`
     - Go: `provided.al2` (custom runtime)
     - Rust: `provided.al2` (custom runtime)
   - Handler: `main.handler` (Python), `index.handler` (Node), `bootstrap` (Go/Rust)
   - Memory: 512 MB, Timeout: 30s
   - Environment: `APP_ID`, `NODE_ENV`
   - Initial code: Placeholder zip returning `{"statusCode": 200}`
   - Build Agent replaces with actual code

3. **API Gateway HTTP API** (`apigateway.create_api`):
   - Name: `opsynth-api-{md5(app_id)[:12]}`
   - Protocol: HTTP
   - Integration: `AWS_PROXY` to Lambda function
   - Route: `$default` (catch-all)
   - Stage: `$default` with `AutoDeploy: True`
   - Lambda permission: `apigateway.amazonaws.com` can invoke

### 2.4 Static Site Deployment (`_provision_static_site`)
1. **S3 Bucket** (`s3.create_bucket`):
   - Name: `opsynth-app-{app_id}`
   - Encryption: SSE-S3 (AES256)
   - Public access: Block ACLs but allow policies (for CloudFront OAI)

2. **CloudFront OAI** (`cloudfront.create_cloud_front_origin_access_identity`):
   - Caller reference: `opsynth-{app_id}`

3. **S3 Bucket Policy**:
   - Allows `s3:GetObject` only from the OAI canonical user

4. **CloudFront Distribution** (`cloudfront.create_distribution`):
   - Origin: S3 bucket with OAI
   - Default root object: `index.html`
   - Viewer protocol: `redirect-to-https`
   - Allowed methods: GET, HEAD
   - Custom error responses: 403 → `/index.html` (200), 404 → `/index.html` (200) — SPA routing support
   - Build Agent uploads built files and invalidates cache

### 2.5 ECS + RDS Deployment (`_provision_ecs_with_db`)
All ECS resources above PLUS:

1. **DB Security Group** (`ec2.create_security_group`):
   - Name: `opsynth-db-sg-{md5(app_id)[:12]}`
   - Ingress: Database port (5432 for PostgreSQL, 3306 for MySQL) from ECS task security group only

2. **RDS Instance** (`rds.create_db_instance`):
   - Identifier: `opsynth-db-{app_id[:12]}`
   - Engine: PostgreSQL (default) or MySQL (for Laravel, Rails, etc.)
   - Instance class: `db.t3.micro`
   - Storage: 20 GB gp2
   - Publicly accessible: False
   - DB name: `app{app_id[:4]}`
   - Master username: `appuser`
   - Master password: `secrets.token_urlsafe(24)` (auto-generated)
   - Tags: `ManagedBy=OpSynth`, `AppId={app_id}`
   - **Wait**: Uses RDS waiter `db_instance_available`, polls every 30s up to 40 attempts (~20 min)

3. **DATABASE_URL Injection**:
   - After RDS is available, updates ECS task definition
   - Adds `DATABASE_URL` env var: `{engine}://{user}:{password}@{host}:{port}/{dbname}`
   - Forces new ECS deployment with updated task definition

### 2.6 Free Tier EC2 (`backend/aws/terraform/free-tier/main.tf`)
- VPC: `10.0.0.0/16`
- Public subnet: `10.0.1.0/24` with auto-assign public IP
- Internet Gateway + Route Table (0.0.0.0/0 → IGW)
- Security Group:
  - HTTP (80): 0.0.0.0/0
  - HTTPS (443): 0.0.0.0/0
  - SSH (22): `var.allowed_ssh_cidr`
  - Backend API (8000): 0.0.0.0/0
  - Egress: All
- EC2 Instance:
  - AMI: Amazon Linux 2023 (`al2023-ami-*-x86_64`)
  - Type: `t2.micro` (Free Tier)
  - Subnet: Public subnet
  - Public IP: Yes
  - IAM instance profile: `DevOpsAI-Backend-Profile`
  - Key pair: `devops-ai-key`
  - User data: `scripts/user-data.sh`
  - Root volume: 30 GB gp3, encrypted
- Elastic IP: Attached to instance (free when attached)

---

## 3. CROSS-ACCOUNT ACCESS

The platform accesses tenant accounts via **STS AssumeRole**:
- `backend/api/core/services/admin_service.py` stores tenant AWS credentials
- `InfrastructureAgent` receives `boto3.Session` for tenant account
- All AWS API calls use tenant session, NOT platform account
- Credentials include: `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN`

---

## 4. EXTERNAL SERVICES (Non-AWS)

1. **Firebase / Firestore** (`backend/api/core/database/firebase.py`):
   - Primary NoSQL database for users, apps, chats, deployments
   - NOT AWS — Google Cloud service

2. **OpenRouter API** (`backend/services/llm_service.py`):
   - LLM provider for intent parsing, deployment planning
   - API key stored in environment variables (NOT in Firestore)

3. **GitHub API** (`backend/services/github_integration_service.py`):
   - OAuth tokens stored in **AWS Secrets Manager** (`github-token-{userId}`)
   - Repository cloning, webhook setup

4. **Redis / ElastiCache**:
   - Cache and message broker for Celery task queue
   - Used for chat session caching, deployment status

---

## 5. SECURITY & MONITORING

### Security
- **IAM Roles**: Least privilege — execution roles only get required managed policies
- **Security Groups**: Minimal required access, ingress only from ALB or specific SGs
- **Encryption**:
  - ECR: AES256 at rest
  - S3: SSE-S3 (AES256)
  - RDS: Storage encrypted (AWS-managed keys)
  - ALB: HTTPS/TLS 1.2+
  - CloudFront: TLS 1.2_2021 minimum
- **Secrets**: GitHub tokens → AWS Secrets Manager; LLM keys → env vars; DB passwords → auto-generated
- **VPC Isolation**: Private subnets for ECS tasks and RDS; public subnets only for ALB

### Monitoring
- **CloudWatch Log Groups**: `/ecs/opsynth-{app_id}` for ECS container logs
- **CloudWatch Metrics**: Via `backend/services/cloudwatch_service.py`
- **CloudWatch Alarms**: Set up by `MonitoringAgent`
- **VPC Flow Logs**: Optional, to CloudWatch Logs
- **ALB Access Logs**: Optional, to S3 bucket
- **CloudFront Logging**: Optional, to S3 bucket

---

## 6. DATA FLOW SUMMARY

```
User Browser
    → CloudFront (Edge cache + TLS termination)
        → ALB (Platform account — HTTP/80 or HTTPS/443)
            → ECS Fargate Tasks (Private subnets — container_port)
                → ECR (Docker images — AES256 encrypted)
                → CloudWatch Logs (Container stdout/stderr)
                → RDS (Private subnet — PostgreSQL/MySQL, encrypted)
                → S3 (State storage, static sites — SSE-S3 encrypted)
                → Secrets Manager (GitHub tokens)
                → SSM Parameter Store (Environment variables)
    
    → API Gateway HTTP API (Tenant account)
        → Lambda Function
            → Same downstream services as ECS

Platform Backend (FastAPI)
    → STS AssumeRole → Tenant AWS Account (all provisioning)
    → Firestore (Google — users, apps, deployments)
    → Redis (Cache / Celery broker)
    → OpenRouter API (LLM intent parsing)
    → GitHub API (OAuth + repo access)
```

---

## 7. FILE MAPPING

| Component | File Path |
|-----------|-----------|
| Control Plane VPC | `infrastructure/modules/vpc/main.tf` |
| Control Plane ALB | `infrastructure/modules/alb/main.tf` |
| Control Plane CloudFront | `infrastructure/modules/cloudfront/main.tf` |
| Tenant ECS Provisioning | `backend/agents/infrastructure_agent.py` lines 188-896 |
| Tenant Lambda Provisioning | `backend/agents/infrastructure_agent.py` lines 898-1136 |
| Tenant Static Site | `backend/agents/infrastructure_agent.py` lines 1138-1376 |
| Tenant ECS+RDS | `backend/agents/infrastructure_agent.py` lines 1397-1605 |
| Build & Deploy | `backend/agents/build_agent.py` |
| Deployment Service | `backend/api/core/services/deployment_service.py` |
| AWS Integration Layer | `backend/aws/integration_layer.py` |
| RDS Module | `backend/aws/rds_module.py` |
| S3 Module | `backend/aws/s3_module.py` |
| Lambda Module | `backend/aws/lambda_module.py` |
| EC2 Module | `backend/aws/ec2_module.py` |
| Free Tier Terraform | `backend/aws/terraform/free-tier/main.tf` |
