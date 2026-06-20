"""Celery task package."""

from tasks.deployment_tasks import (
    run_deployment_pipeline_task,
    run_env_vars_full_redeploy_task,
    run_env_vars_rebuild_task,
    run_env_vars_redeploy_task,
    run_fullstack_deployment_task,
)
from tasks.admin_tasks import (  # noqa: F401 — register with Celery
    scan_tenant_resources_task,
    scan_all_tenants_task,
    cleanup_tenant_resources_task,
    cleanup_tenant_ecs_resources_task,
    suspend_tenant_task,
    activate_tenant_task,
)
from tasks.billing_tasks import (  # noqa: F401 — register with Celery
    sync_monthly_costs_task,
)
from tasks.deletion_tasks import (  # noqa: F401 — register with Celery
    delete_application_task,
    delete_cloudfront_task,
)

__all__ = [
    "run_deployment_pipeline_task",
    "run_env_vars_full_redeploy_task",
    "run_env_vars_rebuild_task",
    "run_env_vars_redeploy_task",
    "run_fullstack_deployment_task",
    "scan_tenant_resources_task",
    "scan_all_tenants_task",
    "cleanup_tenant_resources_task",
    "cleanup_tenant_ecs_resources_task",
    "suspend_tenant_task",
    "activate_tenant_task",
    "sync_monthly_costs_task",
    "delete_application_task",
    "delete_cloudfront_task",
]
