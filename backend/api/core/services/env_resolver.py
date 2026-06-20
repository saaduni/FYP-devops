"""
Environment Orchestration Engine — Resolves and merges environment variables.

Deterministic precedence:
  system_generated > user_provided > repo_defaults

Auto-generated vars for fullstack_coupled repos:
  FRONTEND_URL         — URL where the frontend is deployed
  API_BASE_URL         — URL where the backend API is reachable
  CORS_ALLOWED_ORIGINS — Comma-separated list of allowed origins for the backend

For monorepo_multi_app: only fill env if .env files exist in the codebase.

Validates required env before build and blocks deployment if unresolved required
environment variables remain.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple


# ---------------------------------------------------------------------------
# Required env vars per component type
# ---------------------------------------------------------------------------

REQUIRED_ENV_BY_TYPE = {
    "frontend": set(),  # Frontend typically doesn't have hard-required env at build time
    "backend": set(),   # Backend may require DB URLs etc, but these are user-specific
    "fullstack": set(),
}

# Vars that the system auto-generates for coupled full-stack repos
AUTO_GENERATED_VARS = {
    "FRONTEND_URL",
    "API_BASE_URL",
    "CORS_ALLOWED_ORIGINS",
}

# Common env var name patterns for API URLs
API_URL_ENV_NAMES = {
    "API_BASE_URL", "API_URL", "REACT_APP_API_URL", "NEXT_PUBLIC_API_URL",
    "VITE_API_URL", "VUE_APP_API_URL", "NEXT_PUBLIC_API_BASE_URL",
    "REACT_APP_API_BASE_URL", "VITE_API_BASE_URL", "NEXT_API_URL",
    "BACKEND_URL", "SERVER_URL", "GRAPHQL_URL",
}

# Common env var name patterns for frontend URLs (used in backend CORS)
FRONTEND_URL_ENV_NAMES = {
    "FRONTEND_URL", "CLIENT_URL", "CORS_ORIGIN", "CORS_ALLOWED_ORIGINS",
    "ALLOWED_ORIGINS", "ORIGIN_URL", "WEB_URL",
}


# ---------------------------------------------------------------------------
# Resolver
# ---------------------------------------------------------------------------

class EnvResolver:
    """
    Resolves environment variables for deployment with deterministic precedence.

    Usage:
        resolver = EnvResolver()
        build_env = resolver.resolve_build_env(
            component_id="frontend",
            component_type="frontend",
            system_env={"API_BASE_URL": "https://api.example.com"},
            user_env={"SOME_KEY": "value"},
            repo_defaults={"NEXT_PUBLIC_API_URL": "http://localhost:3001"},
        )
    """

    def __init__(self):
        self._resolution_report: Dict[str, Any] = {}

    def resolve_build_env(
        self,
        component_id: str,
        component_type: str,
        system_env: Optional[Dict[str, str]] = None,
        user_env: Optional[Dict[str, str]] = None,
        repo_defaults: Optional[Dict[str, str]] = None,
        scanned_env_vars: Optional[List[str]] = None,
    ) -> Dict[str, str]:
        """
        Resolve environment variables for build time.

        Precedence: system_generated > user_provided > repo_defaults

        For frontend components, maps API_BASE_URL to the ACTUAL env var
        name the frontend code uses (from scanned_env_vars), not a blanket
        set of framework-specific guesses. Falls back to framework mappings
        only if no scanned vars are available.

        Args:
            component_id: Component identifier
            component_type: "frontend" | "backend" | "fullstack"
            system_env: System-generated env vars (highest priority)
            user_env: User-provided env vars
            repo_defaults: Default env from .env files in repo
            scanned_env_vars: Var names detected from source code scanning

        Returns:
            Merged env dict with deterministic precedence
        """
        system_env = system_env or {}
        user_env = user_env or {}
        repo_defaults = repo_defaults or {}
        scanned_env_vars = scanned_env_vars or []

        # Apply precedence: system > user > repo
        resolved = {**repo_defaults, **user_env, **system_env}

        # Track resolution sources for the report
        resolution_trace = {}
        for key, value in resolved.items():
            if key in system_env:
                resolution_trace[key] = {"source": "system", "value": value}
            elif key in user_env:
                resolution_trace[key] = {"source": "user", "value": value}
            elif key in repo_defaults:
                resolution_trace[key] = {"source": "repo_default", "value": value}

        # For frontend: map API_BASE_URL to the var name the code actually uses
        if component_type == "frontend" and "API_BASE_URL" in resolved:
            api_url = resolved["API_BASE_URL"]

            # Find which API URL var the frontend code actually references
            target_var = self._find_api_url_var(scanned_env_vars)

            if target_var and target_var != "API_BASE_URL" and target_var not in resolved:
                # Set only the var the code actually uses
                resolved[target_var] = api_url
                resolution_trace[target_var] = {
                    "source": "system_mapped",
                    "value": api_url,
                    "mapped_from": "API_BASE_URL",
                    "detected_in_code": True,
                }
            elif not target_var:
                # No scanned var found — fall back to framework-specific mappings
                framework_mappings = {
                    "REACT_APP_API_URL": api_url,
                    "REACT_APP_API_BASE_URL": api_url,
                    "NEXT_PUBLIC_API_URL": api_url,
                    "NEXT_PUBLIC_API_BASE_URL": api_url,
                    "VITE_API_URL": api_url,
                    "VITE_API_BASE_URL": api_url,
                    "VUE_APP_API_URL": api_url,
                }
                for env_name, url in framework_mappings.items():
                    if env_name not in resolved:
                        resolved[env_name] = url
                        resolution_trace[env_name] = {
                            "source": "system_mapped",
                            "value": url,
                            "mapped_from": "API_BASE_URL",
                            "detected_in_code": False,
                        }

        # For backend: map FRONTEND_URL to the CORS var the code actually uses
        if component_type == "backend" and "FRONTEND_URL" in resolved:
            frontend_url = resolved["FRONTEND_URL"]

            target_cors_var = self._find_cors_var(scanned_env_vars)

            if target_cors_var and target_cors_var not in resolved:
                resolved[target_cors_var] = frontend_url
                resolution_trace[target_cors_var] = {
                    "source": "system_mapped",
                    "value": frontend_url,
                    "mapped_from": "FRONTEND_URL",
                    "detected_in_code": True,
                }
            else:
                # Fallback: set common CORS var names
                cors_mappings = {
                    "CORS_ALLOWED_ORIGINS": frontend_url,
                    "CORS_ORIGIN": frontend_url,
                    "ALLOWED_ORIGINS": frontend_url,
                }
                for env_name, url in cors_mappings.items():
                    if env_name not in resolved:
                        resolved[env_name] = url
                        resolution_trace[env_name] = {
                            "source": "system_mapped",
                            "value": url,
                            "mapped_from": "FRONTEND_URL",
                            "detected_in_code": False,
                        }

        # Store in resolution report
        self._resolution_report[component_id] = {
            "build_env": resolution_trace,
            "component_type": component_type,
            "scanned_env_vars": scanned_env_vars,
        }

        return resolved

    def resolve_runtime_env(
        self,
        component_id: str,
        component_type: str,
        system_env: Optional[Dict[str, str]] = None,
        user_env: Optional[Dict[str, str]] = None,
        repo_defaults: Optional[Dict[str, str]] = None,
        scanned_env_vars: Optional[List[str]] = None,
    ) -> Dict[str, str]:
        """
        Resolve environment variables for runtime.

        Same precedence as build env, but also handles runtime-specific
        vars like database URLs, secrets, etc.
        """
        resolved = self.resolve_build_env(
            component_id=component_id,
            component_type=component_type,
            system_env=system_env,
            user_env=user_env,
            repo_defaults=repo_defaults,
            scanned_env_vars=scanned_env_vars,
        )

        # Runtime-specific: ensure PORT is set for backend (framework-aware defaults)
        if component_type == "backend" and "PORT" not in resolved:
            # Use framework-specific port defaults instead of hardcoding 8000
            framework_hint = (system_env.get("FRAMEWORK") or "").lower()
            if any(kw in framework_hint for kw in ("go", "rust", "gin", "echo", "fiber", "actix", "rocket", "axum")):
                resolved["PORT"] = "8080"
            elif any(kw in framework_hint for kw in ("php", "laravel", "symfony")):
                resolved["PORT"] = "80"
            elif any(kw in framework_hint for kw in ("ruby", "rails", "sinatra")):
                resolved["PORT"] = "3000"
            else:
                resolved["PORT"] = "8000"

        return resolved

    def validate_required_env(
        self,
        component_id: str,
        component_type: str,
        resolved_env: Dict[str, str],
        required_vars: Optional[List[str]] = None,
    ) -> Tuple[bool, List[str]]:
        """
        Validate that all required environment variables are resolved.

        Args:
            component_id: Component identifier
            component_type: Component type
            resolved_env: The resolved env dict
            required_vars: Additional required vars beyond defaults

        Returns:
            Tuple of (is_valid, missing_vars)
        """
        required = REQUIRED_ENV_BY_TYPE.get(component_type, set()).copy()
        if required_vars:
            required.update(required_vars)

        # Remove auto-generated vars from required check (they'll be filled)
        required -= AUTO_GENERATED_VARS

        # Check for unresolved placeholders
        missing = []
        for var in required:
            if var not in resolved_env:
                missing.append(var)
            elif resolved_env[var] in ("", "PENDING", "PLACEHOLDER", "TODO"):
                missing.append(var)

        is_valid = len(missing) == 0

        # Update resolution report
        if component_id in self._resolution_report:
            self._resolution_report[component_id]["validation"] = {
                "is_valid": is_valid,
                "missing_vars": missing,
            }

        return is_valid, missing

    def generate_fullstack_env(
        self,
        backend_url: Optional[str] = None,
        frontend_url: Optional[str] = None,
        user_env: Optional[Dict[str, str]] = None,
        scanned_env_vars: Optional[List[str]] = None,
    ) -> Dict[str, Dict[str, str]]:
        """
        Generate auto-linked env vars for a fullstack coupled deployment.

        Uses scanned_env_vars to set the EXACT var names the code uses
        instead of guessing. For example, if the frontend code uses
        NEXT_PUBLIC_API_URL, that's what gets set — not VITE_API_URL too.

        Args:
            backend_url: Deployed backend URL (or None if not yet known)
            frontend_url: Deployed frontend URL (or None if not yet known)
            user_env: User-provided env vars to merge with
            scanned_env_vars: Var names detected from source code scanning

        Returns:
            {"frontend": {...}, "backend": {...}}
        """
        scanned_env_vars = scanned_env_vars or []
        frontend_system_env = {}
        backend_system_env = {}

        if backend_url:
            frontend_system_env["API_BASE_URL"] = backend_url

            # Also set the actual var name the frontend code uses
            api_var = self._find_api_url_var(scanned_env_vars)
            if api_var and api_var != "API_BASE_URL":
                frontend_system_env[api_var] = backend_url

        if frontend_url:
            backend_system_env["FRONTEND_URL"] = frontend_url

            # Set the actual CORS var the backend code uses
            cors_var = self._find_cors_var(scanned_env_vars)
            if cors_var:
                backend_system_env[cors_var] = frontend_url
            else:
                backend_system_env["CORS_ALLOWED_ORIGINS"] = frontend_url

        return {
            "frontend": frontend_system_env,
            "backend": backend_system_env,
        }

    def parse_dotenv(self, content: str) -> Dict[str, str]:
        """
        Parse a .env file content into a dict.

        Handles:
          - KEY=VALUE
          - KEY="VALUE with spaces"
          - KEY='single quoted'
          - # comments
          - empty lines
        """
        env_vars = {}
        for line in content.splitlines():
            line = line.strip()
            # Skip comments and empty lines
            if not line or line.startswith("#"):
                continue

            # Match KEY=VALUE patterns
            match = re.match(r'^([A-Za-z_][A-Za-z0-9_]*)=(.*)$', line)
            if match:
                key = match.group(1)
                value = match.group(2).strip()

                # Remove surrounding quotes
                if (value.startswith('"') and value.endswith('"')) or \
                   (value.startswith("'") and value.endswith("'")):
                    value = value[1:-1]

                env_vars[key] = value

        return env_vars

    def discover_repo_env(
        self,
        repo_path: str,
        component_path: Optional[str] = None,
    ) -> Dict[str, str]:
        """
        Discover .env files in a repository and return merged defaults.

        For monorepo_multi_app: only returns env if .env files exist.
        For fullstack_coupled: returns env from both root and component dirs.

        Args:
            repo_path: Path to the repository root
            component_path: Optional subdirectory for a specific component

        Returns:
            Merged env vars from .env files
        """
        env_defaults = {}
        repo_root = Path(repo_path)

        # Check root .env files
        for env_file in [".env", ".env.defaults", ".env.example", ".env.template"]:
            env_path = repo_root / env_file
            if env_path.exists():
                try:
                    content = env_path.read_text(encoding="utf-8")
                    parsed = self.parse_dotenv(content)
                    env_defaults.update(parsed)
                except Exception as e:
                    print(f"⚠ Failed to parse {env_path}: {e}")

        # Check component-specific .env files
        if component_path and component_path != ".":
            comp_dir = repo_root / component_path
            for env_file in [".env", ".env.defaults", ".env.example"]:
                env_path = comp_dir / env_file
                if env_path.exists():
                    try:
                        content = env_path.read_text(encoding="utf-8")
                        parsed = self.parse_dotenv(content)
                        # Component env overrides root env
                        env_defaults.update(parsed)
                    except Exception as e:
                        print(f"⚠ Failed to parse {env_path}: {e}")

        return env_defaults

    # ── Scanned var lookups ──────────────────────────────────────────

    def _find_api_url_var(self, scanned_env_vars: List[str]) -> Optional[str]:
        """
        Find the env var name the frontend uses for the API URL.

        Checks scanned vars in priority order: if the code uses
        NEXT_PUBLIC_API_URL, that's what we return — not a guess.
        """
        # Priority-ordered list of known API URL var patterns
        api_var_candidates = [
            "NEXT_PUBLIC_API_URL", "NEXT_PUBLIC_API_BASE_URL",
            "VITE_API_URL", "VITE_API_BASE_URL",
            "REACT_APP_API_URL", "REACT_APP_API_BASE_URL",
            "VUE_APP_API_URL",
            "API_URL", "BACKEND_URL", "SERVER_URL",
            "GRAPHQL_URL", "API_ENDPOINT",
        ]
        for candidate in api_var_candidates:
            if candidate in scanned_env_vars:
                return candidate

        # Check for any scanned var containing API/URL/BACKEND/SERVER
        for var in scanned_env_vars:
            upper = var.upper()
            if any(kw in upper for kw in ("API_URL", "API_BASE", "BACKEND_URL", "SERVER_URL")):
                if var not in ("API_BASE_URL",):  # Already handled
                    return var

        return None

    def _find_cors_var(self, scanned_env_vars: List[str]) -> Optional[str]:
        """
        Find the env var name the backend uses for CORS origin.

        Checks scanned vars for CORS-related names.
        """
        cors_var_candidates = [
            "CORS_ORIGIN", "CORS_ALLOWED_ORIGINS", "ALLOWED_ORIGINS",
            "CORS_ORIGINS", "CORS_WHITELIST", "ORIGIN_URL",
        ]
        for candidate in cors_var_candidates:
            if candidate in scanned_env_vars:
                return candidate

        # Check for any scanned var containing CORS
        for var in scanned_env_vars:
            upper = var.upper()
            if "CORS" in upper and "ORIGIN" in upper:
                return var

        return None

    def get_resolution_report(self) -> Dict[str, Any]:
        """Get the full env resolution report for the current operation."""
        return self._resolution_report

    def reset_report(self) -> None:
        """Reset the resolution report for a new deployment."""
        self._resolution_report = {}
