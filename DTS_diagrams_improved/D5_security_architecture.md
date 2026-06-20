```mermaid
---
config:
  layout: elk
---
flowchart TB
    subgraph Actors["Actors"]
        direction LR
        U1["Viewer"]
        U2["Developer"]
        U3["DevOps Engineer"]
        U4["Admin"]
    end

    subgraph EdgeSecurity["Edge and Transport Security"]
        direction LR
        CF["CloudFront\nTLS 1.2+"]
        ALB["ALB\nHTTPS to backend"]
        TLS["TLSConfig\nstrong ciphers + cert validation"]
    end

    subgraph Authentication["Authentication Layer"]
        direction TB
        AUTH["Auth Routes\n/login /me"]
        FB["Firebase Auth\nidToken verification"]
        JWT["JWT Validation\njwt_auth.py + decode_token"]
        MFA["MFA / TOTP\noptional policy"]
    end

    subgraph Authorization["Authorization and Tenant Isolation"]
        direction TB
        TENANT["TenantMiddleware\nX-Tenant-ID + TenantService"]
        ROUTE["Route Guards\nrole-based checks"]
        RBAC["Frontend RBAC\nuseRBAC.ts"]
        ROLES["Roles\nadmin / devops_engineer / developer / viewer"]
    end

    subgraph SecretMgmt["Secrets and Credential Security"]
        direction TB
        SECRETS["AWS Secrets Manager\nGitHub OAuth tokens"]
        SSM["SSM Parameter Store\nruntime env secrets"]
        CREDS["Credential Manager\nFernet encryption at rest"]
        STS["STS AssumeRole\ntemporary tenant credentials"]
        IAM["IAM Roles\nleast privilege (execution + task)"]
    end

    subgraph DataSecurity["Data and Storage Security"]
        direction LR
        FS["Firestore\ntenant-scoped access"]
        S3[("S3\nSSE-S3 AES256")]
        RDS[("RDS\nEncrypted at Rest")]
        ECR[("ECR\nScan on Push + AES256")]
    end

    subgraph Audit["Audit and Monitoring"]
        direction TB
        SEC_AUDIT["security_audit_logger.py\nsecurity_audit_log"]
        SEC_LOG["security_logger.py\nstructured redacted events"]
        APP_LOG["logging_service.py\nAWS call logs sanitized"]
        CW["CloudWatch\nlogs, alarms, deployment traces"]
    end

    subgraph TenantAWS["Tenant AWS Boundary"]
        direction LR
        ECS["ECS Fargate Tasks"]
        LMB["Lambda Functions"]
        API["API Gateway"]
    end

    U1 -->|"WSS / HTTPS"| CF
    U2 --> CF
    U3 --> CF
    U4 --> CF
    CF --> ALB --> AUTH
    AUTH --> FB --> JWT
    JWT --> MFA --> TENANT

    TENANT --> ROUTE
    RBAC --> ROUTE
    ROLES --> RBAC
    ROUTE --> FS

    TENANT --> STS --> IAM
    IAM --> ECS & LMB & API

    ROUTE --> SECRETS
    ROUTE --> SSM
    STS --> CREDS

    ECS --> S3 & RDS
    ECS --> ECR

    AUTH --> SEC_LOG
    ROUTE --> SEC_AUDIT
    STS --> APP_LOG
    ECS --> CW
    LMB --> CW
    API --> CW

    TLS -.-> CF
    TLS -.-> ALB

    style U1 fill:#e3f2fd,stroke:#1565c0
    style U2 fill:#e3f2fd,stroke:#1565c0
    style U3 fill:#e3f2fd,stroke:#1565c0
    style U4 fill:#e3f2fd,stroke:#1565c0

    style CF fill:#e8f5e9,stroke:#2e7d32
    style ALB fill:#e8f5e9,stroke:#2e7d32
    style TLS fill:#e8f5e9,stroke:#2e7d32

    style AUTH fill:#fff3e0,stroke:#ef6c00
    style FB fill:#fff3e0,stroke:#ef6c00
    style JWT fill:#fff3e0,stroke:#ef6c00
    style MFA fill:#fff3e0,stroke:#ef6c00

    style TENANT fill:#e1f5fe,stroke:#0277bd
    style ROUTE fill:#e1f5fe,stroke:#0277bd
    style RBAC fill:#e1f5fe,stroke:#0277bd
    style ROLES fill:#e1f5fe,stroke:#0277bd

    style SECRETS fill:#f3e5f5,stroke:#6a1b9a
    style SSM fill:#f3e5f5,stroke:#6a1b9a
    style CREDS fill:#f3e5f5,stroke:#6a1b9a
    style STS fill:#f3e5f5,stroke:#6a1b9a
    style IAM fill:#f3e5f5,stroke:#6a1b9a

    style FS fill:#e0f2f1,stroke:#00695c
    style S3 fill:#e0f2f1,stroke:#00695c
    style RDS fill:#e0f2f1,stroke:#00695c
    style ECR fill:#e0f2f1,stroke:#00695c

    style SEC_AUDIT fill:#fce4ec,stroke:#c2185b
    style SEC_LOG fill:#fce4ec,stroke:#c2185b
    style APP_LOG fill:#fce4ec,stroke:#c2185b
    style CW fill:#fce4ec,stroke:#c2185b

    style ECS fill:#fff9c4,stroke:#f57f17
    style LMB fill:#fff9c4,stroke:#f57f17
    style API fill:#fff9c4,stroke:#f57f17

    style Actors fill:#bbdefb,stroke:#1565c0,stroke-width:2px
    style EdgeSecurity fill:#c8e6c9,stroke:#2e7d32,stroke-width:2px
    style Authentication fill:#fff8e1,stroke:#ff6f00,stroke-width:2px
    style Authorization fill:#e1f5fe,stroke:#0277bd,stroke-width:2px
    style SecretMgmt fill:#f3e5f5,stroke:#6a1b9a,stroke-width:2px
    style DataSecurity fill:#e0f2f1,stroke:#00695c,stroke-width:2px
    style Audit fill:#fce4ec,stroke:#c2185b,stroke-width:2px
    style TenantAWS fill:#fff9c4,stroke:#f57f17,stroke-width:2px
```
