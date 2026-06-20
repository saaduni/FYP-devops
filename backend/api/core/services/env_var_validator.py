"""
Env-var validation for redeploy paths.

Validates names and values before they are written to:
  - ECS task definitions
  - Lambda $LATEST / versions
  - SSM Parameter Store (for EC2)
  - Docker build-args
  - S3+CloudFront builds (bundled into the artifact)

A bad var name or value should NEVER be sent to AWS — it will either
silently fail, leak into a log, or break a runtime. We fail fast here
with a clear HTTPException.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from fastapi import HTTPException

# POSIX env-var names: letters, digits, underscore; not start with digit; <= 256
_ENV_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,255}$")

# Reserved names we never allow users to set. These are set by the
# platform and overriding them would break the deployment.
_RESERVED_NAMES = frozenset({
    "PATH",
    "HOME",
    "USER",
    "SHELL",
    "LANG",
    "LC_ALL",
    "LD_LIBRARY_PATH",
    "LD_PRELOAD",
    "PWD",
    "OLDPWD",
    "TERM",
    "SHLVL",
    "_",
    "HOSTNAME",
    "AWS_EXECUTION_ENV",
    "AWS_REGION",
    "AWS_DEFAULT_REGION",
    "AWS_LAMBDA_FUNCTION_NAME",
    "AWS_LAMBDA_FUNCTION_VERSION",
    "AWS_LAMBDA_INITIALIZATION_TYPE",
    "AWS_LAMBDA_RUNTIME_API",
    "ECS_CONTAINER_METADATA_URI",
    "ECS_CONTAINER_METADATA_URI_V4",
    "ECS_CONTAINER_METADATA_FILE",
})


def _validate_name(name: str) -> str:
    if not name:
        raise HTTPException(
            status_code=400,
            detail="Env var name is empty.",
        )
    if not isinstance(name, str):
        raise HTTPException(
            status_code=400,
            detail=f"Env var name must be a string, got {type(name).__name__}.",
        )
    if not _ENV_NAME_RE.match(name):
        raise HTTPException(
            status_code=400,
            detail=(
                f"Invalid env var name: {name!r}. "
                "Names must match [A-Za-z_][A-Za-z0-9_]* and be at most 256 characters."
            ),
        )
    if name in _RESERVED_NAMES:
        raise HTTPException(
            status_code=400,
            detail=f"Env var name {name!r} is reserved and cannot be set by users.",
        )
    return name


def _validate_value(value: Any) -> str:
    # Reject None explicitly — most runners convert that to the string "None"
    # which is a footgun.
    if value is None:
        raise HTTPException(
            status_code=400,
            detail="Env var value is None; omit the var instead.",
        )
    if not isinstance(value, (str, int, float, bool)):
        raise HTTPException(
            status_code=400,
            detail=f"Env var value must be string/number/bool, got {type(value).__name__}.",
        )
    s = str(value)
    # Strip NULs — they break C-based runtimes and are almost never intentional.
    if "\x00" in s:
        raise HTTPException(
            status_code=400,
            detail="Env var value contains NUL byte (0x00), which is not allowed.",
        )
    # Newlines are legal in env vars but break ECS task definition JSON and
    # Lambda env-var JSON. Reject them with a clear message.
    if "\n" in s or "\r" in s:
        raise HTTPException(
            status_code=400,
            detail="Env var value contains a newline, which is not allowed.",
        )
    # 4 KiB is a soft cap; ECS task defs and Lambda env vars both allow up
    # to 4 KiB total of env vars. We don't enforce a global limit here; AWS
    # will error at apply time. We do enforce a per-value cap of 32 KiB
    # which is well above any realistic config.
    if len(s) > 32 * 1024:
        raise HTTPException(
            status_code=400,
            detail="Env var value is too large (>32 KiB).",
        )
    return s


def validate_env_var(name: str, value: Any) -> Tuple[str, str]:
    """Return (cleaned_name, cleaned_value) or raise HTTPException(400)."""
    return _validate_name(name), _validate_value(value)


def validate_env_var_list(
    variables: Optional[Sequence[Dict[str, Any]]],
) -> List[Dict[str, str]]:
    """
    Validate a list of {key, value, is_secret?} dicts and return a
    cleaned list with the same shape. Duplicates (after trimming) are
    rejected.
    """
    if not variables:
        return []
    seen = set()
    cleaned: List[Dict[str, str]] = []
    for v in variables:
        if not isinstance(v, dict):
            raise HTTPException(
                status_code=400,
                detail=f"Env var entry must be an object, got {type(v).__name__}.",
            )
        name = _validate_name(v.get("key", "") or "")
        value = _validate_value(v.get("value", ""))
        is_secret = bool(v.get("is_secret", False))
        if name in seen:
            raise HTTPException(
                status_code=400,
                detail=f"Duplicate env var name: {name!r}.",
            )
        seen.add(name)
        cleaned.append({
            "key": name,
            "value": value,
            "is_secret": is_secret,
        })
    return cleaned
