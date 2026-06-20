"""
Per-app Dockerfile cache (commit-SHA-keyed).

Purpose
-------
The env-var fast-path rebuild needs a Dockerfile to feed CodeBuild, but
re-running the AI Dockerfile generator on every env-var change costs
~30–60s of LLM latency and ~5min total wall-clock time. To avoid that,
we cache the LAST SUCCESSFULLY BUILT Dockerfile (per app, per commit SHA)
and reuse it on subsequent env-var updates that target the SAME commit.

This cache is read ONLY by the env-var fast-path. The full deployment
pipeline NEVER reads it; it always regenerates via the AI loop.

Safety
------
- Cache is keyed by `applications/{app_id}.last_successful_dockerfile`.
  Cross-app contamination is impossible because Firestore document paths
  are app-scoped.
- The cache entry stores the `commit_sha` it was generated for. A
  `get_cached_dockerfile` call returns `None` unless the requested
  `commit_sha` matches the stored one. New commits automatically
  invalidate the cache and force a fresh AI generation.
- The cache write is best-effort: a Firestore failure does not block
  the deployment. We log a warning and continue.
- The post-process step ALWAYS runs after loading the cache, so the
  new env-var values are injected into the cached Dockerfile before it
  reaches CodeBuild. The cache stores only the structural Dockerfile
  (FROM, COPY, RUN, CMD); the env-var block is added at the fast-path
  call site so it always reflects the latest env vars.
"""

from __future__ import annotations

import logging
from typing import Optional

logger = logging.getLogger(__name__)


def get_cached_dockerfile(app_id: str, commit_sha: str) -> Optional[str]:
    """
    Return the cached Dockerfile text for the given app+commit, or None.

    Returns None when:
      - The app record does not exist.
      - No cache entry is present.
      - The cached entry's commit_sha does not match the requested one
        (i.e. there has been a new commit since the cache was written).

    Args:
        app_id:     Firestore application document id.
        commit_sha: The git commit SHA the fast path is about to build for.

    Returns:
        The Dockerfile source text, or None on cache miss.
    """
    if not app_id or not commit_sha:
        return None

    try:
        from core.database.firebase import initialize_store

        db = initialize_store()
        app_doc = db.collection("applications").document(app_id).get()
        if not app_doc.exists:
            return None
        app_data = app_doc.to_dict() or {}
        cached = app_data.get("last_successful_dockerfile") or {}
        cached_commit = cached.get("commit_sha")
        cached_text = cached.get("dockerfile_text")
        if not cached_text:
            return None
        if cached_commit != commit_sha:
            logger.info(
                "Dockerfile cache miss for app %s: cached commit=%s != current=%s",
                app_id, cached_commit, commit_sha,
            )
            return None
        return cached_text
    except Exception as exc:
        logger.warning(
            "Failed to read cached Dockerfile for app %s: %s",
            app_id, exc,
        )
        return None


def set_cached_dockerfile(
    app_id: str,
    commit_sha: str,
    dockerfile_text: str,
    source: str = "ai_generated",
) -> bool:
    """
    Persist the Dockerfile text to the per-app cache. Best-effort.

    Called by the build pipeline after a successful Docker build. Never
    raises — failures are logged and swallowed so the deployment is
    not blocked.

    Args:
        app_id:            Firestore application document id.
        commit_sha:        The git commit SHA the build ran for.
        dockerfile_text:   The final Dockerfile source (AFTER post-process).
        source:            Where the Dockerfile came from
                           ("ai_generated" | "user_provided" | "fast_path").

    Returns:
        True if persisted, False on any failure.
    """
    if not app_id or not commit_sha or not dockerfile_text:
        return False

    try:
        from datetime import datetime, timezone
        from firebase_admin import firestore

        from core.database.firebase import initialize_store

        db = initialize_store()
        payload = {
            "commit_sha": commit_sha,
            "dockerfile_text": dockerfile_text,
            "source": source,
            "cached_at": firestore.SERVER_TIMESTAMP,
            "length": len(dockerfile_text),
        }
        db.collection("applications").document(app_id).set(
            {"last_successful_dockerfile": payload},
            merge=True,
        )
        logger.info(
            "Cached Dockerfile for app %s (commit %s, %d bytes, source=%s)",
            app_id, commit_sha[:7] if commit_sha else "?", len(dockerfile_text), source,
        )
        return True
    except Exception as exc:
        logger.warning(
            "Failed to cache Dockerfile for app %s: %s",
            app_id, exc,
        )
        return False
