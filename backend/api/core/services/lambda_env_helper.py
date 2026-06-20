"""
Helper functions for injecting environment variables into Lambda deployments
"""

from typing import Dict, List, Optional, Callable, Awaitable
from core.services.secrets_manager_service import SecretsManagerService
from core.database.firebase import initialize_store
import boto3


async def _zip_lambda_source(
    *,
    app_id: str,
    last_deployment: dict,
    app_data: dict,
    status_callback: Optional[Callable[[str, str, str], Awaitable[None]]] = None,
) -> bytes:
    """
    Re-clone the source repo at the last deployment's commit SHA and
    package it as a zip suitable for `lambda.update_function_code(ZipFile=...)`.

    Falls back to raising if the repo can't be cloned.

    The caller (RedeployService._rebuild_for_lambda) is responsible for
    calling this ONLY for zip-based Lambda functions (PackageType=Zip).
    Container-based Lambdas use the Docker path instead.
    """
    import io
    import os
    import shutil
    import tempfile
    import zipfile
    from agents.build_agent import BuildAgent

    commit_sha = (
        last_deployment.get("commit_sha")
        or last_deployment.get("config", {}).get("commit_sha")
        or ""
    )
    if not commit_sha:
        raise ValueError(
            "Cannot re-zip Lambda source: no commit_sha on the last deployment"
        )

    builder = BuildAgent()
    if status_callback:
        await status_callback(
            "redeploy_service", "rebuilding_env",
            f"Re-cloning source at commit {commit_sha[:7]} for Lambda zip...",
        )
    temp_dir = await builder._clone_repository(
        app_id=app_id,
        code_analysis={},
        status_callback=status_callback,
        session=None,
    )
    try:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for root, _dirs, files in os.walk(temp_dir):
                for name in files:
                    full = os.path.join(root, name)
                    rel = os.path.relpath(full, temp_dir)
                    # Skip common heavy / useless paths to keep the
                    # zip small and avoid bundling build artifacts.
                    if rel.startswith((
                        ".git/", "node_modules/", ".next/", "dist/",
                        "__pycache__/", "venv/", ".venv/",
                    )):
                        continue
                    zf.write(full, arcname=rel.replace(os.sep, "/"))
        return buf.getvalue()
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


async def get_lambda_environment_variables(
    app_id: str,
    user_id: str,
    session: boto3.Session = None
) -> Dict[str, str]:
    """
    Fetch and combine environment variables for Lambda deployment.
    
    Args:
        app_id: Application ID
        user_id: User ID
        session: AWS session for Secrets Manager access
    
    Returns:
        Dictionary of environment variables (secrets and non-secrets combined)
    """
    db = initialize_store()
    app_doc = db.collection("applications").document(app_id).get()
    app_data = app_doc.to_dict() if app_doc.exists else {}
    
    env_vars = {}
    
    # Add non-secret env vars from Firestore
    for var in app_data.get("environment_variables", []):
        env_vars[var['key']] = var['value']
    
    # Add secrets from AWS Secrets Manager
    if app_data.get("has_secrets") and app_data.get("secrets_arn"):
        try:
            secrets_service = SecretsManagerService(session=session)
            secrets_dict = await secrets_service.retrieve_app_secrets(app_id, user_id)
            env_vars.update(secrets_dict)
        except Exception as e:
            print(f"Warning: Could not fetch secrets from Secrets Manager: {str(e)}")
    
    return env_vars


# Example usage in Lambda deployment:
"""
from core.services.lambda_env_helper import get_lambda_environment_variables

# In your Lambda deployment function:
env_vars = await get_lambda_environment_variables(app_id, user_id, user_session)

# Pass to Lambda configuration:
lambda_config = LambdaFunctionConfig(
    function_name=f"opsynth-{app_id}",
    runtime="python3.11",
    handler="index.handler",
    code_content=code_bytes,
    role_arn=role_arn,
    environment_variables=env_vars,  # <-- Environment variables injected here
    timeout=30,
    memory_size=512
)

# Deploy Lambda
result = await lambda_module.provision_lambda(lambda_config, tags)
"""
