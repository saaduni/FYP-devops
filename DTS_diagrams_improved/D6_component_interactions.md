```mermaid
---
config:
  layout: elk
---
flowchart TB
    subgraph Frontend["Frontend"]
        FE["Next.js App + WebSocket"]
    end

    subgraph API["FastAPI Backend"]
        ROUTERS["Routers\nChat / Deploy / Monitor / GitHub / Analysis"]
    end

    subgraph Core["Core Services"]
        LLM["LLMService → OpenRouter"]
        PIPELINE["Deployment Pipeline\nDeployInt → OrchestrationEngine → TaskDispatcher"]
    end

    subgraph Agents["AI Agents"]
        AGENTS["7-Agent Pipeline\nPlanner / Security / Cost / Approval / Infra / Build / Monitor"]
    end

    subgraph AWS["AWS Integration"]
        AWS_INT["AWSIntegrationLayer\nBoto3 + STS + CloudWatch"]
    end

    subgraph Support["Support Services"]
        SUPPORT["Templates / Logging / Rollback\nNotifications / CostThreshold / Cache"]
    end

    subgraph External["External Systems"]
        LLM_EXT["OpenRouter + Redis"]
        GIT_EXT["GitHub API + Secrets + CodeBuild"]
        FIRESTORE["Firestore"]
    end

    subgraph Tenant["Tenant AWS"]
        TENANT["ECS / Lambda / RDS / S3"]
    end

    FE --> ROUTERS

    ROUTERS --> LLM
    LLM --> LLM_EXT
    LLM --> PIPELINE

    ROUTERS --> PIPELINE
    PIPELINE --> AGENTS
    PIPELINE --> SUPPORT
    PIPELINE --> FIRESTORE

    AGENTS --> AWS_INT
    AWS_INT --> TENANT

    ROUTERS --> GIT_EXT
    GIT_EXT --> FIRESTORE

    ROUTERS --> AWS_INT
    AWS_INT --> FIRESTORE

    PIPELINE --> FE
    TENANT --> FE

    style FE fill:#e3f2fd,stroke:#1565c0
    style ROUTERS fill:#fff3e0,stroke:#ef6c00
    style LLM fill:#e1f5fe,stroke:#0277bd
    style PIPELINE fill:#e1f5fe,stroke:#0277bd
    style AGENTS fill:#f3e5f5,stroke:#6a1b9a
    style AWS_INT fill:#fff9c4,stroke:#f57f17
    style SUPPORT fill:#e0f2f1,stroke:#00695c
    style LLM_EXT fill:#ffcdd2,stroke:#c62828
    style GIT_EXT fill:#ffcdd2,stroke:#c62828
    style FIRESTORE fill:#ffcdd2,stroke:#c62828
    style TENANT fill:#fff9c4,stroke:#f57f17

    style Frontend fill:#bbdefb,stroke:#1565c0,stroke-width:2px
    style API fill:#fff8e1,stroke:#ff6f00,stroke-width:2px
    style Core fill:#e1f5fe,stroke:#0277bd,stroke-width:2px
    style Agents fill:#f3e5f5,stroke:#6a1b9a,stroke-width:2px
    style AWS fill:#fff9c4,stroke:#f57f17,stroke-width:2px
    style Support fill:#e0f2f1,stroke:#00695c,stroke-width:2px
    style External fill:#ffcdd2,stroke:#c62828,stroke-width:2px
    style Tenant fill:#fff9c4,stroke:#f57f17,stroke-width:2px
```
