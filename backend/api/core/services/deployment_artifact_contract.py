"""Deployment artifact contract persistence.

The contract is the durable source of truth for env redeploys and rollback. It
captures the exact artifact and build/runtime metadata from a successful
deployment so later lifecycle actions do not depend on scattered stale fields.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Iterable, Optional

from firebase_admin import firestore

try:
    from core.services.component_path import normalize_component_path
except ModuleNotFoundError:  # pragma: no cover - import fallback for tests
    from backend.api.core.services.component_path import normalize_component_path


@dataclass
class DeploymentArtifactContract:
    deployment_id: str
    app_id: str
    commit_sha: str = ""
    branch: str = "main"
    deployment_type: str = "ecs_app"
    component_path: str = ""
    framework: str = ""
    port: int = 3000
    build_command: str = ""
    start_command: str = ""
    output_directory: str = ""
    dockerfile_text: str = ""
    dockerfile_source: str = ""
    image_uri: str = ""
    image_digest: str = ""
    image_tag: str = ""
    build_arg_var_names: list[str] = field(default_factory=list)
    runtime_env_var_names: list[str] = field(default_factory=list)
    task_definition_arn: str = ""
    url: str = ""

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["component_path"] = normalize_component_path(data.get("component_path"))
        data["build_arg_var_names"] = sorted(set(data.get("build_arg_var_names") or []))
        data["runtime_env_var_names"] = sorted(
            set(data.get("runtime_env_var_names") or [])
        )
        return data


def _first(*values: Any, default: Any = "") -> Any:
    for value in values:
        if value not in (None, ""):
            return value
    return default


def _env_names(env_vars: Iterable[dict], *, runtime_only: bool = False) -> list[str]:
    names = []
    for item in env_vars or []:
        if not isinstance(item, dict):
            continue
        key = item.get("key") or item.get("name")
        if key:
            names.append(str(key))
    return sorted(set(names))


def build_contract_from_success(
    *,
    deployment_id: str,
    app_id: str,
    deployment: Optional[dict] = None,
    app_data: Optional[dict] = None,
    build_result: Optional[dict] = None,
    code_analysis: Optional[dict] = None,
    config: Optional[dict] = None,
    dockerfile_text: str = "",
    dockerfile_source: str = "",
    url: str = "",
) -> Dict[str, Any]:
    deployment = deployment or {}
    app_data = app_data or {}
    build_result = build_result or {}
    code_analysis = code_analysis or {}
    config = config or deployment.get("config") or {}

    component_path = normalize_component_path(
        _first(
            build_result.get("component_path"),
            code_analysis.get("componentPath"),
            code_analysis.get("component_path"),
            deployment.get("component_path"),
            config.get("component_path"),
            default="",
        )
    )
    port = _first(
        build_result.get("port"),
        code_analysis.get("port"),
        deployment.get("port"),
        config.get("port"),
        app_data.get("port"),
        default=3000,
    )
    try:
        port = int(port)
    except (TypeError, ValueError):
        port = 3000

    contract = DeploymentArtifactContract(
        deployment_id=deployment_id,
        app_id=app_id,
        commit_sha=_first(
            build_result.get("commit_hash"),
            deployment.get("commit_sha"),
            deployment.get("commitSha"),
            config.get("commit_sha"),
            app_data.get("last_commit_sha"),
            app_data.get("lastCommitSha"),
            default="",
        ),
        branch=_first(
            deployment.get("branch"), config.get("repo_branch"), default="main"
        ),
        deployment_type=_first(
            deployment.get("deployment_type"),
            config.get("deployment_type"),
            app_data.get("deployment_type"),
            default="ecs_app",
        ),
        component_path=component_path,
        framework=_first(
            build_result.get("framework"),
            code_analysis.get("framework"),
            code_analysis.get("detectedTechStack"),
            default="",
        ),
        port=port,
        build_command=_first(
            build_result.get("build_command"),
            code_analysis.get("buildCommand"),
            config.get("build_command"),
            default="",
        ),
        start_command=_first(
            build_result.get("start_command"),
            code_analysis.get("startCommand"),
            config.get("start_command"),
            default="",
        ),
        output_directory=_first(
            build_result.get("output_directory"),
            code_analysis.get("outputDirectory"),
            default="",
        ),
        dockerfile_text=_first(
            build_result.get("dockerfile_text"), dockerfile_text, default=""
        ),
        dockerfile_source=_first(
            build_result.get("dockerfile_source"), dockerfile_source, default=""
        ),
        image_uri=_first(
            build_result.get("image_uri"), deployment.get("image_uri"), default=""
        ),
        image_digest=_first(
            build_result.get("image_digest"), deployment.get("image_digest"), default=""
        ),
        image_tag=_first(
            build_result.get("image_tag"), deployment.get("image_tag"), default=""
        ),
        build_arg_var_names=list(
            _first(
                build_result.get("build_arg_var_names"),
                deployment.get("build_arg_var_names"),
                app_data.get("build_arg_var_names"),
                default=[],
            )
            or []
        ),
        runtime_env_var_names=_env_names(app_data.get("environment_variables") or []),
        task_definition_arn=_first(
            build_result.get("task_definition_arn"),
            deployment.get("task_definition_arn"),
            default="",
        ),
        url=_first(
            url, deployment.get("url"), app_data.get("deployment_url"), default=""
        ),
    )
    return contract.to_dict()


def persist_contract(
    db, *, app_id: str, deployment_id: str, contract: Dict[str, Any]
) -> None:
    """Persist the contract on deployment and latest pointer on application."""
    contract = dict(contract or {})
    contract["deployment_id"] = deployment_id
    contract["app_id"] = app_id
    contract["component_path"] = normalize_component_path(
        contract.get("component_path")
    )

    deployment_update = {
        "artifact_contract": contract,
        "image_uri": contract.get("image_uri", ""),
        "image_tag": contract.get("image_tag", ""),
        "image_digest": contract.get("image_digest", ""),
        "task_definition_arn": contract.get("task_definition_arn", ""),
        "build_arg_var_names": contract.get("build_arg_var_names", []),
        "runtime_env_var_names": contract.get("runtime_env_var_names", []),
        "component_path": contract.get("component_path", ""),
        "dockerfile_source": contract.get("dockerfile_source", ""),
        "updated_at": firestore.SERVER_TIMESTAMP,
    }
    app_update = {
        "latest_successful_deployment_id": deployment_id,
        "latest_artifact_contract": contract,
        "last_deployment_id": deployment_id,
        "last_commit_sha": contract.get("commit_sha", ""),
        "lastCommitSha": contract.get("commit_sha", ""),
        "last_image_uri": contract.get("image_uri", ""),
        "last_image_tag": contract.get("image_tag", ""),
        "deployment_url": contract.get("url", ""),
        "updated_at": firestore.SERVER_TIMESTAMP,
    }
    db.collection("deployments").document(deployment_id).update(deployment_update)
    db.collection("applications").document(app_id).update(app_update)


def load_latest_contract(
    db, app_id: str, app_data: Optional[dict] = None
) -> Optional[Dict[str, Any]]:
    app_data = app_data or {}
    contract = app_data.get("latest_artifact_contract")
    if contract:
        return dict(contract)

    app_doc = db.collection("applications").document(app_id).get()
    if app_doc.exists:
        contract = (app_doc.to_dict() or {}).get("latest_artifact_contract")
        if contract:
            return dict(contract)
    return None


def load_target_contract(db, deployment_id: str) -> Optional[Dict[str, Any]]:
    dep_doc = db.collection("deployments").document(deployment_id).get()
    if not dep_doc.exists:
        return None
    data = dep_doc.to_dict() or {}
    contract = data.get("artifact_contract")
    return dict(contract) if contract else None
