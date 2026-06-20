```mermaid
classDiagram
    direction LR

    class OrchestrationEngine {
        +executeDeployment()
        +rollback()
        +handleUserApproval()
        -buildGraph()
        -runAgentNodes()
        -runRollbackNode()
    }

    class AgentPipeline {
        +DeploymentPlannerAgent
        +SecurityAgent
        +CostOptimizerAgent
        +InfrastructureAgent
        +BuildAgent
        +MonitoringAgent
        +createPlan()
        +validate()
        +estimateCosts()
        +provision()
        +buildAndDeploy()
        +configure()
    }

    class DeploymentSpecification {
        +intent
        +resources
        +securityConfig
        +monitoringConfig
        +estimatedCost
    }

    class Intent {
        +AppType
        +appType
        +targetServices
        +configuration
        +isAmbiguous
    }

    class GraphState {
        +deploymentSpec
        +deploymentPlan
        +securityValidation
        +costEstimate
        +provisionedResources
        +currentStep
        +progress
    }

    class FirestoreDocumentModel {
        <<abstract>>
        +toFirestore()
    }

    class FirestoreModels {
        <<other Firestore documents>>
        +Tenant
        +User
        +ChatSession
        +ChatMessage
        +GitHubIntegration
        +Subscription
        +SubscriptionTier
        +MetricsCostSummary
    }

    class DeploymentRecord {
        +id
        +tenantId
        +userId
        +appId
        +envId
        +planId
        +status
        +progress
    }

    class SupportServices {
        +RollbackService
        +NotificationService
        +CostThresholdService
        +SecurityAuditLogger
        +CloudWatchAlarmHandler
        +rollback()
        +notify()
        +checkThreshold()
        +logSecurityDecision()
        +createAlarm()
    }

    class IntentParser {
        +serialize()
        +deserialize()
    }

    class FeatureFlags {
        +enableRedis
        +enableCelery
        +enableMultiTenancy
        +enableStsAssumeRole
        +enableEnhancedMonitoring
    }

    OrchestrationEngine *-- AgentPipeline
    OrchestrationEngine *-- SupportServices
    OrchestrationEngine o-- GraphState
    OrchestrationEngine ..> DeploymentSpecification

    DeploymentSpecification *-- Intent
    GraphState o-- DeploymentSpecification
    DeploymentRecord *-- DeploymentSpecification

    AgentPipeline ..> SupportServices
    AgentPipeline ..> DeploymentSpecification
    IntentParser ..> DeploymentSpecification
    FeatureFlags ..> OrchestrationEngine

    FirestoreDocumentModel <|-- FirestoreModels
    FirestoreDocumentModel <|-- DeploymentRecord
    FirestoreModels o-- DeploymentRecord
```
