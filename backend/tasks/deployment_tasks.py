"""Celery tasks for background deployment jobs."""

from __future__ import annotations

import asyncio

from celery_app import celery_app
from services.deployment_job_service import (
    run_deployment_pipeline_job,
    run_env_vars_full_redeploy_job,
    run_env_vars_rebuild_job,
    run_env_vars_redeploy_job,
    run_fullstack_deployment_job,
)


@celery_app.task(name="tasks.run_deployment_pipeline")
def run_deployment_pipeline_task(**kwargs):
    """Execute the deployment pipeline in a Celery worker."""
    return asyncio.run(run_deployment_pipeline_job(**kwargs))


@celery_app.task(name="tasks.run_fullstack_deployment")
def run_fullstack_deployment_task(**kwargs):
    """Execute the full-stack deployment pipeline in a Celery worker."""
    return asyncio.run(run_fullstack_deployment_job(**kwargs))


@celery_app.task(name="tasks.run_env_vars_redeploy")
def run_env_vars_redeploy_task(**kwargs):
    """Execute an environment-variable redeploy in a Celery worker."""
    return asyncio.run(run_env_vars_redeploy_job(**kwargs))


@celery_app.task(name="tasks.run_env_vars_full_redeploy")
def run_env_vars_full_redeploy_task(**kwargs):
    """Execute a full-pipeline env-var redeploy (rebuild) in a Celery worker.

    Used when build-time-inlined env vars changed AND the per-type
    fast path is not applicable (cache miss, new commit, unsupported
    deployment type). The full deployment pipeline runs.
    """
    return asyncio.run(run_env_vars_full_redeploy_job(**kwargs))


@celery_app.task(name="tasks.run_env_vars_rebuild")
def run_env_vars_rebuild_task(**kwargs):
    """Execute the per-type fast env-var rebuild in a Celery worker.

    Used when build-time-inlined env vars changed. Reuses the cached
    Dockerfile (no AI call) and re-runs only the build + deploy step
    for the given deployment type (ECS, container Lambda, zip Lambda,
    EC2, static site). Same URL preserved, no dead resources.

    Raises `_RebuildFallbackRequired` if the fast path can't proceed
    — the job catches this and re-dispatches to the full-pipeline task.
    """
    return asyncio.run(run_env_vars_rebuild_job(**kwargs))
