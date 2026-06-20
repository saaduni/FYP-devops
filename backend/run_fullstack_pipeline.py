#!/usr/bin/env python3
"""
Standalone Fullstack Pipeline Runner
=====================================
Runs the entire deployment pipeline from a GitHub URL — no Celery, no backend server needed.

Usage:
    python run_fullstack_pipeline.py

The script:
1. Clones the GitHub repo
2. Runs code analysis (framework, deps, env vars, monorepo detection)
3. Runs env var source scanning (process.env, os.environ, etc.)
4. Resolves environment variables with EnvResolver
5. Provisions AWS infrastructure via InfrastructureAgent
6. Builds & deploys via BuildAgent
7. If fullstack: orchestrates frontend/backend coupling via FullStackOrchestrator
8. Logs every step to both console and a log file
"""

import asyncio
import argparse
import json
import os
import sys
import uuid
import tempfile
import shutil
import subprocess
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

# ── Add backend to sys.path so imports work ────────────────────────────
BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(BACKEND_DIR / "api") not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR / "api"))

# ── Load .env early ────────────────────────────────────────────────────
try:
    from dotenv import load_dotenv
    load_dotenv(BACKEND_DIR / "api" / ".env")
except ImportError:
    pass

# ── Configuration (override via CLI --repo-url or env vars) ────────────
def get_repo_config():
    parser = argparse.ArgumentParser(description="Run deployment pipeline for a GitHub repo")
    parser.add_argument("--repo-url", default=os.getenv("PIPELINE_REPO_URL", "https://github.com/Icecubesaad/CodeConnect.git"), help="GitHub repo URL")
    parser.add_argument("--branch", default=os.getenv("PIPELINE_BRANCH", "main"), help="Git branch to clone")
    parser.add_argument("--app-id", default=os.getenv("PIPELINE_APP_ID"), help="Fixed app_id (optional)")
    parser.add_argument("--user-id", default=os.getenv("PIPELINE_USER_ID"), help="Fixed user_id (optional)")
    parser.add_argument("--env-json", default=os.getenv("PIPELINE_ENV_JSON", ""), help="JSON string of backend env vars")
    args = parser.parse_args()

    env_vars = {}
    if args.env_json:
        try:
            env_vars = json.loads(args.env_json)
        except json.JSONDecodeError:
            logger.warning(f"Could not parse --env-json, ignoring: {args.env_json[:200]}")

    url = args.repo_url
    parsed = urlparse(url)
    path_parts = parsed.path.strip("/").split("/")
    owner = path_parts[0] if len(path_parts) > 0 else "unknown"
    repo = path_parts[1].replace(".git", "") if len(path_parts) > 1 else "unknown"
    return {
        "url": url,
        "owner": owner,
        "repo": repo,
        "branch": args.branch,
        "app_id": args.app_id,
        "user_id": args.user_id,
        "env_vars": env_vars,
    }

_REPO_CFG = get_repo_config()
GITHUB_URL = _REPO_CFG["url"]
OWNER = _REPO_CFG["owner"]
REPO = _REPO_CFG["repo"]
BRANCH = _REPO_CFG["branch"]
FIXED_APP_ID = _REPO_CFG["app_id"]
FIXED_USER_ID = _REPO_CFG["user_id"]

# Backend env vars (supply via CLI --env-json or env vars)
BACKEND_ENV = {}
BACKEND_ENV.update(_REPO_CFG.get("env_vars", {}))

# AI service key (OpenRouter)
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

# ── Logging setup ──────────────────────────────────────────────────────
LOG_DIR = BACKEND_DIR / "pipeline_logs"
LOG_DIR.mkdir(exist_ok=True)
TIMESTAMP = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
LOG_FILE = LOG_DIR / f"pipeline_{TIMESTAMP}.log"

# Create logger that writes to both file and console
logger = logging.getLogger("pipeline")
logger.setLevel(logging.DEBUG)

# File handler — detailed
fh = logging.FileHandler(LOG_FILE, encoding="utf-8")
fh.setLevel(logging.DEBUG)
fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))

# Console handler — less verbose
ch = logging.StreamHandler()
ch.setLevel(logging.INFO)
ch.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))

logger.addHandler(fh)
logger.addHandler(ch)


def log_section(title: str):
    line = "=" * 70
    logger.info(f"\n{line}\n  {title}\n{line}")


def log_dict(label: str, data: Dict, max_keys: int = 30):
    """Log a dict, truncating if too many keys."""
    keys = list(data.keys())
    truncated = keys[:max_keys]
    display = {k: data[k] for k in truncated}
    if len(keys) > max_keys:
        display["..."] = f"({len(keys) - max_keys} more keys)"
    logger.info(f"{label}: {json.dumps(display, indent=2, default=str)}")


# ── Status callback for agents ─────────────────────────────────────────
async def status_callback(agent: str, stage: str, message: str):
    logger.info(f"[{agent}] {stage}: {message}")


# ── Step 1: Clone repo ────────────────────────────────────────────────
async def clone_repo() -> str:
    log_section("STEP 1: Clone Repository")
    temp_dir = tempfile.mkdtemp(prefix="opsynth-pipeline-")
    logger.info(f"Cloning {GITHUB_URL} → {temp_dir}")

    proc = subprocess.run(
        ["git", "clone", "--depth", "1", "--branch", BRANCH, GITHUB_URL, temp_dir],
        capture_output=True, text=True, timeout=120,
    )
    if proc.returncode != 0:
        logger.error(f"Git clone failed: {proc.stderr}")
        raise RuntimeError(f"Git clone failed: {proc.stderr}")

    logger.info(f"✓ Repo cloned to {temp_dir}")
    return temp_dir


# ── Step 2: Run code analysis ──────────────────────────────────────────
async def run_code_analysis(source_dir: str) -> Dict[str, Any]:
    log_section("STEP 2: Code Analysis")

    # Try GitHub API first (richer analysis), fall back to local scan
    github_token = os.getenv("GITHUB_TOKEN")
    if github_token:
        logger.info("GitHub token found — using GitHub API analysis")
        try:
            from api.core.services.github_service import GitHubService
            from api.core.services.code_analyzer import CodeAnalyzer

            github = GitHubService(token=github_token)
            analyzer = CodeAnalyzer(github_service=github)

            analysis = await analyzer.analyze_repository(
                owner=OWNER, repo=REPO, branch=BRANCH
            )

            if analysis.get("framework") or analysis.get("isMonorepo"):
                log_dict("GitHub API Analysis", {
                    k: analysis[k] for k in [
                        "framework", "language", "appType", "isMonorepo",
                        "monorepoStructure", "hasBackend", "hasFrontend",
                        "recommendedDeploymentType", "envVariables",
                        "scannedEnvVars", "externalDatabase", "database",
                        "buildCommand", "startCommand", "port",
                    ] if k in analysis
                })
                return analysis
            else:
                logger.warning("GitHub API analysis returned empty — falling back to local analysis")
        except Exception as e:
            logger.warning(f"GitHub API analysis failed: {e} — falling back to local analysis")

    # Local analysis: scan the cloned repo on disk (no API needed)
    logger.info("Running LOCAL analysis on cloned repo")
    analysis = _analyze_local_repo(source_dir)
    log_dict("Local Analysis Result", {
        k: analysis[k] for k in [
            "framework", "language", "appType", "isMonorepo",
            "monorepoStructure", "hasBackend", "hasFrontend",
            "recommendedDeploymentType", "envVariables",
            "database", "buildCommand", "startCommand", "port",
        ] if k in analysis
    })
    return analysis


def _analyze_local_repo(source_dir: str) -> Dict[str, Any]:
    """
    Analyze a cloned repo on disk — no GitHub API needed.
    Detects monorepo structure, frameworks, env vars from actual files.
    """
    import json as _json

    root = Path(source_dir)
    analysis: Dict[str, Any] = {
        "framework": None,
        "language": None,
        "appType": None,
        "isMonorepo": False,
        "monorepoStructure": None,
        "hasBackend": False,
        "hasFrontend": False,
        "frontendFramework": None,
        "backendFramework": None,
        "recommendedDeploymentType": None,
        "envVariables": [],
        "database": None,
        "buildCommand": None,
        "startCommand": None,
        "port": None,
        "externalDatabase": {"detected": False, "provider": None, "needsRDS": False},
    }

    FRONTEND_CONFIG_FILES = {
        "next.config.js", "next.config.mjs", "next.config.ts",
        "vite.config.js", "vite.config.ts", "vite.config.mjs",
        "vue.config.js", "nuxt.config.js", "nuxt.config.ts",
        "angular.json", "svelte.config.js",
        "gatsby-config.js", "gatsby-config.ts",
        "remix.config.js", "astro.config.mjs", "astro.config.ts",
    }
    FRONTEND_DEPS = {
        "react", "react-dom", "next", "nuxt", "vue", "@vue/cli-service",
        "@angular/core", "svelte", "@sveltejs/kit", "astro", "gatsby",
        "vite", "@remix-run/react",
    }
    BACKEND_DEPS = {
        "express", "fastify", "koa", "hapi", "@nestjs/core", "@hono/node-server",
        "socket.io",
    }
    BACKEND_LANG_MARKERS = {
        "requirements.txt", "pyproject.toml", "go.mod", "Cargo.toml",
        "composer.json", "Gemfile", "pom.xml", "build.gradle",
    }
    SKIP_DIRS = {
        "node_modules", ".git", "dist", "build", "coverage", "docs",
        "scripts", "config", "public", "static", "assets",
        "tests", "test", "__tests__", "shared", "common",
        "lib", "utils", "packages", "types", ".next", ".cache",
    }

    found_frontend = None
    found_backend = None

    # First check root-level files (for single-app repos not in subdirs)
    root_files = {f.name for f in root.iterdir() if f.is_file()}
    if root_files & BACKEND_LANG_MARKERS:
        found_backend = "."
        analysis["hasBackend"] = True
        if "requirements.txt" in root_files:
            try:
                req = (root / "requirements.txt").read_text(encoding="utf-8").lower()
                if "fastapi" in req: analysis["backendFramework"] = "FastAPI"
                elif "flask" in req: analysis["backendFramework"] = "Flask"
                elif "django" in req: analysis["backendFramework"] = "Django"
            except Exception: pass
        elif "Cargo.toml" in root_files:
            analysis["backendFramework"] = "Rust"
        elif "composer.json" in root_files:
            try:
                comp = _json.loads((root / "composer.json").read_text(encoding="utf-8"))
                if "laravel/framework" in comp.get("require", {}): analysis["backendFramework"] = "Laravel"
                else: analysis["backendFramework"] = "PHP"
            except Exception: analysis["backendFramework"] = "PHP"
        elif "go.mod" in root_files:
            analysis["backendFramework"] = "Go"
        elif "Gemfile" in root_files:
            try:
                gf = (root / "Gemfile").read_text(encoding="utf-8").lower()
                if "rails" in gf: analysis["backendFramework"] = "Rails"
                else: analysis["backendFramework"] = "Ruby"
            except Exception: analysis["backendFramework"] = "Ruby"
        analysis["language"] = analysis["backendFramework"]
        analysis["framework"] = analysis["backendFramework"]
        analysis["appType"] = "backend"
        analysis["recommendedDeploymentType"] = "ecs_app"

    if "package.json" in root_files:
        try:
            pkg = _json.loads((root / "package.json").read_text(encoding="utf-8"))
            deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
            if any(fw in deps for fw in BACKEND_DEPS):
                found_backend = "."
                analysis["hasBackend"] = True
                if "express" in deps: analysis["backendFramework"] = "Express.js"
                elif "@nestjs/core" in deps: analysis["backendFramework"] = "NestJS"
                elif "fastify" in deps: analysis["backendFramework"] = "Fastify"
                analysis["language"] = "Node.js"
                analysis["framework"] = analysis["backendFramework"]
                analysis["appType"] = "backend"
                analysis["recommendedDeploymentType"] = "ecs_app"
            elif any(fw in deps for fw in FRONTEND_DEPS):
                found_frontend = "."
                analysis["hasFrontend"] = True
                if "next" in deps: analysis["frontendFramework"] = "Next.js"
                elif "react" in deps or "react-dom" in deps: analysis["frontendFramework"] = "React"
                analysis["appType"] = "frontend"
                analysis["recommendedDeploymentType"] = "static_site"
        except Exception: pass

    # Scan ALL root-level directories (for monorepo detection)
    for item in root.iterdir():
        if not item.is_dir():
            continue
        d = item.name
        if d.startswith(".") or d.lower() in SKIP_DIRS:
            continue

        dir_files = {f.name for f in item.iterdir() if f.is_file()}

        # ── Frontend detection ──────────────────────────────────────
        if not found_frontend:
            is_frontend = False
            # Check for frontend config files
            if dir_files & FRONTEND_CONFIG_FILES:
                is_frontend = True
            # Check package.json for frontend deps (also detects specific framework)
            if "package.json" in dir_files:
                try:
                    pkg = _json.loads((item / "package.json").read_text(encoding="utf-8"))
                    deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
                    if any(fw in deps for fw in FRONTEND_DEPS):
                        is_frontend = True
                    # Always detect specific frontend framework from package.json
                    if is_frontend and not analysis.get("frontendFramework"):
                        if "next" in deps:
                            analysis["frontendFramework"] = "Next.js"
                        elif "react" in deps or "react-dom" in deps:
                            analysis["frontendFramework"] = "React"
                        elif "vue" in deps or "@vue/cli-service" in deps:
                            analysis["frontendFramework"] = "Vue.js"
                        elif "@angular/core" in deps:
                            analysis["frontendFramework"] = "Angular"
                        elif "svelte" in deps or "@sveltejs/kit" in deps:
                            analysis["frontendFramework"] = "Svelte"
                        elif "astro" in deps:
                            analysis["frontendFramework"] = "Astro"
                        elif "vite" in deps:
                            analysis["frontendFramework"] = "Vite"
                except Exception:
                    pass

            if is_frontend:
                found_frontend = d
                analysis["hasFrontend"] = True
                continue

        # ── Backend detection ───────────────────────────────────────
        if not found_backend:
            is_backend = bool(dir_files & BACKEND_LANG_MARKERS)

            if not is_backend and "package.json" in dir_files:
                try:
                    pkg = _json.loads((item / "package.json").read_text(encoding="utf-8"))
                    deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
                    if any(fw in deps for fw in BACKEND_DEPS):
                        is_backend = True
                        if "express" in deps:
                            analysis["backendFramework"] = "Express.js"
                        elif "@nestjs/core" in deps:
                            analysis["backendFramework"] = "NestJS"
                        elif "fastify" in deps:
                            analysis["backendFramework"] = "Fastify"
                        elif "koa" in deps:
                            analysis["backendFramework"] = "Koa"
                        # Database detection
                        if "mongoose" in deps or "mongodb" in deps:
                            analysis["database"] = "MongoDB"
                        elif "pg" in deps or "postgres" in deps:
                            analysis["database"] = "PostgreSQL"
                        elif "@prisma/client" in deps or "prisma" in deps:
                            analysis["database"] = "Prisma (Multi-DB)"
                        # Build/start commands
                        scripts = pkg.get("scripts", {})
                        if not analysis["buildCommand"]:
                            analysis["buildCommand"] = scripts.get("build")
                        if not analysis["startCommand"]:
                            analysis["startCommand"] = scripts.get("start", "npm start")
                        # Port from start script
                        start_script = scripts.get("start", "")
                        import re as _re
                        port_match = _re.search(r'PORT.*?(\d{4})', start_script)
                        if port_match:
                            analysis["port"] = int(port_match.group(1))
                except Exception:
                    pass

            # Python backend
            if not is_backend and "requirements.txt" in dir_files:
                is_backend = True
                try:
                    req = (item / "requirements.txt").read_text(encoding="utf-8").lower()
                    if "fastapi" in req:
                        analysis["backendFramework"] = "FastAPI"
                    elif "flask" in req:
                        analysis["backendFramework"] = "Flask"
                    elif "django" in req:
                        analysis["backendFramework"] = "Django"
                except Exception:
                    pass

            # Go
            if not is_backend and "go.mod" in dir_files:
                is_backend = True
                analysis["backendFramework"] = "Go"

            # Rust
            if not is_backend and "Cargo.toml" in dir_files:
                is_backend = True
                analysis["backendFramework"] = "Rust"

            # PHP
            if not is_backend and "composer.json" in dir_files:
                is_backend = True
                try:
                    comp = _json.loads((item / "composer.json").read_text(encoding="utf-8"))
                    if "laravel/framework" in comp.get("require", {}):
                        analysis["backendFramework"] = "Laravel"
                    else:
                        analysis["backendFramework"] = "PHP"
                except Exception:
                    analysis["backendFramework"] = "PHP"

            # Ruby
            if not is_backend and "Gemfile" in dir_files:
                is_backend = True
                try:
                    gf = (item / "Gemfile").read_text(encoding="utf-8").lower()
                    if "rails" in gf:
                        analysis["backendFramework"] = "Rails"
                    else:
                        analysis["backendFramework"] = "Ruby"
                except Exception:
                    analysis["backendFramework"] = "Ruby"

            if is_backend:
                found_backend = d
                analysis["hasBackend"] = True
                analysis["apiRoutes"] = True

    # ── Determine monorepo structure ────────────────────────────────
    if found_frontend and found_backend:
        analysis["isMonorepo"] = True
        analysis["monorepoStructure"] = {
            "frontend": found_frontend,
            "backend": found_backend,
        }
        analysis["appType"] = "fullstack"
        analysis["recommendedDeploymentType"] = "ecs_app"
        analysis["framework"] = analysis.get("backendFramework") or analysis.get("frontendFramework")
        logger.info(f"  ✓ Monorepo detected: frontend={found_frontend}, backend={found_backend}")
    elif found_frontend:
        analysis["appType"] = "frontend"
        analysis["framework"] = analysis.get("frontendFramework")
        analysis["recommendedDeploymentType"] = "static_site"
    elif found_backend:
        analysis["appType"] = "api"
        analysis["framework"] = analysis.get("backendFramework")
        analysis["recommendedDeploymentType"] = "ecs_app"
    else:
        # Check if root itself is an app
        root_pkg = root / "package.json"
        if root_pkg.exists():
            try:
                pkg = _json.loads(root_pkg.read_text(encoding="utf-8"))
                deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
                if any(fw in deps for fw in FRONTEND_DEPS | BACKEND_DEPS):
                    analysis["framework"] = "Node.js"
                    analysis["recommendedDeploymentType"] = "ecs_app"
            except Exception:
                pass
        analysis["appType"] = analysis.get("appType") or "unknown"
        analysis["recommendedDeploymentType"] = analysis.get("recommendedDeploymentType") or "ecs_app"

    # ── Detect external database from .env files ───────────────────
    for env_file in root.rglob(".env*"):
        if env_file.name in (".gitignore", ".env.production", ".env.development"):
            continue
        try:
            content = env_file.read_text(encoding="utf-8", errors="ignore")
            for line in content.splitlines():
                line = line.strip()
                if "=" not in line or line.startswith("#"):
                    continue
                key, _, value = line.partition("=")
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if "mongodb" in value.lower():
                    analysis["externalDatabase"] = {"detected": True, "provider": "MongoDB Atlas", "needsRDS": False}
                    if not analysis["database"]:
                        analysis["database"] = "MongoDB"
                elif "supabase" in value.lower():
                    analysis["externalDatabase"] = {"detected": True, "provider": "Supabase", "needsRDS": False}
                elif "neon" in value.lower():
                    analysis["externalDatabase"] = {"detected": True, "provider": "Neon", "needsRDS": False}
        except Exception:
            pass

    return analysis


# ── Step 3: Local env var scan on cloned repo ──────────────────────────
async def scan_local_env_vars(source_dir: str, component_path: Optional[str] = None) -> List[str]:
    log_section("STEP 3: Local Env Var Scan (Defense in Depth)")

    from agents.build_agent import BuildAgent

    scanned = BuildAgent._scan_local_source_for_env_vars(source_dir, component_path)
    logger.info(f"Local scan found {len(scanned)} env vars: {scanned}")
    return scanned


# ── Step 4: Resolve env vars with EnvResolver ─────────────────────────
async def resolve_env_vars(
    analysis: Dict[str, Any],
    local_scanned: List[str],
) -> Dict[str, Dict[str, str]]:
    log_section("STEP 4: Environment Variable Resolution")

    from api.core.services.env_resolver import EnvResolver

    resolver = EnvResolver()

    # Get scanned var names from analysis + local scan
    analysis_scanned = []
    if analysis.get("scannedEnvVars"):
        analysis_scanned = [v["name"] if isinstance(v, dict) else v for v in analysis["scannedEnvVars"]]
    all_scanned = list(set(analysis_scanned + local_scanned))

    logger.info(f"Combined scanned env vars ({len(all_scanned)}): {all_scanned}")

    # Resolve for backend
    backend_env = resolver.resolve_build_env(
        component_id="backend",
        component_type="backend",
        system_env={
            "PORT": "5000",
            "NODE_ENV": "production",
            **BACKEND_ENV,
        },
        user_env=BACKEND_ENV,
        repo_defaults={},
        scanned_env_vars=all_scanned,
    )
    log_dict("Backend resolved env", backend_env)

    # Resolve for frontend (will get API_BASE_URL mapped to correct var)
    frontend_env = resolver.resolve_build_env(
        component_id="frontend",
        component_type="frontend",
        system_env={"API_BASE_URL": "http://PLACEHOLDER_BACKEND_URL"},
        user_env={},
        repo_defaults={},
        scanned_env_vars=all_scanned,
    )
    log_dict("Frontend resolved env", frontend_env)

    # Generate fullstack env linking
    fullstack_env = resolver.generate_fullstack_env(
        backend_url="http://PLACEHOLDER_BACKEND_URL",
        frontend_url="http://PLACEHOLDER_FRONTEND_URL",
        user_env=BACKEND_ENV,
        scanned_env_vars=all_scanned,
    )
    log_dict("Fullstack auto-linked env", fullstack_env)

    report = resolver.get_resolution_report()
    log_dict("Resolution report", report)

    return {
        "backend_env": backend_env,
        "frontend_env": frontend_env,
        "fullstack_env": fullstack_env,
        "all_scanned": all_scanned,
    }


# ── Step 5: Classify repo mode ─────────────────────────────────────────
async def classify_repo(analysis: Dict[str, Any]) -> Dict[str, Any]:
    log_section("STEP 5: Repository Classification")

    from api.core.services.repo_classifier import RepoClassifier

    result = RepoClassifier.classify_from_analysis(analysis)

    logger.info(f"Repo mode: {result.repo_mode.value}")
    logger.info(f"Is fullstack coupled: {result.is_fullstack_coupled}")
    for comp in result.components:
        logger.info(f"  Component: {comp.component_id} | type={comp.component_type.value} | "
                     f"framework={comp.framework} | path={comp.path}")

    return {
        "mode": result.repo_mode.value,
        "is_fullstack_coupled": result.is_fullstack_coupled,
        "components": [c.to_dict() for c in result.components],
    }


# ── Step 6: Run full deployment pipeline ──────────────────────────────
async def run_deployment(
    analysis: Dict[str, Any],
    env_resolution: Dict[str, Any],
    repo_classification: Dict[str, Any],
    source_dir: str,
) -> Dict[str, Any]:
    log_section("STEP 6: Deployment Pipeline")

    # Initialize Firebase (needed by deployment_service)
    try:
        from api.core.database.firebase import initialize_app
        initialize_app()
        logger.info("✓ Firebase initialized")
    except Exception as e:
        logger.warning(f"Firebase init failed (will use mock): {e}")

    # Check if we have AWS credentials
    has_aws = bool(os.getenv("AWS_ACCESS_KEY_ID") or os.getenv("AWS_PROFILE"))
    if not has_aws:
        logger.warning("No AWS credentials detected — running in DRY-RUN mode")
        return await dry_run_deployment(analysis, env_resolution, repo_classification, source_dir)

    # Real deployment
    from api.core.services.deployment_service import DeploymentService
    from api.core.services.aws_account_service import AWSAccountService

    # Get or create user + app records in Firestore
    user_id, app_id = await ensure_firestore_records(analysis)

    # Build deployment config
    deployment_config = build_deployment_config(analysis, env_resolution, BACKEND_ENV)

    # Determine if fullstack or single
    is_fullstack = repo_classification["mode"] == "fullstack_coupled"

    if is_fullstack:
        logger.info("Detected FULLSTACK_COUPLED — using FullStackOrchestrator")
        return await run_fullstack_deployment(
            user_id=user_id,
            app_id=app_id,
            analysis=analysis,
            repo_classification=repo_classification,
            deployment_config=deployment_config,
        )
    else:
        logger.info(f"Detected {repo_classification['mode']} — using standard DeploymentService")
        service = DeploymentService()
        result = await service.deploy_application(
            user_id=user_id,
            app_id=app_id,
            deployment_config=deployment_config,
            status_callback=status_callback,
            pre_approved=True,
        )
        log_dict("Deployment result", result)
        return result


async def dry_run_deployment(
    analysis: Dict[str, Any],
    env_resolution: Dict[str, Any],
    repo_classification: Dict[str, Any],
    source_dir: str,
) -> Dict[str, Any]:
    """Simulate the deployment pipeline without AWS credentials."""
    logger.info("═══ DRY-RUN MODE ═══")
    logger.info("Set AWS_ACCESS_KEY_ID + AWS_SECRET_ACCESS_KEY for real deployment\n")

    is_fullstack = repo_classification.get("is_fullstack_coupled") or repo_classification["mode"] == "fullstack_coupled"
    components = repo_classification.get("components", [])

    # ── Show Dockerfile that would be generated ────────────────────────
    logger.info("── Dockerfile Preview ──")
    try:
        from agents.build_agent import BuildAgent
        build_agent = BuildAgent()

        for comp in components:
            comp_path = comp.get("path", "")
            comp_type = comp.get("type", "backend")
            framework = comp.get("framework", analysis.get("framework", "unknown"))
            port = comp.get("port") or analysis.get("port", 3000)

            build_dir = Path(source_dir) / comp_path if comp_path else Path(source_dir)
            if not build_dir.exists():
                build_dir = Path(source_dir)

            logger.info(f"\n  Component: {comp.get('id', comp_path)} ({comp_type})")
            logger.info(f"  Framework: {framework} | Port: {port}")

            dockerfile_path = build_dir / "Dockerfile"
            if dockerfile_path.exists():
                logger.info("  Existing repo Dockerfile detected (final build Dockerfile is still AI-resolved at runtime)")
                lines = dockerfile_path.read_text(encoding="utf-8").strip().split("\n")
                for line in lines[:30]:
                    logger.info(f"    {line}")
                if len(lines) > 30:
                    logger.info(f"    ... ({len(lines) - 30} more lines)")
            else:
                logger.info("  No static Dockerfile preview. Final Dockerfile is resolved by the AI build planner during execution.")

    except Exception as e:
        logger.warning(f"Could not preview Dockerfile: {e}")

    # ── Simulate what each agent would do ──────────────────────────────
    phases = []
    if is_fullstack:
        phases = [
            ("infrastructure_agent", "Provision ECS cluster + ALB + ECR + IAM role + SG for backend"),
            ("build_agent", "Clone repo, generate Dockerfile for backend, build & push to ECR"),
            ("build_agent", "Register ECS task definition with env vars, create service"),
            ("fullstack_orchestrator", "Discover backend URL from ALB DNS"),
            ("infrastructure_agent", "Provision S3 bucket + CloudFront for frontend"),
            ("build_agent", "Build frontend with API_BASE_URL injected, upload to S3, invalidate CF"),
            ("fullstack_orchestrator", "Update backend CORS env vars with frontend CloudFront URL"),
            ("fullstack_orchestrator", "Re-deploy backend with CORS_FRONTEND_URL"),
            ("fullstack_orchestrator", "Health check both components"),
        ]
    else:
        dep_type = analysis.get("recommendedDeploymentType", "ecs_app")
        if dep_type == "static_site":
            phases = [
                ("infrastructure_agent", "Provision S3 bucket + CloudFront distribution"),
                ("build_agent", "Build static site, upload to S3, invalidate CloudFront"),
                ("monitoring_agent", "Setup CloudWatch alarms"),
            ]
        else:
            phases = [
                ("infrastructure_agent", "Provision ECS cluster + ALB + ECR + IAM roles + SG"),
                ("build_agent", "Generate Dockerfile, build Docker image, push to ECR"),
                ("build_agent", "Register ECS task definition with env vars, update service"),
                ("monitoring_agent", "Setup CloudWatch alarms + dashboard"),
            ]

    logger.info("\n── Pipeline Phases ──")
    for i, (agent, desc) in enumerate(phases, 1):
        logger.info(f"  Phase {i}: [{agent}] {desc}")

    # ── Show env vars that would be injected ───────────────────────────
    logger.info("\n── Env Vars That Would Be Injected ──")
    for comp_env_name, comp_env in [
        ("Backend", env_resolution["backend_env"]),
        ("Frontend", env_resolution["frontend_env"]),
    ]:
        logger.info(f"\n  {comp_env_name}:")
        for k, v in comp_env.items():
            # Mask secrets
            if any(s in k.upper() for s in ("SECRET", "KEY", "PASSWORD", "TOKEN", "CLOUDINARY_SECRET")):
                v = "***" + v[-4:] if len(str(v)) > 4 else "***"
            logger.info(f"    {k}={v}")

    # ── Show fullstack auto-linking ────────────────────────────────────
    if is_fullstack:
        logger.info("\n── Fullstack Auto-Linked Env Vars ──")
        for comp_name, comp_env in env_resolution["fullstack_env"].items():
            logger.info(f"  {comp_name}:")
            for k, v in comp_env.items():
                logger.info(f"    {k}={v}")

        # Show the env var mapping logic
        scanned = env_resolution.get("all_scanned", [])
        from api.core.services.env_resolver import EnvResolver
        resolver = EnvResolver()
        api_var = resolver._find_api_url_var(scanned)
        cors_var = resolver._find_cors_var(scanned)
        logger.info(f"\n  API URL var detected in code: {api_var or '(none — will use framework fallback)'}")
        logger.info(f"  CORS var detected in code: {cors_var or '(none — will use CORS_ALLOWED_ORIGINS)'}")

    # ── Show what would be written to Firestore ────────────────────────
    logger.info("\n── Firestore Records That Would Be Created ──")
    logger.info(f"  users/{{user_id}}: email, aws_account_id, displayName")
    logger.info(f"  applications/{{app_id}}: name={REPO}, codeAnalysis, environment_variables")
    logger.info(f"  deployments/{{deployment_id}}: status, componentRuns, envResolutionReport, healthReport")

    return {
        "status": "dry_run",
        "mode": repo_classification["mode"],
        "is_fullstack_coupled": is_fullstack,
        "components": components,
        "deployment_type": analysis.get("recommendedDeploymentType"),
        "phases": [{"agent": a, "description": d} for a, d in phases],
        "env_resolution": {
            "backend_env_count": len(env_resolution["backend_env"]),
            "frontend_env_count": len(env_resolution["frontend_env"]),
            "scanned_vars": env_resolution["all_scanned"],
        },
    }


async def run_fullstack_deployment(
    user_id: str,
    app_id: str,
    analysis: Dict[str, Any],
    repo_classification: Dict[str, Any],
    deployment_config: Dict[str, Any],
) -> Dict[str, Any]:
    """Run the fullstack orchestrator for coupled frontend/backend."""
    from api.core.services.deployment_service import DeploymentService
    from api.core.services.fullstack_orchestrator import FullStackOrchestrator
    from api.core.services.env_resolver import EnvResolver

    service = DeploymentService()
    env_resolver = EnvResolver()
    orchestrator = FullStackOrchestrator(
        deployment_service=service,
        env_resolver=env_resolver,
    )

    components = repo_classification.get("components", [])
    if len(components) < 2:
        logger.error(f"Fullstack needs 2+ components, found {len(components)}")
        return {"status": "failed", "error": "Not enough components for fullstack"}

    result = await orchestrator.deploy_fullstack(
        user_id=user_id,
        app_id=app_id,
        components=components,
        deployment_config=deployment_config,
        status_callback=status_callback,
        pre_approved=True,  # Pipeline runs are pre-approved
    )

    log_dict("Fullstack deployment result", result)
    return result


async def ensure_firestore_records(analysis: Dict[str, Any]) -> tuple:
    """Create or get user + app records in Firestore for the pipeline."""
    from api.core.database.firebase import initialize_store

    db = initialize_store()

    # Use CLI-provided or fixed user ID, or find existing user
    user_id = FIXED_USER_ID or os.getenv("PIPELINE_USER_ID")
    if not user_id:
        # Find a user that already has an AWS account
        users = list(db.collection("users").limit(20).stream())
        for u in users:
            ud = u.to_dict()
            if ud.get("aws_account_id"):
                user_id = u.id
                logger.info(f"  Using existing user: {user_id} (aws_account={ud['aws_account_id']})")
                break

    if not user_id:
        # No user with AWS account — create one
        user_id = f"pipeline-user-{uuid.uuid4()[:8]}"
        from api.core.services.aws_account_service import AWSAccountService
        account_service = AWSAccountService()
        account_result = await account_service.create_user_account(user_id, "pipeline@opsynth.dev")
        user_ref = db.collection("users").document(user_id)
        user_ref.set({
            "email": "pipeline@opsynth.dev",
            "displayName": "Pipeline Runner",
            "aws_account_id": account_result.get("account_id"),
            "aws_account_email": account_result.get("email"),
            "aws_account_name": account_result.get("account_name"),
            "createdAt": datetime.utcnow().isoformat(),
        })
        logger.info(f"  ✓ Created new user: {user_id} (aws_account={account_result.get('account_id')})")

    # Create or update app record with full analysis + sourceRepo
    app_id = FIXED_APP_ID or os.getenv("PIPELINE_APP_ID")
    if not app_id:
        # Check if an app for this repo already exists
        apps = list(db.collection("applications")
                    .where("user_id", "==", user_id)
                    .where("github_url", "==", GITHUB_URL)
                    .limit(1).stream())
        if apps:
            app_id = apps[0].id
            logger.info(f"  Using existing app: {app_id}")
        else:
            app_id = str(uuid.uuid4())

    env_list = [
        {"key": k, "value": v, "is_secret": any(s in k.upper() for s in ("SECRET", "KEY", "PASSWORD"))}
        for k, v in BACKEND_ENV.items()
    ]

    # Add deployableComponents to analysis so deployment_service can find component data
    if analysis.get("isMonorepo") and analysis.get("monorepoStructure"):
        ms = analysis["monorepoStructure"]
        components_for_analysis = []
        fe_path = ms.get("frontend", "")
        be_path = ms.get("backend", "")
        if fe_path:
            components_for_analysis.append({
                "id": fe_path,
                "name": f"{fe_path}-{(analysis.get('frontendFramework') or 'frontend').lower()}",
                "path": fe_path,
                "type": "frontend",
                "framework": analysis.get("frontendFramework", "Unknown"),
                "recommendedDeploymentType": "static_site" if analysis.get("frontendFramework") not in ("Next.js",) else "ecs_app",
            })
        if be_path:
            components_for_analysis.append({
                "id": be_path,
                "name": f"{be_path}-{(analysis.get('backendFramework') or 'backend').lower()}",
                "path": be_path,
                "type": "backend",
                "framework": analysis.get("backendFramework", "Unknown"),
                "recommendedDeploymentType": "ecs_app",
            })
        analysis["deployableComponents"] = components_for_analysis

    app_data = {
        "user_id": user_id,
        "name": REPO,
        "github_url": GITHUB_URL,
        "sourceRepo": {
            "url": GITHUB_URL,
            "owner": OWNER,
            "repo": REPO,
            "branch": BRANCH,
        },
        "codeAnalysis": analysis,
        "environment_variables": env_list,
        "createdAt": datetime.utcnow().isoformat(),
    }

    app_ref = db.collection("applications").document(app_id)
    if not app_ref.get().exists:
        app_ref.set(app_data)
        logger.info(f"  ✓ Created app record: {app_id}")
    else:
        app_ref.update({
            "codeAnalysis": analysis,
            "sourceRepo": app_data["sourceRepo"],
            "environment_variables": env_list,
        })
        logger.info(f"  ✓ Updated app record: {app_id}")

    return user_id, app_id


def build_deployment_config(
    analysis: Dict[str, Any],
    env_resolution: Dict[str, Any],
    user_env: Dict[str, str],
) -> Dict[str, Any]:
    """Build deployment_config dict that the pipeline expects."""
    # Extract scanned env vars per component from the resolution report
    scanned_env_vars = {}
    report = env_resolution.get("report", {})
    for comp_key in ("frontend", "backend"):
        comp_report = report.get(comp_key, {})
        if comp_report.get("scanned_env_vars"):
            # Map component key to component ID
            scanned_env_vars[comp_key] = comp_report["scanned_env_vars"]

    return {
        "type": analysis.get("recommendedDeploymentType", "auto"),
        "env_vars": user_env,
        "analysis": analysis,
        "repo_env": {},
        "scanned_env_vars": scanned_env_vars,
        "env_resolution_report": env_resolution.get("report", {}),
    }


# ── Main orchestrator ──────────────────────────────────────────────────
async def main():
    log_section("FULLSTACK PIPELINE RUNNER")
    logger.info(f"Repo: {GITHUB_URL}")
    logger.info(f"Branch: {BRANCH}")
    logger.info(f"Log file: {LOG_FILE}")
    logger.info(f"Timestamp: {TIMESTAMP}")

    source_dir = None
    try:
        # Step 1: Clone
        source_dir = await clone_repo()

        # Step 2: Code analysis (GitHub API with local fallback)
        analysis = await run_code_analysis(source_dir)

        # Step 3: Local env var scan on cloned repo
        # Use component paths from repo classification (more reliable than monorepoStructure)
        components = []  # will be populated after step 5, but we can pre-scan
        if analysis.get("isMonorepo") and analysis.get("monorepoStructure"):
            ms = analysis["monorepoStructure"]
            local_scanned = []
            for role, path in ms.items():
                if path and path != ".":
                    role_vars = await scan_local_env_vars(source_dir, path)
                    local_scanned.extend(role_vars)
                    logger.info(f"  {role} ({path}): found {len(role_vars)} vars")
                else:
                    role_vars = await scan_local_env_vars(source_dir)
                    local_scanned.extend(role_vars)
            local_scanned = list(set(local_scanned))
        else:
            local_scanned = await scan_local_env_vars(source_dir)

        # Step 4: Resolve env vars
        env_resolution = await resolve_env_vars(analysis, local_scanned)

        # Step 5: Classify repo
        repo_classification = await classify_repo(analysis)

        # Step 6: Run deployment
        result = await run_deployment(analysis, env_resolution, repo_classification, source_dir)

        # ── Final summary ──────────────────────────────────────────────
        log_section("PIPELINE COMPLETE")
        logger.info(f"Status: {result.get('status', 'unknown')}")
        if result.get("url"):
            logger.info(f"URL: {result['url']}")
        if result.get("backend_url"):
            logger.info(f"Backend URL: {result['backend_url']}")
        if result.get("frontend_url"):
            logger.info(f"Frontend URL: {result['frontend_url']}")
        if result.get("error"):
            logger.error(f"Error: {result['error']}")

        # Write result JSON
        result_file = LOG_DIR / f"result_{TIMESTAMP}.json"
        with open(result_file, "w") as f:
            json.dump(result, f, indent=2, default=str)
        logger.info(f"Full result saved to: {result_file}")

        return result

    except Exception as e:
        logger.error(f"Pipeline failed: {e}", exc_info=True)
        return {"status": "failed", "error": str(e)}

    finally:
        if source_dir and os.path.exists(source_dir):
            shutil.rmtree(source_dir, ignore_errors=True)
            logger.info(f"Cleaned up temp dir: {source_dir}")


if __name__ == "__main__":
    # Ensure env vars are set
    if not os.getenv("OPENROUTER_API_KEY"):
        os.environ["OPENROUTER_API_KEY"] = OPENROUTER_API_KEY
    if not os.getenv("AWS_DEFAULT_REGION") and not os.getenv("AWS_REGION"):
        os.environ["AWS_DEFAULT_REGION"] = os.getenv("AWS_DEFAULT_REGION", "us-east-1")
        os.environ["AWS_REGION"] = "us-east-1"

    result = asyncio.run(main())
    sys.exit(0 if result.get("status") != "failed" else 1)
