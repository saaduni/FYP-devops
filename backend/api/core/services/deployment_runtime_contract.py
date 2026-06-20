"""Canonical runtime contract for build/deployment generation.

The AI can classify an app, but downstream build and infra code should consume
one normalized contract. This module is intentionally rule-based so Dockerfile
and infrastructure selection are deterministic across frameworks.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional


SUPPORTED_DEPLOYMENT_TARGETS = {
    "static_site",
    "ecs_app",
    "ecs_with_db",
    "ec2_app",
    "ec2_with_db",
    "lambda_api",
}

STATIC_CONTAINER_MODES = {"next_static_export", "spa_static"}
SERVER_CONTAINER_MODES = {
    "next_server_app",
    "node_server",
    "python_server",
    "php_server",
    "ruby_server",
    "go_server",
    "rust_server",
    "java_server",
    "dotnet_server",
}


@dataclass(frozen=True)
class DeploymentRuntimeContract:
    framework_family: str
    framework: str
    runtime_family: str
    app_kind: str
    deployment_target: str
    container_mode: str
    build_command: Optional[str] = None
    start_command: Optional[str] = None
    install_command: Optional[str] = None
    output_directory: Optional[str] = None
    port: Optional[int] = None
    needs_managed_db: bool = False
    uses_external_db: bool = False
    needs_build_time_env: bool = False
    needs_runtime_env: bool = False


def build_runtime_contract(
    analysis: Optional[Dict[str, Any]],
    config: Optional[Dict[str, Any]] = None,
    build_dir: Optional[str | Path] = None,
) -> DeploymentRuntimeContract:
    """Normalize AI analysis and user config into one deployment contract."""
    analysis = analysis or {}
    config = config or {}

    framework = str(
        analysis.get("framework")
        or config.get("framework")
        or analysis.get("detectedFramework")
        or ""
    )
    framework_family = _framework_family(framework)
    runtime_family = _runtime_family(framework_family, framework)
    app_kind = _app_kind(analysis, framework_family)
    deployment_target = _deployment_target(analysis, config)
    container_mode = _container_mode(
        framework_family=framework_family,
        runtime_family=runtime_family,
        deployment_target=deployment_target,
        analysis=analysis,
        build_dir=Path(build_dir) if build_dir else None,
    )

    return DeploymentRuntimeContract(
        framework_family=framework_family,
        framework=framework or framework_family,
        runtime_family=runtime_family,
        app_kind=app_kind,
        deployment_target=deployment_target,
        container_mode=container_mode,
        build_command=_str_or_none(analysis.get("buildCommand") or config.get("build_command")),
        start_command=_str_or_none(analysis.get("startCommand") or config.get("start_command")),
        install_command=_str_or_none(analysis.get("installCommand") or config.get("install_command")),
        output_directory=_str_or_none(analysis.get("outputDirectory") or config.get("output_directory")),
        port=_int_or_none(analysis.get("port") or config.get("port")),
        needs_managed_db=bool(analysis.get("hasDatabase") and not analysis.get("hasExternalDatabase")),
        uses_external_db=bool(analysis.get("hasExternalDatabase") or analysis.get("usesExternalDb")),
        needs_build_time_env=bool(analysis.get("needsBuildTimeEnv")),
        needs_runtime_env=bool(analysis.get("needsRuntimeEnv") or analysis.get("environmentVariables")),
    )


def validate_contract(contract: DeploymentRuntimeContract) -> List[str]:
    """Validate target/mode/runtime compatibility before any build starts."""
    errors: List[str] = []

    if contract.deployment_target not in SUPPORTED_DEPLOYMENT_TARGETS:
        errors.append(f"Unsupported deployment target: {contract.deployment_target}")

    if contract.deployment_target in {"ec2_app", "ec2_with_db"}:
        errors.append(
            f"{contract.deployment_target} is not production-ready; choose the ECS equivalent until EC2 provisioning is implemented"
        )

    if contract.deployment_target == "static_site" and contract.container_mode not in STATIC_CONTAINER_MODES:
        errors.append(
            f"static_site target requires a static container mode, got {contract.container_mode}"
        )

    if contract.deployment_target != "static_site" and contract.container_mode in STATIC_CONTAINER_MODES:
        # Allow repair loop to fix the Dockerfile — downgrade to warning so
        # BuildAgent._repair_dockerfile_with_ai can actually run and produce
        # a server-mode Dockerfile.  The loop will re-derive the mode from
        # the repaired Dockerfile and fail later if it’s still wrong.
        errors.append(
            f"WARNING: {contract.deployment_target} target with static container mode "
            f"{contract.container_mode} — Dockerfile will be repaired into server mode"
        )

    if contract.deployment_target in {"ecs_app", "ecs_with_db", "ec2_app", "ec2_with_db"}:
        if contract.container_mode not in SERVER_CONTAINER_MODES | STATIC_CONTAINER_MODES:
            errors.append(f"Unknown container mode: {contract.container_mode}")
        if contract.container_mode in SERVER_CONTAINER_MODES and not contract.port:
            errors.append(f"{contract.deployment_target} server deployment requires a container port")

    if contract.deployment_target == "lambda_api":
        errors.append(
            "lambda_api is not production-ready until Lambda code packaging/deployment is implemented; use ecs_app"
        )
        if contract.runtime_family not in {"node", "python"}:
            errors.append(
                f"lambda_api is only contract-safe for Node/Python adapters, got {contract.runtime_family}"
            )
        if contract.container_mode in STATIC_CONTAINER_MODES:
            errors.append("lambda_api cannot deploy a static frontend container mode")

    if contract.needs_managed_db and contract.deployment_target not in {"ecs_with_db", "ec2_with_db"}:
        errors.append(
            f"App needs a managed database but target is {contract.deployment_target}; use *_with_db"
        )

    return errors


def validate_dockerfile_for_contract(
    dockerfile_content: str,
    contract: DeploymentRuntimeContract,
    build_dir: Optional[str | Path] = None,
) -> List[str]:
    """Catch Dockerfile/spec contradictions before CodeBuild burns time."""
    # Lowercase and normalize exec-form list characters for simple and robust substring lookups
    raw_content = (dockerfile_content or "").lower()
    content = raw_content.replace('"', '').replace("'", "").replace(',', '').replace('[', '').replace(']', '')
    errors: List[str] = []

    if contract.container_mode == "next_server_app":
        if "next export" in content:
            errors.append("Next.js server app Dockerfile must not run `next export`")
        if "/app/out" in content or "usr/share/nginx/html" in content or "nginx" in content:
            errors.append("Next.js server app Dockerfile must not use static nginx/out output")
        
        resolved_start_command = None
        if build_dir:
            pkg_path = Path(build_dir) / "package.json"
            if pkg_path.exists():
                try:
                    pkg_data = json.loads(pkg_path.read_text(encoding="utf-8"))
                    scripts = pkg_data.get("scripts") or {}
                    resolved_start_command = scripts.get("start")
                except Exception:
                    pass

        next_server_tokens = (
            "next start", ".next/standalone", "server.js",
            "node .next/standalone/server.js",
        )
        is_valid_next_server = False
        if any(token in content for token in next_server_tokens):
            is_valid_next_server = True
        elif resolved_start_command:
            resolved_lower = resolved_start_command.lower()
            if any(token in resolved_lower for token in ("next start", "node server.js", "node .next/standalone/server.js", "server.js")):
                runner_tokens = (
                    "npm start", "npm run start",
                    "yarn start", "yarn run start",
                    "pnpm start", "pnpm run start",
                    "bun start", "bun run start",
                    "npx next start",
                )
                if any(token in content for token in runner_tokens):
                    is_valid_next_server = True

        if not is_valid_next_server:
            errors.append("Next.js server app Dockerfile must start a Next runtime or standalone server")

    if contract.container_mode == "next_static_export":
        if "next export" not in content and "output: 'export'" not in content and 'output: "export"' not in content:
            # `next build` is enough for modern Next when next.config has output export,
            # but if the Dockerfile has no sign of export mode then the contract must
            # come from config analysis, not from the Dockerfile itself.
            pass
        if ".next/standalone" in content or 'cmd ["node", "server.js"]' in content:
            errors.append("Next.js static export Dockerfile must not use a standalone server runtime")

    if contract.container_mode == "spa_static":
        if ".next/standalone" in content or 'cmd ["node", "server.js"]' in content:
            errors.append("Static frontend Dockerfile must not use a Node standalone server runtime")

    if contract.container_mode in SERVER_CONTAINER_MODES and contract.runtime_family != "node":
        node_tokens = ("npm start", "npm run", "yarn start", "pnpm start", "next start")
        if any(token in content for token in node_tokens):
            errors.append(
                f"{contract.runtime_family} server Dockerfile must not use Node runtime commands"
            )

    return errors


def next_config_explicitly_exports(project_dir: Optional[Path]) -> bool:
    """Return True only when Next config explicitly contains output: 'export'."""
    if not project_dir or not project_dir.exists():
        return False

    for filename in ("next.config.js", "next.config.mjs", "next.config.ts", "next.config.cjs"):
        config_path = project_dir / filename
        if not config_path.exists():
            continue
        try:
            content = config_path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        if re.search(r"output\s*:\s*['\"]export['\"]", content):
            return True

    return False


def _framework_family(framework: str) -> str:
    fw = (framework or "").lower()
    if "next" in fw:
        return "nextjs"
    if any(token in fw for token in ("react", "vue", "angular", "svelte", "vite", "astro", "gatsby")):
        return "spa"
    if any(token in fw for token in ("express", "fastify", "nest", "koa", "hapi", "node")):
        return "node"
    if any(token in fw for token in ("fastapi", "flask", "django", "tornado", "sanic", "python")):
        return "python"
    if any(token in fw for token in ("laravel", "symfony", "slim", "php")):
        return "php"
    if any(token in fw for token in ("rails", "sinatra", "hanami", "ruby")):
        return "ruby"
    if any(token in fw for token in ("gin", "echo", "fiber", "chi", "gorilla", "go")):
        return "go"
    if any(token in fw for token in ("actix", "rocket", "axum", "warp", "rust")):
        return "rust"
    if any(token in fw for token in ("spring", "java", "maven", "gradle")):
        return "java"
    if any(token in fw for token in ("dotnet", ".net", "asp.net")):
        return "dotnet"
    return "node"


def _runtime_family(framework_family: str, framework: str) -> str:
    if framework_family in {"nextjs", "spa", "node"}:
        return "node"
    return framework_family


def _app_kind(analysis: Dict[str, Any], framework_family: str) -> str:
    app_type = str(analysis.get("appType") or "").lower()
    if "fullstack" in app_type:
        return "fullstack"
    if analysis.get("hasBackend") and analysis.get("hasFrontend"):
        return "fullstack"
    if framework_family in {"nextjs", "spa"}:
        return "frontend"
    return "api"


def _deployment_target(analysis: Dict[str, Any], config: Dict[str, Any]) -> str:
    configured = str(config.get("deployment_type") or config.get("deploymentTarget") or "").lower()
    if configured and configured not in {"auto", "unknown"}:
        return configured

    recommended = str(
        analysis.get("recommendedDeploymentType")
        or analysis.get("deploymentTarget")
        or ""
    ).lower()
    if recommended:
        return recommended

    if analysis.get("isStatic") is True or analysis.get("staticFiles") is True:
        return "static_site"
    if analysis.get("hasDatabase") and not analysis.get("hasExternalDatabase"):
        return "ecs_with_db"
    return "ecs_app"


def _container_mode(
    framework_family: str,
    runtime_family: str,
    deployment_target: str,
    analysis: Dict[str, Any],
    build_dir: Optional[Path],
) -> str:
    build_command = str(analysis.get("buildCommand") or "").lower()

    # Trust AI if it explicitly told us the container mode
    ai_mode = (analysis.get("containerMode") or analysis.get("outputMode") or "").lower()
    if ai_mode in SERVER_CONTAINER_MODES | STATIC_CONTAINER_MODES:
        return ai_mode

    if framework_family == "nextjs":
        # Next.js is server-rendered by default.
        # Only consider it static when the deployment target IS static_site
        # AND the config file confirms export mode. Never let a config file
        # on disk override an ecs_app / ecs_with_db target.
        explicit_static = deployment_target == "static_site"
        if deployment_target == "static_site" and next_config_explicitly_exports(build_dir):
            explicit_static = True
        if "next export" in build_command and deployment_target == "static_site":
            explicit_static = True
        return "next_static_export" if explicit_static else "next_server_app"

    if framework_family == "spa":
        return "spa_static"

    mode_map = {
        "node": "node_server",
        "python": "python_server",
        "php": "php_server",
        "ruby": "ruby_server",
        "go": "go_server",
        "rust": "rust_server",
        "java": "java_server",
        "dotnet": "dotnet_server",
    }
    return mode_map.get(runtime_family, "node_server")


def _str_or_none(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _int_or_none(value: Any) -> Optional[int]:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
