"""
Deep Repository Analysis Engine (v2.0)

Runs inside CodeBuild on a fully cloned repository.
Produces a comprehensive JSON report for the AI deployment assistant.

Usage:
    python analyze_repo.py --repo-path /path/to/repo --output /tmp/analysis.json --app-id abc123
"""

import os
import sys
import json
import re
import argparse
from pathlib import Path
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Set


# ═══════════════════════════════════════════════════════════════════
#  Data Classes
# ═══════════════════════════════════════════════════════════════════

class DeployableComponent:
    def __init__(self, name: str, comp_type: str, path: str):
        self.name = name
        self.type = comp_type  # frontend, backend, fullstack, shared
        self.path = path
        self.framework: Optional[str] = None
        self.language: Optional[str] = None
        self.build_command: Optional[str] = None
        self.start_command: Optional[str] = None
        self.install_command: Optional[str] = None
        self.output_dir: Optional[str] = None
        self.port: int = 3000
        self.database: Optional[str] = None
        self.has_package_json: bool = False
        self.has_requirements_txt: bool = False
        self.can_deploy_standalone: bool = True
        self.recommended_deployment: str = "ecs_app"
        self.dependencies: Dict[str, str] = {}
        self.dev_dependencies: Dict[str, str] = {}

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "type": self.type,
            "path": self.path,
            "framework": self.framework,
            "language": self.language,
            "buildCommand": self.build_command,
            "startCommand": self.start_command,
            "installCommand": self.install_command,
            "outputDir": self.output_dir,
            "port": self.port,
            "database": self.database,
            "hasPackageJson": self.has_package_json,
            "hasRequirementsTxt": self.has_requirements_txt,
            "canDeployStandalone": self.can_deploy_standalone,
            "recommendedDeployment": self.recommended_deployment,
            "recommendedDeploymentType": self.recommended_deployment,
        }


# ═══════════════════════════════════════════════════════════════════
#  Main Analyzer
# ═══════════════════════════════════════════════════════════════════

class RepositoryAnalyzer:
    """Deep repository analysis engine."""

    # Directories to scan as potential monorepo component roots
    FRONTEND_DIRS = ["client", "frontend", "web", "app", "ui", "packages/web", "apps/web", "packages/frontend", "apps/frontend"]
    BACKEND_DIRS = ["server", "backend", "api", "service", "packages/api", "apps/api", "packages/backend", "apps/backend"]
    SHARED_DIRS = ["shared", "common", "packages/shared", "libs", "packages/common"]

    def __init__(self, repo_path: str, app_id: str = "", component_path: Optional[str] = None):
        self.repo_path = Path(repo_path)
        self.app_id = app_id
        self.component_path = component_path  # NEW: Specific component to analyze

        # Analysis state
        self.directory_tree: Dict[str, Any] = {}
        self.all_files: List[str] = []
        self.platform: str = "unknown"
        self.platform_details: Dict[str, Any] = {}
        self.is_monorepo: bool = False
        self.monorepo_tool: Optional[str] = None
        self.components: List[DeployableComponent] = []
        self.tech_stack: Dict[str, Any] = {}
        self.deployment_signals: Dict[str, Any] = {}
        self.env_variables: List[str] = []
        self.readme_content: str = ""
        self.repo_description: str = ""
        self.languages: Set[str] = set()
        self.total_files: int = 0

    # ── Public Entry Point ──────────────────────────────────────

    def analyze(self) -> dict:
        """Run all detectors and return the complete report."""
        print("=== Repository Analysis v2.0 ===")
        print(f"Path: {self.repo_path}")
        
        # NEW: If component_path is specified, analyze only that directory
        if self.component_path:
            print(f"🎯 Analyzing specific component: {self.component_path}")
            return self._analyze_component_only()

        self._scan_directory_tree()
        print(f"  Scanned {self.total_files} files")

        self._detect_app_platform()
        print(f"  Platform: {self.platform}")

        self._detect_monorepo_structure()
        print(f"  Monorepo: {self.is_monorepo}")

        self._detect_tech_stack()
        print(f"  Languages: {', '.join(self.languages) or 'unknown'}")

        self._detect_deployment_signals()
        self._detect_env_variables()
        self._read_readme()
        self._classify_and_recommend()

        return self._build_report()
    
    def _analyze_component_only(self) -> dict:
        """
        Analyze only a specific component directory.
        This is used when user selects a component from a monorepo.
        """
        component_full_path = self.repo_path / self.component_path
        
        if not component_full_path.exists():
            raise ValueError(f"Component path does not exist: {self.component_path}")
        
        print(f"  Component path: {component_full_path}")
        
        # Temporarily change repo_path to component path for analysis
        original_repo_path = self.repo_path
        self.repo_path = component_full_path
        
        # Run analysis on component directory
        self._scan_directory_tree()
        print(f"  Scanned {self.total_files} files in component")
        
        self._detect_app_platform()
        print(f"  Platform: {self.platform}")
        
        self._detect_tech_stack()
        print(f"  Languages: {', '.join(self.languages) or 'unknown'}")
        
        self._detect_deployment_signals()
        self._detect_env_variables()
        
        # Read README from component directory if exists
        self._read_readme()
        
        self._classify_and_recommend()
        
        # Restore original repo path
        self.repo_path = original_repo_path
        
        # Build report with component context
        report = self._build_report()
        report['analyzedComponentPath'] = self.component_path
        report['isComponentAnalysis'] = True
        
        return report

    # ── Step 1: Scan Directory Tree ──────────────────────────────

    def _scan_directory_tree(self):
        """Build a file listing (first 4 levels deep)."""
        max_depth = 4
        skip_dirs = {".git", "node_modules", "__pycache__", ".next", ".nuxt",
                     "dist", "build", ".venv", "venv", "env", ".tox",
                     ".pytest_cache", ".mypy_cache", "coverage", ".cache",
                     ".gradle", ".idea", ".vscode", "vendor", "target"}

        for root, dirs, files in os.walk(self.repo_path):
            # Calculate depth relative to repo root
            rel = Path(root).relative_to(self.repo_path)
            depth = len(rel.parts) if str(rel) != "." else 0

            if depth >= max_depth:
                dirs.clear()
                continue

            # Skip common non-source directories
            dirs[:] = [d for d in dirs if d not in skip_dirs and not d.startswith(".")]

            for f in files:
                rel_path = str((Path(root) / f).relative_to(self.repo_path)).replace("\\", "/")
                self.all_files.append(rel_path)

        self.total_files = len(self.all_files)

        # Build tree dict (top 2 levels only for the report)
        tree: Dict[str, Any] = {}
        for f in self.all_files:
            parts = f.split("/")
            if len(parts) == 1:
                tree[parts[0]] = "file"
            elif len(parts) >= 2:
                if parts[0] not in tree or tree[parts[0]] == "file":
                    tree[parts[0]] = {}
                if isinstance(tree[parts[0]], dict):
                    tree[parts[0]][parts[1]] = "file" if len(parts) == 2 else "dir"

        self.directory_tree = tree

    # ── Helpers ──────────────────────────────────────────────────

    def _has_file(self, path: str) -> bool:
        """Check if a file exists relative to repo root."""
        return (self.repo_path / path).is_file()

    def _has_dir(self, path: str) -> bool:
        """Check if a directory exists relative to repo root."""
        return (self.repo_path / path).is_dir()

    def _has_any_file(self, paths: List[str]) -> Optional[str]:
        """Return first matching file path, or None."""
        for p in paths:
            if self._has_file(p):
                return p
        return None

    def _has_extension(self, ext: str) -> bool:
        """Check if any file has the given extension."""
        return any(f.endswith(ext) for f in self.all_files)

    def _read_file(self, path: str, max_bytes: int = 50000) -> Optional[str]:
        """Read a file's content, or None if it doesn't exist."""
        full = self.repo_path / path
        if not full.is_file():
            return None
        try:
            return full.read_text(encoding="utf-8", errors="replace")[:max_bytes]
        except Exception:
            return None

    def _read_json(self, path: str) -> Optional[dict]:
        """Read and parse a JSON file."""
        content = self._read_file(path)
        if not content:
            return None
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            return None

    def _find_files_by_ext(self, ext: str) -> List[str]:
        """Find all files matching an extension."""
        return [f for f in self.all_files if f.endswith(ext)]

    # ── Step 2: Detect App Platform ──────────────────────────────

    def _detect_app_platform(self):
        """
        Determine the primary platform category.
        Waterfall: first match wins.
        """
        # ── Games ──
        if self._has_file("ProjectSettings/ProjectVersion.txt") and self._has_dir("Assets"):
            self.platform = "game"
            self.platform_details = {"engine": "Unity", "subType": "unity_game"}
            return

        if self._has_extension(".uproject"):
            self.platform = "game"
            self.platform_details = {"engine": "Unreal Engine", "subType": "unreal_game"}
            return

        if self._has_file("project.godot"):
            self.platform = "game"
            self.platform_details = {"engine": "Godot", "subType": "godot_game"}
            return

        # ── Flutter ──
        pubspec = self._read_file("pubspec.yaml")
        if pubspec and "flutter" in pubspec:
            # Check if it targets web
            platforms = []
            if self._has_dir("android"):
                platforms.append("android")
            if self._has_dir("ios"):
                platforms.append("ios")
            if self._has_dir("web"):
                platforms.append("web")
            if self._has_dir("linux") or self._has_dir("macos") or self._has_dir("windows"):
                platforms.append("desktop")

            if platforms == ["web"]:
                self.platform = "web"
                self.platform_details = {"framework": "Flutter Web", "subType": "flutter_web"}
            else:
                self.platform = "mobile"
                self.platform_details = {"framework": "Flutter", "subType": "flutter_mobile", "platforms": platforms}
            return

        # ── React Native ──
        root_pkg = self._read_json("package.json")
        if root_pkg:
            all_deps = {**root_pkg.get("dependencies", {}), **root_pkg.get("devDependencies", {})}
            if "react-native" in all_deps:
                self.platform = "mobile"
                self.platform_details = {"framework": "React Native", "subType": "react_native"}
                return

            # ── Electron ──
            if "electron" in all_deps:
                self.platform = "desktop"
                self.platform_details = {"framework": "Electron", "subType": "electron_app"}
                return

        # ── Tauri ──
        if self._has_file("src-tauri/tauri.conf.json"):
            self.platform = "desktop"
            self.platform_details = {"framework": "Tauri", "subType": "tauri_app"}
            return

        # ── Android Native (no React Native) ──
        if (self._has_file("app/build.gradle") or self._has_file("app/build.gradle.kts")) and self._has_dir("app/src/main"):
            manifest = self._has_any_file(["app/src/main/AndroidManifest.xml", "AndroidManifest.xml"])
            if manifest:
                self.platform = "mobile"
                self.platform_details = {"framework": "Android Native", "subType": "android_native"}
                return

        # ── iOS Native ──
        if self._has_dir("ios"):
            xcodeproj = [f for f in self.all_files if f.endswith(".xcodeproj") or f.endswith(".xcworkspace")]
            if xcodeproj:
                self.platform = "mobile"
                self.platform_details = {"framework": "iOS Native", "subType": "ios_native"}
                return

        # ── .NET Desktop ──
        csproj_files = self._find_files_by_ext(".csproj")
        for csproj in csproj_files:
            content = self._read_file(csproj) or ""
            if "<OutputType>WinExe</OutputType>" in content or "Wpf" in content or "WindowsForms" in content:
                self.platform = "desktop"
                self.platform_details = {"framework": ".NET Desktop", "subType": "dotnet_desktop"}
                return

        # ── Qt/C++ Desktop ──
        cmake = self._read_file("CMakeLists.txt")
        if cmake and "find_package(Qt" in cmake:
            self.platform = "desktop"
            self.platform_details = {"framework": "Qt", "subType": "qt_desktop"}
            return

        # ── Serverless ──
        serverless_yml = self._read_file("serverless.yml") or self._read_file("serverless.yaml")
        if serverless_yml:
            self.platform = "serverless"
            self.platform_details = {"framework": "Serverless Framework", "subType": "serverless_framework"}
            return

        sam_template = self._read_file("template.yaml") or self._read_file("template.yml")
        if sam_template and "AWS::Serverless" in (sam_template or ""):
            self.platform = "serverless"
            self.platform_details = {"framework": "AWS SAM", "subType": "aws_sam"}
            return

        # ── Library/Package Detection ──
        if root_pkg:
            has_main = "main" in root_pkg or "exports" in root_pkg
            has_start = "start" in root_pkg.get("scripts", {})
            has_bin = "bin" in root_pkg
            no_index_html = not self._has_file("public/index.html") and not self._has_file("index.html")

            if has_bin and not has_start:
                self.platform = "cli"
                self.platform_details = {"language": "Node.js", "subType": "node_cli"}
                return

            if has_main and not has_start and no_index_html and not has_bin:
                self.platform = "library"
                self.platform_details = {"registry": "npm", "subType": "npm_package"}
                return

        # ── Python Library/CLI ──
        setup_py = self._read_file("setup.py")
        pyproject = self._read_file("pyproject.toml")
        if setup_py or pyproject:
            content = setup_py or pyproject or ""
            if "console_scripts" in content:
                self.platform = "cli"
                self.platform_details = {"language": "Python", "subType": "python_cli"}
                return
            # Check if it's a library (no web framework deps)
            reqs = self._read_file("requirements.txt") or ""
            has_web = any(fw in reqs.lower() for fw in ["flask", "django", "fastapi", "tornado", "starlette", "uvicorn"])
            if not has_web and (pyproject and "[project]" in pyproject or setup_py):
                self.platform = "library"
                self.platform_details = {"registry": "PyPI", "subType": "pypi_package"}
                return

        # ── Data Science ──
        ipynb_files = self._find_files_by_ext(".ipynb")
        if len(ipynb_files) > 2:
            reqs = self._read_file("requirements.txt") or ""
            if any(lib in reqs for lib in ["pandas", "numpy", "sklearn", "tensorflow", "torch", "jupyter"]):
                self.platform = "data_science"
                self.platform_details = {"subType": "jupyter_project", "notebooks": len(ipynb_files)}
                return

        # ── Default: Web ──
        self.platform = "web"
        self.platform_details = {"subType": "web_app"}

    # ── Step 3: Detect Monorepo Structure ────────────────────────

    def _detect_monorepo_structure(self):
        """Detect monorepo layout and identify deployable components."""
        # Check for monorepo tooling
        if self._has_file("pnpm-workspace.yaml"):
            self.monorepo_tool = "pnpm"
        elif self._has_file("lerna.json"):
            self.monorepo_tool = "lerna"
        elif self._has_file("nx.json"):
            self.monorepo_tool = "nx"
        elif self._has_file("turbo.json"):
            self.monorepo_tool = "turborepo"
        elif self._has_file("rush.json"):
            self.monorepo_tool = "rush"
        else:
            root_pkg = self._read_json("package.json")
            if root_pkg and "workspaces" in root_pkg:
                self.monorepo_tool = "npm-workspaces"

        # Scan for frontend components
        for dir_name in self.FRONTEND_DIRS:
            if self._has_dir(dir_name):
                has_pkg = self._has_file(f"{dir_name}/package.json")
                has_reqs = self._has_file(f"{dir_name}/requirements.txt")
                if has_pkg or has_reqs:
                    comp = DeployableComponent(
                        name=dir_name.split("/")[-1],
                        comp_type="frontend",
                        path=f"{dir_name}/"
                    )
                    comp.has_package_json = has_pkg
                    comp.has_requirements_txt = has_reqs
                    self.components.append(comp)
                    self.is_monorepo = True

        # Scan for backend components
        for dir_name in self.BACKEND_DIRS:
            if self._has_dir(dir_name):
                has_pkg = self._has_file(f"{dir_name}/package.json")
                has_reqs = self._has_file(f"{dir_name}/requirements.txt")
                has_go = self._has_file(f"{dir_name}/go.mod")
                has_cargo = self._has_file(f"{dir_name}/Cargo.toml")
                if has_pkg or has_reqs or has_go or has_cargo:
                    comp = DeployableComponent(
                        name=dir_name.split("/")[-1],
                        comp_type="backend",
                        path=f"{dir_name}/"
                    )
                    comp.has_package_json = has_pkg
                    comp.has_requirements_txt = has_reqs
                    self.components.append(comp)
                    self.is_monorepo = True

        # If we detected monorepo tool but no components, check workspaces
        if self.monorepo_tool and not self.components:
            self.is_monorepo = bool(self.monorepo_tool)

        # If no monorepo, treat root as single component
        if not self.components:
            root_comp = DeployableComponent(name="root", comp_type="fullstack", path="./")
            root_comp.has_package_json = self._has_file("package.json")
            root_comp.has_requirements_txt = self._has_file("requirements.txt")
            self.components.append(root_comp)

    # ── Step 4: Detect Tech Stack ────────────────────────────────

    def _detect_tech_stack(self):
        """For each component, detect languages, frameworks, deps."""
        for comp in self.components:
            base = comp.path.rstrip("/")
            if base == ".":
                base = ""

            # Node.js
            if comp.has_package_json:
                pkg_path = f"{base}/package.json" if base else "package.json"
                self._analyze_node_component(comp, pkg_path)

            # Python
            if comp.has_requirements_txt:
                reqs_path = f"{base}/requirements.txt" if base else "requirements.txt"
                self._analyze_python_component(comp, reqs_path)
            elif self._has_file(f"{base}/Pipfile" if base else "Pipfile"):
                self._analyze_python_component(comp, f"{base}/Pipfile" if base else "Pipfile")
            elif self._has_file(f"{base}/pyproject.toml" if base else "pyproject.toml"):
                self._analyze_python_component(comp, f"{base}/pyproject.toml" if base else "pyproject.toml")

            # Go
            go_mod = f"{base}/go.mod" if base else "go.mod"
            if self._has_file(go_mod):
                self._analyze_go_component(comp, go_mod)

            # Rust
            cargo = f"{base}/Cargo.toml" if base else "Cargo.toml"
            if self._has_file(cargo):
                self._analyze_rust_component(comp, cargo)

            # Java/Kotlin
            pom = f"{base}/pom.xml" if base else "pom.xml"
            gradle = f"{base}/build.gradle" if base else "build.gradle"
            if self._has_file(pom) or self._has_file(gradle):
                self._analyze_java_component(comp, pom if self._has_file(pom) else gradle)

            # Ruby
            gemfile = f"{base}/Gemfile" if base else "Gemfile"
            if self._has_file(gemfile):
                self._analyze_ruby_component(comp, gemfile)

            # PHP
            composer = f"{base}/composer.json" if base else "composer.json"
            if self._has_file(composer):
                self._analyze_php_component(comp, composer)

        # Build aggregated tech stack
        self.tech_stack = self._aggregate_tech_stack()

    def _analyze_node_component(self, comp: DeployableComponent, pkg_path: str):
        """Analyze a Node.js component from its package.json."""
        pkg = self._read_json(pkg_path)
        if not pkg:
            return

        comp.language = "TypeScript" if self._has_file(
            f"{comp.path}tsconfig.json" if comp.path != "./" else "tsconfig.json"
        ) else "JavaScript"
        self.languages.add(comp.language)

        deps = pkg.get("dependencies", {})
        dev_deps = pkg.get("devDependencies", {})
        all_deps = {**deps, **dev_deps}
        scripts = pkg.get("scripts", {})
        comp.dependencies = deps
        comp.dev_dependencies = dev_deps

        # Framework detection (order matters)
        if "next" in deps:
            comp.framework = "Next.js"
            comp.build_command = scripts.get("build", "npm run build")
            comp.start_command = scripts.get("start", "npm start")
            comp.output_dir = ".next"
            comp.port = 3000
            # Next.js with API routes = fullstack
            base = comp.path.rstrip("/")
            api_dirs = [f"{base}/pages/api", f"{base}/app/api", f"{base}/src/pages/api", f"{base}/src/app/api"]
            if base in [".", ""]:
                api_dirs = ["pages/api", "app/api", "src/pages/api", "src/app/api"]
            if any(self._has_dir(d) for d in api_dirs):
                if comp.type == "frontend":
                    comp.type = "fullstack"
        elif "nuxt" in deps or "nuxt3" in deps:
            comp.framework = "Nuxt.js"
            comp.build_command = scripts.get("build", "npm run build")
            comp.start_command = scripts.get("start", "npm start")
            comp.output_dir = ".output"
            comp.port = 3000
        elif "gatsby" in deps:
            comp.framework = "Gatsby"
            comp.build_command = scripts.get("build", "npm run build")
            comp.start_command = "npx serve public"
            comp.output_dir = "public"
            comp.port = 3000
        elif "express" in deps:
            comp.framework = "Express.js"
            comp.start_command = scripts.get("start", "node index.js")
            comp.port = 3000
            if comp.type != "frontend":
                comp.type = "backend"
        elif "fastify" in deps:
            comp.framework = "Fastify"
            comp.start_command = scripts.get("start", "node index.js")
            comp.port = 3000
            if comp.type != "frontend":
                comp.type = "backend"
        elif "@nestjs/core" in deps:
            comp.framework = "NestJS"
            comp.build_command = scripts.get("build", "npm run build")
            comp.start_command = scripts.get("start:prod", scripts.get("start", "node dist/main.js"))
            comp.port = 3000
            comp.type = "backend"
        elif "hono" in deps:
            comp.framework = "Hono"
            comp.start_command = scripts.get("start", "node index.js")
            comp.port = 3000
            comp.type = "backend"
        elif "koa" in deps:
            comp.framework = "Koa"
            comp.start_command = scripts.get("start", "node index.js")
            comp.port = 3000
            comp.type = "backend"
        elif "react" in deps and "react-dom" in deps:
            comp.framework = "React"
            comp.build_command = scripts.get("build", "npm run build")
            if "vite" in all_deps:
                comp.output_dir = "dist"
                comp.start_command = "npx serve -s dist"
            else:
                comp.output_dir = "build"
                comp.start_command = "npx serve -s build"
            comp.port = 3000
            if comp.type != "backend":
                comp.type = "frontend"
        elif "vue" in deps:
            comp.framework = "Vue.js"
            comp.build_command = scripts.get("build", "npm run build")
            comp.output_dir = "dist"
            comp.start_command = "npx serve -s dist"
            comp.port = 3000
            if comp.type != "backend":
                comp.type = "frontend"
        elif "@angular/core" in deps:
            comp.framework = "Angular"
            comp.build_command = scripts.get("build", "npm run build")
            comp.output_dir = "dist"
            comp.start_command = "npx serve -s dist"
            comp.port = 4200
            if comp.type != "backend":
                comp.type = "frontend"
        elif "svelte" in deps or "@sveltejs/kit" in deps:
            comp.framework = "SvelteKit" if "@sveltejs/kit" in deps else "Svelte"
            comp.build_command = scripts.get("build", "npm run build")
            comp.output_dir = "build"
            comp.start_command = scripts.get("start", "node build")
            comp.port = 3000
        elif "astro" in deps:
            comp.framework = "Astro"
            comp.build_command = scripts.get("build", "npm run build")
            comp.output_dir = "dist"
            comp.start_command = scripts.get("start", "npx serve dist")
            comp.port = 3000
        else:
            # Generic Node.js
            comp.framework = "Node.js"
            comp.start_command = scripts.get("start", "node index.js")
            comp.port = 3000

        # Fallbacks
        if not comp.install_command:
            comp.install_command = "npm install"
        if not comp.build_command and "build" in scripts:
            comp.build_command = "npm run build"

        # Database detection from deps
        comp.database = self._detect_database_from_deps(all_deps)

        # Node version
        engines = pkg.get("engines", {})
        node_version = engines.get("node")
        if node_version:
            self.tech_stack.setdefault("nodeVersion", node_version)

    def _analyze_python_component(self, comp: DeployableComponent, path: str):
        """Analyze a Python component."""
        comp.language = "Python"
        self.languages.add("Python")
        content = self._read_file(path) or ""

        deps_lower = content.lower()

        if "fastapi" in deps_lower:
            comp.framework = "FastAPI"
            comp.start_command = "uvicorn main:app --host 0.0.0.0 --port 8000"
            comp.port = 8000
            comp.type = "backend"
        elif "django" in deps_lower:
            comp.framework = "Django"
            comp.build_command = "python manage.py collectstatic --noinput"
            comp.start_command = "gunicorn project.wsgi:application --bind 0.0.0.0:8000"
            comp.port = 8000
            comp.type = "backend"
        elif "flask" in deps_lower:
            comp.framework = "Flask"
            comp.start_command = "gunicorn app:app --bind 0.0.0.0:5000"
            comp.port = 5000
            comp.type = "backend"
        elif "tornado" in deps_lower:
            comp.framework = "Tornado"
            comp.start_command = "python main.py"
            comp.port = 8000
            comp.type = "backend"
        elif "starlette" in deps_lower:
            comp.framework = "Starlette"
            comp.start_command = "uvicorn main:app --host 0.0.0.0 --port 8000"
            comp.port = 8000
            comp.type = "backend"
        else:
            comp.framework = "Python"
            comp.start_command = "python main.py"

        comp.install_command = "pip install -r requirements.txt"

        # Database
        db_map = {"psycopg2": "PostgreSQL", "pymongo": "MongoDB", "motor": "MongoDB",
                   "mysql": "MySQL", "pymysql": "MySQL", "sqlite3": "SQLite",
                   "sqlalchemy": "PostgreSQL", "django.db": "PostgreSQL",
                   "tortoise": "PostgreSQL", "redis": "Redis"}
        for dep, db_name in db_map.items():
            if dep in deps_lower:
                comp.database = db_name
                break

    def _analyze_go_component(self, comp: DeployableComponent, path: str):
        comp.language = "Go"
        self.languages.add("Go")
        content = self._read_file(path) or ""

        if "gin-gonic/gin" in content:
            comp.framework = "Gin"
        elif "gorilla/mux" in content:
            comp.framework = "Gorilla Mux"
        elif "labstack/echo" in content:
            comp.framework = "Echo"
        elif "gofiber/fiber" in content:
            comp.framework = "Fiber"
        else:
            comp.framework = "Go"

        comp.build_command = "go build -o app"
        comp.start_command = "./app"
        comp.port = 8080
        comp.type = "backend"

    def _analyze_rust_component(self, comp: DeployableComponent, path: str):
        comp.language = "Rust"
        self.languages.add("Rust")
        content = self._read_file(path) or ""

        if "actix-web" in content:
            comp.framework = "Actix Web"
        elif "axum" in content:
            comp.framework = "Axum"
        elif "rocket" in content:
            comp.framework = "Rocket"
        else:
            comp.framework = "Rust"

        comp.build_command = "cargo build --release"
        comp.start_command = "./target/release/app"
        comp.port = 8080
        comp.type = "backend"

    def _analyze_java_component(self, comp: DeployableComponent, path: str):
        comp.language = "Java"
        self.languages.add("Java")
        content = self._read_file(path) or ""

        if "spring-boot" in content or "org.springframework.boot" in content:
            comp.framework = "Spring Boot"
            comp.build_command = "mvn package -DskipTests" if path.endswith("pom.xml") else "gradle build"
            comp.start_command = "java -jar target/*.jar"
        else:
            comp.framework = "Java"

        comp.port = 8080
        comp.type = "backend"

    def _analyze_ruby_component(self, comp: DeployableComponent, path: str):
        comp.language = "Ruby"
        self.languages.add("Ruby")
        content = self._read_file(path) or ""

        if "rails" in content.lower():
            comp.framework = "Ruby on Rails"
            comp.start_command = "rails server -b 0.0.0.0"
        elif "sinatra" in content.lower():
            comp.framework = "Sinatra"
            comp.start_command = "ruby app.rb"
        else:
            comp.framework = "Ruby"

        comp.install_command = "bundle install"
        comp.port = 3000
        comp.type = "backend"

    def _analyze_php_component(self, comp: DeployableComponent, path: str):
        comp.language = "PHP"
        self.languages.add("PHP")
        pkg = self._read_json(path) or {}
        deps = pkg.get("require", {})

        if "laravel/framework" in deps:
            comp.framework = "Laravel"
            comp.start_command = "php artisan serve --host=0.0.0.0 --port=8000"
        elif "symfony/framework-bundle" in deps:
            comp.framework = "Symfony"
            comp.start_command = "symfony server:start"
        else:
            comp.framework = "PHP"

        comp.install_command = "composer install"
        comp.port = 8000
        comp.type = "backend"

    def _detect_database_from_deps(self, deps: dict) -> Optional[str]:
        """Detect database from Node.js dependencies."""
        db_map = {
            "mongoose": "MongoDB", "mongodb": "MongoDB",
            "pg": "PostgreSQL", "postgres": "PostgreSQL", "prisma": "PostgreSQL",
            "@prisma/client": "PostgreSQL",
            "mysql": "MySQL", "mysql2": "MySQL",
            "better-sqlite3": "SQLite", "sqlite3": "SQLite",
            "typeorm": "PostgreSQL", "sequelize": "PostgreSQL",
            "drizzle-orm": "PostgreSQL", "knex": "PostgreSQL",
            "redis": "Redis", "ioredis": "Redis",
        }
        for dep, db in db_map.items():
            if dep in deps:
                return db
        return None

    def _aggregate_tech_stack(self) -> dict:
        """Build aggregated tech stack across all components."""
        frontend_fw = None
        backend_fw = None
        database = None

        # First pass: prefer pure-type components for accuracy
        for comp in self.components:
            if comp.type == "frontend" and comp.framework:
                frontend_fw = frontend_fw or comp.framework
            if comp.type == "backend" and comp.framework:
                backend_fw = backend_fw or comp.framework
            if comp.database:
                database = database or comp.database

        # Second pass: fill gaps from fullstack components
        for comp in self.components:
            if comp.type == "fullstack" and comp.framework:
                frontend_fw = frontend_fw or comp.framework
                # Only use fullstack framework as backend if no dedicated backend found
                if not backend_fw and comp.database:
                    backend_fw = comp.framework

        return {
            "languages": sorted(self.languages),
            "frontend": {"framework": frontend_fw},
            "backend": {"framework": backend_fw},
            "database": {"primary": database},
        }

    # ── Step 5: Detect Deployment Signals ────────────────────────

    def _detect_deployment_signals(self):
        """Detect Docker, CI/CD, IaC, and other deployment config."""
        signals: Dict[str, Any] = {}

        # Docker
        has_dockerfile = self._has_file("Dockerfile")
        has_compose = self._has_file("docker-compose.yml") or self._has_file("docker-compose.yaml")
        if has_dockerfile or has_compose:
            docker_info: Dict[str, Any] = {"hasDockerfile": has_dockerfile, "hasCompose": has_compose}
            if has_dockerfile:
                df = self._read_file("Dockerfile") or ""
                expose = re.findall(r"EXPOSE\s+(\d+)", df)
                if expose:
                    docker_info["exposedPorts"] = [int(p) for p in expose]
                from_match = re.search(r"FROM\s+(\S+)", df)
                if from_match:
                    docker_info["baseImage"] = from_match.group(1)
            signals["docker"] = docker_info

        # CI/CD
        ci: Dict[str, bool] = {}
        if self._has_dir(".github/workflows"):
            ci["githubActions"] = True
        if self._has_file(".gitlab-ci.yml"):
            ci["gitlabCI"] = True
        if self._has_file("Jenkinsfile"):
            ci["jenkins"] = True
        if self._has_dir(".circleci"):
            ci["circleCI"] = True
        if ci:
            signals["ci"] = ci

        # IaC
        iac: Dict[str, bool] = {}
        if self._has_extension(".tf") or self._has_dir("terraform"):
            iac["terraform"] = True
        if self._has_file("cdk.json"):
            iac["awsCDK"] = True
        if self._has_file("Pulumi.yaml"):
            iac["pulumi"] = True
        if iac:
            signals["iac"] = iac

        # Platform configs
        platform_configs: Dict[str, bool] = {}
        for name, files in [
            ("vercel", ["vercel.json"]),
            ("netlify", ["netlify.toml"]),
            ("render", ["render.yaml"]),
            ("railway", ["railway.json", "railway.toml"]),
            ("fly", ["fly.toml"]),
            ("heroku", ["Procfile"]),
        ]:
            if any(self._has_file(f) for f in files):
                platform_configs[name] = True
        if platform_configs:
            signals["platformConfigs"] = platform_configs

        # Kubernetes
        k8s_patterns = ["k8s/", "kubernetes/", "helm/", "Chart.yaml"]
        if any(self._has_dir(d.rstrip("/")) if d.endswith("/") else self._has_file(d) for d in k8s_patterns):
            signals["kubernetes"] = True

        self.deployment_signals = signals

    # ── Step 6: Detect Environment Variables ─────────────────────

    def _detect_env_variables(self):
        """Detect required environment variables from .env files."""
        env_files = [".env.example", ".env.sample", ".env.template", ".env.local.example"]
        for ef in env_files:
            content = self._read_file(ef)
            if content:
                for line in content.splitlines():
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        key = line.split("=", 1)[0].strip()
                        if key:
                            self.env_variables.append(key)
                break  # Only read the first found

    # ── Step 7: Read README ──────────────────────────────────────

    def _read_readme(self):
        """Read README for project description."""
        readme_files = ["README.md", "readme.md", "README.rst", "README.txt", "README"]
        for rf in readme_files:
            content = self._read_file(rf, max_bytes=5000)
            if content:
                self.readme_content = content[:2000]
                # Extract first paragraph as description
                lines = [l.strip() for l in content.split("\n") if l.strip() and not l.strip().startswith("#") and not l.strip().startswith("!")]
                if lines:
                    self.repo_description = lines[0][:200]
                break

    # ── Step 8: Classify and Recommend ───────────────────────────

    def _detect_nextjs_static_export(self, comp_path: str) -> bool:
        """Check if a Next.js project has output: 'export' configured."""
        base = comp_path.rstrip("/")
        config_files = ['next.config.js', 'next.config.mjs', 'next.config.ts', 'next.config.cjs']
        for cf in config_files:
            cfg_path = self.repo_path / base / cf if base else self.repo_path / cf
            if cfg_path.is_file():
                try:
                    content = cfg_path.read_text(encoding='utf-8', errors='ignore')
                    if re.search(r"output\s*:\s*['\"]export['\"]", content):
                        return True
                except:
                    pass
        return False

    def _classify_and_recommend(self):
        """Final classification based on all collected data."""
        # For each component, set recommended deployment
        for comp in self.components:
            if comp.type == "frontend":
                # Check if it's a true static site or needs a server
                if comp.framework in ("Next.js", "Nuxt.js", "SvelteKit", "Remix"):
                    if comp.framework == "Next.js" and self._detect_nextjs_static_export(comp.path):
                        comp.recommended_deployment = "static_site"
                    else:
                        comp.recommended_deployment = "ecs_app"  # SSR needs a server
                else:
                    comp.recommended_deployment = "static_site"
            elif comp.type == "backend":
                comp.recommended_deployment = "ecs_with_db" if comp.database else "ecs_app"
            elif comp.type == "fullstack":
                comp.recommended_deployment = "ecs_with_db" if comp.database else "ecs_app"

        # Docker override
        if self.deployment_signals.get("docker", {}).get("hasDockerfile"):
            for comp in self.components:
                if comp.recommended_deployment not in ("ecs_with_db",):
                    comp.recommended_deployment = "ecs_app"

    # ── Build Report ─────────────────────────────────────────────

    def _build_report(self) -> dict:
        """Assemble the final analysis report."""
        # Determine if deployable
        non_deployable_platforms = {"mobile", "desktop", "game", "library", "cli", "data_science"}
        is_deployable = self.platform not in non_deployable_platforms

        # Determine if user choice is required
        deployable_components = [c for c in self.components if c.name != "root"] if self.is_monorepo else self.components
        has_frontend_like = any(c.type in ("frontend", "fullstack") for c in deployable_components)
        has_backend_like = any(c.type in ("backend",) for c in deployable_components)
        requires_user_choice = (
            is_deployable
            and self.is_monorepo
            and len(deployable_components) > 1
            and has_frontend_like
            and has_backend_like
        )

        # Non-deployable guidance
        non_deployable_reason = None
        guidance = None
        if not is_deployable:
            guidance_map = {
                "mobile": {
                    "reason": f"This is a {self.platform_details.get('framework', 'mobile')} app that runs on phones/tablets, not cloud servers.",
                    "guidance": "Consider: App Store / Play Store publishing, CI/CD with Fastlane or Bitrise, backend API deployment separately, Firebase App Distribution for testing."
                },
                "desktop": {
                    "reason": f"This is a {self.platform_details.get('framework', 'desktop')} app that runs on desktops, not cloud servers.",
                    "guidance": "Consider: Auto-update with electron-updater or Sparkle, distribution via MSI/DMG/AppImage, code signing, GitHub Releases for hosting builds."
                },
                "game": {
                    "reason": f"This is a {self.platform_details.get('engine', 'game')} project that can't be deployed as a web service.",
                    "guidance": "Consider: Steam/Epic Games Store, itch.io for indie games, hosting multiplayer game servers on EC2, WebGL builds for browser games."
                },
                "library": {
                    "reason": "This is a library/package, not a deployable application.",
                    "guidance": f"Consider: Publishing to {self.platform_details.get('registry', 'package registry')}, setting up CI/CD for automated releases, documentation hosting."
                },
                "cli": {
                    "reason": "This is a CLI tool, not a web application.",
                    "guidance": f"Consider: Publishing to {self.platform_details.get('language', 'package')} registry, creating install scripts, Docker images for distribution."
                },
                "data_science": {
                    "reason": "This is a data science/ML project with notebooks.",
                    "guidance": "Consider: SageMaker for model hosting, deploying as an API with FastAPI, using Streamlit/Gradio for demo apps."
                },
            }
            info = guidance_map.get(self.platform, {"reason": "Unknown app type", "guidance": ""})
            non_deployable_reason = info["reason"]
            guidance = info["guidance"]

        # Best overall recommendation
        if is_deployable and deployable_components:
            if len(deployable_components) == 1:
                overall_recommendation = deployable_components[0].recommended_deployment
            else:
                # Pick the most complex one
                if any(c.recommended_deployment == "ecs_with_db" for c in deployable_components):
                    overall_recommendation = "ecs_with_db"
                else:
                    overall_recommendation = "ecs_app"
        else:
            overall_recommendation = None

        # Choice reason
        choice_reason = None
        if requires_user_choice:
            comp_names = [f"{c.name} ({c.framework or c.type})" for c in deployable_components]
            choice_reason = f"Repository contains multiple deployable components: {', '.join(comp_names)}. Each component needs its own deployment — please choose which one to deploy in this project."

        return {
            "schemaVersion": "2.0",
            "analyzedAt": datetime.now(timezone.utc).isoformat(),
            "appId": self.app_id,
            "repository": {
                "description": self.repo_description,
                "totalFiles": self.total_files,
            },
            "classification": {
                "primaryType": self.platform_details.get("subType", self.platform),
                "platform": self.platform,
                "isDeployable": is_deployable,
                "deployableComponents": [c.to_dict() for c in deployable_components],
                "requiresUserChoice": requires_user_choice,
                "choiceReason": choice_reason,
                "nonDeployableReason": non_deployable_reason,
                "guidance": guidance,
                "recommendedDeployment": overall_recommendation,
            },
            "structure": {
                "isMonorepo": self.is_monorepo,
                "monorepoTool": self.monorepo_tool,
                "directoryTree": self.directory_tree,
            },
            "techStack": self.tech_stack,
            "deploymentSignals": self.deployment_signals,
            "environmentVariables": self.env_variables,
            "platformDetails": self.platform_details,

            # ── Backward-compatible v1.0 fields ──
            # These are read by the existing deployment_service.py
            "framework": self.tech_stack.get("frontend", {}).get("framework")
                         or self.tech_stack.get("backend", {}).get("framework")
                         or (self.components[0].framework if self.components else None),
            "frontendFramework": self.tech_stack.get("frontend", {}).get("framework"),
            "backendFramework": self.tech_stack.get("backend", {}).get("framework"),
            "hasFrontend": any(c.type in ("frontend", "fullstack") for c in self.components),
            "hasBackend": any(c.type in ("backend", "fullstack") for c in self.components),
            "isMonorepo": self.is_monorepo,
            "appType": self.platform if self.platform != "web" else (
                "fullstack" if any(c.type == "fullstack" for c in self.components) or
                (any(c.type == "frontend" for c in self.components) and any(c.type == "backend" for c in self.components))
                else "api" if all(c.type == "backend" for c in self.components)
                else "static" if all(c.recommended_deployment == "static_site" for c in self.components)
                else "frontend_only"
            ),
            "recommendedDeploymentType": overall_recommendation,
            "database": self.tech_stack.get("database", {}).get("primary"),
            "buildCommand": self.components[0].build_command if self.components else None,
            "startCommand": self.components[0].start_command if self.components else None,
            "installCommand": self.components[0].install_command if self.components else None,
            "ports": list(set(c.port for c in self.components)),
            "monorepoStructure": {
                c.type: c.path.rstrip("/") for c in self.components if c.name != "root"
            } if self.is_monorepo else {},
            "codeAnalysisVersion": "2.0",
        }


# ═══════════════════════════════════════════════════════════════════
#  CLI Entry Point
# ═══════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(description="Deep Repository Analyzer v2.0")
    parser.add_argument("--repo-path", required=True, help="Path to the cloned repository")
    parser.add_argument("--output", default="/tmp/analysis.json", help="Output JSON path")
    parser.add_argument("--app-id", default="", help="Application ID")
    parser.add_argument("--component-path", default=None, help="Specific component path to analyze (e.g., 'client/', 'apps/web/')")
    args = parser.parse_args()

    if not os.path.isdir(args.repo_path):
        print(f"Error: {args.repo_path} is not a directory")
        sys.exit(1)

    analyzer = RepositoryAnalyzer(
        repo_path=args.repo_path, 
        app_id=args.app_id,
        component_path=args.component_path
    )
    report = analyzer.analyze()

    # Write output
    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, default=str)

    print(f"\n=== Analysis Complete ===")
    if args.component_path:
        print(f"Component: {args.component_path}")
    print(f"Platform: {report['classification']['platform']}")
    print(f"Type: {report['classification']['primaryType']}")
    print(f"Deployable: {report['classification']['isDeployable']}")
    print(f"Components: {len(report['classification']['deployableComponents'])}")
    print(f"Requires choice: {report['classification']['requiresUserChoice']}")
    print(f"Output: {args.output}")


if __name__ == "__main__":
    main()
