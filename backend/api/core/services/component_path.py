"""Shared helpers for safely handling stored component paths.

Stored deployment metadata can contain UI component IDs, stale AI-generated
names, root sentinels like ``/``, or (badly) absolute paths. These helpers keep
all build paths relative to the cloned repository and make root handling
consistent across redeploy and build code.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Tuple

ROOT_COMPONENT_PATH = ""
_ROOT_SENTINELS = {"", ".", "/", "\\"}


def normalize_component_path(component_path: Optional[str]) -> str:
    """Return a safe repository-relative component path.

    ``""``, ``"."``, ``"/"`` and ``"\\"`` all normalize to repo root
    represented by ``""``. Leading slashes are stripped from normal relative
    paths. Absolute paths and traversal are rejected.
    """
    raw = str(component_path or "").strip()
    if raw in _ROOT_SENTINELS:
        return ROOT_COMPONENT_PATH

    raw = raw.replace("\\", "/")
    # Treat leading slash as stale root-ish metadata, not an absolute host path.
    raw = raw.lstrip("/")
    candidate = Path(raw)
    if candidate.is_absolute():
        raise ValueError(
            f"Component path must be repository-relative: {component_path!r}"
        )

    parts = []
    for part in candidate.parts:
        if part in ("", "."):
            continue
        if part == "..":
            raise ValueError(
                f"Component path cannot traverse outside repository: {component_path!r}"
            )
        parts.append(part)
    return "/".join(parts)


def resolve_component_dir(repo_dir: str | Path, component_path: Optional[str]) -> Path:
    """Resolve a normalized component path under ``repo_dir`` safely."""
    repo = Path(repo_dir).resolve()
    normalized = normalize_component_path(component_path)
    resolved = (repo / normalized).resolve() if normalized else repo
    try:
        resolved.relative_to(repo)
    except ValueError as exc:
        raise ValueError(
            f"Component path escapes repository: {component_path!r}"
        ) from exc
    return resolved


def choose_existing_component_path(
    repo_dir: str | Path,
    *,
    stored_path: Optional[str] = None,
    contract_path: Optional[str] = None,
) -> Tuple[str, str]:
    """Pick a verified component path, preferring stored path then contract.

    Returns ``(normalized_path, source)`` where source is ``"stored"``,
    ``"contract"``, or ``"root"``. If neither non-root candidate exists but the
    repo root exists, root is returned. Raises only for unsafe paths.
    """
    repo = Path(repo_dir).resolve()
    attempts = ((stored_path, "stored"), (contract_path, "contract"))
    for raw, source in attempts:
        normalized = normalize_component_path(raw)
        candidate = resolve_component_dir(repo, normalized)
        if candidate.exists() and candidate.is_dir():
            return normalized, source
    if repo.exists() and repo.is_dir():
        return ROOT_COMPONENT_PATH, "root"
    raise FileNotFoundError(f"Repository directory does not exist: {repo}")
