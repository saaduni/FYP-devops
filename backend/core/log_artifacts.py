"""Persistent local artifact logging for AI responses, deployment events, build logs, and repo snapshots.

Writes under: <repo-root>/logs/<project_name>/<app_id>/
  ai_responses/
  deployment/
  codebuild/
  snapshots/
"""

import os
import shutil
import json
from datetime import datetime
from pathlib import Path
from typing import Optional


def _repo_root() -> Path:
    # backend/core/log_artifacts.py → repo root
    return Path(__file__).resolve().parent.parent.parent


def _log_base(project_name: str) -> Path:
    base = _repo_root() / "logs" / _sanitize(project_name)
    base.mkdir(parents=True, exist_ok=True)
    return base


def _sanitize(name: str) -> str:
    return "".join(c if c.isalnum() or c in "_-" else "_" for c in name)


def _app_dir(project_name: str, app_id: Optional[str] = None) -> Path:
    base = _log_base(project_name)
    if app_id:
        d = base / _sanitize(app_id)
        d.mkdir(parents=True, exist_ok=True)
        return d
    return base


# ── AI responses ──────────────────────────────────────────────────────

def write_ai_response(
    project_name: str,
    app_id: Optional[str],
    label: str,
    content: str,
) -> Path:
    d = _app_dir(project_name, app_id) / "ai_responses"
    d.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    path = d / f"{ts}_{label}.txt"
    path.write_text(content, encoding="utf-8")
    return path


# ── Deployment event logs ─────────────────────────────────────────────

def write_deployment_log(
    project_name: str,
    app_id: Optional[str],
    deployment_id: str,
    stage: str,
    message: str,
    level: str = "info",
) -> Path:
    d = _app_dir(project_name, app_id) / "deployment"
    d.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().isoformat()
    entry = {"ts": ts, "deployment_id": deployment_id, "stage": stage, "level": level, "message": message}
    path = d / "deployment_events.jsonl"
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return path


# ── CodeBuild / CloudWatch raw lines ────────────────────────────────────

def write_codebuild_log(
    project_name: str,
    app_id: Optional[str],
    build_id: str,
    message: str,
) -> Path:
    d = _app_dir(project_name, app_id) / "codebuild"
    d.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().isoformat()
    entry = {"ts": ts, "build_id": build_id, "message": message}
    path = d / "codebuild_events.jsonl"
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return path


# ── Repo snapshot ───────────────────────────────────────────────────────

def snapshot_repo(
    project_name: str,
    app_id: Optional[str],
    source_dir: str,
    label: str = "repo",
) -> Path:
    d = _app_dir(project_name, app_id) / "snapshots"
    d.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    dest = d / f"{ts}_{label}"
    dest.mkdir(parents=True, exist_ok=True)
    src = Path(source_dir)
    for item in src.rglob("*"):
        if item.is_file():
            # Skip large noise directories
            rel = item.relative_to(src)
            parts = rel.parts
            if any(
                p in (".git", "node_modules", ".venv", "venv", "__pycache__", ".next", "dist", "build")
                for p in parts
            ):
                continue
            dest_file = dest / rel
            dest_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, dest_file)
    return dest
