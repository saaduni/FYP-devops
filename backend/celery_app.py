"""Optional Celery application bootstrap."""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from celery import Celery
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# Mirror backend/api/start.py path behavior so Celery resolves imports
# the same way as the FastAPI process:
# 1. backend/api first
# 2. backend second
backend_dir = Path(__file__).parent
api_dir = backend_dir / "api"
repo_root = backend_dir.parent

# Don't remove existing paths - just ensure our paths are at the front
sys.path.insert(0, str(api_dir))
if str(backend_dir) not in sys.path:
    sys.path.insert(1, str(backend_dir))
if str(repo_root) not in sys.path:
    sys.path.insert(2, str(repo_root))

# Load the same environment file the API process uses before importing
# modules that read environment variables.
env_path = api_dir / ".env"
load_dotenv(dotenv_path=env_path)


def touch_backend_files_for_startup() -> None:
    """Access every file under backend during worker startup (metadata-only access)."""
    if os.getenv("CELERY_STARTUP_TOUCH_BACKEND_FILES", "true").lower() not in {"1", "true", "yes", "on"}:
        return

    touched = 0
    failed = 0
    for root, _, files in os.walk(backend_dir):
        for filename in files:
            file_path = Path(root) / filename
            try:
                file_path.stat()
                touched += 1
            except OSError:
                failed += 1

    logger.info("Celery startup file access completed: touched=%s failed=%s root=%s", touched, failed, backend_dir)


touch_backend_files_for_startup()

from core.feature_flags import get_feature_flags

flags = get_feature_flags()
broker_url = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
is_windows = os.name == "nt"
default_worker_pool = "solo" if is_windows else "prefork"
worker_pool = os.getenv("CELERY_WORKER_POOL", default_worker_pool)
default_concurrency = 1 if worker_pool == "solo" else 4
worker_concurrency = int(os.getenv("CELERY_WORKER_CONCURRENCY", str(default_concurrency)))

celery_app = Celery("devops_ai_agent", broker=broker_url, backend=broker_url)
celery_app.conf.task_always_eager = not flags.enable_celery
celery_app.conf.task_ignore_result = False
celery_app.conf.accept_content = ["json"]
celery_app.conf.task_serializer = "json"
celery_app.conf.result_serializer = "json"
celery_app.conf.worker_pool = worker_pool
celery_app.conf.worker_concurrency = worker_concurrency

# Import tasks module to register tasks (autodiscover doesn't work well with custom path setup)
import tasks  # noqa: F401


# Initialize Firebase when worker process starts
def init_firebase_on_worker(**kwargs):
    """Initialize Firebase SDK in the Celery worker process."""
    from core.database.firebase import initialize_app
    initialize_app()


# Connect to the worker_process_init signal
from celery.signals import worker_process_init
worker_process_init.connect(init_firebase_on_worker)

if flags.enable_celery:
    logger.info(
        "Celery enabled via ENABLE_CELERY=true; broker=%s pool=%s concurrency=%s platform=%s sys_path0=%s sys_path1=%s env=%s",
        broker_url,
        worker_pool,
        worker_concurrency,
        "windows" if is_windows else "non-windows",
        sys.path[0] if len(sys.path) > 0 else "",
        sys.path[1] if len(sys.path) > 1 else "",
        env_path,
    )
    if is_windows and worker_pool != "solo":
        logger.warning(
            "Windows detected with CELERY_WORKER_POOL=%s. Celery is most reliable on Windows with CELERY_WORKER_POOL=solo.",
            worker_pool,
        )
else:
    logger.info("Celery disabled via ENABLE_CELERY=false; background jobs will run with local async fallback.")
