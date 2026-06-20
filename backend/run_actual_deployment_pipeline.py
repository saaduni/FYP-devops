#!/usr/bin/env python3
import argparse
import asyncio
import json
import os
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

BACKEND_DIR = Path(__file__).resolve().parent
API_DIR = BACKEND_DIR / "api"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

try:
    from dotenv import load_dotenv
    load_dotenv(API_DIR / ".env")
except Exception:
    pass

from api.core.database.firebase import initialize_app, initialize_store
from api.core.services.ai_code_analyzer import AICodeAnalyzer
from api.core.services.deployment_service import DeploymentService
from api.core.services.github_service import GitHubService
from api.core.services.repo_classifier import RepoClassifier


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the real OpSynth deployment flow from a GitHub URL")
    parser.add_argument("repo_url", help="GitHub repository URL")
    parser.add_argument("--branch", help="Git branch. Defaults to repository default branch")
    parser.add_argument("--user-id", help="Existing Firestore user ID with aws_account_id")
    parser.add_argument("--app-id", help="Existing or fixed application ID")
    parser.add_argument("--name", help="Override application name")
    parser.add_argument("--region", default="us-east-1")
    parser.add_argument("--deployment-type", default="auto")
    parser.add_argument("--instance-type", default="t3.micro")
    parser.add_argument("--db-instance-type", default="db.t3.micro")
    parser.add_argument("--component-id", help="Deploy only one analyzed component")
    parser.add_argument("--github-token", help="Explicit GitHub token override")
    parser.add_argument("--env", action="append", default=[], help="Environment variable override in KEY=VALUE form")
    parser.add_argument("--env-json", help="JSON object of environment variables")
    parser.add_argument("--reuse-app", action="store_true", help="Reuse an existing app record for this repo and user if found")
    parser.add_argument("--deploy-only", action="store_true", help="Skip analysis and reuse cached analysis from Firestore")
    parser.add_argument("--analysis-only", action="store_true", help="Run app creation + analysis/classification only")
    parser.add_argument("--require-approval", action="store_true", help="Do not pre-approve the cost gate")
    return parser.parse_args()


def parse_repo_url(repo_url: str) -> Tuple[str, str]:
    parsed = urlparse(repo_url)
    parts = [part for part in parsed.path.strip("/").split("/") if part]
    if len(parts) < 2:
        raise ValueError(f"Invalid GitHub URL: {repo_url}")
    owner = parts[0]
    repo = parts[1].replace(".git", "")
    return owner, repo


def parse_env_overrides(args: argparse.Namespace) -> Dict[str, str]:
    env_vars: Dict[str, str] = {}
    if args.env_json:
        payload = json.loads(args.env_json)
        if not isinstance(payload, dict):
            raise ValueError("--env-json must be a JSON object")
        env_vars.update({str(k): str(v) for k, v in payload.items()})
    for item in args.env:
        if "=" not in item:
            raise ValueError(f"Invalid --env value '{item}'. Expected KEY=VALUE")
        key, value = item.split("=", 1)
        env_vars[key.strip()] = value
    return env_vars


def secret_like(key: str) -> bool:
    upper = key.upper()
    return any(token in upper for token in ("SECRET", "TOKEN", "KEY", "PASSWORD", "PASS", "PRIVATE", "DATABASE_URL"))


def env_list_to_map(items: List[Dict[str, Any]]) -> Dict[str, str]:
    result: Dict[str, str] = {}
    for item in items or []:
        key = item.get("key")
        value = item.get("value")
        if key:
            result[str(key)] = "" if value is None else str(value)
    return result


def env_map_to_list(values: Dict[str, str]) -> List[Dict[str, Any]]:
    return [
        {"key": key, "value": value, "is_secret": secret_like(key)}
        for key, value in sorted(values.items())
    ]


def print_json(label: str, payload: Dict[str, Any]) -> None:
    print(f"\n=== {label} ===")
    print(json.dumps(payload, indent=2, default=str))


async def status_callback(agent: str, stage: str, message: str) -> None:
    print(f"[{agent}] {stage}: {message}")


async def resolve_user(db, requested_user_id: Optional[str]) -> Tuple[str, Dict[str, Any]]:
    if requested_user_id:
        user_doc = db.collection("users").document(requested_user_id).get()
        if not user_doc.exists:
            raise ValueError(f"User {requested_user_id} not found")
        user_data = user_doc.to_dict() or {}
        if not user_data.get("aws_account_id"):
            raise ValueError(f"User {requested_user_id} does not have aws_account_id")
        return requested_user_id, user_data

    for user_doc in db.collection("users").limit(50).stream():
        user_data = user_doc.to_dict() or {}
        if user_data.get("aws_account_id"):
            return user_doc.id, user_data

    raise ValueError("No Firestore user with aws_account_id found. Pass --user-id.")


async def resolve_branch(owner: str, repo: str, requested_branch: Optional[str], github_token: Optional[str]) -> str:
    if requested_branch:
        return requested_branch
    github = GitHubService(github_token)
    return await github.get_default_branch(owner, repo)


def build_deployable_components(analysis: Dict[str, Any], classified_components: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    existing = analysis.get("deployableComponents") or []
    if existing:
        return existing

    deployable_components: List[Dict[str, Any]] = []
    for component in classified_components:
        component_type = (component.get("type") or "unknown").lower()
        framework = component.get("framework") or "Unknown"
        recommended = "ecs_app"
        if component_type == "frontend" and "next" not in framework.lower():
            recommended = "static_site"

        deployable_components.append({
            "id": component.get("id") or component.get("path") or "unknown",
            "name": component.get("id") or component.get("path") or "unknown",
            "path": component.get("path") or "",
            "type": component_type,
            "framework": framework,
            "buildCommand": component.get("buildCommand"),
            "startCommand": component.get("startCommand"),
            "port": component.get("port"),
            "recommendedDeploymentType": recommended,
        })
    return deployable_components


async def resolve_app_record(
    db,
    args: argparse.Namespace,
    user_id: str,
    user_data: Dict[str, Any],
    owner: str,
    repo: str,
    branch: str,
    repo_url: str,
    env_overrides: Dict[str, str],
) -> Tuple[str, Dict[str, Any]]:
    app_id = args.app_id
    app_data: Dict[str, Any] = {}

    if app_id:
        app_doc = db.collection("applications").document(app_id).get()
        if app_doc.exists:
            app_data = app_doc.to_dict() or {}
    elif args.reuse_app:
        for app_doc in db.collection("applications").where("createdByUserId", "==", user_id).limit(100).stream():
            existing = app_doc.to_dict() or {}
            source_repo = existing.get("sourceRepo") or {}
            if source_repo.get("url") == repo_url or existing.get("github_url") == repo_url:
                app_id = app_doc.id
                app_data = existing
                break

    if not app_id:
        app_id = str(uuid.uuid4())

    merged_env = env_list_to_map(app_data.get("environment_variables", []))
    merged_env.update(env_overrides)

    now = datetime.utcnow().isoformat()
    base_app_data = {
        "appId": app_id,
        "tenantId": user_data.get("tenantId") or user_id,
        "name": args.name or app_data.get("name") or repo,
        "description": app_data.get("description") or f"Pipeline runner app for {owner}/{repo}",
        "sourceType": "github",
        "sourceRepo": {
            "owner": owner,
            "repo": repo,
            "branch": branch,
            "url": repo_url,
        },
        "github_url": repo_url,
        "techStack": app_data.get("techStack") or "Unknown",
        "createdByUserId": user_id,
        "user_id": user_id,
        "environment_variables": env_map_to_list(merged_env),
        "updatedAt": now,
    }

    app_ref = db.collection("applications").document(app_id)
    if app_data:
        app_ref.update(base_app_data)
        app_data = {**app_data, **base_app_data}
    else:
        base_app_data["createdAt"] = now
        base_app_data.setdefault("environments", [])
        app_ref.set(base_app_data)
        app_data = dict(base_app_data)

    return app_id, app_data


async def analyze_and_store_app(
    db,
    app_id: str,
    owner: str,
    repo: str,
    branch: str,
    github_token: Optional[str],
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], Dict[str, Any]]:
    github = GitHubService(github_token)
    analyzer = AICodeAnalyzer(github)
    analysis = await analyzer.analyze_repository(owner=owner, repo=repo, branch=branch)
    classification = RepoClassifier.classify_from_analysis(analysis)
    components = [component.to_dict() for component in classification.components]
    analysis["deployableComponents"] = build_deployable_components(analysis, components)

    update_payload = {
        "codeAnalysis": analysis,
        "codeAnalysisVersion": analysis.get("codeAnalysisVersion") or "3.0",
        "analysis_status": "COMPLETED",
        "analysis_completed_at": datetime.utcnow().isoformat(),
        "repo_mode": classification.repo_mode.value,
        "components": components,
        "is_fullstack_coupled": classification.is_fullstack_coupled,
        "classification_reasoning": classification.reasoning,
    }
    db.collection("applications").document(app_id).update(update_payload)
    return analysis, components, update_payload


async def load_existing_analysis(db, app_id: str) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    app_doc = db.collection("applications").document(app_id).get()
    if not app_doc.exists:
        raise ValueError(f"Application {app_id} not found")
    app_data = app_doc.to_dict() or {}
    analysis = app_data.get("codeAnalysis") or {}
    if not analysis:
        raise ValueError("No cached codeAnalysis found. Run without --deploy-only first.")
    components = app_data.get("components") or [component.to_dict() for component in RepoClassifier.classify_from_analysis(analysis).components]
    if not analysis.get("deployableComponents"):
        analysis["deployableComponents"] = build_deployable_components(analysis, components)
        db.collection("applications").document(app_id).update({"codeAnalysis": analysis, "components": components})
    return analysis, components


async def run_pipeline(args: argparse.Namespace) -> Dict[str, Any]:
    initialize_app()
    db = initialize_store()

    repo_url = args.repo_url.strip()
    owner, repo = parse_repo_url(repo_url)
    env_overrides = parse_env_overrides(args)

    user_id, user_data = await resolve_user(db, args.user_id)
    github_token = args.github_token or user_data.get("github_access_token") or user_data.get("githubAccessToken") or os.getenv("GITHUB_TOKEN")
    branch = await resolve_branch(owner, repo, args.branch, github_token)

    app_id, app_data = await resolve_app_record(
        db=db,
        args=args,
        user_id=user_id,
        user_data=user_data,
        owner=owner,
        repo=repo,
        branch=branch,
        repo_url=repo_url,
        env_overrides=env_overrides,
    )

    print_json("Pipeline Input", {
        "user_id": user_id,
        "app_id": app_id,
        "repo_url": repo_url,
        "branch": branch,
        "deployment_type": args.deployment_type,
        "component_id": args.component_id,
    })

    if args.deploy_only:
        analysis, components = await load_existing_analysis(db, app_id)
        classification_payload = {
            "repo_mode": app_data.get("repo_mode") or RepoClassifier.classify_from_analysis(analysis).repo_mode.value,
            "components": components,
            "is_fullstack_coupled": app_data.get("is_fullstack_coupled", False),
        }
    else:
        analysis, components, classification_payload = await analyze_and_store_app(
            db=db,
            app_id=app_id,
            owner=owner,
            repo=repo,
            branch=branch,
            github_token=github_token,
        )

    print_json("Analysis Summary", {
        "framework": analysis.get("framework"),
        "appType": analysis.get("appType"),
        "recommendedDeploymentType": analysis.get("recommendedDeploymentType"),
        "componentPath": analysis.get("componentPath"),
        "repo_mode": classification_payload.get("repo_mode"),
        "components": classification_payload.get("components", []),
    })

    if args.analysis_only:
        return {
            "status": "analysis_complete",
            "user_id": user_id,
            "app_id": app_id,
            "analysis": analysis,
            "classification": classification_payload,
        }

    deployment_service = DeploymentService()
    deployment_id = str(uuid.uuid4())
    deployment_config = {
        "type": args.deployment_type,
        "instance_type": args.instance_type,
        "db_instance_type": args.db_instance_type,
        "region": args.region,
    }

    is_fullstack = bool(classification_payload.get("is_fullstack_coupled")) and not args.component_id
    if is_fullstack:
        result = await deployment_service.deploy_fullstack(
            user_id=user_id,
            app_id=app_id,
            components=classification_payload.get("components", []),
            deployment_config=deployment_config,
            status_callback=status_callback,
            pre_approved=not args.require_approval,
            deployment_id=deployment_id,
        )
    else:
        result = await deployment_service.deploy_application(
            user_id=user_id,
            app_id=app_id,
            deployment_config=deployment_config,
            status_callback=status_callback,
            selected_component=args.component_id,
            pre_approved=not args.require_approval,
            deployment_id=deployment_id,
        )

    return {
        "status": result.get("status") or result.get("canonicalStatus") or "unknown",
        "user_id": user_id,
        "app_id": app_id,
        "deployment_id": deployment_id,
        "result": result,
    }


async def main() -> int:
    args = parse_args()
    try:
        result = await run_pipeline(args)
        print_json("Pipeline Result", result)
        return 0 if result.get("status") not in {"failed", "error"} else 1
    except Exception as exc:
        print(f"\nPipeline failed: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
