"""
Code analysis service for detecting frameworks, dependencies, and build configuration.
Supports monorepos and full-stack applications.
"""

import json
import re
from typing import Dict, Any, List, Optional
from .github_service import GitHubService
from .deployment_inference import infer_node_deployment_strategy


class CodeAnalyzer:
    """Analyzes repository code to extract deployment information"""
    
    def __init__(self, github_service: GitHubService):
        self.github = github_service
    
    async def analyze_repository(
        self,
        owner: str,
        repo: str,
        branch: str = "main"
    ) -> Dict[str, Any]:
        """
        Analyze repository and extract deployment information.
        
        Returns comprehensive analysis including:
        - Framework detection
        - Dependencies
        - Build/start commands
        - Environment variables
        - Docker configuration
        - Application type classification
        - Monorepo detection
        """
        print(f"🔍 Analyzing repository: {owner}/{repo} (branch: {branch})")
        
        analysis = {
            "framework": None,
            "language": None,
            "dependencies": {},
            "devDependencies": {},
            "buildCommand": None,
            "startCommand": None,
            "installCommand": None,
            "envVariables": [],
            "detectedTechStack": None,
            "hasDockerfile": False,
            "dockerConfig": None,
            "packageManager": None,
            "nodeVersion": None,
            "pythonVersion": None,
            "ports": [],
            "staticFiles": False,
            "apiRoutes": False,
            "database": None,
            "fileStructure": {},
            # New fields for proper deployment type detection
            "appType": None,           # 'static', 'fullstack', 'api', 'frontend_only'
            "isMonorepo": False,
            "monorepoStructure": None, # { frontend: "client/", backend: "server/" }
            "hasBackend": False,
            "hasFrontend": False,
            "backendFramework": None,
            "frontendFramework": None,
            "recommendedDeploymentType": None,  # 'static_site', 'ec2_app', 'ec2_with_db', 'ecs_app'
            "deploymentStrategy": None,
        }
        
        # First, analyze root structure to detect monorepo
        await self._analyze_structure(owner, repo, branch, analysis)
        
        # Check for monorepo — scan subdirectories for package.json, requirements.txt etc.
        await self._detect_monorepo(owner, repo, branch, analysis)
        
        # Analyze different file types
        await self._analyze_nodejs(owner, repo, branch, analysis)
        await self._analyze_python(owner, repo, branch, analysis)
        await self._analyze_go(owner, repo, branch, analysis)
        await self._analyze_rust(owner, repo, branch, analysis)
        await self._analyze_php(owner, repo, branch, analysis)
        await self._analyze_ruby(owner, repo, branch, analysis)
        await self._analyze_docker(owner, repo, branch, analysis)
        # NOTE: env var detection disabled — user manages env vars manually
        # await self._analyze_env_variables(owner, repo, branch, analysis)

        # Detect external databases (Supabase, MongoDB Atlas, PlanetScale, etc.)
        await self._detect_external_database(owner, repo, branch, analysis)
        
        # Detect stateful indicators (WebSockets, file uploads, sessions, queues)
        self._detect_stateful_indicators(analysis)
        
        # Classify application type and recommend deployment
        self._classify_app_type(analysis)
        
        print(f"✓ Analysis complete: {analysis.get('detectedTechStack', 'Unknown')}")
        print(f"  App type: {analysis.get('appType', 'unknown')}")
        print(f"  Recommended deployment: {analysis.get('recommendedDeploymentType', 'unknown')}")
        
        return analysis
    
    async def _detect_monorepo(
        self,
        owner: str,
        repo: str,
        branch: str,
        analysis: Dict[str, Any]
    ):
        """Detect monorepo structure by scanning ALL subdirectories for frontend/backend markers."""

        # Get root directory contents
        root_contents = await self.github.fetch_directory_contents(owner, repo, "", branch)

        root_dirs = [item.get("name", "") for item in root_contents if item.get("type") == "dir"]
        root_files = [item.get("name", "") for item in root_contents if item.get("type") == "file"]

        # Check if there's a root package.json
        has_root_package = "package.json" in root_files

        found_frontend = None
        found_backend = None

        # Frontend config files that prove a directory is a frontend app
        FRONTEND_CONFIG_FILES = {
            "next.config.js", "next.config.mjs", "next.config.ts",
            "vite.config.js", "vite.config.ts", "vite.config.mjs",
            "vue.config.js", "nuxt.config.js", "nuxt.config.ts",
            "angular.json", "svelte.config.js",
            "gatsby-config.js", "gatsby-config.ts",
            "remix.config.js", "astro.config.mjs", "astro.config.ts",
        }
        # Frontend framework deps in package.json
        FRONTEND_DEPS = {
            "react", "react-dom", "next", "nuxt", "vue", "@vue/cli-service",
            "@angular/core", "svelte", "@sveltejs/kit", "astro", "gatsby",
            "vite", "@remix-run/react",
        }
        # Backend framework deps in package.json
        BACKEND_DEPS = {
            "express", "fastify", "koa", "hapi", "@nestjs/core", "@hono/node-server",
            "socket.io",
        }
        # Backend language markers (files that prove a directory is a backend)
        BACKEND_LANG_MARKERS = {
            "requirements.txt", "pyproject.toml",   # Python
            "go.mod",                                 # Go
            "Cargo.toml",                             # Rust
            "composer.json",                          # PHP
            "Gemfile",                                # Ruby
            "pom.xml", "build.gradle",                # Java
        }

        # Scan ALL root directories — don't assume names like "client" or "server"
        for d in root_dirs:
            # Skip obvious non-app directories
            if d.startswith(".") or d.lower() in {
                "node_modules", "dist", "build", "coverage", "docs",
                "scripts", "config", "public", "static", "assets",
                "tests", "test", "__tests__", "shared", "common",
                "lib", "utils", "packages", "types",
            }:
                continue

            # Fetch directory contents to check for markers
            dir_contents = await self.github.fetch_directory_contents(owner, repo, d, branch)
            dir_file_names = {item.get("name", "") for item in dir_contents if item.get("type") == "file"}

            # ── Check if this directory is a FRONTEND ─────────────────
            if not found_frontend:
                is_frontend = False
                # Check for frontend config files
                if dir_file_names & FRONTEND_CONFIG_FILES:
                    is_frontend = True
                # Check package.json for frontend deps
                if not is_frontend and "package.json" in dir_file_names:
                    pkg = await self.github.fetch_file_content(owner, repo, f"{d}/package.json", branch)
                    if pkg:
                        try:
                            pkg_data = json.loads(pkg)
                            deps = {**pkg_data.get("dependencies", {}), **pkg_data.get("devDependencies", {})}
                            if any(fw in deps for fw in FRONTEND_DEPS):
                                is_frontend = True
                                # Detect specific frontend framework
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
                                elif "gatsby" in deps:
                                    analysis["frontendFramework"] = "Gatsby"
                                elif "vite" in deps:
                                    analysis["frontendFramework"] = "Vite"
                        except json.JSONDecodeError:
                            pass

                if is_frontend:
                    found_frontend = d
                    analysis["hasFrontend"] = True
                    continue  # Don't check same dir for backend

            # ── Check if this directory is a BACKEND ──────────────────
            if not found_backend:
                is_backend = False
                # Check for backend language markers
                if dir_file_names & BACKEND_LANG_MARKERS:
                    is_backend = True

                # Check package.json for backend deps
                if not is_backend and "package.json" in dir_file_names:
                    pkg = await self.github.fetch_file_content(owner, repo, f"{d}/package.json", branch)
                    if pkg:
                        try:
                            pkg_data = json.loads(pkg)
                            deps = {**pkg_data.get("dependencies", {}), **pkg_data.get("devDependencies", {})}
                            if any(fw in deps for fw in BACKEND_DEPS):
                                is_backend = True
                                # Detect specific backend framework
                                if "express" in deps:
                                    analysis["backendFramework"] = "Express.js"
                                elif "@nestjs/core" in deps:
                                    analysis["backendFramework"] = "NestJS"
                                elif "fastify" in deps:
                                    analysis["backendFramework"] = "Fastify"
                                elif "koa" in deps:
                                    analysis["backendFramework"] = "Koa"

                                # Detect database from backend deps
                                if "mongoose" in deps or "mongodb" in deps:
                                    analysis["database"] = "MongoDB"
                                elif "pg" in deps or "postgres" in deps:
                                    analysis["database"] = "PostgreSQL"
                                elif "mysql" in deps or "mysql2" in deps:
                                    analysis["database"] = "MySQL"
                                elif "@prisma/client" in deps or "prisma" in deps:
                                    analysis["database"] = "Prisma (Multi-DB)"
                                elif "sequelize" in deps:
                                    analysis["database"] = "Sequelize (Multi-DB)"
                                elif "typeorm" in deps:
                                    analysis["database"] = "TypeORM (Multi-DB)"
                        except json.JSONDecodeError:
                            pass

                # Check Python backend
                if not is_backend and "requirements.txt" in dir_file_names:
                    req = await self.github.fetch_file_content(owner, repo, f"{d}/requirements.txt", branch)
                    if req:
                        is_backend = True
                        req_lower = req.lower()
                        if "fastapi" in req_lower:
                            analysis["backendFramework"] = "FastAPI"
                        elif "flask" in req_lower:
                            analysis["backendFramework"] = "Flask"
                        elif "django" in req_lower:
                            analysis["backendFramework"] = "Django"

                # Check Go backend
                if not is_backend and "go.mod" in dir_file_names:
                    is_backend = True
                    analysis["backendFramework"] = "Go"

                # Check Rust backend
                if not is_backend and "Cargo.toml" in dir_file_names:
                    is_backend = True
                    analysis["backendFramework"] = "Rust"

                # Check PHP/Laravel backend
                if not is_backend and "composer.json" in dir_file_names:
                    composer = await self.github.fetch_file_content(owner, repo, f"{d}/composer.json", branch)
                    if composer:
                        is_backend = True
                        try:
                            composer_data = json.loads(composer)
                            if "laravel/framework" in composer_data.get("require", {}):
                                analysis["backendFramework"] = "Laravel"
                            else:
                                analysis["backendFramework"] = "PHP"
                        except json.JSONDecodeError:
                            analysis["backendFramework"] = "PHP"

                # Check Ruby/Rails backend
                if not is_backend and "Gemfile" in dir_file_names:
                    gemfile = await self.github.fetch_file_content(owner, repo, f"{d}/Gemfile", branch)
                    if gemfile:
                        is_backend = True
                        if "rails" in gemfile.lower():
                            analysis["backendFramework"] = "Rails"
                        else:
                            analysis["backendFramework"] = "Ruby"

                if is_backend:
                    found_backend = d
                    analysis["hasBackend"] = True
                    analysis["apiRoutes"] = True
        
        # Determine if it's a monorepo
        if found_frontend and found_backend:
            analysis["isMonorepo"] = True
            analysis["monorepoStructure"] = {
                "frontend": found_frontend,
                "backend": found_backend
            }
            analysis["hasFrontend"] = True
            analysis["hasBackend"] = True
            print(f"  ✓ Detected monorepo: frontend={found_frontend}/, backend={found_backend}/")
        elif found_frontend and not has_root_package:
            # Frontend-only in subdirectory (no root package.json)
            analysis["isMonorepo"] = True
            analysis["monorepoStructure"] = {"frontend": found_frontend}
            analysis["hasFrontend"] = True
            print(f"  ✓ Detected monorepo with frontend in {found_frontend}/")
        elif found_backend and not has_root_package:
            analysis["isMonorepo"] = True
            analysis["monorepoStructure"] = {"backend": found_backend}
            analysis["hasBackend"] = True
            print(f"  ✓ Detected monorepo with backend in {found_backend}/")
    
    async def _analyze_nodejs(
        self,
        owner: str,
        repo: str,
        branch: str,
        analysis: Dict[str, Any]
    ):
        """Analyze Node.js/JavaScript projects"""
        
        # Determine where to look for package.json
        paths_to_check = ["package.json"]
        
        if analysis.get("isMonorepo") and analysis.get("monorepoStructure"):
            ms = analysis["monorepoStructure"]
            if "frontend" in ms:
                paths_to_check.insert(0, f"{ms['frontend']}/package.json")
            if "backend" in ms:
                paths_to_check.append(f"{ms['backend']}/package.json")
        
        for pkg_path in paths_to_check:
            package_json_content = await self.github.fetch_file_content(
                owner, repo, pkg_path, branch
            )
            
            if package_json_content:
                try:
                    package_json = json.loads(package_json_content)
                    analysis["language"] = "JavaScript/TypeScript"
                    
                    # Determine if this is frontend or backend
                    is_frontend_pkg = pkg_path != "package.json" and any(
                        d in pkg_path for d in ['client', 'frontend', 'web', 'app', 'ui']
                    )
                    is_backend_pkg = pkg_path != "package.json" and any(
                        d in pkg_path for d in ['server', 'backend', 'api', 'service']
                    )
                    
                    # Extract dependencies
                    deps = {
                        **package_json.get("dependencies", {}), 
                        **package_json.get("devDependencies", {})
                    }
                    
                    # For root or frontend package
                    if not is_backend_pkg:
                        analysis["dependencies"] = package_json.get("dependencies", {})
                        analysis["devDependencies"] = package_json.get("devDependencies", {})
                        
                        # Extract scripts
                        scripts = package_json.get("scripts", {})
                        analysis["buildCommand"] = scripts.get("build")
                        analysis["startCommand"] = scripts.get("start")
                        
                        lock_dir = pkg_path.rsplit("/", 1)[0] + "/" if "/" in pkg_path else ""
                        lockfiles = []
                        if await self.github.fetch_file_content(owner, repo, f"{lock_dir}pnpm-lock.yaml", branch):
                            lockfiles.append("pnpm-lock.yaml")
                        elif await self.github.fetch_file_content(owner, repo, f"{lock_dir}yarn.lock", branch):
                            lockfiles.append("yarn.lock")
                        elif await self.github.fetch_file_content(owner, repo, f"{lock_dir}package-lock.json", branch):
                            lockfiles.append("package-lock.json")
                        
                        # Detect frontend framework
                        if "next" in deps:
                            analysis["framework"] = "Next.js"
                            analysis["frontendFramework"] = "Next.js"
                            analysis["detectedTechStack"] = f"Next.js {deps.get('next', '')}"
                            analysis["hasFrontend"] = True
                            analysis["ports"] = [3000]
                            
                            # Next.js can be static OR server-side
                            # Check for API routes or server components
                            has_api = analysis.get("apiRoutes", False)
                            if not has_api:
                                # Check for pages/api or app/api
                                api_dir = pkg_path.rsplit("/", 1)[0] + "/" if "/" in pkg_path else ""
                                pages_api = await self.github.fetch_directory_contents(
                                    owner, repo, f"{api_dir}pages/api", branch
                                )
                                app_api = await self.github.fetch_directory_contents(
                                    owner, repo, f"{api_dir}app/api", branch
                                )
                                src_api = await self.github.fetch_directory_contents(
                                    owner, repo, f"{api_dir}src/app/api", branch
                                )
                                if pages_api or app_api or src_api:
                                    analysis["apiRoutes"] = True
                                    
                        elif "react" in deps and "react-scripts" in deps:
                            analysis["framework"] = "Create React App"
                            analysis["frontendFramework"] = "Create React App"
                            analysis["detectedTechStack"] = f"React {deps.get('react', '')}"
                            analysis["staticFiles"] = True
                            analysis["hasFrontend"] = True
                        elif "react" in deps and "vite" in deps:
                            analysis["framework"] = "Vite + React"
                            analysis["frontendFramework"] = "Vite + React"
                            analysis["detectedTechStack"] = f"Vite + React {deps.get('react', '')}"
                            analysis["staticFiles"] = True
                            analysis["hasFrontend"] = True
                        elif "vue" in deps:
                            analysis["framework"] = "Vue.js"
                            analysis["frontendFramework"] = "Vue.js"
                            analysis["detectedTechStack"] = f"Vue.js {deps.get('vue', '')}"
                            analysis["staticFiles"] = True
                            analysis["hasFrontend"] = True
                        elif "angular" in deps or "@angular/core" in deps:
                            analysis["framework"] = "Angular"
                            analysis["frontendFramework"] = "Angular"
                            analysis["detectedTechStack"] = f"Angular"
                            analysis["staticFiles"] = True
                            analysis["hasFrontend"] = True
                        elif "svelte" in deps or "@sveltejs/kit" in deps:
                            analysis["framework"] = "SvelteKit"
                            analysis["frontendFramework"] = "SvelteKit"
                            analysis["detectedTechStack"] = f"SvelteKit"
                            analysis["hasFrontend"] = True
                        
                        # If root package and has server frameworks, it's also an API
                        if not is_frontend_pkg:
                            if "express" in deps:
                                analysis["framework"] = analysis.get("framework") or "Express.js"
                                analysis["backendFramework"] = "Express.js"
                                analysis["apiRoutes"] = True
                                analysis["hasBackend"] = True
                                analysis["ports"] = analysis.get("ports") or [3000, 8080]
                            elif "fastify" in deps:
                                analysis["backendFramework"] = "Fastify"
                                analysis["apiRoutes"] = True
                                analysis["hasBackend"] = True
                            elif "@nestjs/core" in deps:
                                analysis["backendFramework"] = "NestJS"
                                analysis["apiRoutes"] = True
                                analysis["hasBackend"] = True
                        
                        # Detect database from this package
                        if not analysis.get("database"):
                            if "mongoose" in deps or "mongodb" in deps:
                                analysis["database"] = "MongoDB"
                            elif "pg" in deps or "postgres" in deps:
                                analysis["database"] = "PostgreSQL"
                            elif "mysql" in deps or "mysql2" in deps:
                                analysis["database"] = "MySQL"
                            elif "prisma" in deps or "@prisma/client" in deps:
                                analysis["database"] = "Prisma (Multi-DB)"
                            elif "sequelize" in deps:
                                analysis["database"] = "Sequelize (Multi-DB)"
                            elif "typeorm" in deps:
                                analysis["database"] = "TypeORM (Multi-DB)"
                        
                        # Extract Node version
                        engines = package_json.get("engines", {})
                        if "node" in engines:
                            analysis["nodeVersion"] = engines["node"]

                        package_dir = pkg_path.rsplit("/", 1)[0] if "/" in pkg_path else ""
                        package_contents = await self.github.fetch_directory_contents(
                            owner, repo, package_dir, branch
                        )
                        package_root_files = [
                            item.get("name", "") for item in package_contents if item.get("type") == "file"
                        ]
                        package_root_dirs = [
                            item.get("name", "") for item in package_contents if item.get("type") == "dir"
                        ]
                        existing_paths = list(package_root_files)
                        config_files = []

                        for dirname in ("dist", "build", "out", "public"):
                            if dirname in package_root_dirs:
                                existing_paths.append(dirname)
                                nested_contents = await self.github.fetch_directory_contents(
                                    owner, repo, f"{lock_dir}{dirname}".rstrip("/"), branch
                                )
                                if any(
                                    nested_item.get("type") == "file" and nested_item.get("name") == "index.html"
                                    for nested_item in nested_contents
                                ):
                                    existing_paths.append(f"{dirname}/index.html")

                        for config_name in (
                            "vite.config.ts", "vite.config.js", "vite.config.mjs",
                            "webpack.config.js", "webpack.config.ts",
                            "astro.config.mjs", "astro.config.js",
                            "gatsby-config.js", "nuxt.config.ts", "nuxt.config.js",
                            "svelte.config.js", "svelte.config.ts",
                        ):
                            if await self.github.fetch_file_content(owner, repo, f"{lock_dir}{config_name}", branch):
                                config_files.append(config_name)

                        strategy = infer_node_deployment_strategy(
                            package_json=package_json,
                            framework_hint=analysis.get("framework") or "",
                            api_routes=analysis.get("apiRoutes", False),
                            has_backend=analysis.get("hasBackend", False),
                            root_files=package_root_files,
                            root_dirs=package_root_dirs,
                            config_files=config_files,
                            existing_paths=existing_paths,
                            lockfiles=lockfiles,
                        )

                        analysis["deploymentStrategy"] = strategy
                        analysis["buildCommand"] = strategy.get("build_command")
                        analysis["installCommand"] = strategy.get("install_command")
                        analysis["startCommand"] = strategy.get("start_command") or analysis.get("startCommand")
                        analysis["packageManager"] = strategy.get("package_manager") or analysis.get("packageManager")
                        if strategy.get("project_type") in ("pure_static", "prebuilt_static", "node_static"):
                            analysis["staticFiles"] = True
                    
                    # Update tech stack for monorepo
                    if analysis.get("isMonorepo") and analysis.get("backendFramework"):
                        frontend = analysis.get("frontendFramework", "Unknown")
                        backend = analysis.get("backendFramework", "Unknown")
                        analysis["detectedTechStack"] = f"{frontend} + {backend} (Full-Stack)"
                    
                    print(f"  ✓ Detected Node.js project: {analysis['framework']} (from {pkg_path})")
                    
                except json.JSONDecodeError:
                    print(f"  ✗ Failed to parse {pkg_path}")
    
    async def _analyze_python(
        self,
        owner: str,
        repo: str,
        branch: str,
        analysis: Dict[str, Any]
    ):
        """Analyze Python projects"""
        
        # Check multiple paths for requirements.txt
        paths_to_check = ["requirements.txt"]
        
        if analysis.get("isMonorepo") and analysis.get("monorepoStructure"):
            ms = analysis["monorepoStructure"]
            if "backend" in ms:
                paths_to_check.insert(0, f"{ms['backend']}/requirements.txt")
        
        for req_path in paths_to_check:
            requirements = await self.github.fetch_file_content(
                owner, repo, req_path, branch
            )
            
            if requirements:
                analysis["language"] = analysis.get("language") or "Python"
                if analysis.get("language") == "JavaScript/TypeScript":
                    analysis["language"] = "JavaScript/TypeScript + Python"
                
                analysis["installCommand"] = analysis.get("installCommand") or "pip install -r requirements.txt"
                
                # Parse dependencies
                deps = {}
                for line in requirements.split('\n'):
                    line = line.strip()
                    if line and not line.startswith('#'):
                        match = re.match(r'^([a-zA-Z0-9\-_]+)([>=<~!]+)?(.+)?$', line)
                        if match:
                            package = match.group(1).lower()
                            version = match.group(3) if match.group(3) else ""
                            deps[package] = version
                
                # Merge with existing deps if monorepo
                if analysis.get("isMonorepo"):
                    analysis["dependencies"] = {**analysis.get("dependencies", {}), **deps}
                else:
                    analysis["dependencies"] = deps
                
                # Detect framework
                if "fastapi" in deps:
                    analysis["backendFramework"] = "FastAPI"
                    analysis["hasBackend"] = True
                    analysis["apiRoutes"] = True
                    analysis["ports"] = analysis.get("ports") or [8000]
                    if not analysis.get("frontendFramework"):
                        analysis["framework"] = "FastAPI"
                        analysis["detectedTechStack"] = "FastAPI"
                    analysis["startCommand"] = "uvicorn main:app --host 0.0.0.0 --port 8000"
                elif "flask" in deps:
                    analysis["backendFramework"] = "Flask"
                    analysis["hasBackend"] = True
                    analysis["apiRoutes"] = True
                    analysis["ports"] = analysis.get("ports") or [5000]
                    if not analysis.get("frontendFramework"):
                        analysis["framework"] = "Flask"
                        analysis["detectedTechStack"] = "Flask"
                    analysis["startCommand"] = "python app.py"
                elif "django" in deps:
                    analysis["backendFramework"] = "Django"
                    analysis["hasBackend"] = True
                    analysis["apiRoutes"] = True
                    analysis["ports"] = analysis.get("ports") or [8000]
                    if not analysis.get("frontendFramework"):
                        analysis["framework"] = "Django"
                        analysis["detectedTechStack"] = "Django"
                    analysis["startCommand"] = "python manage.py runserver 0.0.0.0:8000"
                
                # Detect database from Python deps
                if not analysis.get("database"):
                    if "pymongo" in deps or "motor" in deps:
                        analysis["database"] = "MongoDB"
                    elif "psycopg2" in deps or "asyncpg" in deps:
                        analysis["database"] = "PostgreSQL"
                    elif "mysqlclient" in deps or "pymysql" in deps:
                        analysis["database"] = "MySQL"
                    elif "sqlalchemy" in deps:
                        analysis["database"] = "SQLAlchemy (Multi-DB)"
                
                print(f"  ✓ Detected Python project: {analysis.get('backendFramework', 'Unknown')} (from {req_path})")
                break  # Only process first found
        
        # Check for Pipfile (pipenv)
        pipfile = await self.github.fetch_file_content(owner, repo, "Pipfile", branch)
        if pipfile:
            analysis["packageManager"] = analysis.get("packageManager") or "pipenv"
        
        # Check for pyproject.toml (poetry)
        pyproject = await self.github.fetch_file_content(owner, repo, "pyproject.toml", branch)
        if pyproject:
            analysis["packageManager"] = analysis.get("packageManager") or "poetry"
    
    async def _analyze_go(
        self,
        owner: str,
        repo: str,
        branch: str,
        analysis: Dict[str, Any]
    ):
        """Analyze Go projects"""
        go_mod = await self.github.fetch_file_content(owner, repo, "go.mod", branch)
        if not go_mod:
            return
        
        analysis["language"] = analysis.get("language") or "Go"
        if analysis.get("language") not in ("Go",) and analysis.get("language"):
            analysis["language"] = f"{analysis['language']} + Go"
        
        analysis["hasBackend"] = True
        analysis["apiRoutes"] = True
        analysis["ports"] = analysis.get("ports") or [8080]
        
        # Detect Go web framework from go.mod
        go_mod_lower = go_mod.lower()
        if "github.com/gin-gonic/gin" in go_mod_lower:
            analysis["backendFramework"] = "Gin"
            analysis["framework"] = analysis.get("framework") or "Gin"
            analysis["detectedTechStack"] = analysis.get("detectedTechStack") or "Go (Gin)"
        elif "github.com/labstack/echo" in go_mod_lower:
            analysis["backendFramework"] = "Echo"
            analysis["framework"] = analysis.get("framework") or "Echo"
            analysis["detectedTechStack"] = analysis.get("detectedTechStack") or "Go (Echo)"
        elif "github.com/gofiber/fiber" in go_mod_lower:
            analysis["backendFramework"] = "Fiber"
            analysis["framework"] = analysis.get("framework") or "Fiber"
            analysis["detectedTechStack"] = analysis.get("detectedTechStack") or "Go (Fiber)"
        elif "github.com/go-chi/chi" in go_mod_lower:
            analysis["backendFramework"] = "Chi"
            analysis["framework"] = analysis.get("framework") or "Chi"
            analysis["detectedTechStack"] = analysis.get("detectedTechStack") or "Go (Chi)"
        elif "github.com/gorilla/mux" in go_mod_lower:
            analysis["backendFramework"] = "Gorilla"
            analysis["framework"] = analysis.get("framework") or "Gorilla"
            analysis["detectedTechStack"] = analysis.get("detectedTechStack") or "Go (Gorilla)"
        else:
            analysis["backendFramework"] = analysis.get("backendFramework") or "Go"
            analysis["framework"] = analysis.get("framework") or "Go"
            analysis["detectedTechStack"] = analysis.get("detectedTechStack") or "Go"
        
        analysis["startCommand"] = analysis.get("startCommand") or "./server"
        analysis["buildCommand"] = "go build -o server ."
        
        # Detect database
        if not analysis.get("database"):
            if "gorm.io" in go_mod_lower or "github.com/lib/pq" in go_mod_lower:
                analysis["database"] = "PostgreSQL"
            elif "go.mongodb.org" in go_mod_lower:
                analysis["database"] = "MongoDB"
            elif "github.com/go-sql-driver/mysql" in go_mod_lower:
                analysis["database"] = "MySQL"
        
        print(f"  ✓ Detected Go project: {analysis.get('backendFramework', 'Go')}")

    async def _analyze_rust(
        self,
        owner: str,
        repo: str,
        branch: str,
        analysis: Dict[str, Any]
    ):
        """Analyze Rust projects"""
        cargo_toml = await self.github.fetch_file_content(owner, repo, "Cargo.toml", branch)
        if not cargo_toml:
            return
        
        analysis["language"] = analysis.get("language") or "Rust"
        if analysis.get("language") not in ("Rust",) and analysis.get("language"):
            analysis["language"] = f"{analysis['language']} + Rust"
        
        analysis["hasBackend"] = True
        analysis["apiRoutes"] = True
        analysis["ports"] = analysis.get("ports") or [8080]
        
        cargo_lower = cargo_toml.lower()
        if "actix-web" in cargo_lower:
            analysis["backendFramework"] = "Actix"
            analysis["framework"] = analysis.get("framework") or "Actix"
            analysis["detectedTechStack"] = analysis.get("detectedTechStack") or "Rust (Actix)"
        elif "rocket" in cargo_lower:
            analysis["backendFramework"] = "Rocket"
            analysis["framework"] = analysis.get("framework") or "Rocket"
            analysis["detectedTechStack"] = analysis.get("detectedTechStack") or "Rust (Rocket)"
        elif "axum" in cargo_lower:
            analysis["backendFramework"] = "Axum"
            analysis["framework"] = analysis.get("framework") or "Axum"
            analysis["detectedTechStack"] = analysis.get("detectedTechStack") or "Rust (Axum)"
        elif "warp" in cargo_lower:
            analysis["backendFramework"] = "Warp"
            analysis["framework"] = analysis.get("framework") or "Warp"
            analysis["detectedTechStack"] = analysis.get("detectedTechStack") or "Rust (Warp)"
        else:
            analysis["backendFramework"] = analysis.get("backendFramework") or "Rust"
            analysis["framework"] = analysis.get("framework") or "Rust"
            analysis["detectedTechStack"] = analysis.get("detectedTechStack") or "Rust"
        
        analysis["startCommand"] = analysis.get("startCommand") or "./server"
        analysis["buildCommand"] = "cargo build --release"
        
        # Detect database
        if not analysis.get("database"):
            if "diesel" in cargo_lower or "sqlx" in cargo_lower:
                analysis["database"] = "PostgreSQL"
            elif "mongodb" in cargo_lower:
                analysis["database"] = "MongoDB"
        
        print(f"  ✓ Detected Rust project: {analysis.get('backendFramework', 'Rust')}")

    async def _analyze_php(
        self,
        owner: str,
        repo: str,
        branch: str,
        analysis: Dict[str, Any]
    ):
        """Analyze PHP/Laravel/Symfony projects"""
        composer_json = await self.github.fetch_file_content(owner, repo, "composer.json", branch)
        if not composer_json:
            return
        
        analysis["language"] = analysis.get("language") or "PHP"
        if analysis.get("language") not in ("PHP",) and analysis.get("language"):
            analysis["language"] = f"{analysis['language']} + PHP"
        
        analysis["hasBackend"] = True
        analysis["apiRoutes"] = True
        
        try:
            composer = json.loads(composer_json)
            deps = composer.get("require", {})
            
            if "laravel/framework" in deps:
                analysis["backendFramework"] = "Laravel"
                analysis["framework"] = analysis.get("framework") or "Laravel"
                analysis["detectedTechStack"] = analysis.get("detectedTechStack") or f"Laravel {deps.get('laravel/framework', '')}"
                analysis["ports"] = analysis.get("ports") or [8000]
                analysis["startCommand"] = "php artisan serve --host=0.0.0.0 --port=8000"
                analysis["installCommand"] = analysis.get("installCommand") or "composer install --no-dev"
            elif "symfony/framework-bundle" in deps:
                analysis["backendFramework"] = "Symfony"
                analysis["framework"] = analysis.get("framework") or "Symfony"
                analysis["detectedTechStack"] = analysis.get("detectedTechStack") or "Symfony"
                analysis["ports"] = analysis.get("ports") or [8000]
                analysis["startCommand"] = "php -S 0.0.0.0:8000 -t public/"
            elif "slim/slim" in deps:
                analysis["backendFramework"] = "Slim"
                analysis["framework"] = analysis.get("framework") or "Slim"
                analysis["detectedTechStack"] = analysis.get("detectedTechStack") or "PHP (Slim)"
                analysis["ports"] = analysis.get("ports") or [8080]
            elif "codeigniter4/framework" in deps:
                analysis["backendFramework"] = "CodeIgniter"
                analysis["framework"] = analysis.get("framework") or "CodeIgniter"
                analysis["detectedTechStack"] = analysis.get("detectedTechStack") or "PHP (CodeIgniter)"
                analysis["ports"] = analysis.get("ports") or [8080]
            else:
                analysis["backendFramework"] = analysis.get("backendFramework") or "PHP"
                analysis["framework"] = analysis.get("framework") or "PHP"
                analysis["detectedTechStack"] = analysis.get("detectedTechStack") or "PHP"
                analysis["ports"] = analysis.get("ports") or [80]
            
            # Detect database
            if not analysis.get("database"):
                all_deps_str = str(deps).lower()
                if "pdo_pgsql" in all_deps_str or "doctrine/dbal" in all_deps_str:
                    analysis["database"] = "PostgreSQL"
                elif "pdo_mysql" in all_deps_str or "mysql" in all_deps_str:
                    analysis["database"] = "MySQL"
                elif "mongodb" in all_deps_str:
                    analysis["database"] = "MongoDB"
            
            print(f"  ✓ Detected PHP project: {analysis.get('backendFramework', 'PHP')}")
        except json.JSONDecodeError:
            print(f"  ✗ Failed to parse composer.json")

    async def _analyze_ruby(
        self,
        owner: str,
        repo: str,
        branch: str,
        analysis: Dict[str, Any]
    ):
        """Analyze Ruby/Rails/Sinatra projects"""
        gemfile = await self.github.fetch_file_content(owner, repo, "Gemfile", branch)
        if not gemfile:
            return
        
        analysis["language"] = analysis.get("language") or "Ruby"
        if analysis.get("language") not in ("Ruby",) and analysis.get("language"):
            analysis["language"] = f"{analysis['language']} + Ruby"
        
        analysis["hasBackend"] = True
        analysis["apiRoutes"] = True
        
        gemfile_lower = gemfile.lower()
        
        if "rails" in gemfile_lower:
            analysis["backendFramework"] = "Rails"
            analysis["framework"] = analysis.get("framework") or "Rails"
            analysis["detectedTechStack"] = analysis.get("detectedTechStack") or "Ruby on Rails"
            analysis["ports"] = analysis.get("ports") or [3000]
            analysis["startCommand"] = "bundle exec rails server -b 0.0.0.0 -p 3000"
            analysis["installCommand"] = analysis.get("installCommand") or "bundle install"
        elif "sinatra" in gemfile_lower:
            analysis["backendFramework"] = "Sinatra"
            analysis["framework"] = analysis.get("framework") or "Sinatra"
            analysis["detectedTechStack"] = analysis.get("detectedTechStack") or "Ruby (Sinatra)"
            analysis["ports"] = analysis.get("ports") or [4567]
            analysis["startCommand"] = "ruby app.rb"
        elif "hanami" in gemfile_lower:
            analysis["backendFramework"] = "Hanami"
            analysis["framework"] = analysis.get("framework") or "Hanami"
            analysis["detectedTechStack"] = analysis.get("detectedTechStack") or "Ruby (Hanami)"
            analysis["ports"] = analysis.get("ports") or [2300]
        else:
            analysis["backendFramework"] = analysis.get("backendFramework") or "Ruby"
            analysis["framework"] = analysis.get("framework") or "Ruby"
            analysis["detectedTechStack"] = analysis.get("detectedTechStack") or "Ruby"
            analysis["ports"] = analysis.get("ports") or [3000]
        
        # Detect database
        if not analysis.get("database"):
            if "pg" in gemfile_lower:
                analysis["database"] = "PostgreSQL"
            elif "mysql2" in gemfile_lower:
                analysis["database"] = "MySQL"
            elif "mongo" in gemfile_lower:
                analysis["database"] = "MongoDB"
            elif "sqlite" in gemfile_lower:
                analysis["database"] = "SQLite"
        
        print(f"  ✓ Detected Ruby project: {analysis.get('backendFramework', 'Ruby')}")

    async def _analyze_docker(
        self,
        owner: str,
        repo: str,
        branch: str,
        analysis: Dict[str, Any]
    ):
        """Analyze Docker configuration"""
        
        # Check root and monorepo paths
        paths = ["Dockerfile"]
        if analysis.get("isMonorepo") and analysis.get("monorepoStructure"):
            ms = analysis["monorepoStructure"]
            if "backend" in ms:
                paths.append(f"{ms['backend']}/Dockerfile")
            if "frontend" in ms:
                paths.append(f"{ms['frontend']}/Dockerfile")
        
        for docker_path in paths:
            dockerfile = await self.github.fetch_file_content(
                owner, repo, docker_path, branch
            )
            
            if dockerfile:
                analysis["hasDockerfile"] = True
                
                docker_config = {
                    "baseImage": None,
                    "exposedPorts": [],
                    "workdir": None,
                    "entrypoint": None,
                    "path": docker_path,
                }
                
                for line in dockerfile.split('\n'):
                    line = line.strip()
                    if line.startswith('FROM '):
                        docker_config["baseImage"] = line.replace('FROM ', '').split()[0]
                    elif line.startswith('EXPOSE '):
                        ports = line.replace('EXPOSE ', '').split()
                        docker_config["exposedPorts"].extend([int(p) for p in ports if p.isdigit()])
                    elif line.startswith('WORKDIR '):
                        docker_config["workdir"] = line.replace('WORKDIR ', '')
                    elif line.startswith('ENTRYPOINT '):
                        docker_config["entrypoint"] = line.replace('ENTRYPOINT ', '')
                
                analysis["dockerConfig"] = docker_config
                if docker_config["exposedPorts"]:
                    analysis["ports"] = docker_config["exposedPorts"]
                
                print(f"  ✓ Found Dockerfile at {docker_path} (base: {docker_config['baseImage']})")
                break
    
    async def _analyze_env_variables(
        self,
        owner: str,
        repo: str,
        branch: str,
        analysis: Dict[str, Any]
    ):
        """Detect required environment variables from .env files AND source code scanning."""

        # ── Part 1: .env file scanning (existing logic) ─────────────────
        paths = [".env.example", ".env.template"]
        if analysis.get("isMonorepo") and analysis.get("monorepoStructure"):
            ms = analysis["monorepoStructure"]
            if "backend" in ms:
                paths.insert(0, f"{ms['backend']}/.env.example")
                paths.insert(1, f"{ms['backend']}/.env.template")
            if "frontend" in ms:
                paths.append(f"{ms['frontend']}/.env.example")

        for env_path in paths:
            env_content = await self.github.fetch_file_content(
                owner, repo, env_path, branch
            )

            if env_content:
                env_vars = []
                for line in env_content.split('\n'):
                    line = line.strip()
                    if line and not line.startswith('#') and '=' in line:
                        var_name = line.split('=')[0].strip()
                        env_vars.append(var_name)

                if env_vars:
                    analysis["envVariables"] = list(set(analysis.get("envVariables", []) + env_vars))
                    print(f"  ✓ Found {len(env_vars)} env variables in {env_path}")

        # ── Part 2: Source code scanning for actual env var usage ───────
        await self._scan_source_for_env_vars(owner, repo, branch, analysis)

    async def _scan_source_for_env_vars(
        self,
        owner: str,
        repo: str,
        branch: str,
        analysis: Dict[str, Any]
    ):
        """
        Scan source code files for actual environment variable names used.

        Detects patterns like:
          - process.env.VAR_NAME          (Node.js / Next.js / React)
          - import.meta.env.VAR_NAME      (Vite / SvelteKit)
          - os.environ["VAR_NAME"]        (Python)
          - os.environ.get("VAR_NAME")    (Python)
          - os.getenv("VAR_NAME")         (Python)
          - env("VAR_NAME")               (PHP/Laravel)
          - ENV["VAR_NAME"]               (Ruby)
          - ENV.fetch("VAR_NAME")         (Ruby)
          - std::env::var("VAR_NAME")     (Rust)
          - os.Getenv("VAR_NAME")         (Go)

        Results are stored in analysis["scannedEnvVars"] as a list of
        { name, usage_type, file } dicts. The var names are also merged
        into analysis["envVariables"] so they flow downstream.
        """
        import re as _re

        # Regex patterns for each language's env var access
        ENV_PATTERNS = [
            # Node.js / React / Next.js
            (_re.compile(r'process\.env\.([A-Z_][A-Z0-9_]*)'), "process_env"),
            (_re.compile(r'process\.env\["([A-Z_][A-Z0-9_]*)"\]'), "process_env"),
            (_re.compile(r'process\.env\[\'([A-Z_][A-Z0-9_]*)\'\]'), "process_env"),
            # Vite / SvelteKit
            (_re.compile(r'import\.meta\.env\.([A-Z_][A-Z0-9_]*)'), "import_meta_env"),
            (_re.compile(r'import\.meta\.env\["([A-Z_][A-Z0-9_]*)"\]'), "import_meta_env"),
            # Python
            (_re.compile(r'os\.environ\.get\(["\']([A-Z_][A-Z0-9_]*)["\']\)'), "os_environ"),
            (_re.compile(r'os\.environ\["([A-Z_][A-Z0-9_]*)"\]'), "os_environ"),
            (_re.compile(r'os\.environ\[\'([A-Z_][A-Z0-9_]*)\'\]'), "os_environ"),
            (_re.compile(r'os\.getenv\(["\']([A-Z_][A-Z0-9_]*)["\']\)'), "os_getenv"),
            # PHP / Laravel
            (_re.compile(r'env\(["\']([A-Z_][A-Z0-9_]*)["\']\)'), "php_env"),
            # Ruby
            (_re.compile(r'ENV\["([A-Z_][A-Z0-9_]*)"\]'), "ruby_env"),
            (_re.compile(r'ENV\[\'([A-Z_][A-Z0-9_]*)\'\]'), "ruby_env"),
            (_re.compile(r'ENV\.fetch\(["\']([A-Z_][A-Z0-9_]*)["\']\)'), "ruby_env"),
            # Rust
            (_re.compile(r'std::env::var\(["\']([A-Z_][A-Z0-9_]*)["\']\)'), "rust_env"),
            (_re.compile(r'env!\("([A-Z_][A-Z0-9_]*)"\)'), "rust_env_macro"),
            # Go
            (_re.compile(r'os\.Getenv\(["\']([A-Z_][A-Z0-9_]*)["\']\)'), "go_env"),
        ]

        # Files to scan — target source code, not node_modules or lock files
        SCAN_EXTENSIONS = {
            ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",   # JS/TS
            ".py",                                             # Python
            ".php",                                            # PHP
            ".rb",                                             # Ruby
            ".rs",                                             # Rust
            ".go",                                             # Go
            ".svelte", ".vue",                                 # SFC
        }

        # Directories to scan (relative to repo root or component dir)
        SCAN_DIRS = ["src", "lib", "app", "pages", "components", "api", "server", "client"]
        if analysis.get("isMonorepo") and analysis.get("monorepoStructure"):
            ms = analysis["monorepoStructure"]
            for role, path in ms.items():
                SCAN_DIRS.append(path)

        scanned_vars = {}  # var_name → { usage_type, files }

        # Directories to skip during recursion
        SKIP_DIRS = {
            "node_modules", ".git", "vendor", "__pycache__", ".next",
            "dist", "build", "out", "coverage", ".husky", ".github",
        }

        async def _scan_dir(scan_dir: str, depth: int = 0):
            """Recursively scan a directory for env var references in source files."""
            if depth > 3:
                return  # Limit recursion depth to avoid excessive API calls

            try:
                contents = await self.github.fetch_directory_contents(owner, repo, scan_dir, branch)
            except Exception:
                return

            for item in contents:
                name = item.get("name", "")
                item_type = item.get("type", "")
                path = item.get("path", f"{scan_dir}/{name}")
                ext = "." + name.rsplit(".", 1)[-1] if "." in name else ""

                if item_type == "file" and ext in SCAN_EXTENSIONS:
                    try:
                        content = await self.github.fetch_file_content(owner, repo, path, branch)
                    except Exception:
                        continue

                    if not content:
                        continue

                    for pattern, usage_type in ENV_PATTERNS:
                        for match in pattern.finditer(content):
                            var_name = match.group(1)
                            # Skip obvious non-env names (lowercase, too short, common JS globals)
                            if len(var_name) < 2 or var_name in (
                                "NODE_ENV", "ENV", "DEBUG", "HOME", "PATH",
                                "USER", "SHELL", "LANG", "TERM", "PWD",
                                "TEMP", "TMP", "OS", "GOOS", "GOARCH",
                                "CGO_ENABLED", "GOPATH", "GOROOT",
                            ):
                                continue

                            if var_name not in scanned_vars:
                                scanned_vars[var_name] = {
                                    "name": var_name,
                                    "usage_type": usage_type,
                                    "files": [path],
                                }
                            else:
                                if usage_type not in scanned_vars[var_name]["usage_type"]:
                                    scanned_vars[var_name]["usage_type"] += f",{usage_type}"
                                if path not in scanned_vars[var_name]["files"]:
                                    scanned_vars[var_name]["files"].append(path)

                elif item_type == "dir" and name not in SKIP_DIRS and not name.startswith("."):
                    await _scan_dir(path, depth + 1)

        for scan_dir in SCAN_DIRS:
            await _scan_dir(scan_dir)

        # Also scan root-level config files that commonly reference env vars
        CONFIG_FILES = [
            "next.config.js", "next.config.ts", "next.config.mjs",
            "vite.config.ts", "vite.config.js",
            "nuxt.config.ts", "nuxt.config.js",
        ]
        for cfg_file in CONFIG_FILES:
            content = await self.github.fetch_file_content(owner, repo, cfg_file, branch)
            if not content:
                continue
            for pattern, usage_type in ENV_PATTERNS:
                for match in pattern.finditer(content):
                    var_name = match.group(1)
                    if len(var_name) < 2 or var_name in ("NODE_ENV",):
                        continue
                    if var_name not in scanned_vars:
                        scanned_vars[var_name] = {
                            "name": var_name,
                            "usage_type": usage_type,
                            "files": [cfg_file],
                        }
                    elif cfg_file not in scanned_vars[var_name]["files"]:
                        scanned_vars[var_name]["files"].append(cfg_file)

        # Store results
        if scanned_vars:
            var_list = list(scanned_vars.values())
            analysis["scannedEnvVars"] = var_list

            # Merge scanned var names into envVariables so they flow downstream
            scanned_names = list(scanned_vars.keys())
            existing = set(analysis.get("envVariables", []))
            newly_found = [n for n in scanned_names if n not in existing]
            if newly_found:
                analysis["envVariables"] = list(existing) + newly_found

            print(f"  ✓ Source scan found {len(scanned_vars)} env vars: {', '.join(sorted(scanned_vars.keys())[:10])}{'...' if len(scanned_vars) > 10 else ''}")
    
    async def _analyze_structure(
        self,
        owner: str,
        repo: str,
        branch: str,
        analysis: Dict[str, Any]
    ):
        """Analyze repository structure"""
        
        root_contents = await self.github.fetch_directory_contents(owner, repo, "", branch)
        
        structure = {
            "hasPublicFolder": False,
            "hasSrcFolder": False,
            "hasApiFolder": False,
            "hasTestFolder": False,
            "hasClientFolder": False,
            "hasServerFolder": False,
            "configFiles": [],
            "rootDirs": [],
            "rootFiles": [],
        }
        
        for item in root_contents:
            name = item.get("name", "")
            item_type = item.get("type", "")
            
            if item_type == "dir":
                structure["rootDirs"].append(name)
                if name == "public":
                    structure["hasPublicFolder"] = True
                elif name == "src":
                    structure["hasSrcFolder"] = True
                elif name == "api":
                    structure["hasApiFolder"] = True
                    analysis["apiRoutes"] = True
                elif name in ["test", "tests", "__tests__"]:
                    structure["hasTestFolder"] = True
                elif name in ["client", "frontend", "web"]:
                    structure["hasClientFolder"] = True
                elif name in ["server", "backend", "api"]:
                    structure["hasServerFolder"] = True
            elif item_type == "file":
                structure["rootFiles"].append(name)
                if name in ["next.config.js", "next.config.ts", "next.config.mjs",
                           "vite.config.js", "vite.config.ts",
                           "vue.config.js",
                           "tsconfig.json", "webpack.config.js", ".babelrc",
                           "angular.json", "svelte.config.js"]:
                    structure["configFiles"].append(name)
        
        analysis["fileStructure"] = structure
        
        # Determine if it's a static site based on structure
        if structure["hasPublicFolder"] and not analysis.get("apiRoutes"):
            analysis["staticFiles"] = True
    
    async def _detect_external_database(
        self,
        owner: str,
        repo: str,
        branch: str,
        analysis: Dict[str, Any]
    ):
        """
        Detect external database services (Supabase, MongoDB Atlas, PlanetScale, Neon, Firebase).
        If found, set needsRDS=False to avoid unnecessary RDS costs.
        """
        external_db_patterns = {
            "supabase": ["supabase.co", "SUPABASE_URL", "SUPABASE_ANON_KEY", "SUPABASE_SERVICE_KEY"],
            "mongodb_atlas": ["mongodb.net", "mongodb+srv://", "MONGODB_URI", "MONGO_URL", "ATLAS_URI"],
            "planetscale": ["psdb.cloud", "planetscale.com", "DATABASE_URL"],
            "neon": ["neon.tech", "neon.database"],
            "firebase": ["FIREBASE_PROJECT_ID", "FIRESTORE_EMULATOR_HOST", "firebase.json"],
            "airtable": ["AIRTABLE_API_KEY", "AIRTABLE_BASE_ID"],
            "upstash": ["UPSTASH_REDIS_URL", "UPSTASH_REDIS_REST_URL"],
            "turso": ["turso.io", "TURSO_DATABASE_URL"],
        }
        
        # Files to check for database connection strings
        env_files = [".env.example", ".env.sample", ".env.local.example", "config/database.yml", 
                     "knexfile.js", "ormconfig.json", "prisma/schema.prisma", "drizzle.config.ts"]
        
        detected_provider = None
        detection_source = None
        
        for env_file in env_files:
            content = await self.github.fetch_file_content(owner, repo, env_file, branch)
            if content:
                content_lower = content.lower()
                for provider, patterns in external_db_patterns.items():
                    for pattern in patterns:
                        if pattern.lower() in content_lower:
                            detected_provider = provider
                            detection_source = env_file
                            break
                    if detected_provider:
                        break
            if detected_provider:
                break
        
        # Also check firebase.json existence
        if not detected_provider:
            firebase_config = await self.github.fetch_file_content(owner, repo, "firebase.json", branch)
            if firebase_config:
                detected_provider = "firebase"
                detection_source = "firebase.json"
        
        if detected_provider:
            analysis["externalDatabase"] = {
                "detected": True,
                "provider": detected_provider,
                "detectionSource": detection_source,
                "needsRDS": False
            }
            print(f"  ✓ External database detected: {detected_provider} (from {detection_source})")
        else:
            # Check if app needs a database but no external provider found
            has_db_deps = analysis.get("database") is not None
            analysis["externalDatabase"] = {
                "detected": False,
                "provider": None,
                "needsRDS": has_db_deps  # Only need RDS if database deps found but no external provider
            }
    
    def _detect_stateful_indicators(self, analysis: Dict[str, Any]):
        """
        Detect stateful indicators that require ECS instead of Lambda.
        WebSockets, file uploads, sessions, background jobs = stateful = ECS required.
        """
        stateful_libraries = {
            # Node.js stateful libraries
            "socket.io": "websockets",
            "ws": "websockets", 
            "socket.io-client": "websockets",
            "multer": "file_uploads",
            "busboy": "file_uploads",
            "formidable": "file_uploads",
            "express-session": "sessions",
            "express-fileupload": "file_uploads",
            "bull": "background_jobs",
            "bee-queue": "background_jobs",
            "agenda": "background_jobs",
            
            # Python stateful libraries
            "websockets": "websockets",
            "python-socketio": "websockets",
            "channels": "websockets",
            "celery": "background_jobs",
            "dramatiq": "background_jobs",
            "huey": "background_jobs",
            "rq": "background_jobs",
            "flask-session": "sessions",
            "django-channels": "websockets",
            
            # PHP stateful libraries
            "laravel/horizon": "background_jobs",
            "pusher/pusher-php-server": "websockets",
            "beyondcode/laravel-websockets": "websockets",
            "predis/predis": "sessions",  # Often used for sessions
            
            # Ruby stateful libraries
            "actioncable": "websockets",
            "sidekiq": "background_jobs",
            "resque": "background_jobs",
            "delayed_job": "background_jobs",
        }
        
        deps = analysis.get("dependencies", {})
        deps_str = " ".join(deps.keys()).lower() if deps else ""
        
        stateful_indicators = []
        has_websockets = False
        has_file_uploads = False
        has_sessions = False
        has_background_jobs = False
        
        for lib, indicator_type in stateful_libraries.items():
            if lib.lower() in deps_str:
                stateful_indicators.append(lib)
                if indicator_type == "websockets":
                    has_websockets = True
                elif indicator_type == "file_uploads":
                    has_file_uploads = True
                elif indicator_type == "sessions":
                    has_sessions = True
                elif indicator_type == "background_jobs":
                    has_background_jobs = True
        
        is_stateless = not (has_websockets or has_file_uploads or has_sessions or has_background_jobs)
        
        analysis["statefulAnalysis"] = {
            "isStateless": is_stateless,
            "hasWebSockets": has_websockets,
            "hasFileUploads": has_file_uploads,
            "hasSessions": has_sessions,
            "hasBackgroundJobs": has_background_jobs,
            "statefulIndicators": stateful_indicators
        }
        
        if not is_stateless:
            print(f"  ⚠ Stateful indicators detected: {stateful_indicators}")
        else:
            print(f"  ✓ Application is stateless (Lambda-compatible)")
    
    def _classify_app_type(self, analysis: Dict[str, Any]):
        """
        Classify the application type and recommend the CHEAPEST deployment that works.
        
        Priority order (cheapest first):
        1. static_site: S3 + CloudFront ($1-5/mo)
        2. ecs_app: ECS Fargate ($35-50/mo) - for stateful/stateless apps
        3. ecs_with_db: ECS + RDS ($50-80/mo) - only if no external DB
        """
        has_frontend = analysis.get("hasFrontend", False)
        has_backend = analysis.get("hasBackend", False)
        has_api = analysis.get("apiRoutes", False)
        has_db = analysis.get("database") is not None
        has_docker = analysis.get("hasDockerfile", False)
        is_static = analysis.get("staticFiles", False)
        framework = analysis.get("framework", "")
        
        # Get stateful analysis (set by _detect_stateful_indicators)
        stateful_analysis = analysis.get("statefulAnalysis", {})
        is_stateless = stateful_analysis.get("isStateless", True)
        
        # Get external database analysis (set by _detect_external_database)
        external_db = analysis.get("externalDatabase", {})
        has_external_db = external_db.get("detected", False)
        needs_rds = external_db.get("needsRDS", False) and not has_external_db
        
        # ═══════════════════════════════════════════════════════════════
        # STEP 1: Classify app type
        # ═══════════════════════════════════════════════════════════════
        
        if has_frontend and has_backend:
            analysis["appType"] = "fullstack"
        elif framework and "Next" in framework and has_api:
            analysis["appType"] = "fullstack"
        elif has_backend and not has_frontend:
            analysis["appType"] = "api"
        elif is_static and not has_api and not has_backend:
            analysis["appType"] = "static"
        elif has_frontend and not has_backend:
            analysis["appType"] = "frontend_only" if not has_api else "fullstack"
        elif has_api or has_db or has_backend:
            analysis["appType"] = "fullstack" if has_frontend else "api"
        else:
            analysis["appType"] = "unknown"
        
        # ═══════════════════════════════════════════════════════════════
        # STEP 2: Recommend deployment (CHEAPEST that works)
        # ═══════════════════════════════════════════════════════════════
        
        # Static sites → S3 + CloudFront (cheapest)
        if analysis["appType"] in ["static", "frontend_only"]:
            analysis["recommendedDeploymentType"] = "static_site"
            print(f"  → Static site: recommending S3 + CloudFront ($1-5/mo)")
        
        # API-only apps → Check if Lambda-compatible
        elif analysis["appType"] == "api":
            if is_stateless:
                # Stateless API → ECS (Lambda not yet available)
                analysis["recommendedDeploymentType"] = "ecs_app"
                print(f"  → Stateless API: recommending ECS ($35-50/mo) - Lambda not yet available")
            else:
                # Stateful API → ECS required
                if needs_rds:
                    analysis["recommendedDeploymentType"] = "ecs_with_db"
                    print(f"  → Stateful API with local DB: recommending ECS + RDS ($50-80/mo)")
                else:
                    analysis["recommendedDeploymentType"] = "ecs_app"
                    print(f"  → Stateful API: recommending ECS ($35-50/mo)")
        
        # Fullstack apps → Check stateful indicators
        elif analysis["appType"] == "fullstack":
            if is_stateless and not needs_rds:
                # Stateless fullstack with external DB → ECS (Lambda not yet available)
                analysis["recommendedDeploymentType"] = "ecs_app"
                print(f"  → Stateless fullstack with external DB: recommending ECS ($35-50/mo) - Lambda not yet available")
            elif needs_rds:
                analysis["recommendedDeploymentType"] = "ecs_with_db"
                print(f"  → Fullstack with local DB: recommending ECS + RDS ($50-80/mo)")
            else:
                analysis["recommendedDeploymentType"] = "ecs_app"
                print(f"  → Fullstack app: recommending ECS ($35-50/mo)")
        
        # Fallback
        else:
            analysis["recommendedDeploymentType"] = "ecs_app"
            print(f"  → Unknown app type: defaulting to ECS ($35-50/mo)")
        
        # ═══════════════════════════════════════════════════════════════
        # STEP 3: Log cost optimization decisions
        # ═══════════════════════════════════════════════════════════════
        
        if has_external_db:
            print(f"  💰 Cost optimization: External DB ({external_db.get('provider')}) detected - no RDS needed")
        
        if is_stateless and analysis["recommendedDeploymentType"] == "ecs_app":
            print(f"  💰 Cost optimization: Stateless app — Lambda could save ~$34/mo when available")


async def analyze_repository(
    owner: str,
    repo: str,
    branch: str = "main",
    github_token: Optional[str] = None
) -> Dict[str, Any]:
    """
    Convenience function to analyze a repository.
    Tries v2.0 deep analysis first (clones repo), falls back to v1.0 (GitHub API).
    """
    try:
        result = await analyze_repository_v2(owner, repo, branch, github_token)
        if result:
            return result
    except Exception as e:
        print(f"V2 analysis failed, falling back to v1: {str(e)}")
    
    # Fallback to v1.0 GitHub API-based analysis
    from .github_service import GitHubService
    
    github_service = GitHubService(github_token)
    analyzer = CodeAnalyzer(github_service)
    
    return await analyzer.analyze_repository(owner, repo, branch)


async def analyze_repository_v2(
    owner: str,
    repo: str,
    branch: str = "main",
    github_token: Optional[str] = None,
    app_id: str = ""
) -> Optional[Dict[str, Any]]:
    """
    V2.0 deep analysis: clones the repo locally and runs the full scanner.
    Used as fallback when CodeBuild is not available.
    """
    import tempfile
    import shutil
    import subprocess
    import asyncio
    import sys
    from pathlib import Path

    # Build clone URL
    if github_token:
        clone_url = f"https://x-access-token:{github_token}@github.com/{owner}/{repo}.git"
    else:
        clone_url = f"https://github.com/{owner}/{repo}.git"

    temp_dir = None
    try:
        temp_dir = tempfile.mkdtemp(prefix="opsynth-analysis-")
        print(f"V2 Analysis: Cloning {owner}/{repo}@{branch} to {temp_dir}")

        # Clone repo (shallow for speed)
        clone_result = await asyncio.to_thread(
            subprocess.run,
            ["git", "clone", "--depth", "1", "--branch", branch, clone_url, temp_dir],
            capture_output=True, text=True, timeout=120
        )

        if clone_result.returncode != 0:
            print(f"Git clone failed: {clone_result.stderr}")
            return None

        # Run v2 analyzer
        scripts_dir = Path(__file__).parent.parent.parent / "scripts"
        sys.path.insert(0, str(scripts_dir))
        from analyze_repo import RepositoryAnalyzer

        analyzer = RepositoryAnalyzer(repo_path=temp_dir, app_id=app_id)
        report = await asyncio.to_thread(analyzer.analyze)

        print(f"V2 Analysis complete: {report.get('classification', {}).get('primaryType', 'unknown')}")
        return report

    except FileNotFoundError:
        print("Git not found, V2 analysis unavailable")
        return None
    except Exception as e:
        print(f"V2 analysis error: {str(e)}")
        import traceback
        traceback.print_exc()
        return None
    finally:
        if temp_dir:
            try:
                shutil.rmtree(temp_dir, ignore_errors=True)
            except Exception:
                pass
