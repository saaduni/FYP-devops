"""
Repository Mode Classifier — Deterministic classification of repo structure.

Outputs one of:
  single_app          – one deployable component at root
  fullstack_coupled   – exactly one frontend dir + one backend dir that call each other
  monorepo_multi_app  – 3+ standalone deployable apps (Turborepo, Nx, etc.)
  ambiguous           – conflicting signals, needs human review

Uses ONLY hard signals (directory names, package.json contents, config files).
No LLM calls — fully deterministic: same repo + same files = same result.
"""

from __future__ import annotations

import json
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple


# ---------------------------------------------------------------------------
# Public types
# ---------------------------------------------------------------------------

class RepoMode(str, Enum):
    SINGLE_APP = "single_app"
    FULLSTACK_COUPLED = "fullstack_coupled"
    MONOREPO_MULTI_APP = "monorepo_multi_app"
    AMBIGUOUS = "ambiguous"


class ComponentType(str, Enum):
    FRONTEND = "frontend"
    BACKEND = "backend"
    FULLSTACK = "fullstack"
    MOBILE = "mobile"
    UNKNOWN = "unknown"


class DetectedComponent:
    """A deployable component detected inside a repository."""

    def __init__(
        self,
        component_id: str,
        path: str,
        component_type: ComponentType,
        framework: str,
        confidence: str = "medium",
        has_api: bool = False,
        has_database: bool = False,
        build_command: Optional[str] = None,
        start_command: Optional[str] = None,
        port: Optional[int] = None,
    ):
        self.component_id = component_id
        self.path = path
        self.component_type = component_type
        self.framework = framework
        self.confidence = confidence
        self.has_api = has_api
        self.has_database = has_database
        self.build_command = build_command
        self.start_command = start_command
        self.port = port

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.component_id,
            "path": self.path,
            "type": self.component_type.value,
            "framework": self.framework,
            "confidence": self.confidence,
            "hasApi": self.has_api,
            "hasDatabase": self.has_database,
            "buildCommand": self.build_command,
            "startCommand": self.start_command,
            "port": self.port,
        }


class ClassificationResult:
    """Full classification result for a repository."""

    def __init__(
        self,
        repo_mode: RepoMode,
        components: List[DetectedComponent],
        reasoning: str,
        is_fullstack_coupled: bool = False,
    ):
        self.repo_mode = repo_mode
        self.components = components
        self.reasoning = reasoning
        self.is_fullstack_coupled = is_fullstack_coupled

    def to_dict(self) -> Dict[str, Any]:
        return {
            "repo_mode": self.repo_mode.value,
            "components": [c.to_dict() for c in self.components],
            "reasoning": self.reasoning,
            "is_fullstack_coupled": self.is_fullstack_coupled,
        }


# ---------------------------------------------------------------------------
# Signal constants
# ---------------------------------------------------------------------------

FRONTEND_DIR_NAMES = {"frontend", "client", "web", "ui", "apps/web", "apps/client"}
BACKEND_DIR_NAMES = {"backend", "server", "api", "apps/api", "apps/server"}

FRONTEND_FRAMEWORKS = {
    "react", "react-dom", "next", "nuxt", "vue", "@vue/cli-service",
    "@angular/core", "svelte", "@sveltejs/kit", "astro", "gatsby",
    "vite", "@remix-run/react",
}
BACKEND_FRAMEWORKS = {
    "express", "fastify", "koa", "hapi", "@nestjs/core", "@hono/node-server",
    "django", "flask", "fastapi", "sanic", "tornado", "starlette",
    "gin", "echo", "fiber", "actix", "rocket", "axum",
    "rails", "sinatra", "spring-boot", "laravel", "symfony",
}

SHARED_DIR_NAMES = {"shared", "common", "utils", "lib", "packages", "libs", "components", "ui-kit", "config", "types"}

MONOREPO_TOOL_MARKERS = {"turbo.json", "nx.json", "lerna.json"}

# Files that indicate a runnable service
SERVICE_ENTRY_FILES = {
    "server.js", "app.js", "index.js",
    "main.py", "app.py", "manage.py",
    "main.go", "app.go",
    "src/main.rs", "main.rs",
    "artisan", "index.php",
    "config.ru",
}

# Frontend config files that indicate a frontend build tool
FRONTEND_CONFIG_FILES = {
    "vite.config.js", "vite.config.ts", "vite.config.mjs",
    "webpack.config.js", "webpack.config.ts",
    "next.config.js", "next.config.mjs", "next.config.ts",
    "nuxt.config.ts", "nuxt.config.js",
    "svelte.config.js", "svelte.config.ts",
    "astro.config.mjs", "astro.config.js",
    "gatsby-config.js", "gatsby-config.ts",
    "angular.json",
    "tsconfig.json",  # could be frontend or backend, used as supporting signal
}


# ---------------------------------------------------------------------------
# Classifier
# ---------------------------------------------------------------------------

class RepoClassifier:
    """
    Deterministic repository classifier.

    Usage:
        result = RepoClassifier.classify_from_structure(
            root_structure=[{"name": "frontend", "type": "dir"}, ...],
            subdirectories={"frontend": [...], "backend": [...]},
            package_jsons={"frontend": {...}, "backend": {...}},
        )
    """

    @staticmethod
    def classify_from_structure(
        root_structure: List[Dict[str, str]],
        subdirectories: Dict[str, List[Dict[str, str]]],
        package_jsons: Optional[Dict[str, Dict[str, Any]]] = None,
        root_package_json: Optional[Dict[str, Any]] = None,
    ) -> ClassificationResult:
        """
        Classify a repository from its directory structure and package.json contents.

        Args:
            root_structure: List of {"name": str, "type": "dir"|"file"} at root
            subdirectories: Map of dir_name -> list of {"name": str, "type": str}
            package_jsons: Map of dir_name -> parsed package.json dict (optional)
            root_package_json: Parsed root package.json (optional)

        Returns:
            ClassificationResult with repo_mode and detected components
        """
        package_jsons = package_jsons or {}
        root_dirs = {item["name"] for item in root_structure if item.get("type") == "dir"}
        root_files = {item["name"] for item in root_structure if item.get("type") == "file"}

        # Step 1: Detect monorepo tool markers
        has_monorepo_tool = bool(root_files.intersection(MONOREPO_TOOL_MARKERS))

        # Step 2: Identify candidate app directories
        frontend_dirs = _find_frontend_dirs(root_dirs, subdirectories, package_jsons)
        backend_dirs = _find_backend_dirs(root_dirs, subdirectories, package_jsons)

        # Step 3: Filter out shared/utility dirs
        frontend_dirs = {d for d in frontend_dirs if d.lower() not in SHARED_DIR_NAMES}
        backend_dirs = {d for d in backend_dirs if d.lower() not in SHARED_DIR_NAMES}

        # Step 4: Build component list
        components: List[DetectedComponent] = []

        for fd in frontend_dirs:
            pkg = package_jsons.get(fd, {})
            components.append(_build_component(fd, ComponentType.FRONTEND, pkg, subdirectories.get(fd, [])))

        for bd in backend_dirs:
            pkg = package_jsons.get(bd, {})
            components.append(_build_component(bd, ComponentType.BACKEND, pkg, subdirectories.get(bd, [])))

        # Step 5: Check if root itself is a standalone app
        root_is_app = _root_is_standalone_app(root_files, root_dirs, root_package_json, subdirectories)
        if root_is_app and not frontend_dirs and not backend_dirs:
            # Single app at root level
            pkg = root_package_json or {}
            components.append(_build_component(".", ComponentType.FULLSTACK, pkg, root_structure))
            return ClassificationResult(
                repo_mode=RepoMode.SINGLE_APP,
                components=components,
                reasoning="Root directory is a standalone deployable application with no separate frontend/backend dirs.",
            )

        # Step 6: Apply classification rules
        num_frontend = len(frontend_dirs)
        num_backend = len(backend_dirs)

        # Rule: Fullstack coupled — exactly 1 frontend + 1 backend
        if num_frontend == 1 and num_backend == 1:
            fe_dir = next(iter(frontend_dirs))
            be_dir = next(iter(backend_dirs))

            # Verify they actually call each other (API calls in frontend, runnable backend)
            fe_calls_api = _dir_has_api_calls(fe_dir, package_jsons.get(fe_dir), subdirectories.get(fe_dir, []))
            be_is_runnable = _dir_is_runnable_service(be_dir, package_jsons.get(be_dir), subdirectories.get(be_dir, []))

            if fe_calls_api and be_is_runnable:
                # Check no shared root deploy target
                has_root_deploy = _has_root_deploy_config(root_files, root_package_json)
                if not has_root_deploy:
                    return ClassificationResult(
                        repo_mode=RepoMode.FULLSTACK_COUPLED,
                        components=components,
                        reasoning=f"Coupled full-stack: frontend '{fe_dir}' calls API, backend '{be_dir}' is runnable, no root deploy config.",
                        is_fullstack_coupled=True,
                    )

        # Rule: Monorepo multi-app — 3+ standalone apps OR monorepo tool + 2+ apps
        total_apps = num_frontend + num_backend
        if total_apps >= 3 or (has_monorepo_tool and total_apps >= 2):
            return ClassificationResult(
                repo_mode=RepoMode.MONOREPO_MULTI_APP,
                components=components,
                reasoning=f"Monorepo with {total_apps} standalone apps (monorepo_tool={has_monorepo_tool}).",
            )

        # Rule: Fullstack coupled (relaxed) — 1 frontend + 1 backend even without API proof
        if num_frontend == 1 and num_backend == 1:
            return ClassificationResult(
                repo_mode=RepoMode.FULLSTACK_COUPLED,
                components=components,
                reasoning=f"Likely coupled full-stack: 1 frontend ({next(iter(frontend_dirs))}) + 1 backend ({next(iter(backend_dirs))}). API linkage not confirmed but structure suggests coupling.",
                is_fullstack_coupled=True,
            )

        # Rule: Single app — only one component detected
        if total_apps == 1:
            return ClassificationResult(
                repo_mode=RepoMode.SINGLE_APP,
                components=components,
                reasoning="Only one deployable component detected.",
            )

        # Rule: Two components of same type (e.g., 2 frontends, 0 backends)
        if total_apps == 2 and (num_frontend == 2 or num_backend == 2):
            return ClassificationResult(
                repo_mode=RepoMode.MONOREPO_MULTI_APP,
                components=components,
                reasoning=f"Two {('frontend' if num_frontend == 2 else 'backend')} apps — treating as monorepo.",
            )

        # Fallback: ambiguous
        return ClassificationResult(
            repo_mode=RepoMode.AMBIGUOUS,
            components=components,
            reasoning=f"Could not classify: {num_frontend} frontend dirs, {num_backend} backend dirs. Needs human review.",
        )

    @staticmethod
    def classify_from_analysis(code_analysis: Dict[str, Any]) -> ClassificationResult:
        """
        Classify from an existing AI code analysis result (stored in Firestore).

        This is a convenience method that extracts structure signals from the
        analysis dict and delegates to classify_from_structure.
        """
        structure = code_analysis.get("structure", {})
        root_structure = structure.get("root_structure", [])
        subdirectories = structure.get("subdirectories", {})
        package_jsons = structure.get("package_jsons", {})
        root_package_json = code_analysis.get("packageJson")

        # If the analysis already has structure info, use it directly
        if root_structure:
            return RepoClassifier.classify_from_structure(
                root_structure=root_structure,
                subdirectories=subdirectories,
                package_jsons=package_jsons,
                root_package_json=root_package_json,
            )

        # Otherwise, try to infer from top-level analysis fields
        components: List[DetectedComponent] = []
        framework_raw = code_analysis.get("framework")
        framework = (framework_raw or "").lower()
        is_monorepo = code_analysis.get("isMonorepo", False)
        standalone_apps = code_analysis.get("standaloneApps", [])

        # Detect fullstack from hasFrontend/hasBackend fields (populated by heuristics)
        has_frontend = code_analysis.get("hasFrontend", False)
        has_backend = code_analysis.get("hasBackend", False)
        frontend_framework = code_analysis.get("frontendFramework") or ""
        backend_framework = code_analysis.get("backendFramework") or ""
        app_type = code_analysis.get("appType", "")

        # If analysis says fullstack or we detect both frontend + backend
        if has_frontend and has_backend:
            # Use actual paths from monorepoStructure (discovered by code_analyzer),
            # not hardcoded guesses. monorepoStructure = {"frontend": "client", "backend": "server"}
            mono = code_analysis.get("monorepoStructure") or {}
            fe_path = mono.get("frontend") or code_analysis.get("frontendPath") or code_analysis.get("frontendDir") or "frontend"
            be_path = mono.get("backend") or code_analysis.get("backendPath") or code_analysis.get("backendDir") or "backend"
            fe_comp = DetectedComponent(
                component_id=fe_path,
                path=fe_path,
                component_type=ComponentType.FRONTEND,
                framework=frontend_framework or framework,
                confidence="medium",
                has_api=False,
            )
            be_comp = DetectedComponent(
                component_id=be_path,
                path=be_path,
                component_type=ComponentType.BACKEND,
                framework=backend_framework or framework,
                confidence="medium",
                has_api=True,
                has_database=bool(code_analysis.get("database")),
            )
            return ClassificationResult(
                repo_mode=RepoMode.FULLSTACK_COUPLED,
                components=[fe_comp, be_comp],
                reasoning="From analysis: frontend + backend detected in repository.",
                is_fullstack_coupled=True,
            )

        if standalone_apps:
            for app in standalone_apps:
                app_type_str = app.get("type", "unknown")
                try:
                    comp_type = ComponentType(app_type_str)
                except ValueError:
                    comp_type = ComponentType.UNKNOWN
                components.append(DetectedComponent(
                    component_id=app.get("id", app.get("path", "unknown")),
                    path=app.get("path", ""),
                    component_type=comp_type,
                    framework=app.get("framework", ""),
                    confidence=app.get("confidence", "medium"),
                    has_api=app.get("hasApi", False),
                    has_database=app.get("hasDatabase", False),
                ))

            fe_count = sum(1 for c in components if c.component_type == ComponentType.FRONTEND)
            be_count = sum(1 for c in components if c.component_type == ComponentType.BACKEND)

            if fe_count == 1 and be_count == 1:
                return ClassificationResult(
                    repo_mode=RepoMode.FULLSTACK_COUPLED,
                    components=components,
                    reasoning="From analysis: 1 frontend + 1 backend detected.",
                    is_fullstack_coupled=True,
                )
            if len(components) >= 3:
                return ClassificationResult(
                    repo_mode=RepoMode.MONOREPO_MULTI_APP,
                    components=components,
                    reasoning=f"From analysis: {len(components)} standalone apps.",
                )

        # Single app fallback
        return ClassificationResult(
            repo_mode=RepoMode.SINGLE_APP,
            components=components or [DetectedComponent(
                component_id="root",
                path=".",
                component_type=ComponentType.FULLSTACK,
                framework=framework,
                confidence="low",
            )],
            reasoning="From analysis: appears to be a single application.",
        )


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _find_frontend_dirs(
    root_dirs: Set[str],
    subdirectories: Dict[str, List[Dict[str, str]]],
    package_jsons: Dict[str, Dict[str, Any]],
) -> Set[str]:
    """Identify directories that are frontend apps."""
    frontend_dirs = set()

    for d in root_dirs:
        d_lower = d.lower()
        # Check name-based hints
        if d_lower in {n.split("/")[-1] for n in FRONTEND_DIR_NAMES}:
            # Verify it looks like a frontend (has package.json with frontend deps or frontend config)
            if _dir_looks_frontend(d, package_jsons.get(d), subdirectories.get(d, [])):
                frontend_dirs.add(d)

        # Also check ALL directories for frontend framework markers
        # (not just ones named "client"/"frontend"/"web" — any dir could be a frontend)
        dir_contents = subdirectories.get(d, [])
        content_names = {item.get("name", "") for item in dir_contents}
        frontend_config_markers = {
            "next.config.js", "next.config.mjs", "next.config.ts",
            "vite.config.js", "vite.config.ts", "vite.config.mjs",
            "vue.config.js", "nuxt.config.js", "nuxt.config.ts",
            "angular.json", "svelte.config.js",
            "gatsby-config.js", "gatsby-config.ts",
            "remix.config.js", "astro.config.mjs", "astro.config.ts",
        }
        if content_names.intersection(frontend_config_markers):
            frontend_dirs.add(d)
        # Also check package.json for frontend deps
        elif _dir_looks_frontend(d, package_jsons.get(d), dir_contents):
            frontend_dirs.add(d)

        # Also check apps/ subdirs
        if d_lower == "apps":
            for sub in subdirectories.get("apps", []):
                sub_name = sub.get("name", "")
                sub_path = f"apps/{sub_name}"
                sub_contents = subdirectories.get(sub_path, [])
                if _dir_looks_frontend(sub_path, package_jsons.get(sub_path), sub_contents):
                    frontend_dirs.add(sub_path)

    return frontend_dirs


def _find_backend_dirs(
    root_dirs: Set[str],
    subdirectories: Dict[str, List[Dict[str, str]]],
    package_jsons: Dict[str, Dict[str, Any]],
) -> Set[str]:
    """Identify directories that are backend services."""
    backend_dirs = set()

    for d in root_dirs:
        d_lower = d.lower()
        # Check by conventional backend directory name
        if d_lower in {n.split("/")[-1] for n in BACKEND_DIR_NAMES}:
            if _dir_looks_backend(d, package_jsons.get(d), subdirectories.get(d, [])):
                backend_dirs.add(d)

        # Also check ALL directories for Go/Rust/PHP/Ruby backend markers
        # (not just ones named "backend"/"server"/"api")
        dir_contents = subdirectories.get(d, [])
        content_names = {item.get("name", "") for item in dir_contents}
        backend_lang_markers = {"go.mod", "Cargo.toml", "composer.json", "Gemfile", "requirements.txt", "pyproject.toml", "pom.xml", "build.gradle"}
        if content_names.intersection(backend_lang_markers):
            backend_dirs.add(d)

        if d_lower == "apps":
            for sub in subdirectories.get("apps", []):
                sub_name = sub.get("name", "")
                sub_path = f"apps/{sub_name}"
                sub_contents = subdirectories.get(sub_path, [])
                if _dir_looks_backend(sub_path, package_jsons.get(sub_path), sub_contents):
                    backend_dirs.add(sub_path)

    return backend_dirs


def _dir_looks_frontend(
    dir_name: str,
    package_json: Optional[Dict[str, Any]],
    dir_contents: List[Dict[str, str]],
) -> bool:
    """Check if a directory looks like a frontend app."""
    if package_json:
        deps = {k.lower() for k in {
            **(package_json.get("dependencies") or {}),
            **(package_json.get("devDependencies") or {}),
        }.keys()}
        if deps.intersection(FRONTEND_FRAMEWORKS):
            return True

    # Check for frontend config files in directory contents
    content_names = {item.get("name", "") for item in dir_contents}
    if content_names.intersection(FRONTEND_CONFIG_FILES):
        return True

    # Check for index.html (SPA indicator)
    if "index.html" in content_names:
        return True

    return False


def _dir_looks_backend(
    dir_name: str,
    package_json: Optional[Dict[str, Any]],
    dir_contents: List[Dict[str, str]],
) -> bool:
    """Check if a directory looks like a backend service."""
    if package_json:
        deps = {k.lower() for k in {
            **(package_json.get("dependencies") or {}),
            **(package_json.get("devDependencies") or {}),
        }.keys()}
        if deps.intersection(BACKEND_FRAMEWORKS):
            return True

    # Check for Python backend markers
    content_names = {item.get("name", "") for item in dir_contents}
    if content_names.intersection({"requirements.txt", "Pipfile", "pyproject.toml", "manage.py", "app.py", "main.py"}):
        return True

    # Check for Go/Rust/Java/PHP/Ruby markers
    if content_names.intersection({"go.mod", "Cargo.toml", "pom.xml", "build.gradle", "Gemfile", "composer.json"}):
        return True

    return False


def _dir_has_api_calls(
    dir_name: str,
    package_json: Optional[Dict[str, Any]],
    dir_contents: List[Dict[str, str]],
) -> bool:
    """Check if a frontend directory makes API calls (indicates coupling)."""
    if package_json:
        deps = {k.lower() for k in (package_json.get("dependencies") or {}).keys()}
        # Common HTTP client libraries
        api_client_deps = {"axios", "fetch", "got", "superagent", "node-fetch", "swr", "@tanstack/react-query"}
        if deps.intersection(api_client_deps):
            return True

    # If we have a package.json at all in a frontend dir, assume it calls APIs
    # (most real frontends do; absence of proof isn't proof of absence)
    if package_json:
        return True

    return False


def _dir_is_runnable_service(
    dir_name: str,
    package_json: Optional[Dict[str, Any]],
    dir_contents: List[Dict[str, str]],
) -> bool:
    """Check if a backend directory is a runnable service (has start script or entry point)."""
    if package_json:
        scripts = package_json.get("scripts") or {}
        if scripts.get("start") or scripts.get("dev"):
            return True

    content_names = {item.get("name", "") for item in dir_contents}
    if content_names.intersection(SERVICE_ENTRY_FILES):
        return True

    return False


def _root_is_standalone_app(
    root_files: Set[str],
    root_dirs: Set[str],
    root_package_json: Optional[Dict[str, Any]],
    subdirectories: Dict[str, List[Dict[str, str]]],
) -> bool:
    """Check if the root directory itself is a deployable app (not a monorepo container)."""
    if root_package_json:
        deps = {k.lower() for k in {
            **(root_package_json.get("dependencies") or {}),
            **(root_package_json.get("devDependencies") or {}),
        }.keys()}
        scripts = root_package_json.get("scripts") or {}

        # If root has a start/build script AND framework deps, it's likely a standalone app
        has_framework = bool(deps.intersection(FRONTEND_FRAMEWORKS | BACKEND_FRAMEWORKS))
        has_scripts = bool(scripts.get("start") or scripts.get("build") or scripts.get("dev"))

        if has_framework and has_scripts:
            return True

    # Check for Python app markers at root
    if root_files.intersection({"app.py", "main.py", "manage.py", "requirements.txt", "pyproject.toml"}):
        return True

    # Check for Go/Rust/PHP/Ruby app markers at root
    if root_files.intersection({"go.mod", "Cargo.toml", "composer.json", "Gemfile", "pom.xml", "build.gradle"}):
        return True

    return False


def _has_root_deploy_config(
    root_files: Set[str],
    root_package_json: Optional[Dict[str, Any]],
) -> bool:
    """Check if root has a deploy config (Dockerfile, docker-compose, etc.)."""
    deploy_config_files = {
        "Dockerfile", "docker-compose.yml", "docker-compose.yaml",
        "vercel.json", "netlify.toml", "railway.json", "render.yaml",
        "Procfile", "app.json", "fly.toml",
    }
    return bool(root_files.intersection(deploy_config_files))


def _build_component(
    dir_name: str,
    comp_type: ComponentType,
    package_json: Optional[Dict[str, Any]],
    dir_contents: List[Dict[str, str]],
) -> DetectedComponent:
    """Build a DetectedComponent from directory info."""
    framework = ""
    build_command = None
    start_command = None
    has_api = False
    has_database = False
    port = None

    if package_json:
        deps = {k.lower(): v for k, v in {
            **(package_json.get("dependencies") or {}),
            **(package_json.get("devDependencies") or {}),
        }.items()}
        scripts = package_json.get("scripts") or {}

        # Detect framework — only match frameworks appropriate for the component type
        if comp_type == ComponentType.FRONTEND:
            for fw in sorted(FRONTEND_FRAMEWORKS, key=len, reverse=True):
                if fw in deps:
                    framework = fw
                    break
        elif comp_type == ComponentType.BACKEND:
            for fw in sorted(BACKEND_FRAMEWORKS, key=len, reverse=True):
                if fw in deps:
                    framework = fw
                    break
        else:
            # FULLSTACK or UNKNOWN — check all
            for fw in sorted(FRONTEND_FRAMEWORKS | BACKEND_FRAMEWORKS, key=len, reverse=True):
                if fw in deps:
                    framework = fw
                    break

        build_command = scripts.get("build")
        start_command = scripts.get("start")

        # Detect API usage
        api_client_deps = {"axios", "got", "superagent", "node-fetch"}
        has_api = bool(deps.keys() & api_client_deps) or comp_type == ComponentType.BACKEND

        # Detect database usage
        db_deps = {"mongoose", "pg", "mysql2", "prisma", "sequelize", "typeorm", "knex", "drizzle-orm"}
        has_database = bool(deps.keys() & db_deps)

        # Detect port from start script
        if start_command:
            import re
            port_match = re.search(r'--port\s+(\d+)|PORT=(\d+)|:(\d{4,5})', start_command)
            if port_match:
                port = int(next(g for g in port_match.groups() if g))

    # Check for Python database markers
    content_names = {item.get("name", "") for item in dir_contents}
    if content_names.intersection({"requirements.txt", "Pipfile", "pyproject.toml"}):
        has_database = True  # Will be refined when we can read file contents

    # Detect non-Node/Python frameworks from config files
    if not framework:
        if "go.mod" in content_names:
            framework = "go"
            port = port or 8080
            build_command = build_command or "go build -o server ."
            start_command = start_command or "./server"
        elif "Cargo.toml" in content_names:
            framework = "rust"
            port = port or 8080
            build_command = build_command or "cargo build --release"
            start_command = start_command or "./app"
        elif "composer.json" in content_names:
            framework = "php"
            port = port or 80
            start_command = start_command or "php artisan serve --host 0.0.0.0 --port $PORT"
        elif "Gemfile" in content_names:
            framework = "ruby"
            port = port or 3000
            start_command = start_command or "bundle exec rails server -b 0.0.0.0 -p $PORT"
        elif "pom.xml" in content_names or "build.gradle" in content_names:
            framework = "java"
            port = port or 8080
            build_command = build_command or "mvn package -DskipTests"
            start_command = start_command or "java -jar app.jar"
        elif any(f.endswith(".csproj") for f in content_names):
            framework = "dotnet"
            port = port or 8080
            build_command = build_command or "dotnet publish -c Release -o out"
            start_command = start_command or "dotnet app.dll"

    return DetectedComponent(
        component_id=dir_name.replace("/", "-"),
        path=dir_name,
        component_type=comp_type,
        framework=framework or comp_type.value,
        confidence="high" if package_json else "medium",
        has_api=has_api,
        has_database=has_database,
        build_command=build_command,
        start_command=start_command,
        port=port,
    )
