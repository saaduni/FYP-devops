"""Generate AWS Architecture Diagrams with official AWS icons."""

from diagrams import Diagram, Cluster, Edge
from diagrams.aws.compute import ECS, EC2, Lambda
from diagrams.aws.network import VPC, ALB, CloudFront, NATGateway, InternetGateway, PrivateSubnet, PublicSubnet
from diagrams.aws.database import RDS, ElastiCache
from diagrams.aws.storage import S3
from diagrams.aws.security import SecretsManager, IAM
from diagrams.aws.management import Cloudwatch
from diagrams.aws.security import IAMRole
from diagrams.onprem.client import Users
from diagrams.firebase.base import Firebase
from diagrams.programming.framework import React
from diagrams.programming.language import Python

# D3 - Deployment Architecture (Control Plane + Tenant Isolation)
with Diagram("D3 - Deployment Architecture", 
             filename="DTS-diagrams/D3_deployment_architecture",
             show=False,
             direction="TB",
             graph_attr={
                 "bgcolor": "white",
                 "pad": "0.5",
                 "ranksep": "1.0",
                 "nodesep": "0.8",
                 "fontname": "Arial",
                 "fontsize": "14",
                 "dpi": "300"
             },
             node_attr={
                 "fontname": "Arial",
                 "fontsize": "11",
                 "fontcolor": "#000000"
             },
             edge_attr={
                 "fontname": "Arial",
                 "fontsize": "10",
                 "fontcolor": "#333333"
             }):
    
    users = Users("Users\n(Browser)")
    
    with Cluster("Internet"):
        firebase = Firebase("Firebase Auth\n+ Firestore")
        github_api = React("GitHub API")
        llm = Python("OpenRouter /\nAnthropic /\nOpenAI APIs")
    
    with Cluster("Control Plane AWS Account"):
        cdn = CloudFront("CloudFront CDN")
        
        with Cluster("Public Subnet"):
            alb_control = ALB("Application\nLoad Balancer\n(HTTPS:443)")
            nat = NATGateway("NAT Gateway")
        
        with Cluster("Private App Subnet (Multi-AZ)"):
            with Cluster("ECS Fargate Cluster"):
                frontend = ECS("Next.js 16\nFrontend")
                backend = ECS("FastAPI\nBackend")
                workers = ECS("Celery\nWorkers")
        
        with Cluster("Private Data Subnet (Multi-AZ)"):
            redis = ElastiCache("ElastiCache\nRedis")
            s3_state = S3("S3 Terraform\nState Bucket")
        
        secrets = SecretsManager("Secrets Manager\n(GitHub tokens,\nLLM keys)")
    
    with Cluster("Tenant AWS Account (Isolated)"):
        sts_role = IAMRole("STS AssumeRole\n(Cross-Account)")
        
        tenant_alb = ALB("Tenant ALB")
        
        with Cluster("Tenant Resources"):
            tenant_ecs = ECS("ECS/Fargate\n(User Apps)")
            tenant_lambda = Lambda("Lambda\n(User Functions)")
            tenant_rds = RDS("RDS Multi-AZ\n(PostgreSQL/MySQL)")
            tenant_s3 = S3("S3 Buckets\n(App Data)")
            tenant_cw = Cloudwatch("CloudWatch\n(Monitoring)")
    
    # User flow
    users >> Edge(label="HTTPS") >> cdn
    cdn >> alb_control
    alb_control >> frontend
    alb_control >> backend
    
    # Frontend-Backend communication
    frontend >> Edge(label="REST +\nWebSocket") >> backend
    backend >> workers
    
    # Backend to data services
    backend >> redis
    backend >> s3_state
    backend >> secrets
    
    # Backend to external services
    backend >> Edge(label="via NAT") >> firebase
    backend >> Edge(label="via NAT") >> llm
    backend >> Edge(label="via NAT") >> github_api
    
    # Cross-account access
    backend >> Edge(label="STS AssumeRole", style="dashed", color="red") >> sts_role
    workers >> Edge(label="Provision\nResources", style="dashed", color="red") >> sts_role
    
    sts_role >> tenant_ecs
    sts_role >> tenant_lambda
    sts_role >> tenant_rds
    sts_role >> tenant_s3
    sts_role >> tenant_cw
    
    # Tenant internal
    tenant_alb >> tenant_ecs
    tenant_alb >> tenant_lambda
    tenant_ecs >> tenant_rds

print("✅ D3 - Deployment Architecture generated!")

# D4 - Networking Architecture (VPC Topology)
with Diagram("D4 - Networking Architecture",
             filename="DTS-diagrams/D4_networking_architecture",
             show=False,
             direction="TB",
             graph_attr={
                 "bgcolor": "white",
                 "pad": "0.5",
                 "ranksep": "1.0",
                 "nodesep": "0.8",
                 "fontname": "Arial",
                 "fontsize": "14",
                 "dpi": "300"
             },
             node_attr={
                 "fontname": "Arial",
                 "fontsize": "11",
                 "fontcolor": "#000000"
             },
             edge_attr={
                 "fontname": "Arial",
                 "fontsize": "10",
                 "fontcolor": "#333333"
             }):
    
    internet = Users("Internet")
    
    with Cluster("Control Plane VPC (10.0.0.0/16)"):
        igw_control = InternetGateway("Internet\nGateway")
        
        with Cluster("Availability Zone 1"):
            with Cluster("Public Subnet AZ1\n(10.0.1.0/24)"):
                alb1 = ALB("ALB")
                nat1 = NATGateway("NAT\nGateway")
            
            with Cluster("Private App Subnet AZ1\n(10.0.10.0/24)"):
                ecs1 = ECS("ECS Fargate\nFrontend +\nBackend")
            
            with Cluster("Private Data Subnet AZ1\n(10.0.20.0/24)"):
                redis1 = ElastiCache("Redis\nPrimary")
        
        with Cluster("Availability Zone 2"):
            with Cluster("Public Subnet AZ2\n(10.0.2.0/24)"):
                alb2 = ALB("ALB\n(standby)")
                nat2 = NATGateway("NAT\nGateway")
            
            with Cluster("Private App Subnet AZ2\n(10.0.11.0/24)"):
                ecs2 = ECS("ECS Fargate\nCelery\nWorkers")
            
            with Cluster("Private Data Subnet AZ2\n(10.0.21.0/24)"):
                redis2 = ElastiCache("Redis\nReplica")
        
        s3_endpoint = S3("S3 VPC\nEndpoint\n(Private)")
    
    vpc_peering = IAMRole("VPC Peering\nConnection\n(STS AssumeRole)")
    
    with Cluster("Tenant VPC (10.1.0.0/16)"):
        igw_tenant = InternetGateway("Internet\nGateway")
        
        with Cluster("Availability Zone 1"):
            with Cluster("Public Subnet AZ1\n(10.1.1.0/24)"):
                tenant_alb1 = ALB("Tenant\nALB")
                tenant_nat1 = NATGateway("NAT\nGateway")
            
            with Cluster("Private App Subnet AZ1\n(10.1.10.0/24)"):
                tenant_ecs1 = ECS("ECS/Lambda\n(User Apps)")
            
            with Cluster("Database Subnet AZ1\n(10.1.20.0/24)"):
                tenant_rds1 = RDS("RDS\nPrimary")
        
        with Cluster("Availability Zone 2"):
            with Cluster("Public Subnet AZ2\n(10.1.2.0/24)"):
                tenant_alb2 = ALB("Tenant ALB\n(standby)")
                tenant_nat2 = NATGateway("NAT\nGateway")
            
            with Cluster("Private App Subnet AZ2\n(10.1.11.0/24)"):
                tenant_ecs2 = ECS("ECS/Lambda\n(User Apps)")
            
            with Cluster("Database Subnet AZ2\n(10.1.21.0/24)"):
                tenant_rds2 = RDS("RDS\nStandby")
    
    external = Firebase("Firebase /\nOpenRouter /\nGitHub")
    
    # Internet to Control Plane
    internet >> Edge(label="Inbound\nHTTPS") >> igw_control
    igw_control >> alb1
    igw_control >> alb2
    alb1 >> ecs1
    alb2 >> ecs2
    
    # Outbound from Private Subnets
    ecs1 >> nat1
    ecs2 >> nat2
    nat1 >> igw_control
    nat2 >> igw_control
    igw_control >> Edge(label="Outbound") >> external
    
    # Private Data Access
    ecs1 >> redis1
    ecs2 >> redis2
    ecs1 >> s3_endpoint
    ecs2 >> s3_endpoint
    
    # VPC Peering
    ecs1 >> Edge(label="Via VPC\nPeering", style="dashed", color="red") >> vpc_peering
    ecs2 >> Edge(label="Via VPC\nPeering", style="dashed", color="red") >> vpc_peering
    vpc_peering >> tenant_ecs1
    vpc_peering >> tenant_ecs2
    vpc_peering >> tenant_rds1
    
    # Tenant Internal
    tenant_alb1 >> tenant_ecs1
    tenant_alb2 >> tenant_ecs2
    tenant_ecs1 >> tenant_rds1
    tenant_ecs2 >> tenant_rds2
    tenant_rds1 >> Edge(label="Replication", style="dashed") >> tenant_rds2

print("✅ D4 - Networking Architecture generated!")
print("\n🎉 All AWS diagrams generated successfully!")
print("📁 Check DTS-diagrams/ folder for PNG files with AWS service icons")
