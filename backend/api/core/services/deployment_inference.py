"""
Helpers for inferring deployment/build strategy from repository evidence.

The goal is to avoid destructive defaults like assuming any package.json
requires npm install/build. Instead, we classify the project from the
available scripts, dependencies, config files, and existing artifacts.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Iterable, Optional


PREBUILT_OUTPUT_DIRS = ("dist", "build", "out", "public")
STATIC_ENTRYPOINTS = ("index.html",)
FRONTEND_CONFIG_HINTS = (
    "vite.config.js",
    "vite.config.ts",
    "vite.config.mjs",
    "webpack.config.js",
    "webpack.config.ts",
    "astro.config.mjs",
    "astro.config.js",
    "gatsby-config.js",
    "nuxt.config.ts",
    "nuxt.config.js",
    "svelte.config.js",
    "svelte.config.ts",
)

SERVER_DEPENDENCY_MARKERS = {
    "express",
    "fastify",
    "koa",
    "hapi",
    "socket.io",
    "@nestjs/core",
    "next",
    "nuxt",
}
STATIC_FRIENDLY_FRAMEWORKS = {
    "react",
    "react-scripts",
    "vite",
    "vue",
    "@angular/core",
    "svelte",
    "@sveltejs/kit",
    "astro",
    "gatsby",
}


def infer_package_manager(lockfiles: Iterable[str]) -> Dict[str, Optional[str]]:
    lockfile_set = {name for name in lockfiles if name}
    if "pnpm-lock.yaml" in lockfile_set:
        return {"package_manager": "pnpm", "install_command": "pnpm install"}
    if "yarn.lock" in lockfile_set:
        return {"package_manager": "yarn", "install_command": "yarn install"}
    if "package-lock.json" in lockfile_set:
        return {"package_manager": "npm", "install_command": "npm ci"}
    return {"package_manager": "npm", "install_command": "npm install"}


def collect_project_evidence(project_dir: Path) -> Dict[str, Any]:
    project_dir = Path(project_dir)

    root_files = set()
    root_dirs = set()
    existing_paths = set()

    if not project_dir.exists():
        return {
            "root_files": root_files,
            "root_dirs": root_dirs,
            "existing_paths": existing_paths,
        }

    for child in project_dir.iterdir():
        if child.is_file():
            root_files.add(child.name)
            existing_paths.add(child.name)
        elif child.is_dir():
            root_dirs.add(child.name)
            if child.name in PREBUILT_OUTPUT_DIRS:
                existing_paths.add(child.name)
                index_file = child / "index.html"
                if index_file.exists():
                    existing_paths.add(f"{child.name}/index.html")

    return {
        "root_files": root_files,
        "root_dirs": root_dirs,
        "existing_paths": existing_paths,
    }


def infer_node_deployment_strategy(
    package_json: Optional[Dict[str, Any]] = None,
    framework_hint: str = "",
    api_routes: bool = False,
    has_backend: bool = False,
    root_files: Optional[Iterable[str]] = None,
    root_dirs: Optional[Iterable[str]] = None,
    config_files: Optional[Iterable[str]] = None,
    existing_paths: Optional[Iterable[str]] = None,
    lockfiles: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    root_file_set = {item for item in (root_files or []) if item}
    root_dir_set = {item for item in (root_dirs or []) if item}
    config_file_set = {item for item in (config_files or []) if item}
    existing_path_set = {item for item in (existing_paths or []) if item}
    lockfile_set = {item for item in (lockfiles or []) if item}

    package_manager_info = infer_package_manager(lockfile_set)
    framework_lower = (framework_hint or "").lower()
    deps = {}
    scripts = {}

    if package_json:
        deps = {
            **(package_json.get("dependencies") or {}),
            **(package_json.get("devDependencies") or {}),
        }
        scripts = package_json.get("scripts") or {}

    dep_names = {name.lower() for name in deps.keys()}
    build_script = scripts.get("build") or None
    start_script = scripts.get("start") or None
    has_root_index = any(item in root_file_set for item in STATIC_ENTRYPOINTS) or "index.html" in existing_path_set

    prebuilt_output_dir = None
    for dirname in PREBUILT_OUTPUT_DIRS:
        if f"{dirname}/index.html" in existing_path_set:
            prebuilt_output_dir = dirname
            break

    if not prebuilt_output_dir and has_root_index:
        prebuilt_output_dir = "."

    output_directory = None
    if "next" in dep_names or "next" in framework_lower:
        output_directory = "out"
    elif "gatsby" in dep_names or "gatsby" in framework_lower:
        output_directory = "public"
    elif (
        "react" in dep_names
        or "vite" in dep_names
        or "vue" in dep_names
        or "@angular/core" in dep_names
        or "svelte" in dep_names
        or "@sveltejs/kit" in dep_names
        or "astro" in dep_names
        or "react" in framework_lower
        or "vite" in framework_lower
        or "vue" in framework_lower
        or "angular" in framework_lower
        or "astro" in framework_lower
    ):
        output_directory = "dist"

    if not output_directory and prebuilt_output_dir and prebuilt_output_dir != ".":
        output_directory = prebuilt_output_dir

    has_frontend_configs = bool(config_file_set.intersection(FRONTEND_CONFIG_HINTS))
    has_frontend_markers = bool(dep_names.intersection(STATIC_FRIENDLY_FRAMEWORKS)) or has_frontend_configs
    has_server_markers = (
        api_routes
        or has_backend
        or bool(dep_names.intersection(SERVER_DEPENDENCY_MARKERS))
        or "server.js" in root_file_set
        or "app.js" in root_file_set
        or "api" in root_dir_set
        or "server" in root_dir_set
        or "backend" in root_dir_set
    )

    if not package_json:
        if prebuilt_output_dir == ".":
            project_type = "pure_static"
        elif prebuilt_output_dir:
            project_type = "prebuilt_static"
        else:
            project_type = "unknown_static"
        return {
            "project_type": project_type,
            "requires_install": False,
            "requires_build": False,
            "install_command": None,
            "build_command": None,
            "start_command": None,
            "package_manager": None,
            "output_directory": prebuilt_output_dir or output_directory,
            "static_source_dir": prebuilt_output_dir or ".",
        }

    if has_server_markers:
        return {
            "project_type": "server_app",
            "requires_install": True,
            "requires_build": bool(build_script),
            "install_command": package_manager_info["install_command"],
            "build_command": build_script,
            "start_command": start_script,
            "package_manager": package_manager_info["package_manager"],
            "output_directory": output_directory,
            "static_source_dir": None,
        }

    if build_script:
        return {
            "project_type": "node_static",
            "requires_install": True,
            "requires_build": True,
            "install_command": package_manager_info["install_command"],
            "build_command": build_script,
            "start_command": start_script,
            "package_manager": package_manager_info["package_manager"],
            "output_directory": output_directory,
            "static_source_dir": output_directory,
        }

    if prebuilt_output_dir:
        return {
            "project_type": "prebuilt_static",
            "requires_install": False,
            "requires_build": False,
            "install_command": None,
            "build_command": None,
            "start_command": start_script,
            "package_manager": package_manager_info["package_manager"],
            "output_directory": prebuilt_output_dir,
            "static_source_dir": prebuilt_output_dir,
        }

    if has_root_index or has_frontend_markers:
        return {
            "project_type": "pure_static",
            "requires_install": False,
            "requires_build": False,
            "install_command": None,
            "build_command": None,
            "start_command": start_script,
            "package_manager": package_manager_info["package_manager"],
            "output_directory": output_directory,
            "static_source_dir": ".",
        }

    return {
        "project_type": "unknown_node",
        "requires_install": False,
        "requires_build": False,
        "install_command": None,
        "build_command": None,
        "start_command": start_script,
        "package_manager": package_manager_info["package_manager"],
        "output_directory": output_directory,
        "static_source_dir": ".",
    }
