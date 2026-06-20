---
config:
  layout: elk
---
flowchart TB
 subgraph Frontend["Frontend (Next.js)"]
        Start(["Start"])
        Login["Login / OAuth"]
        CreateApp["Create Application"]
        ConnectSource["Connect GitHub / Upload ZIP"]
        ConfigEnv["Configure Environment"]
        ChatAI["Chat with AI"]
        ReviewPlan["Review Plan & Cost"]
        ApproveDeploy["Approve Deployment"]
        ViewDashboard["View Monitoring"]
        RequestRollback["Request Rollback"]
        End(["End"])
  end
 subgraph Backend["Backend API (FastAPI)"]
        AuthService{"Validate Auth"}
        AppService["Save Application"]
        GitHubService["Fetch Repositories"]
        EnvService["Save Environment"]
        ChatService["Create Chat Session"]
        StoreMessages["Store Messages"]
        PlanService["Save Plan"]
        ValidateTier{"Check Tier Limits"}
        DeployService["Create Deployment"]
        MonitorService["Fetch Metrics"]
        RollbackService["Create Rollback"]
  end
 subgraph AI["AI Layer (CrewAI)"]
        ParseIntent["Parse User Intent"]
        GeneratePlan["Generate Infra Plan"]
        EstimateCost["Estimate Cost"]
        GenRecommendations["Generate Insights"]
  end
 subgraph Workers["Background Workers (Celery)"]
        QueueDeploy["Queue Deployment"]
        TerraformGen["Generate Terraform"]
        TerraformApply["Execute Terraform"]
        SyncMetrics["Sync Metrics"]
        TerraformRollback["Execute Rollback"]
  end
 subgraph AWS["AWS Cloud"]
        S3["S3 Storage"]
        ECS["ECS / Lambda"]
        RDS["RDS Database"]
        CloudWatch["CloudWatch"]
  end
 subgraph External["External Services"]
        OAuth["OAuth Providers"]
        GitHub["GitHub API"]
        LLM["LLM API"]
  end
    Start --> Login
    Login --> CreateApp
    CreateApp --> ConnectSource
    ConnectSource --> ConfigEnv
    ConfigEnv --> ChatAI
    ChatAI --> ReviewPlan
    ReviewPlan --> ApproveDeploy
    ApproveDeploy --> ViewDashboard
    ViewDashboard --> RequestRollback & End
    RequestRollback --> ViewDashboard
    Login -- Credentials --> AuthService
    CreateApp -- App Data --> AppService
    ConnectSource -- Source Type --> GitHubService
    ConfigEnv -- Env Config --> EnvService
    ChatAI -- Message --> ChatService
    ReviewPlan -- Approval --> PlanService
    ApproveDeploy -- Deploy --> ValidateTier
    ViewDashboard -- Request --> MonitorService
    RequestRollback -- Rollback --> RollbackService
    AuthService -- OAuth --> OAuth
    GitHubService -- API --> GitHub
    ChatService --> StoreMessages
    StoreMessages --> ParseIntent
    ParseIntent -- Context --> GeneratePlan
    GeneratePlan --> EstimateCost
    EstimateCost --> PlanService
    MonitorService --> GenRecommendations & CloudWatch
    ParseIntent -- Prompt --> LLM
    GeneratePlan -- Prompt --> LLM
    ValidateTier -- OK --> QueueDeploy
    QueueDeploy --> TerraformGen
    TerraformGen --> TerraformApply
    RollbackService --> TerraformRollback
    TerraformApply --> S3 & ECS & RDS
    TerraformRollback --> ECS
    SyncMetrics --> CloudWatch
    AuthService -- JWT --> Login
    CloudWatch -- Metrics --> ViewDashboard
    TerraformApply -- Status --> ViewDashboard
    ValidateTier -- Exceeded --> ReviewPlan

    style Frontend fill:#e3f2fd,stroke:#1565c0,stroke-width:2px
    style Backend fill:#e8f5e9,stroke:#2e7d32,stroke-width:2px
    style AI fill:#f3e5f5,stroke:#7b1fa2,stroke-width:2px
    style Workers fill:#fff3e0,stroke:#e65100,stroke-width:2px
    style AWS fill:#ffccbc,stroke:#bf360c,stroke-width:2px
    style External fill:#d1c4e9,stroke:#512da8,stroke-width:2px