```mermaid
---
config:
  layout: elk
---
flowchart LR
    classDef start fill:#C8E6C9,stroke:#388E3C,stroke-width:3px,color:#000
    classDef node fill:#E3F2FD,stroke:#1976D2,stroke-width:2px,color:#000
    classDef gate fill:#FFF3E0,stroke:#EF6C00,stroke-width:2px,color:#000
    classDef endok fill:#C8E6C9,stroke:#2E7D32,stroke-width:3px,color:#000
    classDef endbad fill:#FFCDD2,stroke:#C62828,stroke-width:2px,color:#000
    classDef rollback fill:#FFEBEE,stroke:#C62828,stroke-width:2px,color:#000

    START([Start]):::start --> P["Planner Node<br/>DeploymentPlannerAgent<br/>resource_order, dependencies"]:::node
    P --> S["Security Node<br/>SecurityAgent.validate()<br/>violations list"]:::node
    S --> CO["Cost Optimizer Node<br/>CostOptimizerAgent<br/>monthly cost breakdown"]:::node
    CO --> AG{"Approval Gate<br/>Cost vs Threshold"}:::gate

    AG -->|Approved| I["Infrastructure Node<br/>InfrastructureAgent<br/>Boto3 -> Tenant AWS"]:::node
    AG -->|Rejected| ER([End: Rejected]):::endbad

    I --> IG{"Infra<br/>Success?"}:::gate
    IG -->|Yes| B["Build Node<br/>BuildAgent<br/>Docker -> ECR -> ECS/Lambda"]:::node
    IG -->|No| RB["Rollback Node<br/>_delete_aws_resource()<br/>Reverse cleanup"]:::rollback

    B --> BG{"Build<br/>Success?"}:::gate
    BG -->|Yes| M["Monitoring Node<br/>MonitoringAgent<br/>CloudWatch alarms + dashboards"]:::node
    BG -->|No| RB

    M --> ES([End: Completed]):::endok
    RB --> EF([End: Rolled Back]):::endbad

    style START fill:#C8E6C9,stroke:#388E3C
    style P fill:#E3F2FD,stroke:#1976D2
    style S fill:#E3F2FD,stroke:#1976D2
    style CO fill:#E3F2FD,stroke:#1976D2
    style AG fill:#FFF3E0,stroke:#EF6C00
    style I fill:#E3F2FD,stroke:#1976D2
    style IG fill:#FFF3E0,stroke:#EF6C00
    style B fill:#E3F2FD,stroke:#1976D2
    style BG fill:#FFF3E0,stroke:#EF6C00
    style M fill:#E3F2FD,stroke:#1976D2
    style RB fill:#FFEBEE,stroke:#C62828
    style ER fill:#FFCDD2,stroke:#C62828
    style EF fill:#FFCDD2,stroke:#C62828
    style ES fill:#C8E6C9,stroke:#2E7D32
```
