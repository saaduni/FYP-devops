"""
Env Var Classifier — Language-agnostic classification of env vars.

Every env var falls into one of two categories:

  BUILD_TIME_INLINED — values that get baked into the artifact (compiled
                        binary, bundled assets, generated code, embedded
                        config). Updating these requires a rebuild for the
                        new value to appear in the running app.

  RUNTIME_ONLY       — values read by the process at startup from the OS
                        / container / function environment. Updating these
                        only requires a process restart with new env.

The classifier never parses the source code (no language-specific AST, no
fragile regex). It works on two robust signals:

  1. The deployment type — for example, S3 static sites have no runtime
     env layer at all, so every var on S3 is build-time.

  2. The set of env var names that the build agent previously passed as
     `docker build --build-arg` (or equivalent) flags. These are recorded
     in Firestore at deploy time. If a var is in that set, it's been
     inlined; if it isn't, the build never touched it, so it's runtime.

  3. The stored "build_arg_var_names" set on the application record, which
     is populated whenever the build agent runs.

  4. Safe fallbacks: any unknown var is treated as BUILD_TIME (the
     conservative direction — slower but always correct).
"""

from __future__ import annotations

from typing import Iterable, List, Optional, Set


# Deployment types that have no runtime env layer at all.
# For these, every var is build-time by definition.
STATIC_DEPLOYMENT_TYPES = {
    "static_site",
    "s3_static",
    "cloudfront_static",
}


# Env var names that the platform itself injects at runtime. These
# must NEVER be classified as build-time even if the user sets them
# in the UI — they are owned by the platform.
RUNTIME_RESERVED_VARS = {
    "PORT",
    "HOSTNAME",
    "NODE_ENV",
    "AWS_REGION",
    "AWS_DEFAULT_REGION",
    "AWS_EXECUTION_ENV",
    "AWS_LAMBDA_FUNCTION_NAME",
    "AWS_LAMBDA_FUNCTION_VERSION",
    "AWS_LAMBDA_INITIALIZATION_TYPE",
    "ECS_CONTAINER_METADATA_URI",
    "ECS_CONTAINER_METADATA_URI_V4",
}


class EnvVarCategory:
    BUILD_TIME_INLINED = "build_time_inlined"
    RUNTIME_ONLY = "runtime_only"


def classify_changed_vars(
    changed_var_names: Iterable[str],
    *,
    deployment_type: Optional[str] = None,
    build_arg_var_names: Optional[Iterable[str]] = None,
    code_analysis: Optional[dict] = None,
) -> dict:
    """
    Classify the set of env vars that just changed.

    Returns:
        {
            "build_time_changed": [names of build-time-inlined vars that changed],
            "runtime_changed":    [names of runtime-only vars that changed],
            "any_build_time":     bool,
            "deployment_type":    str,
        }

    Args:
        changed_var_names:   Var names that were added/modified/removed.
        deployment_type:     "ecs_app" | "ecs_with_db" | "static_site" |
                             "lambda_api" | "ec2_app" | "ec2_with_db" | etc.
        build_arg_var_names: Set of var names the last build actually passed
                             as --build-arg. Recorded by BuildAgent and
                             stored on the application / deployment record.
        code_analysis:       Optional code-analysis blob. Currently unused
                             for classification (kept for future expansion)
                             but accepted so callers don't have to strip it.
    """
    changed = {n for n in (changed_var_names or []) if n}
    if not changed:
        return {
            "build_time_changed": [],
            "runtime_changed": [],
            "any_build_time": False,
            "deployment_type": deployment_type or "",
        }

    # Reserved runtime vars are always runtime.
    is_static = (deployment_type or "").lower() in STATIC_DEPLOYMENT_TYPES

    build_arg_set: Set[str] = set()
    if build_arg_var_names:
        build_arg_set = {n for n in build_arg_var_names if n}

    build_time: List[str] = []
    runtime: List[str] = []

    for name in sorted(changed):
        # Reserved platform runtime vars → always runtime
        if name in RUNTIME_RESERVED_VARS:
            runtime.append(name)
            continue

        # Static deployments have no runtime env → must rebuild
        if is_static:
            build_time.append(name)
            continue

        # If we have authoritative build-arg info: trust it
        if build_arg_set:
            if name in build_arg_set:
                build_time.append(name)
            else:
                runtime.append(name)
            continue

        # No authoritative build-arg info available.
        # Conservative fallback: treat as build-time (rebuild to be safe).
        # This is correct in all cases — it just costs more time.
        build_time.append(name)

    return {
        "build_time_changed": build_time,
        "runtime_changed": runtime,
        "any_build_time": bool(build_time),
        "deployment_type": deployment_type or "",
    }


def is_inplace_eligible_deployment_type(deployment_type: Optional[str]) -> bool:
    """
    Whether the deployment type supports an in-place env-only update
    (no rebuild, same URL, no dead resources).

    Currently:
      - ECS (Fargate/EC2): YES (in-place rolling update of task def)
      - Lambda:             YES (alias → new version, same alias URL)
      - EC2:                YES (SSM + run command on same instance)
      - S3/CloudFront:      NO  (always rebuild; static files only)
    """
    dt = (deployment_type or "").lower()
    return dt in {
        "ecs_app",
        "ecs_with_db",
        "lambda_api",
        "ec2_app",
        "ec2_with_db",
    }
