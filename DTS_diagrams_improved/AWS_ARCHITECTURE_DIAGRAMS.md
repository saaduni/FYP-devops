# AWS Architecture Diagram Prompt

## Objective
Generate a detailed, industry-standard AWS architecture diagram for the DevOps AI Agent platform.

## High-Level Context
Multi-tenant SaaS control plane that deploys into tenant AWS accounts via STS AssumeRole.

## Required Components — Do Not Omit

### Ingress & Edge Layer
- **CloudFront** distribution as the primary CDN/edge entry point.
- **AWS WAF** attached to CloudFront and/or ALB.
- **Application Load Balancer (ALB)** in the Management VPC public subnets, forwarding to the ECS cluster.

### Compute & Container Registry
- **ECS Fargate cluster** running the backend API and agent workers.
- **ECR** repositories for container images built by the CI/CD pipeline.
- **ECS Task Definitions** referencing ECR images.

### CI/CD Pipeline
- **CodeBuild** projects for Docker image builds and static-site builds.
- **CodePipeline** or equivalent orchestration triggering builds on GitHub webhooks.
- Show the artifact flow from GitHub → CodeBuild → ECR → ECS deployment.

### Networking — Management Account
- **Management VPC** with Public Subnets, Private Subnets, and Security Groups.
- **NAT Gateways** in public subnets for outbound traffic from private subnets.
- **VPC Endpoints** for AWS services (SSM, CloudWatch, etc.).
- **Internet Gateway** attached to the VPC.

### Networking — Tenant Account
- **Tenant VPC** per tenant with Public Subnets, Private Subnets, Security Groups.
- **NAT Gateways** and **VPC Endpoints** in the tenant VPC.
- **Internet Gateway** for tenant egress.

### Data & State
- **RDS / Aurora** for relational data in the management account.
- **ElastiCache (Redis)** — explicitly label its purpose: session caching, rate-limiting, or task queue broker.
- **S3** buckets for deployment artifacts, Terraform state, and static site hosting.
- **Firestore** as the external primary document store (tenant/user/subscription data).

### Identity, Secrets & Security
- **IAM Roles & Policies** for ECS task execution, CodeBuild, and STS cross-account AssumeRole.
- **AWS Secrets Manager** or **SSM Parameter Store** for credentials and tokens.
- **OIDC** integration for GitHub authentication.

### Observability, Compliance & Cost
- **CloudWatch** — Logs, Metrics, Alarms, and Dashboards.
- **CloudTrail** for API audit logging.
- **AWS Config** for compliance and drift detection.
- **Cost Explorer** + budget alerts.

### External Integrations
- **GitHub** (source repository + GitHub Apps).
- **Slack** (deployment notifications).
- **Jira / Bitbucket** (optional issue tracking).
- **Other Cloud Providers** (GCP / Azure connections if applicable).

### Backup & Disaster Recovery
- **RDS automated snapshots** and/or **Aurora cross-region read replicas**.
- **S3 versioning** and **cross-region replication** for critical buckets.
- Explicitly show a secondary region for DR if the platform supports multi-region.

## Traffic Direction & Flow Annotations
- **North-South**: User/Device → CloudFront → ALB → ECS/RDS.
- **East-West**: ECS → ElastiCache, ECS → RDS, ECS → S3, ECS → Firestore via VPC endpoints or NAT.
- **Cross-Account**: Management Account ECS → STS AssumeRole → Tenant Account ECS/Lambda/RDS/S3.

## Style & Layout Requirements
- Use standard AWS architecture icons (purple for networking, orange for compute, blue for databases, green for external).
- Group components by account boundary (Management Account vs Tenant Account) and by VPC.
- Show dashed lines for cross-account / external connections.
- Show solid lines for intra-VPC / internal service connections.
- Label every major service with its AWS service name.

## Gaps to Fix in Current Diagram
1. Add CloudFront + WAF in front of ALB.
2. Add ALB as the explicit ingress target for ECS.
3. Add ECR and show image pull flow into ECS.
4. Add CodeBuild + CodePipeline CI/CD stage.
5. Annotate ElastiCache role (Redis for caching / queue).
6. Add backup/DR layer (RDS snapshots, S3 versioning, optional cross-region).
7. Clarify network flow with N-S and E-W labels.
