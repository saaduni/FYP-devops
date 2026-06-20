from typing import Union
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from dotenv import load_dotenv
import logging
import os
import time

# Load environment variables BEFORE importing any modules that read env vars
# This ensures OPENROUTER_API_KEY etc. are available when chat/routes.py loads
env_path = os.path.join(os.path.dirname(__file__), ".env")
load_dotenv(dotenv_path=env_path)

# database
from core.database.firebase import initialize_app
from core.feature_flags import get_feature_flags

# Security middleware
from core.security.security_headers import SecurityHeadersMiddleware
from core.security.tls_config import tls_config
from core.middleware.tenant_middleware import TenantMiddleware

from core.routes.auth.routes import auth_router
from core.routes.user.routes import user_router
from core.routes.github_app.routes import github_app_router
from core.routes.deploy.routes import deployment_router
from core.routes.chat.routes import chat_router
from core.routes.monitoring.routes import monitoring_router
from core.routes.logs.routes import logs_router
from core.routes.websocket.routes import websocket_router
# Temporarily disabled due to import issues - will fix
# from core.routes.notifications.routes import router as notifications_router
from core.routes.templates.routes import templates_router
from core.routes.integrations.routes import integrations_router
from core.routes.applications.routes import applications_router
from core.routes.applications.env_vars import env_vars_router
from core.routes.settings.routes import settings_router
from core.routes.deployments.routes import deployments_router
from core.routes.billing.routes import billing_router
from core.routes.analysis.routes import analysis_router
from core.routes.webhooks.routes import webhooks_router
from core.routes.github_app.routes import github_app_router

logging.basicConfig(level=getattr(logging, os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO))
logger = logging.getLogger(__name__)

# Initialize Firebase BEFORE importing routes that depend on it
try:
    initialize_app()
except Exception as e:
    logger.error(f"Failed to initialize Firebase: {str(e)}", exc_info=True)
    raise RuntimeError(f"Firebase initialization failed: {str(e)}") from e

# Pre-warm Firestore gRPC channel to avoid cold-start latency
from core.database.firebase import warm_firestore
try:
    warm_firestore()
except Exception:
    logger.warning("Firestore warm-up failed (non-fatal)", exc_info=True)

# Import admin_router AFTER Firebase initialization
from core.routes.admin.routes import admin_router

# Validate TLS configuration in production (skip when TLS is terminated at ingress, e.g. Azure Container Apps)
if tls_config.is_production():
    if tls_config.cert_path and tls_config.key_path:
        if not tls_config.validate_certificate_exists():
            raise RuntimeError(
                "Production environment requires TLS certificates. "
                "Set TLS_CERT_PATH and TLS_KEY_PATH environment variables."
            )
        print("✓ TLS certificates validated for production environment")
    else:
        logger.info("Production mode: in-container TLS disabled (terminated at platform ingress).")

# Create FastAPI app
app = FastAPI(
    title="DevOps AI Agent API",
    description="API Gateway for DevOps AI Agent Platform",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc"
)
feature_flags = get_feature_flags()
logger.info(
    "Feature flags loaded: redis=%s celery=%s multi_tenancy=%s sts_assume_role=%s enhanced_monitoring=%s",
    feature_flags.enable_redis,
    feature_flags.enable_celery,
    feature_flags.enable_multi_tenancy,
    feature_flags.enable_sts_assume_role,
    feature_flags.enable_enhanced_monitoring,
)

if feature_flags.enable_redis:
    logger.info("Redis support is enabled. The app will use Redis when the server is reachable.")
else:
    logger.info("Redis support is disabled. The app will use in-process fallbacks.")

if feature_flags.enable_celery:
    logger.info("Celery support is enabled. Background jobs will try the worker queue first.")
else:
    logger.info("Celery support is disabled. Background jobs will run in the API process fallback.")

# CORS configuration - whitelist frontend origins from environment
# Supports WebSocket upgrade requests
origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000,ws://localhost:3000,wss://localhost:3000").split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],  # Allow WebSocket headers to be exposed
)
app.add_middleware(TenantMiddleware)

# Add security headers middleware
# TEMPORARILY DISABLED: BaseHTTPMiddleware can break WebSocket connections
# TODO: Re-enable with raw ASGI middleware approach
# app.add_middleware(SecurityHeadersMiddleware)

# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Handle all unhandled exceptions without exposing sensitive information."""
    # Log the error (credentials should already be redacted by logging service)
    print(f"Unhandled exception: {str(exc)}")
    
    return JSONResponse(
        status_code=500,
        content={
            "detail": "An internal error occurred. Please try again later.",
            "error_id": "internal_server_error"
        }
    )


@app.middleware("http")
async def request_timing_middleware(request: Request, call_next):
    """Log entry/exit for every HTTP request so local hangs are easy to trace."""
    start = time.perf_counter()
    client_host = getattr(request.client, "host", "unknown")
    logger.info("HTTP start %s %s from %s", request.method, request.url.path, client_host)
    try:
        response = await call_next(request)
    except Exception:
        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.exception("HTTP error %s %s after %.1fms", request.method, request.url.path, elapsed_ms)
        raise

    elapsed_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "HTTP done %s %s -> %s in %.1fms",
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
    )
    return response

# Health check endpoints
@app.get("/")
async def read_root():
    return {"message": "DevOps AI Agent API", "status": "running"}


@app.get("/healthz")
async def healthz():
    """Ultra-light local liveness endpoint."""
    return {"status": "ok"}


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "features": {
            "redis": feature_flags.enable_redis,
            "celery": feature_flags.enable_celery,
            "multiTenancy": feature_flags.enable_multi_tenancy,
            "stsAssumeRole": feature_flags.enable_sts_assume_role,
            "enhancedMonitoring": feature_flags.enable_enhanced_monitoring,
        },
    }

# Include routers
app.include_router(auth_router, prefix="/api/auth", tags=["Authentication"])
app.include_router(user_router, prefix="/api/users", tags=["Users"])
app.include_router(github_app_router, prefix="/api/github-app", tags=["GitHub App"])
app.include_router(deployment_router, prefix="/api/deploy", tags=["Deployments"])
app.include_router(chat_router, prefix="/api", tags=["Chat"])  # Prefix is /api so routes are /api/chat/*
app.include_router(monitoring_router, prefix="/api/monitoring", tags=["Monitoring"])
app.include_router(logs_router, prefix="/api/logs", tags=["Logs"])
app.include_router(websocket_router, prefix="/api", tags=["WebSocket"])
# app.include_router(notifications_router, prefix="/api/notifications", tags=["Notifications"])
app.include_router(templates_router, prefix="/api/templates", tags=["Templates"])
app.include_router(integrations_router, prefix="/api/integrations", tags=["Integrations"])
app.include_router(applications_router, prefix="/api", tags=["Applications"])
app.include_router(env_vars_router, prefix="/api", tags=["Environment Variables"])
app.include_router(settings_router, prefix="/api/settings", tags=["Settings"])
app.include_router(deployments_router, prefix="/api", tags=["Deployments - Real"])
app.include_router(billing_router, prefix="/api", tags=["Billing & Cost Tracking"])
app.include_router(admin_router, prefix="/api/admin", tags=["Admin"])
app.include_router(analysis_router, prefix="/api", tags=["Repository Analysis"])
app.include_router(webhooks_router, prefix="/api/webhooks", tags=["Webhooks"])
app.include_router(github_app_router, prefix="/api/github-app", tags=["GitHub App"])
