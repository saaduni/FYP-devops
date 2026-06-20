"""
Environment Variables Management for Applications
"""

import asyncio
import hashlib
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from core.database.firebase import initialize_store
from fastapi import APIRouter, HTTPException, Request, status
from firebase_admin import firestore
from pydantic import BaseModel

env_vars_router = APIRouter()


class EnvironmentVariable(BaseModel):
    key: str
    value: str
    is_secret: bool = False
    preserve_existing: bool = False


class UpdateEnvVarsRequest(BaseModel):
    variables: List[EnvironmentVariable]


# Validation functions
def validate_env_var_key(key: str) -> bool:
    """
    Validate environment variable key
    - Must start with letter or underscore
    - Can contain letters, numbers, underscores
    - Cannot be empty
    - Max 255 characters
    """
    if not key or len(key) > 255:
        return False

    # Must match pattern: [A-Za-z_][A-Za-z0-9_]*
    pattern = r"^[A-Za-z_][A-Za-z0-9_]*$"
    return bool(re.match(pattern, key))


def validate_env_var_value(value: str) -> bool:
    """
    Validate environment variable value
    - Max 32KB (AWS Secrets Manager limit)
    - No null bytes
    """
    if len(value) > 32768:  # 32KB
        return False

    if "\x00" in value:  # Null byte
        return False

    return True


def check_reserved_keys(key: str) -> bool:
    """
    Check if key is reserved by AWS or system
    """
    reserved = [
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "AWS_SESSION_TOKEN",
        "AWS_REGION",
        "AWS_DEFAULT_REGION",
        "PATH",
        "HOME",
        "USER",
        "SHELL",
    ]
    return key.upper() in reserved


def _env_value_hash(value: Any) -> str:
    return hashlib.sha256(str(value or "").encode("utf-8")).hexdigest()


def _env_state_snapshot(variables: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Safe env snapshot for diffing; stores hashes, never raw secrets."""
    snapshot = []
    for var in variables or []:
        key = var.get("key")
        if not key:
            continue
        snapshot.append(
            {
                "key": key,
                "value_hash": _env_value_hash(var.get("value", "")),
                "is_secret": bool(var.get("is_secret", False)),
            }
        )
    return snapshot


def _safe_env_snapshot_diff(
    before: List[Dict[str, Any]], after: List[Dict[str, Any]]
) -> Dict[str, List[str]]:
    def _map(items):
        mapped = {}
        for item in items or []:
            key = item.get("key")
            if not key:
                continue
            comparable = item.get("value_hash")
            if comparable is None:
                comparable = _env_value_hash(item.get("value", ""))
            mapped[key] = comparable
        return mapped

    before_map = _map(before)
    after_map = _map(after)
    return {
        "added": sorted(set(after_map) - set(before_map)),
        "removed": sorted(set(before_map) - set(after_map)),
        "changed": sorted(
            key
            for key in (set(before_map) & set(after_map))
            if before_map.get(key) != after_map.get(key)
        ),
    }


def mask_secret_value(value: str) -> str:
    if len(value) > 4:
        return value[:2] + "*" * (len(value) - 4) + value[-2:]
    return "*" * len(value)


@env_vars_router.get("/applications/{app_id}/env-vars")
async def get_env_vars(app_id: str, request: Request):
    """
    Get environment variables for an application.
    Secrets are masked in the response.
    """
    # Get token from cookie or Authorization header
    token = request.cookies.get("auth_token") or request.cookies.get("token")

    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.replace("Bearer ", "")

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated"
        )

    from utils.jwt.index import decode_token

    payload = decode_token(token)  # Let HTTPException bubble up
    user_id = payload.get("sub")

    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token - missing user ID",
        )

    db = initialize_store()

    # Get application
    app_doc = db.collection("applications").document(app_id).get()
    if not app_doc.exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
        )

    app_data = app_doc.to_dict()

    # Verify ownership - check both user_id and createdByUserId
    if (
        app_data.get("user_id") != user_id
        and app_data.get("createdByUserId") != user_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized"
        )

    # Get non-secret environment variables from Firestore
    env_vars = app_data.get("environment_variables", [])

    # Mask secrets in non-secret vars (shouldn't have any, but just in case)
    masked_vars = []
    for var in env_vars:
        masked_var = var.copy()
        if var.get("is_secret"):
            masked_var["value"] = mask_secret_value(var.get("value", ""))
            masked_var["value_is_masked"] = True
        else:
            masked_var["value_is_masked"] = False
        masked_vars.append(masked_var)

    # Get secrets from AWS Secrets Manager (masked)
    secrets_error = None
    if app_data.get("has_secrets") and app_data.get("secrets_arn"):
        try:
            from core.services.aws_account_service import AWSAccountService
            from core.services.secrets_manager_service import SecretsManagerService

            user_doc = db.collection("users").document(user_id).get()
            if not user_doc.exists:
                secrets_error = "User document not found"
                print(f"⚠ Warning: User document not found for user_id: {user_id}")
            else:
                aws_account_id = user_doc.to_dict().get("aws_account_id")

                if not aws_account_id:
                    secrets_error = "AWS account not configured"
                    print(f"⚠ Warning: No AWS account ID for user {user_id}")
                else:
                    try:
                        account_service = AWSAccountService()
                        user_session = account_service.assume_user_account_role(
                            aws_account_id
                        )

                        secrets_service = SecretsManagerService(session=user_session)
                        secrets_dict = await secrets_service.retrieve_app_secrets(
                            app_id, user_id
                        )

                        print(
                            f"✓ Retrieved {len(secrets_dict)} secrets from Secrets Manager"
                        )

                        # Add masked secrets to response
                        for key, value in secrets_dict.items():
                            masked_vars.append(
                                {
                                    "key": key,
                                    "value": mask_secret_value(value),
                                    "is_secret": True,
                                    "value_is_masked": True,
                                }
                            )
                    except Exception as session_err:
                        secrets_error = f"Failed to assume AWS role: {str(session_err)}"
                        print(
                            f"⚠ Warning: Could not assume AWS role: {str(session_err)}"
                        )
        except Exception as e:
            secrets_error = f"Secrets fetch error: {str(e)}"
            print(f"⚠ Warning: Could not fetch secrets from Secrets Manager: {str(e)}")
            # Continue without secrets - don't fail the entire request

    return {
        "app_id": app_id,
        "variables": masked_vars,
        "has_secrets": app_data.get("has_secrets", False),
        "secrets_error": secrets_error,  # Include error info if secrets failed to load
    }


@env_vars_router.put("/applications/{app_id}/env-vars")
async def update_env_vars(
    app_id: str,
    request: Request,
    env_request: UpdateEnvVarsRequest,
):
    """
    Update environment variables for an application.
    This does NOT trigger a redeployment.
    """
    # Get token from cookie or Authorization header
    token = request.cookies.get("auth_token") or request.cookies.get("token")

    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.replace("Bearer ", "")

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated"
        )

    from utils.jwt.index import decode_token

    try:
        payload = decode_token(token)
    except HTTPException:
        raise  # Re-raise HTTPException as-is
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Token decode failed: {str(e)}",
        )

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token - missing user ID",
        )

    # Rate limiting: 10 updates per minute per user
    from core.middleware.rate_limiter import rate_limiter

    await rate_limiter.check_rate_limit(
        key=f"env_vars_update:{user_id}", max_requests=10, window_seconds=60
    )

    db = initialize_store()

    # Get application
    app_doc = db.collection("applications").document(app_id).get()
    if not app_doc.exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
        )

    app_data = app_doc.to_dict()

    # Verify ownership - check both user_id and createdByUserId
    if (
        app_data.get("user_id") != user_id
        and app_data.get("createdByUserId") != user_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized"
        )

    user_doc = db.collection("users").document(user_id).get()
    user_data = user_doc.to_dict() if user_doc.exists else {}
    aws_account_id = user_data.get("aws_account_id")
    tenant_id = user_data.get("tenant_id") or user_id

    # Validate all variables
    errors = []
    seen_keys = set()
    for var in env_request.variables:
        normalized_key = var.key.strip()
        if normalized_key in seen_keys:
            errors.append(
                f"Duplicate key: {normalized_key}. Environment variable keys must be unique."
            )
        seen_keys.add(normalized_key)

        if not validate_env_var_key(var.key):
            errors.append(
                f"Invalid key: {var.key}. Must start with letter/underscore and contain only alphanumeric characters."
            )

        if check_reserved_keys(var.key):
            errors.append(
                f"Reserved key: {var.key}. Cannot use AWS or system reserved keys."
            )

        if not validate_env_var_value(var.value):
            errors.append(f"Invalid value for {var.key}. Max 32KB, no null bytes.")

    if errors:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail={"errors": errors}
        )

    existing_secrets = {}
    preserve_keys = {
        var.key
        for var in env_request.variables
        if var.is_secret and var.preserve_existing
    }
    if preserve_keys:
        try:
            from core.services.aws_account_service import AWSAccountService
            from core.services.secrets_manager_service import SecretsManagerService

            if not aws_account_id:
                raise ValueError("AWS account not configured")

            account_service = AWSAccountService()
            user_session = account_service.assume_user_account_role(aws_account_id)
            secrets_service = SecretsManagerService(session=user_session)
            existing_secrets = await secrets_service.retrieve_app_secrets(
                app_id, user_id
            )
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Could not preserve existing secret values. "
                    f"Please re-enter these secrets: {', '.join(sorted(preserve_keys))}. "
                    f"Reason: {str(e)}"
                ),
            )

    resolved_variables: List[EnvironmentVariable] = []
    for var in env_request.variables:
        value = var.value
        if var.is_secret and var.preserve_existing:
            if var.key not in existing_secrets:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Could not preserve secret {var.key}. "
                        "Please re-enter the value before saving."
                    ),
                )
            value = existing_secrets[var.key]

        resolved_variables.append(
            EnvironmentVariable(
                key=var.key.strip(),
                value=value,
                is_secret=var.is_secret,
            )
        )

    def serialize_env_var(var: EnvironmentVariable) -> dict:
        return {
            "key": var.key,
            "value": var.value,
            "is_secret": var.is_secret,
        }

    # Separate secrets from non-secrets
    # Filter out vars with empty values — they serve no purpose and
    # SSM Parameter Store rejects them (ValidationException: length >= 1)
    valid_vars = [var for var in resolved_variables if var.value and var.value.strip()]
    secrets = [var for var in valid_vars if var.is_secret]
    non_secrets = [var for var in valid_vars if not var.is_secret]
    secrets_warning: Optional[str] = None

    env_state = _env_state_snapshot([serialize_env_var(var) for var in valid_vars])

    # Store non-secrets in Firestore (for UI display) and a hash-only
    # complete state (including secrets) for safe redeploy diffing.
    db.collection("applications").document(app_id).update(
        {
            "environment_variables": [serialize_env_var(var) for var in non_secrets],
            "env_vars_state": env_state,
            "has_secrets": len(secrets) > 0,
            "updated_at": firestore.SERVER_TIMESTAMP,
        }
    )

    # Sync ALL env vars to SSM Parameter Store (source of truth for ECS)
    ssm_arns = {}
    try:
        from core.services.aws_account_service import AWSAccountService

        if aws_account_id:
            account_service = AWSAccountService()
            user_session = account_service.assume_user_account_role(aws_account_id)

            from core.services.ssm_service import SSMService

            ssm_service = SSMService(session=user_session)

            all_vars = [serialize_env_var(var) for var in valid_vars]
            ssm_arns = await ssm_service.sync_env_vars(
                app_id=app_id, variables=all_vars
            )

            print(f"✓ Synced {len(ssm_arns)} env vars to SSM Parameter Store")

            # Store SSM ARN mapping in Firestore for task definitions
            db.collection("applications").document(app_id).update(
                {
                    "ssm_env_arns": ssm_arns,
                }
            )
    except Exception as e:
        print(f"⚠ SSM sync failed (env vars stored in Firestore only): {e}")

    # Store secrets in AWS Secrets Manager (for dedicated secret management)
    secret_arn = None
    if secrets:
        try:
            from core.services.aws_account_service import AWSAccountService
            from core.services.secrets_manager_service import SecretsManagerService

            if aws_account_id:
                account_service = AWSAccountService()
                user_session = account_service.assume_user_account_role(aws_account_id)

                secrets_service = SecretsManagerService(session=user_session)
                secret_arn = await secrets_service.store_app_secrets(
                    app_id=app_id,
                    user_id=user_id,
                    secrets=[{"key": s.key, "value": s.value} for s in secrets],
                )

                # Store ARN reference in Firestore
                db.collection("applications").document(app_id).update(
                    {"secrets_arn": secret_arn}
                )
        except Exception as e:
            # Don't fail the whole request — Firestore + SSM sync already
            # succeeded above. Surfacing a 500 here makes the UI show
            # "Failed to save" even though every var is persisted and ECS
            # will pick them up on next deploy. Log and continue; the
            # response payload reports the secrets-storage status.
            print(
                f"⚠ Secrets Manager storage failed (env vars still saved to SSM/Firestore): {str(e)}"
            )
            secret_arn = None
            secrets_warning = f"Secrets Manager storage failed: {str(e)}"

    # Audit logging
    try:
        from core.services.audit_logger import AuditLogger
        from core.services.aws_account_service import AWSAccountService

        if aws_account_id:
            account_service = AWSAccountService()
            user_session = account_service.assume_user_account_role(aws_account_id)
            audit_logger = AuditLogger(session=user_session)
        else:
            audit_logger = AuditLogger()

        await audit_logger.log_env_var_change(
            app_id=app_id,
            user_id=user_id,
            action="update",
            changes={
                "variables_count": len(non_secrets),
                "secrets_count": len(secrets),
                "ip_address": request.client.host if request.client else "unknown",
            },
        )
    except Exception as e:
        print(f"Warning: Audit logging failed: {str(e)}")
        # Don't fail the request if audit logging fails

    try:
        from core.websocket_manager import websocket_manager

        await websocket_manager.emit_app_message(
            tenant_id=tenant_id,
            app_id=app_id,
            message={
                "type": "app_env_vars_updated",
                "app_id": app_id,
                "variables_count": len(non_secrets),
                "secrets_count": len(secrets),
                "has_secrets": len(secrets) > 0,
                "timestamp": datetime.utcnow().isoformat(),
            },
        )
    except Exception as exc:
        print(f"⚠ Could not broadcast env var update: {exc}")

    return {
        "success": True,
        "message": "Environment variables updated",
        "variables_count": len(non_secrets),
        "secrets_count": len(secrets),
        "secrets_warning": secrets_warning,
    }


@env_vars_router.post("/applications/{app_id}/redeploy-with-env")
async def redeploy_with_env_vars(app_id: str, request: Request):
    """
    Redeploy the application with updated environment variables.

    Uses the same version/commit as the last deployment.

    Smart-hybrid path (language-agnostic):
      1. Compare current env vars against the last deployment's snapshot
         to compute the diff.
      2. Classify each changed var as build-time-inlined or runtime-only
         using the env-var classifier (no language-specific parsing).
      3. If no build-time-inlined vars changed AND the deployment type
         supports in-place updates (ECS / Lambda / EC2 / S3+CloudFront),
         take the in-place path:
           - ECS:        patch task definition, force new deployment
                         (same URL, no dead resources)
           - Lambda:     update $LATEST, publish new version, repoint alias
                         (same alias URL, old version kept on "previous")
           - EC2:        write SSM, restart app process on same instance
                         (same EC2 instance, same URL)
           - S3+CF:      rebuild bundle, sync to S3, invalidate CloudFront
                         (same CloudFront domain, old S3 versions retained)
      4. If any build-time-inlined var changed, run the full pipeline
         (rebuild + deploy) so the new values are baked into the artifact.

    Same URL is preserved in ALL paths. No dead resources. Fast for
    runtime-only changes; slower but correct for build-time changes.
    """
    # Get token from cookie or Authorization header
    token = request.cookies.get("auth_token") or request.cookies.get("token")

    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.replace("Bearer ", "")

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated"
        )

    from utils.jwt.index import decode_token

    try:
        payload = decode_token(token)
    except HTTPException:
        raise  # Re-raise HTTPException as-is
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Token decode failed: {str(e)}",
        )

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token - missing user ID",
        )

    db = initialize_store()

    # Get application
    app_doc = db.collection("applications").document(app_id).get()
    if not app_doc.exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
        )

    app_data = app_doc.to_dict()

    # Verify ownership - check both user_id and createdByUserId
    if (
        app_data.get("user_id") != user_id
        and app_data.get("createdByUserId") != user_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized"
        )

    user_doc = db.collection("users").document(user_id).get()
    user_data = user_doc.to_dict() if user_doc.exists else {}
    aws_account_id = user_data.get("aws_account_id")
    tenant_id = user_data.get("tenant_id") or user_id

    # Get latest successful deployment
    all_deployments = list(
        db.collection("deployments").where("app_id", "==", app_id).stream()
    )
    successful_deployments = [
        d
        for d in all_deployments
        if d.to_dict().get("status") in ["success", "succeeded", "completed"]
    ]
    if not successful_deployments:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No previous successful deployment found. Deploy the application first.",
        )

    def get_created_at(deployment):
        data = deployment.to_dict()
        created_at = data.get("created_at")
        if not created_at:
            return 0.0
        if hasattr(created_at, "timestamp"):
            try:
                return float(created_at.timestamp())
            except Exception:
                return 0.0
        if isinstance(created_at, str):
            try:
                parsed = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=timezone.utc)
                return float(parsed.timestamp())
            except Exception:
                return 0.0
        return 0.0

    successful_deployments.sort(key=get_created_at, reverse=True)
    last_deployment_doc = successful_deployments[0]
    last_deployment = last_deployment_doc.to_dict()
    last_deployment.setdefault("deployment_id", last_deployment_doc.id)

    if not aws_account_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="AWS account not configured. Please connect your AWS account first.",
        )

    # Compute env-var diff without raw values. Prefer hash-only snapshots
    # so secret-only updates and repeated non-secret redeploys are detected
    # correctly without leaking values into deployment records/logs.
    current_vars = app_data.get("environment_variables", []) or []
    current_state = app_data.get("env_vars_state") or _env_state_snapshot(current_vars)
    last_vars = (
        last_deployment.get("env_vars_snapshot")
        or last_deployment.get("config", {}).get("env_vars_snapshot")
        or []
    )
    diff = _safe_env_snapshot_diff(before=last_vars, after=current_state)
    changed_keys = sorted(
        set(diff["added"]) | set(diff["removed"]) | set(diff["changed"])
    )

    # Classify the changed vars (language-agnostic, safe even if empty)
    from core.services.env_var_classifier import (
        classify_changed_vars,
        is_inplace_eligible_deployment_type,
    )

    deployment_type = app_data.get("deployment_type") or last_deployment.get(
        "deployment_type", "ecs_app"
    )
    artifact_contract = (
        last_deployment.get("artifact_contract")
        or app_data.get("latest_artifact_contract")
        or {}
    )
    build_arg_var_names = (
        artifact_contract.get("build_arg_var_names")
        or last_deployment.get("build_arg_var_names")
        or app_data.get("build_arg_var_names")
    )
    code_analysis = app_data.get("codeAnalysis") or {}
    classification = classify_changed_vars(
        changed_var_names=changed_keys,
        deployment_type=deployment_type,
        build_arg_var_names=build_arg_var_names,
        code_analysis=code_analysis,
    )

    if not changed_keys:
        print(f"Env redeploy decision: mode=noop reason=no_env_diff app={app_id}")
        return {
            "success": True,
            "mode": "noop",
            "message": "No environment variable changes detected; redeploy skipped.",
            "deployment_id": last_deployment.get("deployment_id"),
            "classification": {"build_time_changed": [], "runtime_changed": []},
        }

    # Browser-visible ECS/static values are often baked into the image or
    # static bundle. Updating only the ECS task definition can succeed while
    # the deployed website still shows old values. Be conservative for these
    # artifact-based targets: any changed non-secret var (added, modified, or
    # removed) must go through the fast rebuild path. Also recover from an
    # earlier in-place env redeploy: that record may have the current snapshot
    # but did not rebuild the image, so force a rebuild of current non-secret
    # vars instead of reporting "no changes".
    current_state_by_key = {
        item.get("key"): item for item in current_state if item.get("key")
    }
    last_state_by_key = {item.get("key"): item for item in last_vars if item.get("key")}
    artifact_env_types = {
        "ecs_app",
        "ecs_with_db",
        "static_site",
        "s3_static",
        "cloudfront_static",
    }
    dt_lower = (deployment_type or "").lower()
    if dt_lower in artifact_env_types:
        non_secret_artifact_changes = []
        for key in changed_keys:
            state = current_state_by_key.get(key) or last_state_by_key.get(key) or {}
            if not state.get("is_secret", False):
                non_secret_artifact_changes.append(key)

        if (
            not non_secret_artifact_changes
            and dt_lower in {"ecs_app", "ecs_with_db"}
            and last_deployment.get("trigger") == "env_vars_update_inplace"
        ):
            non_secret_artifact_changes = [
                key
                for key, state in current_state_by_key.items()
                if not state.get("is_secret", False)
            ]
            if non_secret_artifact_changes:
                changed_keys = sorted(
                    set(changed_keys) | set(non_secret_artifact_changes)
                )
                diff.setdefault("changed", [])
                diff["changed"] = sorted(
                    set(diff["changed"]) | set(non_secret_artifact_changes)
                )

        # Only force all non-secret artifact vars through rebuild when we do not
        # have authoritative build-arg metadata. If the contract recorded the
        # build args, runtime-only non-secret vars can safely use in-place ECS.
        if non_secret_artifact_changes and not build_arg_var_names:
            print(
                f"  → No authoritative env classification for {deployment_type}; "
                f"conservatively rebuilding for non-secret vars: {sorted(non_secret_artifact_changes)}"
            )
            build_time = set(classification.get("build_time_changed") or [])
            runtime = set(classification.get("runtime_changed") or [])
            build_time.update(non_secret_artifact_changes)
            runtime.difference_update(non_secret_artifact_changes)
            classification["build_time_changed"] = sorted(build_time)
            classification["runtime_changed"] = sorted(runtime)
            classification["any_build_time"] = bool(build_time)

    secret_changed = {
        key
        for key in changed_keys
        if (current_state_by_key.get(key) or last_state_by_key.get(key) or {}).get(
            "is_secret", False
        )
    }
    if secret_changed:
        build_time = set(classification.get("build_time_changed") or [])
        runtime = set(classification.get("runtime_changed") or [])
        build_time.difference_update(secret_changed)
        runtime.update(secret_changed)
        classification["build_time_changed"] = sorted(build_time)
        classification["runtime_changed"] = sorted(runtime)
        classification["any_build_time"] = bool(build_time)
        print(
            f"Env redeploy decision: treating secret vars as runtime-only: {sorted(secret_changed)}"
        )

    selected_mode = (
        "fast_rebuild" if classification["any_build_time"] else "inplace_runtime"
    )
    print(
        f"Env redeploy decision: mode={selected_mode} app={app_id} type={deployment_type} "
        f"changed={changed_keys} build_time={classification['build_time_changed']} "
        f"runtime={classification['runtime_changed']}"
    )

    # Persist a redacted snapshot of the current vars on the new deployment
    # record so the next redeploy can compute an accurate diff. Secrets
    # are masked — we only need the key set for the diff.
    redacted_snapshot = current_state

    selected_component = last_deployment.get(
        "selected_component"
    ) or last_deployment.get("config", {}).get("selected_component", "")
    if not selected_component:
        selected_component = app_data.get("selected_component", "")

    # ── DECISION: in-place vs full pipeline ───────────────────────────
    # Take the in-place path when:
    #   - The deployment type supports it
    #   - There are NO build-time-inlined vars that changed
    #     (i.e. the new values can be picked up by the running artifact
    #      just by updating the process's environment)
    #   - There are changes at all (no need to redeploy if nothing changed)
    should_inplace = (
        is_inplace_eligible_deployment_type(deployment_type)
        and not classification["any_build_time"]
        and len(changed_keys) > 0
    )

    if should_inplace:
        from core.services.redeploy_service import RedeployService

        from services.deployment_job_service import run_env_vars_redeploy_job
        from services.task_dispatcher import TaskDispatcher
        from tasks.deployment_tasks import run_env_vars_redeploy_task

        redeploy_service = RedeployService()
        new_deployment_id = await redeploy_service.create_redeploy_record(
            app_id=app_id,
            user_id=user_id,
            aws_account_id=aws_account_id,
            last_deployment=last_deployment,
            trigger="env_vars_update_inplace",
            branch=last_deployment.get("branch", "main"),
            commit_sha=last_deployment.get("commit_sha", ""),
            tenant_id=tenant_id,
        )
        # Attach the redacted snapshot for next diff
        db.collection("deployments").document(new_deployment_id).update(
            {
                "env_vars_snapshot": redacted_snapshot,
                "env_classification": classification,
                "inplace": True,
                "updated_at": firestore.SERVER_TIMESTAMP,
            }
        )

        TaskDispatcher().submit_background_job(
            coroutine_factory=lambda: run_env_vars_redeploy_job(
                user_id=user_id,
                app_id=app_id,
                deployment_id=new_deployment_id,
                last_deployment_id=last_deployment["deployment_id"],
            ),
            celery_task=run_env_vars_redeploy_task,
            task_kwargs={
                "user_id": user_id,
                "app_id": app_id,
                "deployment_id": new_deployment_id,
                "last_deployment_id": last_deployment["deployment_id"],
            },
        )

        return {
            "success": True,
            "mode": "inplace",
            "message": (
                f"In-place env-var update triggered (same URL, no dead resources). "
                f"{len(classification['runtime_changed'])} runtime-only var(s) updated."
            ),
            "deployment_id": new_deployment_id,
            "classification": {
                "build_time_changed": classification["build_time_changed"],
                "runtime_changed": classification["runtime_changed"],
            },
        }

    # ── FULL PIPELINE FALLBACK ────────────────────────────────────────
    # Either build-time-inlined vars changed, or the deployment type
    # doesn't support in-place updates, or there are no changes.
    # We try the per-type FAST REBUILD path first (reuses the cached
    # Dockerfile + re-runs only the affected build/deploy step), and
    # if that path can't proceed (cache miss, new commit, unsupported
    # type) the rebuild job itself re-dispatches to the full pipeline.
    # The job is dispatched through Celery (via TaskDispatcher) — never
    # on the FastAPI event loop — so a slow rebuild doesn't block the
    # request.

    new_deployment_id = str(uuid.uuid4())
    db.collection("deployments").document(new_deployment_id).set(
        {
            "deployment_id": new_deployment_id,
            "app_id": app_id,
            "user_id": user_id,
            "aws_account_id": aws_account_id,
            "status": "pending",
            "trigger": (
                "env_vars_update_rebuild"
                if classification["any_build_time"]
                else "env_vars_update"
            ),
            "branch": last_deployment.get("branch", "main"),
            "commit_sha": last_deployment.get("commit_sha"),
            "region": last_deployment.get("region", "us-east-1"),
            "deployment_type": deployment_type,
            "selected_component": selected_component or "",
            "resources": last_deployment.get("resources", []),
            "config": last_deployment.get("config", {}),
            "url": last_deployment.get("url"),
            "inplace": False,
            "env_classification": classification,
            "env_vars_snapshot": redacted_snapshot,
            "created_at": firestore.SERVER_TIMESTAMP,
            "updated_at": firestore.SERVER_TIMESTAMP,
        }
    )

    print(f"✓ Created deployment record: {new_deployment_id} (Celery)")
    if classification["any_build_time"]:
        print(
            f"  → Build-time-inlined vars changed: {classification['build_time_changed']} "
            f"— trying fast per-type rebuild (will fall back to full pipeline if needed)"
        )

    # Dispatch the rebuild to Celery. The TaskDispatcher falls back to
    # asyncio.create_task only if Celery is misconfigured / unreachable,
    # but in normal operation this runs in a worker. The rebuild job
    # transparently re-dispatches to the full pipeline when the fast
    # path cannot proceed.
    from services.deployment_job_service import (
        run_env_vars_full_redeploy_job,
        run_env_vars_rebuild_job,
    )
    from services.task_dispatcher import TaskDispatcher
    from tasks.deployment_tasks import (
        run_env_vars_full_redeploy_task,
        run_env_vars_rebuild_task,
    )

    if classification["any_build_time"]:
        # Fast per-type rebuild — falls back to full pipeline internally
        # if cached Dockerfile is missing or commit SHA changed.
        env_change_payload = {
            "added": list(diff.get("added", [])),
            "modified": list(diff.get("changed", [])),
            "removed": list(diff.get("removed", [])),
        }
        TaskDispatcher().submit_background_job(
            coroutine_factory=lambda: run_env_vars_rebuild_job(
                user_id=user_id,
                app_id=app_id,
                deployment_id=new_deployment_id,
                last_deployment_id=last_deployment["deployment_id"],
                env_var_changes=env_change_payload,
            ),
            celery_task=run_env_vars_rebuild_task,
            task_kwargs={
                "user_id": user_id,
                "app_id": app_id,
                "deployment_id": new_deployment_id,
                "last_deployment_id": last_deployment["deployment_id"],
                "env_var_changes": env_change_payload,
            },
        )
    else:
        # No build-time vars changed but type isn't in-place eligible
        # (static sites, etc.) — go straight to the full pipeline.
        TaskDispatcher().submit_background_job(
            coroutine_factory=lambda: run_env_vars_full_redeploy_job(
                user_id=user_id,
                app_id=app_id,
                deployment_id=new_deployment_id,
                last_deployment_id=last_deployment["deployment_id"],
                selected_component=selected_component or None,
            ),
            celery_task=run_env_vars_full_redeploy_task,
            task_kwargs={
                "user_id": user_id,
                "app_id": app_id,
                "deployment_id": new_deployment_id,
                "last_deployment_id": last_deployment["deployment_id"],
                "selected_component": selected_component or None,
            },
        )

    return {
        "success": True,
        "mode": "full_pipeline",
        "message": (
            f"Full redeployment triggered (Celery) with updated environment variables. "
            f"Build-time-inlined vars changed: {len(classification['build_time_changed'])}."
        ),
        "deployment_id": new_deployment_id,
        "classification": {
            "build_time_changed": classification["build_time_changed"],
            "runtime_changed": classification["runtime_changed"],
        },
    }
