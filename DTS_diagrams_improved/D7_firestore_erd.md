```mermaid
erDiagram
    TENANTS {
        string tenant_id PK
        string primary_user_id FK
        string subscription_tier_id FK
        string name
        string aws_account_id
        string aws_role_arn
        string status
        datetime created_at
        datetime updated_at
    }

    USERS {
        string user_id PK
        string tenant_id FK
        string email UK
        string username
        string full_name
        string role
        string status
        string auth_provider
        boolean mfa_enabled
        string mfa_secret
        string backup_codes
        int total_deployments
        float total_cost_spent
        float current_month_cost_spent
        float monthly_budget_limit
        float budget_alert_threshold
        datetime budget_reset_date
        datetime created_at
        datetime last_login_at
    }

    SUBSCRIPTION_TIERS {
        string tier_id PK
        string name UK
        float price_monthly
        int max_ecs_instances
        int max_deployments_monthly
        int max_storage_gb
        int max_bandwidth_gb
        boolean can_connect_aws
        boolean priority_support
        boolean advanced_monitoring
    }

    SUBSCRIPTIONS {
        string subscription_id PK
        string tenant_id FK
        string tier_id FK
        string tier_name
        string status
        boolean cancel_at_period_end
        string external_customer_id
        string external_subscription_id
        datetime started_at
        datetime current_period_start
        datetime current_period_end
        datetime created_at
        datetime updated_at
    }

    APPLICATIONS {
        string app_id PK
        string tenant_id FK
        string github_integration_id FK
        string created_by FK
        string name
        string description
        string app_type
        string repository_url
        string repository_branch
        datetime created_at
        datetime updated_at
    }

    ENVIRONMENTS {
        string env_id PK
        string tenant_id FK
        string app_id FK
        string name
        string aws_region
        object configuration
        datetime created_at
        datetime updated_at
    }

    DEPLOYMENT_PLANS {
        string plan_id PK
        string tenant_id FK
        string app_id FK
        string env_id FK
        string created_by FK
        object intent
        object resources
        float estimated_cost
        object security_validation
        object cost_optimization
        datetime created_at
    }

    DEPLOYMENTS {
        string deployment_id PK
        string tenant_id FK
        string user_id FK
        string app_id FK
        string env_id FK
        string plan_id FK
        string rollback_of_deployment_id FK
        object specification
        string status
        int progress
        string current_step
        object provisioned_resources
        object cost_estimate
        string template
        string terraform_state_ref
        string cloudwatch_dashboard_url
        string aws_region
        int infra_version
        datetime created_at
        datetime updated_at
        datetime completed_at
        string error_details
    }

    CHAT_SESSIONS {
        string session_id PK
        string tenant_id FK
        string user_id FK
        string app_id FK
        string env_id FK
        string topic
        string status
        datetime created_at
        datetime last_message_at
    }

    CHAT_MESSAGES {
        string message_id PK
        string session_id FK
        string tenant_id FK
        string sender_id FK
        string sender_type
        string role
        string content
        object metadata
        datetime created_at
    }

    GITHUB_INTEGRATIONS {
        string integration_id PK
        string tenant_id FK
        string user_id FK
        string installation_id
        string token_ref
        datetime connected_at
        datetime last_used_at
    }

    METRICS {
        string summary_id PK
        string tenant_id FK
        string app_id FK
        string env_id FK
        datetime period_start
        datetime period_end
        float cpu_avg
        float memory_avg
        int requests
        float error_rate
        float cost_usd
    }

    TENANTS ||--o{ USERS : has
    USERS ||--o| TENANTS : primary

    SUBSCRIPTION_TIERS ||--o{ TENANTS : tier
    TENANTS ||--o| SUBSCRIPTIONS : has
    SUBSCRIPTION_TIERS ||--o{ SUBSCRIPTIONS : has

    TENANTS ||--o{ APPLICATIONS : has
    USERS ||--o{ APPLICATIONS : creates
    GITHUB_INTEGRATIONS ||--o{ APPLICATIONS : links

    APPLICATIONS ||--o{ ENVIRONMENTS : has
    TENANTS ||--o{ ENVIRONMENTS : has

    TENANTS ||--o{ DEPLOYMENT_PLANS : has
    APPLICATIONS ||--o{ DEPLOYMENT_PLANS : plans
    ENVIRONMENTS ||--o{ DEPLOYMENT_PLANS : targets
    USERS ||--o{ DEPLOYMENT_PLANS : creates

    TENANTS ||--o{ DEPLOYMENTS : has
    USERS ||--o{ DEPLOYMENTS : triggers
    APPLICATIONS ||--o{ DEPLOYMENTS : has
    ENVIRONMENTS ||--o{ DEPLOYMENTS : has
    DEPLOYMENT_PLANS ||--o{ DEPLOYMENTS : runs
    DEPLOYMENTS ||--o{ DEPLOYMENTS : rollsback

    TENANTS ||--o{ CHAT_SESSIONS : has
    USERS ||--o{ CHAT_SESSIONS : starts
    APPLICATIONS ||--o{ CHAT_SESSIONS : has
    ENVIRONMENTS ||--o{ CHAT_SESSIONS : has
    CHAT_SESSIONS ||--o{ CHAT_MESSAGES : contains
    TENANTS ||--o{ CHAT_MESSAGES : has
    USERS ||--o{ CHAT_MESSAGES : sends

    TENANTS ||--o{ GITHUB_INTEGRATIONS : has
    USERS ||--o{ GITHUB_INTEGRATIONS : connects

    TENANTS ||--o{ METRICS : has
    APPLICATIONS ||--o{ METRICS : has
    ENVIRONMENTS ||--o{ METRICS : has
```
