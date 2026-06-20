"""
Phase 1: Repository Structure Analyzer

Quick AI-based analysis to detect monorepo structure and standalone applications.
Does NOT analyze configs deeply - just determines if user needs to choose a component.

This runs BEFORE CodeBuild to avoid wasting resources on full repo analysis
when user only wants to deploy one component.
"""

import json
import os
import httpx
from typing import Dict, Any, List, Optional
from .github_service import GitHubService


# OpenRouter configuration
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "nvidia/nemotron-3-nano-30b-a3b:free")
OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"


class StructureAnalyzer:
    """
    Phase 1 analyzer that quickly determines repository structure.
    
    Purpose:
    - Detect if repo has multiple standalone applications
    - Identify which directories are deployable apps vs shared modules
    - Return options for user to choose from
    - Skip deep analysis until user selects a component
    """

    def __init__(self, github_service: GitHubService):
        self.github = github_service

    async def analyze_structure(
        self,
        owner: str,
        repo: str,
        branch: str = "main"
    ) -> Dict[str, Any]:
        """
        Quick structure analysis to detect monorepo and standalone apps.

        Returns:
        {
            "isMonorepo": bool,
            "requiresUserChoice": bool,
            "standalonApps": [
                {
                    "id": "client-nextjs",
                    "name": "Frontend App",
                    "path": "client/",
                    "type": "frontend",
                    "framework": "Next.js"
                }
            ]
        }
        """
        print(f"📊 Phase 1: Analyzing repository structure: {owner}/{repo}")

        # Gather minimal context - just structure, no file contents
        context = await self._gather_structure_context(owner, repo, branch)

        # Send to AI for structure analysis
        structure_analysis = await self._analyze_structure_with_ai(context, owner, repo, branch)

        print(f"✓ Structure analysis complete")
        print(f"  - Is monorepo: {structure_analysis.get('isMonorepo', False)}")
        print(f"  - Requires choice: {structure_analysis.get('requiresUserChoice', False)}")
        print(f"  - Standalone apps: {len(structure_analysis.get('standaloneApps', []))}")

        return structure_analysis

    async def _gather_structure_context(
        self,
        owner: str,
        repo: str,
        branch: str
    ) -> Dict[str, Any]:
        """
        Gather full repository tree via GitHub git/trees API.
        Single API call gives us the complete recursive file tree.
        """
        context: Dict[str, Any] = {
            "root_structure": [],
            "subdirectories": {},
            "all_paths": [],
        }

        tree_entries = await self.github.fetch_repository_tree(owner, repo, branch, recursive=True)

        # Build root structure from top-level entries
        top_level: Dict[str, str] = {}
        subdirs: Dict[str, Dict[str, str]] = {}

        for entry in tree_entries:
            path = entry.get("path", "")
            kind = "dir" if entry.get("type") == "tree" else "file"
            if not path:
                continue

            context["all_paths"].append(path)

            parts = path.split("/")
            if len(parts) == 1:
                top_level[path] = kind
            elif len(parts) >= 2:
                root_dir = parts[0]
                child = parts[1]
                child_kind = "dir" if len(parts) > 2 else kind
                subdirs.setdefault(root_dir, {})
                # keep directory classification if mixed
                if child not in subdirs[root_dir] or child_kind == "dir":
                    subdirs[root_dir][child] = child_kind

        context["root_structure"] = [
            {"name": name, "type": t}
            for name, t in sorted(top_level.items())
        ]

        for dirname, children in sorted(subdirs.items()):
            context["subdirectories"][dirname] = [
                {"name": name, "type": t}
                for name, t in sorted(children.items())
            ]

        return context

    async def _analyze_structure_with_ai(
        self,
        context: Dict[str, Any],
        owner: str,
        repo: str,
        branch: str
    ) -> Dict[str, Any]:
        """
        Send structure to AI for monorepo detection and app identification.
        """

        system_prompt = self._build_structure_system_prompt()
        user_prompt = self._build_structure_user_prompt(context, owner, repo, branch)

        print(f"📤 Sending structure analysis request to AI")

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    OPENROUTER_API_URL,
                    headers={
                        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                        "Content-Type": "application/json",
                        "HTTP-Referer": "http://localhost:3000",
                        "X-Title": "OpSynth Structure Analyzer"
                    },
                    json={
                        "model": OPENROUTER_MODEL,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt}
                        ],
                        "stream": False,
                        "temperature": 0.1,
                    }
                )

                if response.status_code == 200:
                    result = response.json()
                    ai_response = result["choices"][0]["message"]["content"]
                    
                    print(f"✓ AI structure analysis received")
                    print(f"📝 Response preview: {ai_response[:300]}...")

                    # Parse JSON response
                    parsed = self._parse_ai_response(ai_response)
                    return parsed
                else:
                    print(f"✗ OpenRouter API error: {response.status_code}")
                    return self._get_fallback_structure()

        except Exception as e:
            print(f"✗ Structure analysis failed: {str(e)}")
            return self._get_fallback_structure()

    def _build_structure_system_prompt(self) -> str:
        """System prompt for structure analysis."""
        
        return """You are a repository structure analyzer for OpSynth. Your ONLY job is to detect if a repository contains multiple standalone applications.

CRITICAL RULES:
1. Identify STANDALONE APPLICATIONS only (apps that can be deployed independently)
2. DO NOT identify shared modules, libraries, or utility packages as standalone apps
3. A standalone app has: package.json/requirements.txt + build/start scripts + deployable code
4. Shared modules typically have names like: "shared", "common", "utils", "lib", "components", "ui-kit"

MONOREPO PATTERNS:
- Separate frontend/backend: /client + /server, /frontend + /backend, /web + /api
- Multiple apps: /apps/web + /apps/mobile + /apps/admin
- Turborepo/Nx: /apps/* or /packages/* (but filter out shared packages)

STANDALONE APP INDICATORS:
✅ Has package.json with "scripts": {"start": ..., "build": ...}
✅ Has requirements.txt with web framework (flask, django, fastapi)
✅ Directory names: client, frontend, web, app, server, backend, api, admin, dashboard, mobile
✅ Contains pages/, routes/, views/, or main application code

SHARED MODULE INDICATORS (NOT standalone apps):
❌ Names: shared, common, utils, lib, components, ui, ui-kit, design-system, config
❌ Only has types/interfaces (no executable code)
❌ Only exports utilities or components
❌ No build/start scripts

RESPOND WITH ONLY VALID JSON:

{
  "isMonorepo": boolean,
  "requiresUserChoice": boolean,
  "standaloneApps": [
    {
      "id": "unique-id",
      "name": "Human readable name",
      "path": "relative/path/",
      "type": "frontend" | "backend" | "fullstack" | "mobile",
      "framework": "Next.js" | "Express" | "Django" | etc,
      "confidence": "high" | "medium" | "low",
      "files_to_read": [
        "package.json",
        "src/main.ts",
        "Dockerfile"
      ]
    }
  ],
  "reasoning": "Brief explanation of your analysis"
}

EXAMPLES:

Example 1 - Monorepo with frontend + backend:
/client (has package.json with Next.js) → standalone app
/server (has package.json with Express) → standalone app
/shared (utilities) → NOT a standalone app
Result: isMonorepo=true, requiresUserChoice=true, 2 standaloneApps
files_to_read for client: ["client/package.json", "client/next.config.js", "client/Dockerfile"]
files_to_read for server: ["server/package.json", "server/src/index.ts", "server/Dockerfile"]

Example 2 - Monorepo with shared packages:
/apps/web (Next.js app) → standalone app
/apps/api (Express API) → standalone app
/packages/ui (component library) → NOT a standalone app
/packages/utils (utilities) → NOT a standalone app
Result: isMonorepo=true, requiresUserChoice=true, 2 standaloneApps
files_to_read for apps/web: ["apps/web/package.json", "apps/web/next.config.js", "apps/web/Dockerfile"]
files_to_read for apps/api: ["apps/api/package.json", "apps/api/src/server.ts", "apps/api/Dockerfile"]

Example 3 - Single app:
/src (Next.js code)
/public
/package.json
Result: isMonorepo=false, requiresUserChoice=false, 0 standaloneApps

Example 4 - Turborepo with one app:
/apps/web (only app)
/packages/ui (shared)
/packages/config (shared)
Result: isMonorepo=false, requiresUserChoice=false, 0 standaloneApps (only one deployable app)

CRITICAL: For each standaloneApp, include "files_to_read" — a list of up to 8 file paths (relative to repo root) that are most important for deep analysis. Include package manifests, framework configs, entrypoints, Dockerfiles, and key source files. This helps Phase 2 fetch only what matters."""

    def _build_structure_user_prompt(
        self,
        context: Dict[str, Any],
        owner: str,
        repo: str,
        branch: str
    ) -> str:
        """Build user prompt with structure context."""

        prompt_parts = [
            f"Analyze the structure of: {owner}/{repo} (branch: {branch})",
            "=" * 60,
            "\n## FULL FILE TREE (pruned):\n",
        ]

        # Show the full file tree (pruned and capped)
        all_paths = context.get("all_paths", [])
        tree_lines = []
        for path in all_paths[:500]:  # Cap at 500 paths to stay within token limits
            icon = "📁" if "/" in path and not path.endswith((".json", ".js", ".ts", ".py", ".md", ".html", ".css", ".yml", ".yaml", ".txt", ".go", ".rs", ".php", ".rb", ".java", ".kt")) else "📄"
            tree_lines.append(f"  {icon} {path}")
        if len(all_paths) > 500:
            tree_lines.append(f"  ... and {len(all_paths) - 500} more files")

        prompt_parts.extend(tree_lines)
        prompt_parts.append("\n\nIdentify standalone applications in this repository. Return JSON only.")

        return "\n".join(prompt_parts)

    def _parse_ai_response(self, response: str) -> Dict[str, Any]:
        """Parse AI JSON response and normalize component IDs."""

        cleaned = response.strip()

        # Remove markdown code blocks
        if cleaned.startswith("```"):
            first_newline = cleaned.index("\n")
            last_backticks = cleaned.rfind("```")
            if last_backticks > first_newline:
                cleaned = cleaned[first_newline + 1:last_backticks].strip()

        try:
            parsed = json.loads(cleaned)
            print(f"  ✓ Structure analysis parsed successfully")

            # Normalize component IDs to stable path-based IDs
            seen_ids = set()
            for app in parsed.get("standaloneApps", []):
                path = (app.get("path") or "").strip().rstrip("/")
                if path and path != "/":
                    app["id"] = path.replace("/", "-")
                elif not app.get("id"):
                    app["id"] = (app.get("name") or "component").lower().replace(" ", "-")
                # Deduplicate
                base_id = app["id"]
                suffix = 2
                while app["id"] in seen_ids:
                    app["id"] = f"{base_id}-{suffix}"
                    suffix += 1
                seen_ids.add(app["id"])

                # Ensure files_to_read exists
                if "files_to_read" not in app:
                    app["files_to_read"] = []

            return parsed
        except json.JSONDecodeError as e:
            print(f"  ✗ Failed to parse structure JSON: {e}")
            return self._get_fallback_structure()

    def _get_fallback_structure(self) -> Dict[str, Any]:
        """Fallback structure when AI fails."""
        
        return {
            "isMonorepo": False,
            "requiresUserChoice": False,
            "standaloneApps": [],
            "reasoning": "AI analysis failed, assuming single application"
        }
