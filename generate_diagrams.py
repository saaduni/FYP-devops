"""Generate all DTS diagrams for DevOps AI Agent platform."""
import os
os.makedirs("DTS-diagrams", exist_ok=True)

from diagrams import Diagram, Cluster, Edge
from diagrams.aws.compute import EC2, ECS, Lambda, Fargate
from diagrams.aws.database import RDS, ElastiCache, Dynamodb
from diagrams.aws.network import ALB, CloudFront, VPC, InternetGateway, NATGateway, PrivateSubnet, PublicSubnet, VPCPeering
from diagrams.aws.storage import S3
from diagrams.aws.security import SecretsManager, IAM, IAMRole
from diagrams.aws.management import Cloudwatch, Cloudformation
from diagrams.aws.ml import Sagemaker
from diagrams.aws.general import User, Users
from diagrams.aws.devtools import Codebuild
from diagrams.onprem.vcs import Github
from diagrams.onprem.queue import Celery
from diagrams.onprem.database import PostgreSQL as Redis
from diagrams.aws.devtools import Codebuild

print("Generating diagrams...")

# ─────────────────────────────────────────────────────────────
# DIAGRAM 1: High-Level System Architecture
# ─────────────────────────────────────────────────────────────
with Diagram("01 - High Level System Architecture",
             filename="DTS-diagrams/01_high_level_architecture",
             outformat="png", show=False, direction="TB"):

    users = Users("Users\n(Dev/Admin/Viewer)")

    with Cluster("Presentation Layer"):
        cf = CloudFront("CloudFront CDN")
        frontend = ECS("Next.js 16\nFrontend")

    with Cluster("Application Layer"):
        alb = ALB("Load Balancer")
        backend = ECS("FastAPI Backend\nPython 3.12")
        workers = ECS("Celery Workers")

    with Cluster("AI Orchestration Layer"):
        with Cluster("LangGraph Workflow"):
            planner = Lambda("Deployment\nPlanner")
            security = Lambda("Security\nAgent")
            cost = Lambda("Cost\nOptimizer")
            infra = Lambda("Infrastructure\nAgent")
            build = Lambda("Build Agent")
            monitor = Lambda("Monitoring\nAgent")

    with Cluster("Data Layer"):
        firestore = Dynamodb("Firebase\nFirestore")
        redis_cache = ElastiCache("Redis Cache")
        s3_state = S3("S3 Terraform\nState")
        secrets = SecretsManager("Secrets\nManager")

    with Cluster("Tenant AWS Account"):
        ec2 = EC2("EC2 Instances")
        rds = RDS("RDS Database")
        cw = Cloudwatch("CloudWatch")
        lf = Lambda("Lambda\nFunctions")

    users >> cf >> frontend
    frontend >> alb >> backend
    backend >> workers
    backend >> [planner, security, cost]
    cost >> infra >> build >> monitor
    backend >> [firestore, redis_cache, s3_state, secrets]
    infra >> [ec2, rds, lf]
    monitor >> cw

print("  [1/6] High Level Architecture done")

# ─────────────────────────────────────────────────────────────
# DIAGRAM 2: Multi-Agent AI Orchestration
# ─────────────────────────────────────────────────────────────
with Diagram("02 - Multi-Agent AI Orchestration",
             filename="DTS-diagrams/02_multi_agent_orchestration",
             outformat="png", show=False, direction="LR"):

    chat = ECS("Chat Interface\n(WebSocket)")

    with Cluster("LangGraph State Machine"):
        planner = Lambda("1. Deployment\nPlanner Agent")
        security = Lambda("2. Security\nAgent")
        cost = Lambda("3. Cost\nOptimizer Agent")
        gate = Lambda("4. Approval\nGate")
        infra = Lambda("5. Infrastructure\nAgent")
        build_ag = Lambda("6. Build\nAgent")
        monitor = Lambda("7. Monitoring\nAgent")
        rollback = Lambda("Rollback\nAgent")

    with Cluster("LLM Providers"):
        openrouter = Sagemaker("OpenRouter\n(Claude/GPT)")

    with Cluster("AWS Resources Provisioned"):
        ec2 = EC2("EC2")
        ecs = ECS("ECS/Fargate")
        rds = RDS("RDS")
        lf = Lambda("Lambda")
        cw = Cloudwatch("CloudWatch")

    chat >> planner >> security >> cost >> gate >> infra >> build_ag >> monitor
    infra >> Edge(label="on failure", color="red", style="dashed") >> rollback
    build_ag >> Edge(label="on failure", color="red", style="dashed") >> rollback
    [planner, security, cost] >> openrouter
    infra >> [ec2, ecs, rds, lf]
    monitor >> cw

print("  [2/6] Multi-Agent Orchestration done")

# ─────────────────────────────────────────────────────────────
# DIAGRAM 3: Deployment Architecture (Control Plane + Tenant)
# ─────────────────────────────────────────────────────────────
with Diagram("03 - Deployment Architecture",
             filename="DTS-diagrams/03_deployment_architecture",
             outformat="png", show=False, direction="TB"):

    internet_users = Users("Users")
    github = Github("GitHub")

    with Cluster("Control Plane AWS Account"):
        cf = CloudFront("CloudFront")

        with Cluster("Public Subnet"):
            alb = ALB("ALB HTTPS:443")
            igw = InternetGateway("Internet\nGateway")
            nat = NATGateway("NAT Gateway")

        with Cluster("Private App Subnet"):
            frontend_c = ECS("Frontend\nContainer")
            backend_c = ECS("Backend\nContainer")
            celery_c = ECS("Celery\nWorkers")

        with Cluster("Private Data Subnet"):
            redis_c = ElastiCache("ElastiCache\nRedis")
            s3_tf = S3("S3 Terraform\nState")

        secrets = SecretsManager("Secrets\nManager")

    with Cluster("External Services"):
        firebase = Dynamodb("Firebase\nFirestore")
        llm = Sagemaker("LLM APIs\n(OpenRouter)")

    with Cluster("Tenant AWS Account"):
        sts = IAMRole("STS\nAssumeRole")
        with Cluster("Tenant VPC"):
            tenant_alb = ALB("Tenant ALB")
            app_svc = ECS("App Services\n(ECS/Lambda)")
            tenant_rds = RDS("RDS Multi-AZ")
            tenant_cw = Cloudwatch("CloudWatch")

    internet_users >> cf >> alb
    alb >> frontend_c >> backend_c
    backend_c >> celery_c
    backend_c >> [redis_c, s3_tf, secrets]
    backend_c >> [firebase, llm]
    github >> backend_c
    backend_c >> Edge(label="STS AssumeRole", style="dashed") >> sts
    sts >> tenant_alb >> app_svc >> tenant_rds
    app_svc >> tenant_cw

print("  [3/6] Deployment Architecture done")

# ─────────────────────────────────────────────────────────────
# DIAGRAM 4: Networking Architecture
# ─────────────────────────────────────────────────────────────
with Diagram("04 - Networking Architecture",
             filename="DTS-diagrams/04_networking_architecture",
             outformat="png", show=False, direction="TB"):

    internet = Users("Internet\n(Users/GitHub/LLM)")

    with Cluster("Control Plane VPC - 10.0.0.0/16"):
        with Cluster("Public Subnets (10.0.1.0/24, 10.0.2.0/24)"):
            igw = InternetGateway("Internet\nGateway")
            nat = NATGateway("NAT Gateway")
            alb = ALB("ALB\nHTTPS:443")

        with Cluster("Private App Subnets (10.0.10.0/24, 10.0.11.0/24)"):
            ecs_cluster = ECS("ECS Cluster\n(Frontend+Backend)")
            celery = ECS("Celery Workers")

        with Cluster("Private Data Subnets (10.0.20.0/24, 10.0.21.0/24)"):
            redis = ElastiCache("Redis")
            s3_ep = S3("S3 VPC\nEndpoint")

    peering = VPCPeering("VPC Peering")

    with Cluster("Tenant VPC - 10.1.0.0/16"):
        with Cluster("Public Subnets (10.1.1.0/24)"):
            tenant_alb = ALB("Tenant ALB")

        with Cluster("Private Subnets (10.1.10.0/24)"):
            app_svc = ECS("App Services")

        with Cluster("DB Subnets (10.1.20.0/24)"):
            rds = RDS("RDS Multi-AZ")

    internet >> igw >> alb >> ecs_cluster
    ecs_cluster >> celery
    ecs_cluster >> [redis, s3_ep]
    nat >> internet
    ecs_cluster >> peering >> tenant_alb >> app_svc >> rds

print("  [4/6] Networking Architecture done")

# ─────────────────────────────────────────────────────────────
# DIAGRAM 5: Security Architecture
# ─────────────────────────────────────────────────────────────
with Diagram("05 - Security Architecture",
             filename="DTS-diagrams/05_security_architecture",
             outformat="png", show=False, direction="LR"):

    user = User("User")

    with Cluster("Authentication Layer"):
        firebase_auth = Dynamodb("Firebase Auth\n(OAuth/Email)")
        jwt = Lambda("JWT Token\nValidation")
        mfa = Lambda("MFA / TOTP")

    with Cluster("Authorization Layer"):
        rbac = IAM("RBAC\n(Admin/DevOps/Dev/Viewer)")
        tenant_mw = ECS("Tenant\nMiddleware")

    with Cluster("Data Security"):
        secrets = SecretsManager("Secrets Manager\n(API Keys/Tokens)")
        kms = IAMRole("IAM Roles\n(Least Privilege)")
        s3_enc = S3("S3 Encrypted\n(SSE-S3)")
        rds_enc = RDS("RDS Encrypted\nat Rest")

    with Cluster("Network Security"):
        alb = ALB("ALB\n(HTTPS/TLS 1.2+)")
        cf = CloudFront("CloudFront\n(WAF Ready)")

    with Cluster("Audit & Monitoring"):
        cw_logs = Cloudwatch("CloudWatch\nAudit Logs")
        trail = Cloudwatch("Deployment\nEvent Logs")

    user >> cf >> alb >> firebase_auth >> jwt >> mfa
    jwt >> rbac >> tenant_mw
    tenant_mw >> [secrets, kms]
    kms >> [s3_enc, rds_enc]
    tenant_mw >> [cw_logs, trail]

print("  [5/6] Security Architecture done")

# ─────────────────────────────────────────────────────────────
# DIAGRAM 6: CI/CD & Deployment Pipeline
# ─────────────────────────────────────────────────────────────
with Diagram("06 - CI/CD Deployment Pipeline",
             filename="DTS-diagrams/06_cicd_pipeline",
             outformat="png", show=False, direction="LR"):

    dev = User("Developer")
    github = Github("GitHub\nRepository")

    with Cluster("GitHub Actions CI/CD"):
        lint = Codebuild("Lint & Type\nCheck")
        test = Codebuild("Unit &\nIntegration Tests")
        build = Codebuild("Docker\nBuild")
        push = Codebuild("Push to\nECR")
        deploy = Codebuild("Deploy to\nECS Fargate")

    with Cluster("AWS Container Registry"):
        ecr = EC2("ECR\nRegistry")

    with Cluster("Production ECS"):
        frontend_svc = ECS("Frontend\nService")
        backend_svc = ECS("Backend\nService")
        worker_svc = ECS("Celery\nWorker Service")

    with Cluster("Monitoring"):
        cw = Cloudwatch("CloudWatch\nAlarms")
        health = ALB("ALB Health\nChecks")

    dev >> github >> lint >> test >> build >> push >> ecr
    ecr >> deploy >> [frontend_svc, backend_svc, worker_svc]
    [frontend_svc, backend_svc] >> health
    [frontend_svc, backend_svc, worker_svc] >> cw

print("  [6/6] CI/CD Pipeline done")

# ─────────────────────────────────────────────────────────────
# DIAGRAM 7: Firestore ERD (Database Schema)
# ─────────────────────────────────────────────────────────────
with Diagram("07 - Firestore Database Schema",
             filename="DTS-diagrams/07_firestore_erd",
             outformat="png", show=False, direction="TB"):

    with Cluster("Core Collections"):
        tenants = Dynamodb("tenants\n(tenant_id, name,\naws_account_id)")
        users = Dynamodb("users\n(user_id, email,\nrole, tenant_id)")
        sub_tiers = Dynamodb("subscription_tiers\n(tier_id, name,\nmax_ecs_instances)")
        subscriptions = Dynamodb("subscriptions\n(subscription_id,\ntenant_id, tier_id)")

    with Cluster("Application Collections"):
        apps = Dynamodb("applications\n(app_id, tenant_id,\napp_type, repo_url)")
        envs = Dynamodb("environments\n(env_id, app_id,\nname, aws_region)")
        deployments = Dynamodb("deployments\n(deployment_id,\napp_id, status)")
        plans = Dynamodb("deployment_plans\n(plan_id, app_id,\nresources, cost)")

    with Cluster("Chat & Integration"):
        sessions = Dynamodb("chat_sessions\n(session_id,\nuser_id, app_id)")
        messages = Dynamodb("messages\n(subcollection:\nmessage_id, role)")
        github_int = Dynamodb("github_integrations\n(integration_id,\ntoken_secret_arn)")

    with Cluster("Monitoring"):
        metrics = Dynamodb("metrics_cost_summary\n(summary_id, tenant_id,\ncpu_avg, cost_usd)")

    # Relationships
    tenants >> Edge(label="1:N") >> users
    tenants >> Edge(label="1:N") >> apps
    tenants >> Edge(label="1:1") >> subscriptions
    subscriptions >> Edge(label="N:1") >> sub_tiers
    apps >> Edge(label="1:N") >> envs
    envs >> Edge(label="1:N") >> deployments
    deployments >> Edge(label="N:1") >> plans
    users >> Edge(label="1:N") >> sessions
    sessions >> Edge(label="1:N") >> messages
    tenants >> Edge(label="1:N") >> github_int
    apps >> Edge(label="1:N") >> metrics

print("  [7/10] Firestore ERD done")

# ─────────────────────────────────────────────────────────────
# DIAGRAM 8: Full Deployment Sequence (Simplified)
# ─────────────────────────────────────────────────────────────
with Diagram("08 - Deployment Sequence Flow",
             filename="DTS-diagrams/08_deployment_sequence",
             outformat="png", show=False, direction="LR"):

    user = User("User")
    frontend = ECS("Next.js\nFrontend")
    backend = ECS("FastAPI\nBackend")
    llm = Sagemaker("LLM Service\n(OpenRouter)")
    orchestrator = Lambda("Orchestration\nEngine")
    
    with Cluster("AI Agents"):
        agents = [
            Lambda("Planner"),
            Lambda("Security"),
            Lambda("Cost"),
            Lambda("Infra"),
            Lambda("Build"),
            Lambda("Monitor")
        ]
    
    aws_tenant = EC2("Tenant AWS\nAccount")
    firestore = Dynamodb("Firestore")
    websocket = ECS("WebSocket\nServer")

    user >> Edge(label="1. Chat message") >> frontend
    frontend >> Edge(label="2. POST /api/chat") >> backend
    backend >> Edge(label="3. Parse intent") >> llm
    llm >> Edge(label="4. Intent") >> backend
    backend >> Edge(label="5. Generate spec") >> llm
    llm >> Edge(label="6. DeploymentSpec") >> backend
    backend >> Edge(label="7. Save plan") >> firestore
    backend >> Edge(label="8. Execute") >> orchestrator
    orchestrator >> Edge(label="9. Sequential") >> agents[0]
    agents[0] >> agents[1] >> agents[2] >> agents[3] >> agents[4] >> agents[5]
    agents[3] >> Edge(label="10. Provision") >> aws_tenant
    agents[4] >> Edge(label="11. Deploy") >> aws_tenant
    agents[5] >> Edge(label="12. Monitor") >> aws_tenant
    orchestrator >> Edge(label="13. Status updates") >> websocket
    websocket >> Edge(label="14. Real-time") >> frontend

print("  [8/10] Deployment Sequence done")

# ─────────────────────────────────────────────────────────────
# DIAGRAM 9: Component Interactions (Backend Services)
# ─────────────────────────────────────────────────────────────
with Diagram("09 - Backend Component Interactions",
             filename="DTS-diagrams/09_component_interactions",
             outformat="png", show=False, direction="TB"):

    with Cluster("API Layer"):
        chat_router = ECS("Chat Router")
        deploy_router = ECS("Deploy Router")
        monitor_router = ECS("Monitor Router")

    with Cluster("Service Layer"):
        llm_svc = Lambda("LLM Service")
        deploy_svc = Lambda("Deployment\nIntegration")
        github_svc = Lambda("GitHub\nIntegration")
        cost_svc = Lambda("Cost Threshold\nService")
        rollback_svc = Lambda("Rollback\nService")
        cw_svc = Lambda("CloudWatch\nService")

    with Cluster("Orchestration"):
        orchestrator = Lambda("Orchestration\nEngine")
        task_dispatcher = Lambda("Task\nDispatcher")

    with Cluster("Infrastructure"):
        aws_layer = EC2("AWS Integration\nLayer (Boto3)")
        session_mgr = IAMRole("Session Manager\n(STS)")

    with Cluster("Data & External"):
        firestore = Dynamodb("Firestore")
        redis = ElastiCache("Redis")
        secrets = SecretsManager("Secrets\nManager")
        openrouter = Sagemaker("OpenRouter")
        celery = Celery("Celery Queue")

    # Interactions
    chat_router >> llm_svc >> openrouter
    chat_router >> deploy_svc >> orchestrator
    deploy_router >> task_dispatcher >> celery
    task_dispatcher >> deploy_svc
    deploy_svc >> [cost_svc, rollback_svc, github_svc]
    orchestrator >> aws_layer >> session_mgr
    monitor_router >> cw_svc >> aws_layer
    [llm_svc, deploy_svc, orchestrator] >> firestore
    llm_svc >> redis
    github_svc >> secrets

print("  [9/10] Component Interactions done")

# ─────────────────────────────────────────────────────────────
# DIAGRAM 10: Frontend Component Architecture
# ─────────────────────────────────────────────────────────────
with Diagram("10 - Frontend Component Architecture",
             filename="DTS-diagrams/10_frontend_components",
             outformat="png", show=False, direction="TB"):

    user = User("User Browser")

    with Cluster("Next.js 16 App Router"):
        with Cluster("Public Routes"):
            landing = ECS("Landing Page\n(Hero, Pricing)")
            login = ECS("Login/Register\n(OAuth)")

        with Cluster("Protected Routes (app)"):
            dashboard = ECS("Dashboard\n(Stats, Quick Actions)")
            apps_page = ECS("Applications\n(Wizard, List)")
            chat_page = ECS("Chat\n(ChatInput, Messages)")
            deploy_page = ECS("Deployments\n(Timeline, Logs)")
            monitor_page = ECS("Monitoring\n(Metrics, Cost)")
            admin_page = ECS("Admin\n(Tenants, Users)")

    with Cluster("State Management"):
        auth_ctx = Lambda("AuthContext\n(user, tenant, role)")
        chat_ctx = Lambda("ChatContext\n(messages, session)")
        query_client = Lambda("TanStack Query\n(server state)")

    with Cluster("Real-time"):
        websocket_hook = Lambda("useWebSocket\n(deployment status)")

    with Cluster("Backend API"):
        api = ALB("FastAPI\nREST + WebSocket")

    user >> landing >> login
    login >> auth_ctx >> dashboard
    dashboard >> [apps_page, chat_page, deploy_page, monitor_page, admin_page]
    [chat_page, deploy_page, monitor_page] >> query_client >> api
    deploy_page >> websocket_hook >> api
    auth_ctx >> [apps_page, chat_page, deploy_page, monitor_page, admin_page]

print("  [10/10] Frontend Components done")

print("\n✅ All 10 diagrams generated successfully in DTS-diagrams/")
print("   - 01_high_level_architecture.png")
print("   - 02_multi_agent_orchestration.png")
print("   - 03_deployment_architecture.png")
print("   - 04_networking_architecture.png")
print("   - 05_security_architecture.png")
print("   - 06_cicd_pipeline.png")
print("   - 07_firestore_erd.png")
print("   - 08_deployment_sequence.png")
print("   - 09_component_interactions.png")
print("   - 10_frontend_components.png")
