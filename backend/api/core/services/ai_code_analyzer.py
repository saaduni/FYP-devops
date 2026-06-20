"""
AI-Powered Code Analyzer — Uses LLM to analyze GitHub repositories.

Instead of relying on rule-based regex/keyword matching, this service:
1. Fetches repository structure and key files via GitHub API
2. Sends the collected info to an LLM (OpenRouter) for intelligent analysis
3. Returns structured analysis with AI-generated insights and recommendations

The LLM understands context, detects patterns, and provides recommendations
that go beyond what simple pattern matching can achieve.
"""

import json
import os
import re
import httpx
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple, Set
from .github_service import GitHubService

# Robust load: backend/api/core/ shadows backend/core/ on sys.path when running from backend/api/
import importlib.util
from pathlib import Path

_log_artifacts_path = None
for _p in Path(__file__).resolve().parents:
    _cand = _p / "core" / "log_artifacts.py"
    if _cand.exists():
        _log_artifacts_path = _cand
        break
if _log_artifacts_path:
    _spec = importlib.util.spec_from_file_location("log_artifacts", _log_artifacts_path)
    _log_mod = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_log_mod)
    write_ai_response = _log_mod.write_ai_response
else:
    def write_ai_response(*args, **kwargs):
        pass


# OpenRouter configuration — must match ai_agent_service.py
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "anthropic/claude-3.5-sonnet")
OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"

NOISE_DIR_NAMES = {
    ".git",
    "node_modules",
    "venv",
    ".venv",
    "dist",
    "build",
    "target",
    "__pycache__",
}
NOISE_FILE_NAMES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "Pipfile.lock",
}
NOISE_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
    ".ico",
    ".pdf",
    ".zip",
    ".tar",
    ".gz",
    ".mp4",
    ".mov",
    ".avi",
}
FRONTEND_DIR_HINTS = ("frontend", "client", "web", "ui")
# 'src' and 'app' removed — they match every React project's component tree
# causing 40+ unnecessary file fetches. Config files + entrypoints are enough.
BACKEND_DIR_HINTS = ("backend", "server", "api", "services")
CODE_EXTENSIONS = {
    ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
    ".py", ".go", ".rb", ".php", ".java", ".kt",
}
FRONTEND_SOURCE_EXTENSIONS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}
MAX_CODE_SCAN_FILES = 25
MAX_PROFILE_KEY_FILES = 16
MAX_FILE_CONTENT_CHARS = 8000
COMPUTE_HEAVY_PACKAGES = {
    "torch",
    "tensorflow",
    "pandas",
    "ffmpeg",
    "sharp",
    "opencv-python",
}


class AICodeAnalyzer:
    """
    AI-powered repository analyzer that uses an LLM to understand code structure,
    detect frameworks, classify application type, and provide deployment recommendations.
    """

    def __init__(self, github_service: Optional[GitHubService] = None):
        self.github = github_service

    async def _call_openrouter(self, messages: List[Dict[str, str]], max_tokens: int = 4000) -> Optional[str]:
        if not OPENROUTER_API_KEY:
            return None
        
        max_retries = 2
        for attempt in range(max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=30.0) as client:
                    response = await client.post(
                        OPENROUTER_API_URL,
                        headers={
                            "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                            "Content-Type": "application/json",
                            "HTTP-Referer": "https://opsynth.ai",
                            "X-Title": "OpSynth AI Code Analyzer"
                        },
                        json={
                            "model": OPENROUTER_MODEL,
                            "messages": messages,
                            "max_tokens": max_tokens,
                            "stream": False,
                            "temperature": 0.1,
                        }
                    )
                    if response.status_code == 200:
                        result = response.json()
                        return result.get("choices", [{}])[0].get("message", {}).get("content")
                    elif response.status_code == 429 and attempt < max_retries:
                        import asyncio
                        await asyncio.sleep(2 ** (attempt + 1))
                    else:
                        break
            except Exception as e:
                print(f"Warning: OpenRouter call failed: {e}")
                if attempt >= max_retries:
                    break
        return None

    async def _plan_files_to_scan_with_llm(
        self,
        all_paths: List[str],
        base_files: Dict[str, str]
    ) -> List[str]:
        """
        First pass: Uses a fast LLM request to analyze the repository file tree
        and package manifests, then return a list of important files to fetch.
        """
        if not OPENROUTER_API_KEY:
            return []

        file_tree = self._build_file_tree_map(all_paths)
        package_json_summary = ""
        for p, content in base_files.items():
            if p.endswith("package.json"):
                try:
                    pkg = json.loads(content)
                    deps = {**(pkg.get("dependencies") or {}), **(pkg.get("devDependencies") or {})}
                    package_json_summary += f"\n- {p}: dependencies={list(deps.keys())[:30]}"
                except Exception:
                    pass

        system_prompt = (
            "You are a repository structure parser. Your job is to select the most important files "
            "in a codebase that will help a deployment analyzer detect API routes, network calls, "
            "database adapters, and frontend-backend communication. Respond ONLY with a valid JSON array of strings."
        )

        user_prompt = f"""Given this repository's file structure and package manifests, return a list of up to 12 files (file paths relative to the root) that are most critical to read in order to analyze:
1. How the frontend communicates with the backend (where API calls/clients are defined).
2. Routing configuration (e.g. Next.js pages/app routes, Vite routers).
3. Server-side rendering (SSR) setup.
4. Database connections, ORMs, and configurations.

File Tree:
{file_tree}

Manifests Summary:
{package_json_summary}

Respond ONLY with a JSON array of strings containing the file paths. Do not include markdown formatting or explanation text.
Example output:
[
  "src/lib/api.ts",
  "src/hooks/useApi.ts",
  "src/app/layout.tsx"
]"""

        try:
            print("🔍 Two-Pass: Planning key files to scan using LLM...")
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ]
            
            raw_response = await self._call_openrouter(messages, max_tokens=1000)
            if not raw_response:
                return []

            cleaned = raw_response.strip()
            if cleaned.startswith("```"):
                first_newline = cleaned.index("\n")
                last_backticks = cleaned.rfind("```")
                if last_backticks > first_newline:
                    cleaned = cleaned[first_newline + 1:last_backticks].strip()
            
            start = cleaned.find("[")
            end = cleaned.rfind("]") + 1
            if start != -1 and end != -1:
                cleaned = cleaned[start:end]

            paths = json.loads(cleaned)
            if isinstance(paths, list):
                existing_paths = [p for p in paths if isinstance(p, str) and p in all_paths]
                print(f"✓ Two-Pass: LLM selected {len(existing_paths)} critical files to scan: {existing_paths}")
                return existing_paths
        except Exception as e:
            print(f"Warning: Two-pass file selection failed: {e}")
        return []


    @staticmethod
    def _should_prune_path(path: str, is_dir: bool) -> bool:
        parts = [p for p in path.replace("\\", "/").split("/") if p]
        if not parts:
            return False
        if any(part in NOISE_DIR_NAMES for part in parts):
            return True
        name = parts[-1].lower()
        if not is_dir:
            if name in NOISE_FILE_NAMES:
                return True
            suffix = Path(name).suffix.lower()
            if suffix in NOISE_EXTENSIONS:
                return True
        return False

    @staticmethod
    def _build_file_tree_map(paths: List[str]) -> str:
        root: Dict[str, Any] = {}
        for raw in sorted(set(paths)):
            clean = raw.strip("/").replace("\\", "/")
            if not clean:
                continue
            node = root
            parts = [p for p in clean.split("/") if p]
            for part in parts:
                node = node.setdefault(part, {})

        lines: List[str] = []

        def walk(node: Dict[str, Any], prefix: str = "", depth: int = 0):
            if depth > 5:
                return
            items = list(node.items())
            for idx, (name, children) in enumerate(items):
                branch = "└── " if idx == len(items) - 1 else "├── "
                lines.append(f"{prefix}{branch}{name}")
                next_prefix = f"{prefix}{'    ' if idx == len(items) - 1 else '│   '}"
                walk(children, next_prefix, depth + 1)

        walk(root)
        return "\n".join(lines[:400])

    @staticmethod
    def _safe_json_loads(payload: Optional[str]) -> Dict[str, Any]:
        if not payload:
            return {}
        try:
            return json.loads(payload)
        except Exception:
            return {}

    @staticmethod
    def _parse_requirements(requirements: str) -> Set[str]:
        deps: Set[str] = set()
        for raw in (requirements or "").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            dep = re.split(r"[<>=!~\[]", line, maxsplit=1)[0].strip().lower()
            if dep:
                deps.add(dep)
        return deps

    @staticmethod
    def _parse_go_mod(go_mod: str) -> Set[str]:
        deps: Set[str] = set()
        for raw in (go_mod or "").splitlines():
            line = raw.strip().lower()
            if not line or line.startswith("//"):
                continue
            if line.startswith("require "):
                chunk = line.replace("require ", "").strip().split(" ")[0]
                if chunk:
                    deps.add(chunk)
        return deps

    @staticmethod
    def _detect_frontend_backend_from_paths(paths: List[str]) -> Tuple[bool, bool]:
        lower_paths = [p.lower() for p in paths]
        has_frontend = any(any(h in p for h in FRONTEND_DIR_HINTS) for p in lower_paths)
        # Also detect frontend via src/ + .tsx/.jsx files (standard React layout)
        if not has_frontend:
            has_src_dir = any(p.startswith("src/") for p in lower_paths)
            has_frontend_ext = any(p.endswith((".tsx", ".jsx")) for p in lower_paths)
            if has_src_dir and has_frontend_ext:
                has_frontend = True
        has_backend = any(any(h in p for h in BACKEND_DIR_HINTS) for p in lower_paths)
        return has_frontend, has_backend

    @staticmethod
    def _classify_network_target(raw_call: str) -> str:
        call = raw_call.strip().strip("'\"")
        if call.startswith("/api") or call.startswith("api/"):
            return "internal"
        if call.startswith("http://") or call.startswith("https://"):
            return "external"
        if call.startswith("//"):
            return "external"
        if call.startswith("/"):
            return "internal"
        return "unknown"

    def _detect_network_calls(self, file_contents: Dict[str, str], frontend_paths: List[str]) -> Dict[str, Any]:
        fetch_pattern = re.compile(r"fetch\s*\(\s*([`'\"][^`'\"]+[`'\"])", re.IGNORECASE)
        xhr_pattern = re.compile(r"XMLHttpRequest", re.IGNORECASE)
        axios_pattern = re.compile(r"\baxios\b", re.IGNORECASE)
        react_query_pattern = re.compile(r"useQuery|useMutation|QueryClient", re.IGNORECASE)
        graphql_pattern = re.compile(r"gql\b|apollo/client|graphql-request|urql", re.IGNORECASE)
        trpc_pattern = re.compile(r"trpc|createTRPCClient", re.IGNORECASE)

        samples: List[Dict[str, str]] = []
        internal = 0
        external = 0
        unknown = 0
        scanned = 0

        for path in frontend_paths[:MAX_CODE_SCAN_FILES]:
            content = file_contents.get(path)
            if not content:
                continue
            scanned += 1

            for match in fetch_pattern.findall(content):
                target = self._classify_network_target(match)
                if target == "internal":
                    internal += 1
                elif target == "external":
                    external += 1
                else:
                    unknown += 1
                if len(samples) < 10:
                    samples.append({"file": path, "pattern": "fetch", "target": target, "sample": match[:80]})

            if axios_pattern.search(content):
                unknown += 1
                if len(samples) < 10:
                    samples.append({"file": path, "pattern": "axios", "target": "unknown", "sample": "axios"})
            if xhr_pattern.search(content):
                unknown += 1
                if len(samples) < 10:
                    samples.append({"file": path, "pattern": "XMLHttpRequest", "target": "unknown", "sample": "XMLHttpRequest"})
            if react_query_pattern.search(content):
                unknown += 1
                if len(samples) < 10:
                    samples.append({"file": path, "pattern": "react-query", "target": "unknown", "sample": "react-query"})
            if graphql_pattern.search(content):
                unknown += 1
                if len(samples) < 10:
                    samples.append({"file": path, "pattern": "graphql", "target": "unknown", "sample": "graphql"})
            if trpc_pattern.search(content):
                unknown += 1
                if len(samples) < 10:
                    samples.append({"file": path, "pattern": "trpc", "target": "unknown", "sample": "trpc"})

        total = internal + external + unknown
        return {
            "scannedFiles": scanned,
            "totalMatches": total,
            "hasNetworkCalls": total > 0,
            "internalMatches": internal,
            "externalMatches": external,
            "unknownMatches": unknown,
            "samples": samples,
        }

    @staticmethod
    def _detect_next_config_export(next_config: Optional[str]) -> bool:
        if not next_config:
            return False
        compact = re.sub(r"\s+", "", next_config)
        return "output:'export'" in compact or 'output:"export"' in compact

    def _build_deterministic_profile(self, context: Dict[str, Any]) -> Dict[str, Any]:
        all_paths = context.get("all_paths", [])
        file_tree_map = self._build_file_tree_map(all_paths)

        files = context.get("files", {})
        dependency_buckets: Dict[str, Set[str]] = {
            "frontend": set(),
            "backend": set(),
            "python": set(),
            "go": set(),
            "all": set(),
        }

        for path, content in files.items():
            lower = path.lower()
            if lower.endswith("package.json"):
                pkg = self._safe_json_loads(content)
                deps = {*(pkg.get("dependencies") or {}).keys(), *(pkg.get("devDependencies") or {}).keys()}
                deps_lower = {d.lower() for d in deps}
                dependency_buckets["all"].update(deps_lower)
                if any(dep in deps_lower for dep in ("react", "next", "vue", "vite", "svelte", "@angular/core")):
                    dependency_buckets["frontend"].update(deps_lower)
                if any(dep in deps_lower for dep in ("express", "fastify", "@nestjs/core", "koa")):
                    dependency_buckets["backend"].update(deps_lower)
            elif lower.endswith("requirements.txt"):
                parsed = self._parse_requirements(content)
                dependency_buckets["python"].update(parsed)
                dependency_buckets["all"].update(parsed)
            elif lower.endswith("pipfile"):
                pipfile_lower = (content or "").lower()
                parsed = set(re.findall(r"^\s*([a-z0-9_.-]+)\s*=", pipfile_lower, flags=re.MULTILINE))
                dependency_buckets["python"].update(parsed)
                dependency_buckets["all"].update(parsed)
            elif lower.endswith("go.mod"):
                parsed = self._parse_go_mod(content)
                dependency_buckets["go"].update(parsed)
                dependency_buckets["all"].update(parsed)

        heavy = sorted([dep for dep in dependency_buckets["all"] if dep in COMPUTE_HEAVY_PACKAGES or any(h in dep for h in COMPUTE_HEAVY_PACKAGES)])
        has_compute_heavy = len(heavy) > 0

        frontend_files = [
            p for p in all_paths
            if Path(p).suffix.lower() in FRONTEND_SOURCE_EXTENSIONS
            and (any(h in p.lower() for h in FRONTEND_DIR_HINTS) or p in files)
        ]
        network = self._detect_network_calls(files, frontend_files)

        has_frontend, has_backend = self._detect_frontend_backend_from_paths(all_paths)

        next_cfg = (
            files.get("next.config.js")
            or files.get("next.config.ts")
            or files.get("next.config.mjs")
            or files.get("frontend/next.config.js")
            or files.get("frontend/next.config.ts")
            or files.get("frontend/next.config.mjs")
        )
        next_static_export = self._detect_next_config_export(next_cfg)
        has_next = any("next" in d for d in dependency_buckets["all"])
        has_next_api_routes = any("/pages/api/" in p.lower() or "/app/api/" in p.lower() or p.lower().startswith("pages/api/") or p.lower().startswith("app/api/") for p in all_paths)
        has_next_dynamic_routes = any(re.search(r"\[[^/\]]+\]", p) for p in all_paths)
        has_next_ssr_functions = any("getserversideprops" in (c or "").lower() for p, c in files.items() if p.endswith((".js", ".jsx", ".ts", ".tsx")))

        infra = {
            "hasDockerfile": any(Path(p).name.lower() == "dockerfile" for p in all_paths),
            "hasDockerCompose": any(Path(p).name.lower() in ("docker-compose.yml", "docker-compose.yaml") for p in all_paths),
            "hasNginxConf": any(Path(p).name.lower() == "nginx.conf" for p in all_paths),
        }

        recommended_hint = "ecs_app"
        if has_next:
            # Treat Next.js as runtime-backed by default. Only mark it as a
            # static site when the repository explicitly declares static
            # export in next.config AND we see no server-side surface:
            # no `app/api` or `pages/api`, no `[param]` dynamic segments,
            # and no `getServerSideProps` usage.
            nextjs_static_safe = (
                next_static_export
                and not has_next_api_routes
                and not has_next_dynamic_routes
                and not has_next_ssr_functions
            )
            if nextjs_static_safe and not (network["hasNetworkCalls"] and has_backend):
                recommended_hint = "static_site"
            else:
                recommended_hint = "ecs_app"
        elif dependency_buckets["backend"] or any("fastapi" in d or "django" in d for d in dependency_buckets["all"]):
            recommended_hint = "ecs_app"
        elif has_frontend:
            if network["hasNetworkCalls"] and has_backend:
                recommended_hint = "ecs_app"
            elif network["hasNetworkCalls"] and not has_backend:
                recommended_hint = "static_site_with_external_api"
            else:
                recommended_hint = "static_site"
        if has_compute_heavy:
            recommended_hint = "ecs_app_compute_optimized"

        key_file_candidates = [
            p for p in all_paths
            if Path(p).name.lower() in {
                # Core config / entrypoint files
                "package.json", "requirements.txt", "pipfile", "go.mod",
                "next.config.js", "next.config.ts", "next.config.mjs",
                "vite.config.js", "vite.config.ts",
                "dockerfile", "docker-compose.yml", "docker-compose.yaml",
                "nginx.conf", "main.py", "app.py", "app.jsx", "app.tsx", "main.tsx", "main.jsx",
                # API convention files — include these in the prompt so the LLM
                # can analyze workload, endpoint patterns, and infrastructure needs.
                "api.js", "api.ts", "api.jsx", "api.tsx",
                "api-client.js", "api-client.ts",
                "client.js", "client.ts",
                "http-client.js", "http-client.ts",
                "fetcher.js", "fetcher.ts",
                "request.js", "request.ts",
            }
        ]
        key_files = sorted(key_file_candidates)[:MAX_PROFILE_KEY_FILES]

        return {
            "fileTreeMap": file_tree_map,
            "scannedPathCount": len(all_paths),
            "prunedPathCount": context.get("pruned_path_count", 0),
            "dependencySummary": {
                "frontend": sorted(dependency_buckets["frontend"])[:60],
                "backend": sorted(dependency_buckets["backend"])[:60],
                "python": sorted(dependency_buckets["python"])[:60],
                "go": sorted(dependency_buckets["go"])[:60],
                "all": sorted(dependency_buckets["all"])[:100],
                "computeHeavy": heavy,
            },
            "frameworkRules": {
                "next": {
                    "detected": has_next,
                    "staticExport": next_static_export,
                    "hasApiRoutes": has_next_api_routes,
                    "hasDynamicRoutes": has_next_dynamic_routes,
                    "hasGetServerSideProps": has_next_ssr_functions,
                }
            },
            "networkMapping": network,
            "infrastructureHints": infra,
            "hasFrontend": has_frontend,
            "hasBackend": has_backend,
            "recommendedDeploymentHint": recommended_hint,
            "keyFiles": key_files,
        }

    async def analyze_repository(
        self,
        owner: str,
        repo: str,
        branch: str = "main"
    ) -> Dict[str, Any]:
        """
        Analyze a repository using AI.

        Steps:
        1. Gather repository context (structure, key files)
        2. Send context to LLM for intelligent analysis
        3. Return structured analysis result

        Args:
            owner: GitHub repo owner
            repo: GitHub repo name
            branch: Branch to analyze

        Returns:
            Comprehensive AI-generated analysis dict
        """
        if not self.github:
            raise ValueError("GitHub service is required for repository analysis. Use analyze_local_directory() for local files.")
        
        print(f"🤖 AI Analyzing repository: {owner}/{repo} (branch: {branch})")

        # Step 1: Gather all the context the LLM needs
        context = await self._gather_repo_context(owner, repo, branch)
        context["deterministicProfile"] = self._build_deterministic_profile(context)

        # Step 2: Send to LLM for analysis
        ai_analysis = await self._analyze_with_llm(context, owner, repo, branch)

        # Step 3: Merge AI analysis with the raw context for completeness
        result = self._build_final_result(ai_analysis, context)

        print(f"✓ AI Analysis complete: {result.get('detectedTechStack', 'Unknown')}")
        print(f"  App type: {result.get('appType', 'unknown')}")
        print(f"  AI Summary: {result.get('aiSummary', 'N/A')[:80]}...")

        return result

    async def _gather_repo_context(
        self,
        owner: str,
        repo: str,
        branch: str
    ) -> Dict[str, Any]:
        """
        Gather repository files and structure to send to the LLM.

        Fetches:
        - Root directory listing
        - Key config files (package.json, requirements.txt, Dockerfile, etc.)
        - Subdirectory listings for common project dirs
        - README content
        """
        context: Dict[str, Any] = {
            "root_structure": [],
            "files": {},
            "subdirectories": {},
            "all_paths": [],
            "pruned_path_count": 0,
        }

        root_contents = await self.github.fetch_directory_contents(owner, repo, "", branch)
        context["root_structure"] = [
            {"name": item.get("name", ""), "type": item.get("type", ""), "size": item.get("size", 0)}
            for item in root_contents
            if not self._should_prune_path(item.get("name", ""), item.get("type", "") == "dir")
        ]

        tree_entries = await self.github.fetch_repository_tree(owner, repo, branch, recursive=True)
        file_paths: List[str] = []
        for entry in tree_entries:
            path = entry.get("path", "")
            kind = entry.get("type", "")
            is_dir = kind == "tree"
            if not path:
                continue
            if self._should_prune_path(path, is_dir):
                context["pruned_path_count"] += 1
                continue
            if kind == "blob":
                file_paths.append(path)

        # Fallback when git tree API is unavailable
        if not file_paths:
            for item in root_contents:
                if item.get("type") == "file":
                    name = item.get("name", "")
                    if not self._should_prune_path(name, False):
                        file_paths.append(name)

        context["all_paths"] = sorted(set(file_paths))

        top_level_children: Dict[str, Dict[str, str]] = {}
        for file_path in context["all_paths"]:
            parts = file_path.split("/")
            if len(parts) < 2:
                continue
            dirname = parts[0]
            child = parts[1]
            top_level_children.setdefault(dirname, {})
            child_type = "dir" if len(parts) > 2 else "file"
            # keep directory classification if mixed
            if child not in top_level_children[dirname] or child_type == "dir":
                top_level_children[dirname][child] = child_type

        for dirname, children in top_level_children.items():
            context["subdirectories"][dirname] = [
                {"name": name, "type": ctype}
                for name, ctype in sorted(children.items())
            ]

        config_names = {
            # Package manifests
            "package.json", "requirements.txt", "pipfile", "pyproject.toml",
            "pom.xml", "build.gradle", "go.mod", "cargo.toml",
            "gemfile", "composer.json",
            # Docker
            "dockerfile", "docker-compose.yml", "docker-compose.yaml",
            # Environment
            ".env.example", ".env.template", ".env.local.example",
            # Framework configs
            "next.config.js", "next.config.ts", "next.config.mjs",
            "vite.config.js", "vite.config.ts", "vite.config.mjs",
            "nuxt.config.js", "nuxt.config.ts",
            "remix.config.js", "remix.config.ts",
            "svelte.config.js", "angular.json",
            "tsconfig.json", "tsconfig.app.json",
            # Deployment configs
            "vercel.json", "netlify.toml", "railway.json", "render.yaml",
            "terraform.tf", "serverless.yml", "serverless.yaml",
            "sam.yaml", "sam.yml", "cloudformation.yaml", "cloudformation.yml",
            # Web servers
            "nginx.conf", "caddy.json",
            # Database schemas
            "prisma.schema", "schema.prisma", "drizzle.config.ts", "drizzle.config.js",
            # Django/Rails/Laravel specifics
            "manage.py", "artisan", "rails", "settings.py", "settings.gradle",
            # Misc
            "readme.md", "readme.rst", "readme.txt",
        }
        fetch_candidates: List[str] = []
        for p in context["all_paths"]:
            base = Path(p).name.lower()
            if base in config_names:
                fetch_candidates.append(p)

        frontend_scan_paths = [
            p for p in context["all_paths"]
            if Path(p).suffix.lower() in FRONTEND_SOURCE_EXTENSIONS
            and any(h in p.lower() for h in FRONTEND_DIR_HINTS)
        ][:MAX_CODE_SCAN_FILES]
        fetch_candidates.extend(frontend_scan_paths)

        # Include key backend entry points for richer deterministic signals.
        entrypoint_names = {
            # Python
            "main.py", "app.py", "server.py", "wsgi.py", "asgi.py",
            # Node/JS — core entrypoints
            "server.js", "server.ts", "index.js", "index.ts",
            "app.js", "app.ts", "app.jsx", "app.tsx",
            "main.js", "main.ts",
            # Node/JS — API convention files (fetch these to analyze workload & infra)
            "api.js", "api.ts", "api.jsx", "api.tsx",
            "api-client.js", "api-client.ts",
            "client.js", "client.ts",
            "http-client.js", "http-client.ts",
            "fetcher.js", "fetcher.ts",
            "request.js", "request.ts",
            # Go
            "main.go",
            # Rust
            "main.rs", "lib.rs",
            # Ruby
            "config.ru",
        }
        for p in context["all_paths"]:
            if Path(p).name.lower() in entrypoint_names:
                fetch_candidates.append(p)

        # Fetch all candidate files in parallel (with concurrency limit)
        unique_candidates = sorted(set(fetch_candidates))
        if unique_candidates:
            import asyncio
            semaphore = asyncio.Semaphore(8)  # Limit concurrent GitHub API calls

            async def _fetch_one(filepath: str) -> tuple:
                async with semaphore:
                    content = await self.github.fetch_file_content(owner, repo, filepath, branch)
                return filepath, content

            results = await asyncio.gather(*[_fetch_one(fp) for fp in unique_candidates])
            for filepath, content in results:
                if not content:
                    continue
                if len(content) > MAX_FILE_CONTENT_CHARS:
                    content = content[:MAX_FILE_CONTENT_CHARS] + "\n... (truncated)"
                context["files"][filepath] = content

        # Two-Pass Phase: Dynamically fetch additional files planned by the LLM
        import asyncio
        dynamic_paths = await self._plan_files_to_scan_with_llm(context["all_paths"], context["files"])
        if dynamic_paths:
            additional_to_fetch = [p for p in dynamic_paths if p not in context["files"]]
            if additional_to_fetch:
                semaphore = asyncio.Semaphore(8)
                async def _fetch_one(filepath: str) -> tuple:
                    async with semaphore:
                        content = await self.github.fetch_file_content(owner, repo, filepath, branch)
                    return filepath, content

                results = await asyncio.gather(*[_fetch_one(fp) for fp in additional_to_fetch])
                for filepath, content in results:
                    if content:
                        if len(content) > MAX_FILE_CONTENT_CHARS:
                            content = content[:MAX_FILE_CONTENT_CHARS] + "\n... (truncated)"
                        context["files"][filepath] = content

        return context

    async def _analyze_with_llm(
        self,
        context: Dict[str, Any],
        owner: str,
        repo: str,
        branch: str
    ) -> Dict[str, Any]:
        """
        Send repository context to the LLM and get structured analysis.

        Returns parsed JSON analysis from the LLM.
        """

        # Build the prompt
        system_prompt = self._build_analysis_system_prompt()
        user_prompt = self._build_analysis_user_prompt(context, owner, repo, branch)
        
        # Log the prompts being sent
        import os
        from datetime import datetime
        log_dir = os.path.join(os.path.dirname(__file__), '..', '..', '..', 'logs')
        os.makedirs(log_dir, exist_ok=True)
        log_file = os.path.join(log_dir, 'ai_analysis_responses.log')
        
        timestamp = datetime.now().isoformat()
        with open(log_file, 'a', encoding='utf-8') as f:
            f.write(f"\n{'='*80}\n")
            f.write(f"NEW ANALYSIS REQUEST\n")
            f.write(f"Timestamp: {timestamp}\n")
            f.write(f"Repository: {owner}/{repo} (branch: {branch})\n")
            f.write(f"Model: {OPENROUTER_MODEL}\n")
            f.write(f"{'='*80}\n")
            f.write(f"CONTEXT SUMMARY:\n")
            f.write(f"- Root files: {len(context.get('root_structure', []))} items\n")
            f.write(f"- Config files loaded: {list(context.get('files', {}).keys())}\n")
            f.write(f"- Subdirectories scanned: {list(context.get('subdirectories', {}).keys())}\n")
            f.write(f"{'='*80}\n\n")
        
        print(f"📤 Sending analysis request for {owner}/{repo}")
        print(f"   Context: {len(context.get('files', {}))} files, {len(context.get('subdirectories', {}))} subdirs")

        # Call OpenRouter API with retry for null responses
        if not OPENROUTER_API_KEY:
            print(f"✗ OPENROUTER_API_KEY not set, using fallback analysis")
            return self._get_fallback_analysis()
        
        max_retries = 2
        
        for attempt in range(max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=None) as client:
                    response = await client.post(
                        OPENROUTER_API_URL,
                        headers={
                            "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                            "Content-Type": "application/json",
                            "HTTP-Referer": "https://opsynth.ai",
                            "X-Title": "OpSynth AI Code Analyzer"
                        },
                        json={
                            "model": OPENROUTER_MODEL,
                            "messages": [
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": user_prompt}
                            ],
                            "max_tokens": 8000,
                            "stream": False,
                            "temperature": 0.1,
                        }
                    )

                    if response.status_code == 200:
                        result = response.json()
                        ai_response = result.get("choices", [{}])[0].get("message", {}).get("content")
                        finish_reason = result.get("choices", [{}])[0].get("finish_reason", "unknown")
                        
                        # Handle null content with retry
                        if ai_response is None:
                            if attempt < max_retries:
                                print(f"  ⚠ AI returned null content (finish_reason={finish_reason}, model={OPENROUTER_MODEL}), retrying ({attempt + 1}/{max_retries})...")
                                import asyncio
                                await asyncio.sleep(1.5)
                                continue
                            print(f"  ✗ AI returned null content after {max_retries + 1} attempts (model={OPENROUTER_MODEL})")
                            return self._get_fallback_analysis()
                        
                        # Handle truncated response with retry
                        if finish_reason == "length":
                            if attempt < max_retries:
                                print(f"  ⚠ AI response truncated (finish_reason=length), retrying ({attempt + 1}/{max_retries})...")
                                import asyncio
                                await asyncio.sleep(1.5)
                                continue
                            print(f"  ✗ AI response truncated after {max_retries + 1} attempts, using fallback")
                            return self._get_fallback_analysis()
                        
                        # Log the raw AI response to file for debugging
                        timestamp = datetime.now().isoformat()
                        with open(log_file, 'a', encoding='utf-8') as f:
                            f.write(f"\n{'='*80}\n")
                            f.write(f"Timestamp: {timestamp}\n")
                            f.write(f"Repository: {owner}/{repo} (branch: {branch})\n")
                            f.write(f"Model: {OPENROUTER_MODEL}\n")
                            f.write(f"{'='*80}\n")
                            f.write(f"RAW AI RESPONSE:\n")
                            f.write(str(ai_response))
                            f.write(f"\n{'='*80}\n\n")
                        
                        # Also persist to logs/<project_name>/ai_responses/...
                        project_name = f"{owner}-{repo}"
                        try:
                            write_ai_response(project_name, None, "analysis", str(ai_response))
                        except Exception as e:
                            print(f"  ⚠ Could not write AI response artifact: {e}")
                        
                        print(f"✓ AI response logged to: {log_file}")
                        print(f"📝 Raw AI response preview (first 500 chars):")
                        print(ai_response[:500])
                        print("...")

                        # Parse the JSON from the AI response
                        parsed = self._parse_ai_response(ai_response)
                        
                        # ── Normalize component IDs to use full path ──
                        # AI generates creative IDs like "logging-test-client" which differ
                        # between runs. The directory path (e.g. "client") is the only stable
                        # identifier. We normalize id = path so all downstream lookups work.
                        # Use full path (e.g. "apps/web" not just "web") to prevent collisions.
                        seen_ids = set()
                        for comp in parsed.get("deployableComponents", []):
                            path = (comp.get("path") or "").strip().rstrip("/")
                            if path and path != "/":
                                comp["id"] = path.replace("/", "-")
                            elif not comp.get("id"):
                                # Fallback: generate id from name
                                comp["id"] = (comp.get("name") or "component").lower().replace(" ", "-")
                            # Deduplicate: append suffix if id already seen
                            base_id = comp["id"]
                            suffix = 2
                            while comp["id"] in seen_ids:
                                comp["id"] = f"{base_id}-{suffix}"
                                suffix += 1
                            seen_ids.add(comp["id"])
                        
                        # Log the parsed result too
                        with open(log_file, 'a', encoding='utf-8') as f:
                            f.write(f"PARSED RESULT:\n")
                            f.write(json.dumps(parsed, indent=2))
                            f.write(f"\n{'='*80}\n\n")
                        
                        print(f"✓ Parsed result - requiresUserChoice: {parsed.get('requiresUserChoice')}")
                        print(f"✓ Parsed result - deployableComponents: {len(parsed.get('deployableComponents', []))} components")
                        for comp in parsed.get("deployableComponents", []):
                            print(f"    - id={comp.get('id')}, path={comp.get('path')}, framework={comp.get('framework')}")
                        
                        return parsed
                    
                    elif response.status_code == 429:
                        # Rate limited — retry with backoff
                        if attempt < max_retries:
                            wait = 2 ** (attempt + 1)
                            print(f"  ⚠ Rate limited (429), waiting {wait}s before retry ({attempt + 1}/{max_retries})...")
                            import asyncio
                            await asyncio.sleep(wait)
                            continue
                        print(f"✗ OpenRouter rate limited after {max_retries + 1} attempts")
                        return self._get_fallback_analysis()
                    
                    elif response.status_code == 402:
                        print(f"✗ OpenRouter: Insufficient credits (402). Add funds at https://openrouter.ai/credits")
                        return self._get_fallback_analysis()
                    
                    else:
                        error_body = response.text[:300]
                        print(f"✗ OpenRouter API error: {response.status_code} - {error_body}")
                        if attempt < max_retries:
                            import asyncio
                            await asyncio.sleep(1)
                            continue
                        return self._get_fallback_analysis()

            except Exception as e:
                print(f"✗ AI analysis failed (attempt {attempt + 1}): {str(e)}")
                if attempt >= max_retries:
                    return self._get_fallback_analysis()
        
        return self._get_fallback_analysis()

    def _build_analysis_system_prompt(self) -> str:
        """Build the system prompt for the AI analyzer."""

        return """You are an expert AWS solutions architect for OpSynth, an AWS deployment platform. Your job is to analyze GitHub repositories and provide AWS-specific deployment recommendations.

You will receive:
- The repository's file/folder structure
- Contents of key configuration files (package.json, requirements.txt, Dockerfile, etc.)
- Subdirectory listings

Your task is to analyze this information and return a JSON object with AWS-focused findings.

FULLSTACK APP DETECTION:
- If the repo has BOTH frontend (React/Next.js/Vue) AND backend (Express/FastAPI/Django) code, it's fullstack
- Common patterns: /client + /server folders, /frontend + /backend folders, or mixed in root
- For fullstack apps: Set requiresUserChoice=true and create separate deployableComponents for each part
- Example: Next.js in /client + Express in /server = 2 components (user chooses which to deploy)
- CRITICAL: The component "path" field MUST be the EXACT directory name from the repository (e.g. "client", "server", "frontend", "backend"). Do NOT invent descriptive names like "client-nextjs" or "server-express". Use the REAL folder names.

ANYOTHER WEB-BASED APP DETECTION:
- No matter the stack, no matter the programming language make sure to give your best recommendations. 


RESPOND WITH ONLY VALID JSON — no markdown, no code blocks, no explanation text outside the JSON.

The JSON must follow this exact schema:

{
    "aiSummary": "A 2-3 sentence summary focusing on AWS deployment approach.",
    "appType": "static | frontend_only | api | fullstack | monorepo | library | mobile_app | desktop_app | game | unknown",
    "isDeployable": true/false,
    "nonDeployableReason": "mobile_app | game | desktop_app | library | null",
    "requiresUserChoice": true/false,
    "framework": "Primary framework name (e.g. Next.js, React, Express, Django, Flask)",
    "language": "Primary language(s) (e.g. JavaScript/TypeScript, Python, Java)",
    "detectedTechStack": "Human-readable tech stack (e.g. 'Next.js + Express + MongoDB')",
    "hasFrontend": true/false,
    "hasBackend": true/false,
    "frontendFramework": "React | Vue.js | Angular | Next.js | Svelte | null",
    "backendFramework": "Express.js | FastAPI | Django | Flask | NestJS | Spring Boot | null",
    "database": "PostgreSQL | MongoDB | MySQL | Redis | SQLite | null",
    "isMonorepo": true/false,
    "monorepoStructure": { "frontend": "client/", "backend": "server/" } or null,
    "hasDockerfile": true/false,
    "buildCommand": "npm run build | pip install | mvn package | null",
    "startCommand": "npm start | python main.py | java -jar app.jar | null",
    "installCommand": "npm install | pip install -r requirements.txt | null",
    "packageManager": "npm | yarn | pnpm | pip | poetry | null",
    "ports": [3000, 8000],
    "envVariables": ["DATABASE_URL", "API_KEY"],
    "staticFiles": true/false,
    "apiRoutes": true/false,
    "recommendedDeploymentType": "static_site | ecs_app | ecs_with_db",
    "buildspec": "YAML string - AWS CodeBuild buildspec.yml customized for this project",
    "deployableComponents": [
        {
            "id": "unique-id",
            "name": "Component Name",
            "type": "frontend | backend | fullstack",
            "framework": "React",
            "path": "client",
            "buildCommand": "npm run build",
            "startCommand": "npm start",
            "port": 3000,
            "database": "null or database name",
            "hasApiRoutes": true/false,
            "hasDynamicRoutes": true/false,
            "recommendedDeploymentType": "static_site | ecs_app | ecs_with_db"
        }
    ],
    "aiRecommendations": [
        "Deploy static frontend to AWS S3 + CloudFront for $5-10/month with global CDN.",
        "Run Express backend on AWS EC2 t3.micro (1 vCPU, 1GB RAM) for $8/month.",
        "Use AWS RDS PostgreSQL db.t3.micro for database at $15/month."
    ],
    "securityNotes": [
        "No .env.example found — ensure secrets are managed with AWS Secrets Manager.",
        "Configure AWS WAF for API protection in production."
    ],
    "estimatedComplexity": "simple | moderate | complex",
    "codeAnalysisVersion": "3.0"
}

CRITICAL RULES FOR AWS FOCUS:
1. ALWAYS return valid JSON. No markdown formatting, no backticks, no extra text.
2. ALL recommendations MUST be AWS-specific (S3, CloudFront, EC2, ECS, RDS, DocumentDB, DynamoDB, Lambda, etc.)
3. NEVER mention Vercel, Netlify, Railway, Render, MongoDB Atlas, Heroku, or other non-AWS platforms
4. For static sites: Recommend "AWS S3 + CloudFront CDN"
5. For APIs/backends: Recommend "AWS EC2 t3.micro" or "AWS ECS Fargate"
6. For databases: 
   - MongoDB → Recommend "AWS DocumentDB (MongoDB-compatible)"
   - PostgreSQL/MySQL → Recommend "AWS RDS"
   - NoSQL → Recommend "AWS DynamoDB"
7. Include AWS cost estimates in recommendations ($X/month)
8. Mention specific AWS instance types (t3.micro, t3.small, etc.) with vCPU/RAM specs
9. CRITICAL: For fullstack apps (has both frontend AND backend), ALWAYS set requiresUserChoice=true
10. CRITICAL: For monorepos with separate client/server folders, set requiresUserChoice=true and list each component
11. For non-deployable projects (mobile apps, games, desktop apps, libraries), set isDeployable=false
12. If you detect a single deployable app (frontend-only OR backend-only), set requiresUserChoice=false
13. estimatedComplexity: "simple" = static site or single service, "moderate" = app with DB or monorepo, "complex" = microservices
14. CRITICAL: For pure HTML/CSS/JS sites with NO package.json and NO build tools, set buildCommand=null and installCommand=null
15. If you see only .html, .css, .js files and no package.json, it's a static HTML site that needs NO build step
16. CRITICAL FOR NEXT.JS: Check subdirectory listings for files with brackets [ ] in names (e.g., [id].tsx, [slug].js) - these are dynamic routes requiring SSR
17. CRITICAL FOR NEXT.JS: Check for pages/api or app/api directories - these indicate API routes requiring SSR
18. For Next.js components, set hasApiRoutes=true if you see pages/api or app/api directories
19. For Next.js components, set hasDynamicRoutes=true if you see files with [ ] in their names (e.g., [id], [slug], [...params])
20. Next.js with hasApiRoutes=true OR hasDynamicRoutes=true should recommend ECS, NOT S3+CloudFront
20a. Next.js should recommend "static_site" ONLY when next.config explicitly declares static export (for example `output: 'export'`) AND hasApiRoutes=false AND hasDynamicRoutes=false AND no getServerSideProps.

CRITICAL RULES FOR COMPONENT PATHS:
26. The "path" field in each deployableComponent MUST be the EXACT real directory name from the repository structure.
27. If the repo has a folder called "client", the path MUST be "client" — NOT "client-nextjs", NOT "client-react", NOT "frontend".
28. If the repo has a folder called "server", the path MUST be "server" — NOT "server-express", NOT "backend-api".
29. For single-component repos with code in the root, use "/" as the path.
30. NEVER invent or modify directory names. The build system uses these paths to find files. Wrong paths cause build failures.

ARCHITECTURE RULEBOOK FOR COMPONENT-LEVEL recommendedDeploymentType:
21. EACH component in deployableComponents MUST have its own recommendedDeploymentType field
22. Valid values: "static_site" | "ecs_app" | "lambda_api"
    - "ecs_with_db" is DEPRECATED and must NEVER be recommended
23. DEFAULT PLATFORM: AWS ECS Fargate is the default for ALL non-static workloads
    - EC2 is ONLY for: GPU workloads, bare-metal requirements, compliance mandates, or explicit user request
    - The platform does NOT provision RDS; never recommend "ecs_with_db"
24. Deployment type selection logic:
    - Static frontend (React/Vue/Angular with NO API routes, NO dynamic routes, NO database) → "static_site"
    - Next.js → "static_site" ONLY when next.config explicitly sets output: 'export' AND hasApiRoutes=false AND hasDynamicRoutes=false AND no getServerSideProps AND no database
    - Next.js with hasApiRoutes=true OR hasDynamicRoutes=true → "ecs_app" (NOT static)
    - Backend API (Express/FastAPI/Django/Go/Rust) with NO database → "ecs_app" (default) or "lambda_api" if sporadic/low-traffic/event-driven
    - Backend API with external database (Supabase, PlanetScale, Neon, MongoDB Atlas) → "ecs_app"
    - Fullstack component → "ecs_app" for the backend; "static_site" for the frontend if truly static
    - Event-driven / SQS / SNS triggers → "lambda_api"
    - Simple REST API with <1000 req/min average, sporadic traffic, cold-start tolerance → "lambda_api"
    - Heavy computation, ML inference, WebSocket, >30s execution → "ecs_app"
    - ANY containerized framework (Dockerfile, docker-compose) → "ecs_app"
25. Cost-aware defaults:
    - Recommend ARM64 (Graviton) architecture for all ECS workloads unless x86_64 is explicitly required
    - Recommend Fargate Spot for dev/test and fault-tolerant production workloads
    - NEVER suggest EC2 t3.micro as a default for modern web apps

EXAMPLE AWS RECOMMENDATIONS:
- "Deploy static frontend to AWS S3 + CloudFront for $5-10/month with global edge delivery."
- "Run Express API on AWS ECS Fargate (ARM64, 0.5 vCPU, 1GB RAM) for $15-25/month with auto-scaling."
- "Use AWS ECS Fargate for containerized deployment with auto-scaling at $15-30/month."
- "Deploy containerized Next.js app on ECS Fargate with CloudFront CDN for $20-35/month."
- "Use AWS Lambda for sporadic REST API with pay-per-request pricing starting at $0."
- "Use AWS DynamoDB for serverless NoSQL with pay-per-request pricing starting at $1/month."

BUILDSPEC GENERATION:
Generate a custom AWS CodeBuild buildspec.yml for this project. The buildspec should:
- Use the correct Node.js/Python/Java version based on package.json or requirements
- Install ALL dependencies including devDependencies (use npm ci --include=dev or npm install --include=dev)
- Handle monorepo structures if detected
- Use the correct build command from package.json scripts
- Output to the correct directory (out/dist/build)
- Include proper error handling and logging
- Cache node_modules or dependencies for faster builds
- Handle TypeScript compilation if needed
- Set appropriate environment variables
- CRITICAL: Always install devDependencies as they contain build tools (TypeScript, Tailwind, PostCSS, etc.)

Example buildspec for Next.js with Tailwind CSS v4:
```yaml
version: 0.2
phases:
  install:
    runtime-versions:
      nodejs: 18
    commands:
      - echo "Installing all dependencies including devDependencies..."
      - npm cache clean --force || true
      - npm install --include=dev --legacy-peer-deps
      - npm list --depth=0
  build:
    commands:
      - echo "Building Next.js application..."
      - npm run build
  post_build:
    commands:
      - echo "Build completed"
      - ls -la out/
artifacts:
  files:
    - '**/*'
  base-directory: 'out'
cache:
  paths:
    - 'node_modules/**/*'
```

Return the buildspec as a YAML string in the "buildspec" field.

Remember: OpSynth is an AWS-only platform. All recommendations must use AWS services."""
    def _build_analysis_user_prompt(
        self,
        context: Dict[str, Any],
        owner: str,
        repo: str,
        branch: str
    ) -> str:
        """Build the user prompt with all the repository context."""
        profile = context.get("deterministicProfile") or self._build_deterministic_profile(context)
        deps = profile.get("dependencySummary", {})
        network = profile.get("networkMapping", {})
        next_rules = profile.get("frameworkRules", {}).get("next", {})
        infra = profile.get("infrastructureHints", {})
        key_files = profile.get("keyFiles", [])

        prompt_parts = [
            f"Analyze this GitHub repository: {owner}/{repo} (branch: {branch})",
            "",
            "Here is the repository profile.",
            "",
            "File Tree:",
            profile.get("fileTreeMap", "(no tree data)"),
            "",
            f"Frontend Dependencies: {', '.join(deps.get('frontend', [])[:20]) or 'None detected'}",
            f"Backend Dependencies: {', '.join(deps.get('backend', [])[:20]) or 'None detected'}",
            f"Python Dependencies: {', '.join(deps.get('python', [])[:20]) or 'None detected'}",
            f"Go Dependencies: {', '.join(deps.get('go', [])[:20]) or 'None detected'}",
            f"Rust Dependencies: {', '.join(deps.get('rust', [])[:20]) or 'None detected'}",
            f"PHP Dependencies: {', '.join(deps.get('php', [])[:20]) or 'None detected'}",
            f"Ruby Dependencies: {', '.join(deps.get('ruby', [])[:20]) or 'None detected'}",
            f"Compute-Heavy Libraries: {', '.join(deps.get('computeHeavy', [])) or 'None detected'}",
            "",
            "Static Analysis:",
            (
                f"- Frontend network calls: hasCalls={network.get('hasNetworkCalls', False)}, "
                f"matches={network.get('totalMatches', 0)}, "
                f"internal={network.get('internalMatches', 0)}, "
                f"external={network.get('externalMatches', 0)}, "
                f"unknown={network.get('unknownMatches', 0)}"
            ),
            (
                f"- Next.js rules: detected={next_rules.get('detected', False)}, "
                f"outputExport={next_rules.get('staticExport', False)}, "
                f"apiRoutes={next_rules.get('hasApiRoutes', False)}, "
                f"dynamicRoutes={next_rules.get('hasDynamicRoutes', False)}, "
                f"getServerSideProps={next_rules.get('hasGetServerSideProps', False)}"
            ),
            (
                f"- Infrastructure hints: Dockerfile={infra.get('hasDockerfile', False)}, "
                f"docker-compose={infra.get('hasDockerCompose', False)}, nginx.conf={infra.get('hasNginxConf', False)}"
            ),
            f"- Deterministic deployment hint: {profile.get('recommendedDeploymentHint', 'unknown')}",
            "",
            f"Key Files Provided: {', '.join(key_files) if key_files else 'None'}",
        ]

        if network.get("samples"):
            prompt_parts.append("Network Samples:")
            for sample in network.get("samples", [])[:8]:
                prompt_parts.append(
                    f"- {sample.get('file')}: {sample.get('pattern')} -> {sample.get('target')} ({sample.get('sample')})"
                )

        prompt_parts.append("")
        prompt_parts.append("Key file contents (only crucial files):")
        for filepath in key_files:
            content = context.get("files", {}).get(filepath)
            if not content:
                continue
            prompt_parts.append(f"\n### {filepath}")
            prompt_parts.append("```")
            prompt_parts.append(content)
            prompt_parts.append("```")

        prompt_parts.append(
            "\nBased on this data, summarize the system architecture and return the required JSON schema."
        )
        return "\n".join(prompt_parts)
    def _parse_ai_response(self, response: str) -> Dict[str, Any]:
        """Parse the AI's JSON response, handling common formatting issues."""

        # Clean up the response — remove markdown code blocks if present
        cleaned = response.strip()

        # Remove ```json ... ``` wrapper if present
        if cleaned.startswith("```"):
            # Find the first newline after opening backticks
            first_newline = cleaned.index("\n")
            # Find the last ```
            last_backticks = cleaned.rfind("```")
            if last_backticks > first_newline:
                cleaned = cleaned[first_newline + 1:last_backticks].strip()

        try:
            parsed = json.loads(cleaned)
            print(f"  ✓ AI response parsed successfully")
            return parsed
        except json.JSONDecodeError as e:
            print(f"  ✗ Failed to parse AI JSON response: {e}")
            print(f"  Response preview: {cleaned[:200]}...")

            # Try to extract JSON from the response using a more lenient approach
            try:
                # Find first { and last }
                start = cleaned.index("{")
                end = cleaned.rindex("}") + 1
                json_str = cleaned[start:end]
                parsed = json.loads(json_str)
                print(f"  ✓ Extracted JSON from response")
                return parsed
            except (ValueError, json.JSONDecodeError):
                print(f"  ✗ Could not extract JSON, using fallback")
                return self._get_fallback_analysis()

    def _get_fallback_analysis(self) -> Dict[str, Any]:
        """Return a fallback analysis when AI is unavailable."""
        return {
            "aiSummary": "AI analysis unavailable. Showing basic detection results.",
            "appType": "unknown",
            "isDeployable": True,
            "nonDeployableReason": None,
            "requiresUserChoice": False,
            "framework": None,
            "language": None,
            "detectedTechStack": None,
            "hasFrontend": False,
            "hasBackend": False,
            "frontendFramework": None,
            "backendFramework": None,
            "database": None,
            "isMonorepo": False,
            "monorepoStructure": None,
            "hasDockerfile": False,
            "buildCommand": None,
            "startCommand": None,
            "installCommand": None,
            "packageManager": None,
            "ports": [],
            "envVariables": [],
            "staticFiles": False,
            "apiRoutes": False,
            "recommendedDeploymentType": "unknown",
            "deployableComponents": [],
            "aiRecommendations": ["AI analysis was unavailable. Please try again."],
            "securityNotes": [],
            "estimatedComplexity": "unknown",
            "codeAnalysisVersion": "3.0",
            "buildspec": None,
        }

    def _apply_context_heuristics(
        self,
        result: Dict[str, Any],
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Enrich fallback/partial AI results with deterministic repository heuristics.
        This prevents unknown/ec2 defaults when AI is unavailable (e.g. OpenRouter 402).
        """
        profile = context.get("deterministicProfile") or self._build_deterministic_profile(context)
        root_files = [item.get("name", "") for item in context.get("root_structure", []) if item.get("type") == "file"]
        root_dirs = [item.get("name", "") for item in context.get("root_structure", []) if item.get("type") == "dir"]
        root_files_lower = {f.lower() for f in root_files}
        root_dirs_lower = {d.lower() for d in root_dirs}

        # Scan ALL package.json files in context (root + subdirectories)
        # Monorepos like frontend/frontend/package.json won't be at root level
        all_deps: Dict[str, str] = {}
        all_dev_deps: Dict[str, str] = {}
        all_scripts: Dict[str, str] = {}
        frontend_deps: Dict[str, str] = {}
        backend_deps: Dict[str, str] = {}
        root_package_json = {}

        for filepath, content in context.get("files", {}).items():
            if not filepath.lower().endswith("package.json"):
                continue
            try:
                pkg = json.loads(content)
            except Exception:
                continue

            pkg_deps = pkg.get("dependencies") or {}
            pkg_dev_deps = pkg.get("devDependencies") or {}
            pkg_scripts = pkg.get("scripts") or {}
            pkg_deps_lower = {k.lower() for k in {**pkg_deps, **pkg_dev_deps}.keys()}

            all_deps.update(pkg_deps)
            all_dev_deps.update(pkg_dev_deps)
            all_scripts.update(pkg_scripts)

            # Classify as frontend or backend package.json
            path_lower = filepath.lower()
            is_frontend_path = any(d in path_lower for d in ("frontend", "client", "web", "ui", "/web/", "/client/", "/frontend/"))
            is_backend_path = any(d in path_lower for d in ("backend", "server", "api", "/server/", "/api/", "/backend/"))

            if is_frontend_path or any(dep in pkg_deps_lower for dep in ("react", "next", "vue", "svelte", "@angular/core", "vite")):
                frontend_deps.update(pkg_deps)
                frontend_deps.update(pkg_dev_deps)
            if is_backend_path or any(dep in pkg_deps_lower for dep in ("express", "fastify", "@nestjs/core", "koa", "mongoose", "prisma", "sequelize")):
                backend_deps.update(pkg_deps)
                backend_deps.update(pkg_dev_deps)

            # Track root package.json separately
            if filepath == "package.json":
                root_package_json = pkg

        package_json = root_package_json
        deps = {**all_deps, **all_dev_deps}
        deps_lower = {k.lower() for k in deps.keys()}
        scripts = all_scripts

        frontend_deps_lower = {k.lower() for k in frontend_deps.keys()}
        backend_deps_lower = {k.lower() for k in backend_deps.keys()}

        has_react = "react" in frontend_deps_lower or "react" in deps_lower
        has_vue = "vue" in frontend_deps_lower or "vue" in deps_lower
        has_svelte = "svelte" in frontend_deps_lower or "svelte" in deps_lower
        has_next = "next" in frontend_deps_lower or "next" in deps_lower
        has_vite = "vite" in frontend_deps_lower or "vite" in deps_lower or "vite.config.ts" in root_files_lower or "vite.config.js" in root_files_lower
        has_backend_deps = any(
            dep in backend_deps_lower or dep in deps_lower for dep in (
                "express", "fastify", "@nestjs/core", "koa", "hapi", "django", "flask", "fastapi",
            )
        )
        # Non-Node/Python backend detection
        has_go_mod = "go.mod" in root_files_lower
        has_cargo = "cargo.toml" in root_files_lower
        has_composer = "composer.json" in root_files_lower
        has_gemfile = "gemfile" in root_files_lower
        has_requirements = "requirements.txt" in root_files_lower or "pyproject.toml" in root_files_lower
        has_go_backend = has_go_mod
        has_rust_backend = has_cargo
        has_php_backend = has_composer
        has_ruby_backend = has_gemfile
        has_python_backend = has_requirements or has_backend_deps and any(
            dep in deps_lower for dep in ("django", "flask", "fastapi")
        )
        has_backend_dirs = any(d in root_dirs_lower for d in ("server", "backend", "api", "services"))
        has_frontend_dirs = any(d in root_dirs_lower for d in ("frontend", "client", "web", "ui"))
        has_backend = has_backend_deps or has_backend_dirs or has_go_backend or has_rust_backend or has_php_backend or has_ruby_backend
        has_frontend = any([has_react, has_vue, has_svelte, has_next, has_vite]) or "index.html" in root_files_lower or has_frontend_dirs
        subdir_entry_names_lower = {
            (entry.get("name") or "").lower()
            for entries in context.get("subdirectories", {}).values()
            for entry in entries
            if entry.get("name")
        }
        api_client_markers = (
            "api.js",
            "api.ts",
            "api.tsx",
            "api-client",
            "client-api",
            "http-client",
            "fetcher",
            "graphql",
            "trpc",
        )
        has_api_client_files = any(
            marker in name
            for name in subdir_entry_names_lower
            for marker in api_client_markers
        )

        # Detect external DB/provider hints from loaded files (README/env examples/etc.)
        combined_text = " ".join(str(v).lower() for v in context.get("files", {}).values())
        has_external_db = any(marker in combined_text for marker in (
            "supabase", "supabase.co", "firebase", "mongodb atlas", "neon.tech",
            "mongodb.net", "mongodb+srv://", "mongodb_uri", "mongo_url", "atlas_uri",
            "planetscale", "psdb.cloud", "airtable", "upstash", "turso",
        ))
        has_http_client_dependency = any(
            dep in deps_lower for dep in ("axios", "@apollo/client", "graphql-request", "ky", "swr", "@tanstack/react-query")
        )
        has_external_api_hints = has_api_client_files or has_http_client_dependency

        if not result.get("framework"):
            if has_next:
                result["framework"] = "Next.js"
            elif has_react and has_vite:
                result["framework"] = "React (Vite)"
            elif has_react:
                result["framework"] = "React"
            elif has_vue:
                result["framework"] = "Vue.js"
            elif has_svelte:
                result["framework"] = "Svelte"
            elif has_vite:
                result["framework"] = "Vite"
            elif has_go_mod:
                result["framework"] = "Go"
            elif has_cargo:
                result["framework"] = "Rust"
            elif has_composer:
                result["framework"] = "PHP"
            elif has_gemfile:
                result["framework"] = "Ruby"

        # Set frontendFramework/backendFramework separately for fullstack detection
        if not result.get("frontendFramework") and has_frontend:
            if has_next:
                result["frontendFramework"] = "Next.js"
            elif has_react and has_vite:
                result["frontendFramework"] = "React (Vite)"
            elif has_react:
                result["frontendFramework"] = "React"
            elif has_vue:
                result["frontendFramework"] = "Vue.js"
            elif has_svelte:
                result["frontendFramework"] = "Svelte"

        if not result.get("backendFramework") and has_backend:
            if "express" in backend_deps_lower:
                result["backendFramework"] = "Express"
            elif "fastify" in backend_deps_lower:
                result["backendFramework"] = "Fastify"
            elif "@nestjs/core" in backend_deps_lower:
                result["backendFramework"] = "NestJS"
            elif "koa" in backend_deps_lower:
                result["backendFramework"] = "Koa"
            elif "mongoose" in backend_deps_lower:
                result["backendFramework"] = "Express + MongoDB"
            elif has_go_mod:
                result["backendFramework"] = "Go"
            elif has_cargo:
                result["backendFramework"] = "Rust"
            elif has_composer:
                result["backendFramework"] = "PHP"
            elif has_gemfile:
                result["backendFramework"] = "Ruby"

        # For fullstack repos, override framework to show both
        if has_frontend and has_backend and result.get("frontendFramework") and result.get("backendFramework"):
            if not result.get("framework") or result["framework"] in ("React", "React (Vite)", "Vue.js", "Svelte", "Vite"):
                result["framework"] = f"{result['frontendFramework']} + {result['backendFramework']}"

        if not result.get("language"):
            if "tsconfig.json" in root_files_lower:
                result["language"] = "TypeScript"
            elif has_frontend or package_json:
                result["language"] = "JavaScript"
            elif has_go_mod:
                result["language"] = "Go"
            elif has_cargo:
                result["language"] = "Rust"
            elif has_composer:
                result["language"] = "PHP"
            elif has_gemfile:
                result["language"] = "Ruby"
            elif has_requirements:
                result["language"] = "Python"

        if not result.get("packageManager"):
            if "pnpm-lock.yaml" in root_files_lower:
                result["packageManager"] = "pnpm"
            elif "yarn.lock" in root_files_lower:
                result["packageManager"] = "yarn"
            elif package_json or all_deps:
                result["packageManager"] = "npm"

        if not result.get("installCommand") and (package_json or all_deps):
            if result.get("packageManager") == "pnpm":
                result["installCommand"] = "pnpm install"
            elif result.get("packageManager") == "yarn":
                result["installCommand"] = "yarn install"
            else:
                result["installCommand"] = "npm install"

        if not result.get("buildCommand"):
            if "build" in scripts:
                result["buildCommand"] = "npm run build"
            elif has_go_mod:
                result["buildCommand"] = "go build -o server ."
            elif has_cargo:
                result["buildCommand"] = "cargo build --release"
            elif has_composer:
                result["buildCommand"] = "composer install --no-dev"
            elif has_gemfile:
                result["buildCommand"] = "bundle install --without development test"

        if not result.get("startCommand"):
            if "start" in scripts:
                result["startCommand"] = "npm run start"
            elif "preview" in scripts:
                result["startCommand"] = "npm run preview"
            elif has_go_mod:
                result["startCommand"] = "./server"
            elif has_cargo:
                result["startCommand"] = "./app"
            elif has_composer:
                result["startCommand"] = "php artisan serve --host 0.0.0.0 --port $PORT"
            elif has_gemfile:
                result["startCommand"] = "bundle exec rails server -b 0.0.0.0 -p $PORT"

        # Port defaults for non-Node frameworks
        if not result.get("ports") or result["ports"] == []:
            if has_go_mod or has_cargo:
                result["ports"] = [8080]
            elif has_composer:
                result["ports"] = [80]
            elif has_gemfile:
                result["ports"] = [3000]
            elif has_requirements:
                result["ports"] = [8000]

        if not result.get("detectedTechStack"):
            stack_bits: List[str] = []
            if result.get("frontendFramework"):
                stack_bits.append(result["frontendFramework"])
            if result.get("backendFramework"):
                stack_bits.append(result["backendFramework"])
            elif result.get("framework") and not result.get("frontendFramework"):
                stack_bits.append(result["framework"])
            if has_external_db and "supabase" in combined_text:
                stack_bits.append("Supabase")
            elif has_external_db and "mongodb" in combined_text:
                stack_bits.append("MongoDB Atlas")
            if stack_bits:
                result["detectedTechStack"] = " + ".join(stack_bits)

        # Detect database from backend deps if not already set
        if not result.get("database"):
            db_markers = {
                "mongoose": "MongoDB",
                "mongodb": "MongoDB",
                "prisma": "Prisma (DB adapter)",
                "sequelize": "SQL (Sequelize)",
                "typeorm": "SQL (TypeORM)",
                "pg": "PostgreSQL",
                "mysql2": "MySQL",
                "sqlite3": "SQLite",
                "redis": "Redis",
                "knex": "SQL (Knex)",
            }
            for marker, db_name in db_markers.items():
                if marker in backend_deps_lower:
                    result["database"] = db_name
                    break

        if result.get("hasFrontend") is False and has_frontend:
            result["hasFrontend"] = True
        if result.get("hasBackend") is False and has_backend:
            result["hasBackend"] = True

        # Set externalDatabase field for downstream deployment policy
        if has_external_db and not result.get("externalDatabase"):
            # Determine provider from combined text
            db_provider = "unknown"
            for provider, marker in [
                ("supabase", "supabase"), ("mongodb_atlas", "mongodb.net"),
                ("firebase", "firebase"), ("neon", "neon.tech"),
                ("planetscale", "planetscale"), ("airtable", "airtable"),
                ("upstash", "upstash"), ("turso", "turso"),
            ]:
                if marker in combined_text:
                    db_provider = provider
                    break
            result["externalDatabase"] = {
                "detected": True,
                "provider": db_provider,
                "needsRDS": False,
            }

        next_rules = profile.get("frameworkRules", {}).get("next", {})
        if next_rules.get("hasApiRoutes") or next_rules.get("hasDynamicRoutes") or next_rules.get("hasGetServerSideProps"):
            result["apiRoutes"] = True
            result["hasBackend"] = True
        if next_rules.get("detected"):
            result["frontendFramework"] = result.get("frontendFramework") or "Next.js"
            result["framework"] = result.get("framework") or "Next.js"
            if next_rules.get("staticExport") and not next_rules.get("hasApiRoutes") and not next_rules.get("hasDynamicRoutes"):
                result["staticFiles"] = True

        network = profile.get("networkMapping", {})
        if network.get("hasNetworkCalls"):
            if result.get("hasFrontend") is False:
                result["hasFrontend"] = True
            if network.get("internalMatches", 0) > 0 and result.get("hasBackend"):
                result["apiRoutes"] = True

        # For frontend-only repos, fill gaps conservatively without clobbering AI findings.
        is_frontend_only = bool(result.get("hasFrontend")) and not bool(result.get("hasBackend"))
        has_api_routes = bool(result.get("apiRoutes"))
        has_dynamic_routes = bool(result.get("hasDynamicRoutes"))
        if result.get("appType") in (None, "", "unknown"):
            if is_frontend_only:
                result["appType"] = "frontend_only"
            elif result.get("hasBackend") and result.get("hasFrontend"):
                result["appType"] = "fullstack"
            elif result.get("hasBackend"):
                result["appType"] = "api"

        # Infer recommendedDeploymentType for fullstack/api apps when still unknown
        # SQLite is file-based — it never needs RDS. Only recommend ecs_with_db
        # for real external databases (PostgreSQL, MySQL, etc.).
        db_name = (result.get("database") or "").lower()
        is_sqlite = "sqlite" in db_name
        if result.get("recommendedDeploymentType") in (None, "", "unknown"):
            if result.get("appType") == "fullstack":
                if has_external_db or is_sqlite:
                    result["recommendedDeploymentType"] = "ecs_app"
                elif result.get("database"):
                    result["recommendedDeploymentType"] = "ecs_with_db"
                else:
                    result["recommendedDeploymentType"] = "ecs_app"
            elif result.get("appType") == "api":
                if result.get("database") and not has_external_db and not is_sqlite:
                    result["recommendedDeploymentType"] = "ecs_with_db"
                else:
                    result["recommendedDeploymentType"] = "ecs_app"

        # SSR frameworks (Next.js, Nuxt, SvelteKit, Remix) always need a
        # server even when no explicit API or dynamic routes are detected.
        # Only plain client-side frameworks (React/CRA, Vue, Svelte, etc.)
        # can safely be served as static files.
        ssr_frameworks = ('next.js', 'next', 'nextjs', 'nuxt.js', 'nuxt', 'nuxtjs', 'sveltekit', 'remix')
        detected_framework = (result.get("framework") or result.get("frontendFramework") or "").lower()
        is_ssr = any(f in detected_framework for f in ssr_frameworks) or has_next

        if is_frontend_only:
            if has_external_api_hints:
                result["usesExternalApi"] = True
            if not has_api_routes and not has_dynamic_routes:
                result["staticFiles"] = True
            # Deterministic override: when the repo is demonstrably a pure
            # static frontend (no API routes, no dynamic routes, no calls
            # out to an external API in the source), we OVERRIDE whatever
            # the AI picked. Previously this only filled in a missing
            # value, so the AI's default of `ecs_app` silently wins for
            # any create-react-app portfolio and the user pays for an ECS
            # service they don't need. The heuristic is conservative:
            # - SSR frameworks (Next.js, Nuxt, etc.) are NEVER downgraded
            #   to static — they need a Node.js server by default.
            # - If we see *any* network call to an external API, we stay
            #   with the AI's choice to avoid downgrading a CSR-with-API SPA.
            if (
                not is_ssr
                and not has_api_routes
                and not has_dynamic_routes
                and not has_external_api_hints
            ):
                result["recommendedDeploymentType"] = "static_site"

        deployment_hint = (profile.get("recommendedDeploymentHint") or "").lower()
        compute_heavy = bool(profile.get("dependencySummary", {}).get("computeHeavy"))
        if compute_heavy:
            result["computeHeavyWorkload"] = True
            result["recommendedComputeProfile"] = "compute_optimized"
        if deployment_hint:
            if deployment_hint.startswith("static_site"):
                # Only apply static hint for non-SSR frameworks
                if not result.get("apiRoutes") and not result.get("hasBackend") and not is_ssr:
                    result["recommendedDeploymentType"] = "static_site"
            elif deployment_hint.startswith("ecs_app"):
                result["recommendedDeploymentType"] = "ecs_app"

        return result

    def _build_final_result(
        self,
        ai_analysis: Dict[str, Any],
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Merge AI analysis with raw context data to produce the final result.

        Ensures all expected fields are present and adds the file structure
        from the raw context.
        """
        # Start with AI analysis
        result = {**ai_analysis}

        # Ensure all required fields exist with defaults
        defaults = {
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
            "appType": "unknown",
            "isMonorepo": False,
            "monorepoStructure": None,
            "hasBackend": False,
            "hasFrontend": False,
            "backendFramework": None,
            "frontendFramework": None,
            "recommendedDeploymentType": "unknown",
            # AI-specific fields
            "aiSummary": None,
            "aiRecommendations": [],
            "securityNotes": [],
            "estimatedComplexity": "unknown",
            "isDeployable": True,
            "nonDeployableReason": None,
            "requiresUserChoice": False,
            "deployableComponents": [],
            "codeAnalysisVersion": "3.0",
            "buildspec": None,
            "deterministicProfile": {},
        }

        for key, default_value in defaults.items():
            if key not in result or result[key] is None:
                result[key] = ai_analysis.get(key, default_value)

        # Add raw file structure from context
        root_dirs = [item["name"] for item in context["root_structure"] if item["type"] == "dir"]
        root_files = [item["name"] for item in context["root_structure"] if item["type"] == "file"]

        result["fileStructure"] = {
            "rootDirs": root_dirs,
            "rootFiles": root_files,
            "hasPublicFolder": "public" in root_dirs,
            "hasSrcFolder": "src" in root_dirs,
            "hasApiFolder": "api" in root_dirs,
            "hasTestFolder": any(d in root_dirs for d in ["test", "tests", "__tests__"]),
            "hasClientFolder": any(d in root_dirs for d in ["client", "frontend", "web"]),
            "hasServerFolder": any(d in root_dirs for d in ["server", "backend", "api"]),
            "configFiles": [f for f in root_files if f in [
                "next.config.js", "next.config.ts", "next.config.mjs",
                "vite.config.js", "vite.config.ts", "vue.config.js",
                "tsconfig.json", "webpack.config.js", "angular.json", "svelte.config.js"
            ]],
        }

        # Extract dependencies from context if package.json was fetched
        # Check ALL package.json files (root + subdirectories for monorepos)
        all_dependencies = {}
        all_dev_dependencies = {}
        for filepath, content in context.get("files", {}).items():
            if not filepath.lower().endswith("package.json"):
                continue
            try:
                pkg = json.loads(content)
                all_dependencies.update(pkg.get("dependencies") or {})
                all_dev_dependencies.update(pkg.get("devDependencies") or {})
            except json.JSONDecodeError:
                pass
        if all_dependencies or all_dev_dependencies:
            result["dependencies"] = {**result.get("dependencies", {}), **all_dependencies}
            result["devDependencies"] = {**result.get("devDependencies", {}), **all_dev_dependencies}

        # Final deterministic pass so "AI unavailable" still yields actionable deployment guidance
        result = self._apply_context_heuristics(result, context)
        result["deterministicProfile"] = context.get("deterministicProfile") or self._build_deterministic_profile(context)

        return result


    async def analyze_component(
        self,
        owner: str,
        repo: str,
        branch: str,
        component_path: str,
        files_to_read: List[str]
    ) -> Dict[str, Any]:
        """
        Phase 2: Deep analysis of a single component using only the AI-recommended files.

        Args:
            owner: GitHub repo owner
            repo: GitHub repo name
            branch: Branch to analyze
            component_path: Directory path of the component (e.g. "client", "server")
            files_to_read: List of file paths (relative to repo root) to fetch and analyze

        Returns:
            Comprehensive AI-generated analysis dict scoped to this component
        """
        if not self.github:
            raise ValueError("GitHub service is required for component analysis.")

        print(f"🤖 AI Analyzing component: {component_path} in {owner}/{repo}")
        print(f"   Fetching {len(files_to_read)} recommended files")

        # Step 1: Fetch only the recommended files
        context = await self._gather_component_context(owner, repo, branch, component_path, files_to_read)
        context["deterministicProfile"] = self._build_deterministic_profile(context)

        # Step 2: Send focused context to LLM for component analysis
        ai_analysis = await self._analyze_component_with_llm(context, owner, repo, branch, component_path)

        # Step 3: Build final result
        result = self._build_final_result(ai_analysis, context)

        # Mark as component-level analysis
        result["isComponentAnalysis"] = True
        result["componentPath"] = component_path

        print(f"✓ Component analysis complete: {result.get('detectedTechStack', 'Unknown')}")
        print(f"  App type: {result.get('appType', 'unknown')}")
        print(f"  AI Summary: {result.get('aiSummary', 'N/A')[:80]}...")

        return result

    async def _gather_component_context(
        self,
        owner: str,
        repo: str,
        branch: str,
        component_path: str,
        files_to_read: List[str]
    ) -> Dict[str, Any]:
        """
        Fetch only the specified files for a component.
        """
        import asyncio

        context: Dict[str, Any] = {
            "root_structure": [],
            "files": {},
            "subdirectories": {},
            "all_paths": files_to_read,
            "pruned_path_count": 0,
            "component_path": component_path,
        }

        # Fetch all recommended files in parallel with an individual file timeout
        semaphore = asyncio.Semaphore(8)

        async def _fetch_one(filepath: str) -> tuple:
            try:
                async with semaphore:
                    # Impose a strict 6-second timeout per file fetch
                    content = await asyncio.wait_for(
                        self.github.fetch_file_content(owner, repo, filepath, branch),
                        timeout=6.0
                    )
                return filepath, content
            except asyncio.TimeoutError:
                print(f"  ⚠ Fetch timeout for file: {filepath}")
                return filepath, None
            except Exception as e:
                print(f"  ⚠ Failed to fetch file {filepath}: {e}")
                return filepath, None

        # Gather files with a total context gathering timeout of 15 seconds
        try:
            results = await asyncio.wait_for(
                asyncio.gather(*[_fetch_one(fp) for fp in files_to_read]),
                timeout=15.0
            )
        except asyncio.TimeoutError:
            print("  ⚠ Context gathering timed out globally, proceeding with partially fetched files")
            results = []
        for filepath, content in results:
            if not content:
                continue
            if len(content) > MAX_FILE_CONTENT_CHARS:
                content = content[:MAX_FILE_CONTENT_CHARS] + "\n... (truncated)"
            context["files"][filepath] = content

        return context

    async def _analyze_component_with_llm(
        self,
        context: Dict[str, Any],
        owner: str,
        repo: str,
        branch: str,
        component_path: str
    ) -> Dict[str, Any]:
        """
        Send component context to LLM for focused deep analysis.
        Reuses the existing _call_openrouter infrastructure.
        """
        system_prompt = self._build_component_analysis_system_prompt()
        user_prompt = self._build_component_analysis_user_prompt(context, owner, repo, branch, component_path)

        print(f"📤 Sending component analysis request for {component_path}")
        print(f"   Files: {list(context.get('files', {}).keys())}")

        if not OPENROUTER_API_KEY:
            print(f"✗ OPENROUTER_API_KEY not set, using fallback analysis")
            return self._get_fallback_analysis()

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        raw_response = await self._call_openrouter(messages, max_tokens=4000)

        if not raw_response:
            print(f"✗ AI returned no response for component analysis")
            return self._get_fallback_analysis()

        parsed = self._parse_ai_response(raw_response)
        return parsed

    def _build_component_analysis_system_prompt(self) -> str:
        """System prompt for focused component analysis."""
        return """You are an expert AWS solutions architect for OpSynth. Analyze the provided source files for ONE component of a repository and provide AWS-focused deployment recommendations.

RESPOND WITH ONLY VALID JSON — no markdown, no code blocks, no explanation text outside the JSON.

The JSON must follow this exact schema:

{
    "aiSummary": "A 2-3 sentence summary focusing on AWS deployment approach.",
    "appType": "static | frontend_only | api | fullstack | monorepo | library | mobile_app | desktop_app | game | unknown",
    "isDeployable": true,
    "nonDeployableReason": null,
    "requiresUserChoice": false,
    "framework": "Primary framework name (e.g. Next.js, React, Express, Django, Flask)",
    "language": "Primary language(s)",
    "detectedTechStack": "Human-readable tech stack",
    "hasFrontend": true/false,
    "hasBackend": true/false,
    "frontendFramework": "React | Vue.js | Angular | Next.js | Svelte | null",
    "backendFramework": "Express.js | FastAPI | Django | Flask | NestJS | null",
    "database": "PostgreSQL | MongoDB | MySQL | Redis | SQLite | null",
    "isMonorepo": false,
    "monorepoStructure": null,
    "hasDockerfile": true/false,
    "buildCommand": "npm run build | pip install | null",
    "startCommand": "npm start | python main.py | null",
    "installCommand": "npm install | pip install -r requirements.txt | null",
    "packageManager": "npm | yarn | pnpm | pip | poetry | null",
    "ports": [3000, 8000],
    "envVariables": ["DATABASE_URL", "API_KEY"],
    "staticFiles": true/false,
    "apiRoutes": true/false,
    "hasDynamicRoutes": true/false,
    "recommendedDeploymentType": "static_site | ecs_app | ecs_with_db",
    "buildspec": "YAML string - AWS CodeBuild buildspec.yml customized for this project",
    "deployableComponents": [],
    "aiRecommendations": [
        "Deploy static frontend to AWS S3 + CloudFront for $5-10/month with global CDN."
    ],
    "securityNotes": [],
    "estimatedComplexity": "simple | moderate | complex",
    "codeAnalysisVersion": "3.0"
}

CRITICAL RULES FOR AWS FOCUS:
1. ALWAYS return valid JSON. No markdown formatting, no backticks, no extra text.
2. ALL recommendations MUST be AWS-specific (S3, CloudFront, EC2, ECS, RDS, DynamoDB, etc.)
3. NEVER mention Vercel, Netlify, Railway, Render, MongoDB Atlas, Heroku, or other non-AWS platforms
4. For static sites: Recommend "AWS S3 + CloudFront CDN"
5. For APIs/backends: Recommend "AWS ECS Fargate"
6. For databases: PostgreSQL/MySQL → "AWS RDS", MongoDB → "AWS DocumentDB", NoSQL → "AWS DynamoDB"
7. Include AWS cost estimates in recommendations
8. CRITICAL: For Next.js, set hasApiRoutes=true if you see pages/api or app/api directories
9. CRITICAL: For Next.js, set hasDynamicRoutes=true if you see files with [ ] in names (e.g. [id].tsx)
10. Next.js with hasApiRoutes=true OR hasDynamicRoutes=true should recommend ECS, NOT S3+CloudFront
11. For pure HTML/CSS/JS with NO package.json and NO build tools, set buildCommand=null and installCommand=null
12. estimatedComplexity: "simple" = static site or single service, "moderate" = app with DB, "complex" = microservices

BUILDSPEC GENERATION:
Generate a custom AWS CodeBuild buildspec.yml for this project. The buildspec should:
- Use the correct runtime version based on package.json or requirements
- Install ALL dependencies including devDependencies
- Handle TypeScript compilation if needed
- Use the correct build command
- Output to the correct directory (out/dist/build)
- Include proper error handling and logging
- Cache node_modules or dependencies for faster builds

Return the buildspec as a YAML string in the "buildspec" field.

Remember: OpSynth is an AWS-only platform. All recommendations must use AWS services."""

    def _build_component_analysis_user_prompt(
        self,
        context: Dict[str, Any],
        owner: str,
        repo: str,
        branch: str,
        component_path: str
    ) -> str:
        """Build user prompt for component analysis."""
        files = context.get("files", {})
        file_sections = []
        for filepath, content in files.items():
            file_sections.append(f"## File: {filepath}")
            file_sections.append("```")
            file_sections.append(content)
            file_sections.append("```")
            file_sections.append("")

        return f"""Analyze this component from the repository {owner}/{repo} (branch: {branch}).

Component path: {component_path}

You have been provided with the most important files for this component. Based on these files, determine the framework, build/start commands, ports, environment variables, database, and the best AWS deployment strategy.

{chr(10).join(file_sections)}

Return your analysis as JSON only."""

    async def analyze_local_directory(
        self,
        directory_path: str,
    ) -> Dict[str, Any]:
        """
        Analyze a local directory using AI.
        Used for ZIP file uploads where code is extracted locally.

        Args:
            directory_path: Path to the extracted code directory

        Returns:
            Comprehensive AI-generated analysis dict (same format as GitHub analysis)
        """
        from pathlib import Path
        
        print(f"🤖 AI Analyzing local directory: {directory_path}")

        # Step 1: Gather context from local files (same structure as GitHub)
        context = await self._gather_local_context(directory_path)
        context["deterministicProfile"] = self._build_deterministic_profile(context)

        # Step 2: Send to LLM for analysis (reuse same method)
        ai_analysis = await self._analyze_with_llm(context, "local", "upload", "main")

        # Step 3: Merge AI analysis with the raw context
        result = self._build_final_result(ai_analysis, context)

        print(f"✓ AI Analysis complete: {result.get('detectedTechStack', 'Unknown')}")
        print(f"  App type: {result.get('appType', 'unknown')}")

        return result

    async def _gather_local_context(
        self,
        directory_path: str,
    ) -> Dict[str, Any]:
        """
        Gather context from local directory files.
        Mirrors _gather_repo_context but reads from filesystem.
        """
        from pathlib import Path

        base_path = Path(directory_path)
        context: Dict[str, Any] = {
            "root_structure": [],
            "files": {},
            "subdirectories": {},
            "all_paths": [],
            "pruned_path_count": 0,
        }

        # 1. Root directory listing
        try:
            for item in base_path.iterdir():
                item_type = "dir" if item.is_dir() else "file"
                if self._should_prune_path(item.name, item.is_dir()):
                    continue
                size = item.stat().st_size if item.is_file() else 0
                context["root_structure"].append({
                    "name": item.name,
                    "type": item_type,
                    "size": size,
                })
        except Exception as e:
            print(f"Warning: Error listing directory: {e}")

        # 2. Recursive map with pruning
        top_level_children: Dict[str, Dict[str, str]] = {}
        all_paths: List[str] = []
        for root, dirs, files in os.walk(base_path):
            rel_root = Path(root).relative_to(base_path).as_posix()
            dirs[:] = [
                d for d in dirs
                if not self._should_prune_path(f"{rel_root}/{d}" if rel_root != "." else d, True)
            ]
            for fname in files:
                rel_file = f"{rel_root}/{fname}" if rel_root != "." else fname
                if self._should_prune_path(rel_file, False):
                    context["pruned_path_count"] += 1
                    continue
                all_paths.append(rel_file)
                parts = rel_file.split("/")
                if len(parts) >= 2:
                    dirname = parts[0]
                    child = parts[1]
                    top_level_children.setdefault(dirname, {})
                    child_type = "dir" if len(parts) > 2 else "file"
                    if child not in top_level_children[dirname] or child_type == "dir":
                        top_level_children[dirname][child] = child_type

        context["all_paths"] = sorted(set(all_paths))
        for dirname, children in top_level_children.items():
            context["subdirectories"][dirname] = [
                {"name": name, "type": ctype}
                for name, ctype in sorted(children.items())
            ]

        # 3. Load only important config/code files
        config_names = {
            # Package manifests
            "package.json", "requirements.txt", "pipfile", "pyproject.toml",
            "pom.xml", "build.gradle", "go.mod", "cargo.toml",
            "gemfile", "composer.json",
            # Docker
            "dockerfile", "docker-compose.yml", "docker-compose.yaml",
            # Environment
            ".env.example", ".env.template", ".env.local.example",
            # Framework configs
            "next.config.js", "next.config.ts", "next.config.mjs",
            "vite.config.js", "vite.config.ts", "vite.config.mjs",
            "nuxt.config.js", "nuxt.config.ts",
            "remix.config.js", "remix.config.ts",
            "svelte.config.js", "angular.json",
            "tsconfig.json", "tsconfig.app.json",
            # Deployment configs
            "vercel.json", "netlify.toml", "railway.json", "render.yaml",
            "terraform.tf", "serverless.yml", "serverless.yaml",
            "sam.yaml", "sam.yml", "cloudformation.yaml", "cloudformation.yml",
            # Web servers
            "nginx.conf", "caddy.json",
            # Database schemas
            "prisma.schema", "schema.prisma", "drizzle.config.ts", "drizzle.config.js",
            # Django/Rails/Laravel specifics
            "manage.py", "artisan", "rails", "settings.py", "settings.gradle",
            # Misc
            "readme.md", "readme.rst", "readme.txt",
        }
        fetch_candidates: List[str] = []
        for p in context["all_paths"]:
            if Path(p).name.lower() in config_names:
                fetch_candidates.append(p)

        frontend_scan_paths = [
            p for p in context["all_paths"]
            if Path(p).suffix.lower() in FRONTEND_SOURCE_EXTENSIONS
            and any(h in p.lower() for h in FRONTEND_DIR_HINTS)
        ][:MAX_CODE_SCAN_FILES]
        fetch_candidates.extend(frontend_scan_paths)

        entrypoint_names = {
            # Python
            "main.py", "app.py", "server.py", "wsgi.py", "asgi.py",
            # Node/JS — core entrypoints
            "server.js", "server.ts", "index.js", "index.ts",
            "app.js", "app.ts", "app.jsx", "app.tsx",
            "main.js", "main.ts",
            # Node/JS — API convention files
            "api.js", "api.ts", "api.jsx", "api.tsx",
            "api-client.js", "api-client.ts",
            "client.js", "client.ts",
            "http-client.js", "http-client.ts",
            "fetcher.js", "fetcher.ts",
            "request.js", "request.ts",
            # Go
            "main.go",
            # Rust
            "main.rs", "lib.rs",
            # Ruby
            "config.ru",
        }
        for p in context["all_paths"]:
            if Path(p).name.lower() in entrypoint_names:
                fetch_candidates.append(p)

        for rel_path in sorted(set(fetch_candidates)):
            file_path = base_path / rel_path
            if not file_path.exists():
                continue
            try:
                content = file_path.read_text(encoding="utf-8")
            except Exception:
                try:
                    content = file_path.read_text(encoding="latin-1")
                except Exception:
                    continue
            if len(content) > MAX_FILE_CONTENT_CHARS:
                content = content[:MAX_FILE_CONTENT_CHARS] + "\n... (truncated)"
            context["files"][rel_path] = content

        # Two-Pass Phase: Dynamically read additional files planned by the LLM
        dynamic_paths = await self._plan_files_to_scan_with_llm(context["all_paths"], context["files"])
        for rel_path in dynamic_paths:
            if rel_path in context["files"]:
                continue
            file_path = base_path / rel_path
            if not file_path.exists():
                continue
            try:
                content = file_path.read_text(encoding="utf-8")
            except Exception:
                try:
                    content = file_path.read_text(encoding="latin-1")
                except Exception:
                    continue
            if len(content) > MAX_FILE_CONTENT_CHARS:
                content = content[:MAX_FILE_CONTENT_CHARS] + "\n... (truncated)"
            context["files"][rel_path] = content

        return context

async def ai_analyze_repository(
    owner: str,
    repo: str,
    branch: str = "main",
    github_token: Optional[str] = None
) -> Dict[str, Any]:
    """
    Convenience function to run AI-powered repository analysis.

    Args:
        owner: GitHub repo owner
        repo: GitHub repo name
        branch: Branch to analyze
        github_token: Optional GitHub token for private repos

    Returns:
        AI-generated analysis dict
    """
    github_service = GitHubService(github_token)
    analyzer = AICodeAnalyzer(github_service)
    return await analyzer.analyze_repository(owner, repo, branch)



