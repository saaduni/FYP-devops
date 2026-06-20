```mermaid
---
config:
  layout: elk
---
flowchart TB
    subgraph Users["Users"]
        direction LR
        U1["Viewer"]
        U2["Developer"]
        U3["Admin"]
    end

    subgraph Presentation["Presentation Layer"]
        direction TB
        CF["CloudFront CDN"]
        FE["Next.js Web App<br/>React + TypeScript"]
    end

    subgraph Application["Application Layer"]
        direction TB
        WS["WebSocket Server"]
        LB["Load Balancer"]
        BE["FastAPI Backend"]

        subgraph Services["Services"]
            direction LR
            S1["Auth"]
            S2["Chat"]
            S3["App"]
            S4["Deploy"]
            S5["Monitor"]
        end

        subgraph AI_Layer["AI Layer"]
            direction TB
            ORCH["AI Orchestrator"]
            AGENTS["CrewAI Agents"]
        end

        subgraph Workers["Workers"]
            direction LR
            W1["Terraform"]
            W2["Celery"]
        end
    end

    subgraph External["External Services"]
        direction LR
        EX1["Google / GitHub OAuth"]
        EX2["OpenAI / Anthropic"]
        EX3["GitHub API"]
    end

    subgraph Data["Data Layer"]
        direction LR
        D1[("Firestore")]
        D2[("Redis")]
        D3[("S3 State")]
        D4[("Secrets Manager")]
    end

    subgraph AWS["AWS Infrastructure"]
        direction TB
        subgraph ControlPlane["Control Plane"]
            CP["VPC"]
        end
        subgraph TenantAccounts["Tenant Accounts"]
            direction LR
            A1["ECS / Lambda"]
            A2["RDS"]
            A3["CloudWatch"]
            A4["VPC"]
            A5["S3"]
        end
    end

    U1 -->|"HTTPS"| CF
    U2 --> CF
    U3 --> CF
    CF --> FE
    FE -->|"WebSocket"| WS
    FE --> LB --> BE

    BE --> S1 & S2 & S3 & S4 & S5
    BE --> ORCH --> AGENTS
    BE --> W1 & W2

    BE --> EX1 & EX2 & EX3
    BE --> D1 & D2 & D3 & D4

    AGENTS -->|"STS AssumeRole"| AWS

    style U1 fill:#e3f2fd,stroke:#1565c0
    style U2 fill:#e3f2fd,stroke:#1565c0
    style U3 fill:#e3f2fd,stroke:#1565c0
    style CF fill:#e8f5e9,stroke:#2e7d32
    style FE fill:#e8f5e9,stroke:#2e7d32
    style WS fill:#fff3e0,stroke:#ef6c00
    style LB fill:#fff3e0,stroke:#ef6c00
    style BE fill:#fff3e0,stroke:#ef6c00
    style S1 fill:#e1f5fe,stroke:#0277bd
    style S2 fill:#e1f5fe,stroke:#0277bd
    style S3 fill:#e1f5fe,stroke:#0277bd
    style S4 fill:#e1f5fe,stroke:#0277bd
    style S5 fill:#e1f5fe,stroke:#0277bd
    style ORCH fill:#f3e5f5,stroke:#6a1b9a
    style AGENTS fill:#f3e5f5,stroke:#6a1b9a
    style W1 fill:#fce4ec,stroke:#c2185b
    style W2 fill:#fce4ec,stroke:#c2185b
    style EX1 fill:#ffcdd2,stroke:#c62828
    style EX2 fill:#ffcdd2,stroke:#c62828
    style EX3 fill:#ffcdd2,stroke:#c62828
    style D1 fill:#e0f2f1,stroke:#00695c
    style D2 fill:#e0f2f1,stroke:#00695c
    style D3 fill:#e0f2f1,stroke:#00695c
    style D4 fill:#e0f2f1,stroke:#00695c
    style CP fill:#fff9c4,stroke:#f57f17
    style A1 fill:#fff9c4,stroke:#f57f17
    style A2 fill:#fff9c4,stroke:#f57f17
    style A3 fill:#fff9c4,stroke:#f57f17
    style A4 fill:#fff9c4,stroke:#f57f17
    style A5 fill:#fff9c4,stroke:#f57f17

    style Users fill:#bbdefb,stroke:#1565c0,stroke-width:2px
    style Presentation fill:#c8e6c9,stroke:#2e7d32,stroke-width:2px
    style Application fill:#fff8e1,stroke:#ff6f00,stroke-width:3px
    style Services fill:#fff3e0,stroke:#ef6c00,stroke-width:1px
    style AI_Layer fill:#f3e5f5,stroke:#6a1b9a,stroke-width:1px
    style Workers fill:#fce4ec,stroke:#c2185b,stroke-width:1px
    style External fill:#ffcdd2,stroke:#c62828,stroke-width:2px
    style Data fill:#e0f2f1,stroke:#00695c,stroke-width:2px
    style AWS fill:#fff9c4,stroke:#f57f17,stroke-width:2px
    style ControlPlane fill:#fff9c4,stroke:#f57f17,stroke-width:1px
    style TenantAccounts fill:#fff9c4,stroke:#f57f17,stroke-width:1px
```
