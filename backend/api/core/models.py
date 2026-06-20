"""Core data models and enums for the DevOps AI Agent platform."""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, TypedDict

from pydantic import Field

# Use importlib to explicitly import from backend/models, not backend/api/models
import importlib.util
import sys
from pathlib import Path

_backend_models_path = Path(__file__).resolve().parent.parent.parent / "models"
_spec = importlib.util.spec_from_file_location("backend_models", _backend_models_path / "__init__.py")
_backend_models = importlib.util.module_from_spec(_spec)
sys.modules["backend_models"] = _backend_models
_spec.loader.exec_module(_backend_models)

MetricsCostSummary = _backend_models.MetricsCostSummary
Subscription = _backend_models.Subscription
SubscriptionTier = _backend_models.SubscriptionTier
Tenant = _backend_models.Tenant
TierName = _backend_models.TierName

# Import base module similarly
_spec_base = importlib.util.spec_from_file_location("backend_models_base", _backend_models_path / "base.py")
_backend_models_base = importlib.util.module_from_spec(_spec_base)
_spec_base.loader.exec_module(_backend_models_base)

FirestoreDocumentModel = _backend_models_base.FirestoreDocumentModel
utcnow = _backend_models_base.utcnow


class AppType(Enum):
    """Supported application types for deployment."""

    NODEJS = "nodejs"
    PYTHON = "python"
    GO = "go"
    RUST = "rust"
    PHP = "php"
    RUBY = "ruby"
    JAVA = "java"
    DOTNET = "dotnet"
    DOCKER = "docker"
    STATIC = "static"
    SERVERLESS = "serverless"


class AgentType(Enum):
    """Types of specialized agents in the orchestration engine."""

    DEPLOYMENT_PLANNER = "deployment_planner"
    INFRASTRUCTURE = "infrastructure"
    SECURITY = "security"
    COST_OPTIMIZER = "cost_optimizer"
    MONITORING = "monitoring"


@dataclass
class Intent:
    """Structured representation of user deployment requirements."""

    app_type: AppType
    target_services: List[str]
    configuration: Dict[str, Any]
    is_ambiguous: bool = False
    clarification_needed: Optional[str] = None


@dataclass
class DeploymentSpecification:
    """Complete configuration for AWS deployment."""

    intent: Intent
    resources: List[Dict[str, Any]]
    security_config: Dict[str, Any]
    monitoring_config: Dict[str, Any]
    estimated_cost: Optional[float] = None


@dataclass
class AgentContext:
    """Shared context passed between agents during orchestration."""

    deployment_spec: DeploymentSpecification
    deployment_plan: Optional[Dict] = None
    security_validation: Optional[Dict] = None
    cost_estimate: Optional[Dict] = None
    provisioned_resources: Optional[List[Dict]] = None
    monitoring_config: Optional[Dict] = None
    errors: Optional[List[str]] = None


class GraphState(TypedDict):
    """Shared state passed between nodes in the LangGraph workflow."""

    deployment_spec: DeploymentSpecification
    deployment_plan: Optional[Dict]
    security_validation: Optional[Dict]
    cost_estimate: Optional[Dict]
    provisioned_resources: List[Dict]
    monitoring_config: Optional[Dict]
    errors: List[str]
    user_approval: Optional[bool]
    current_step: str
    progress: int


class DeploymentRecord(FirestoreDocumentModel):
    """Persisted deployment information."""

    id: str
    tenant_id: str
    user_id: str
    app_id: str
    env_id: str
    plan_id: str
    specification: DeploymentSpecification
    status: str = Field(pattern=r"^(pending|applying|succeeded|failed|rolled_back|cancelled)$")
    progress: int = Field(ge=0, le=100)
    current_step: str
    provisioned_resources: List[Dict[str, Any]]
    cost_estimate: Dict[str, float]
    template: Optional[str] = None
    terraform_state_ref: Optional[str] = None
    cloudwatch_dashboard_url: Optional[str] = None
    aws_region: str
    infra_version: int = Field(ge=1)
    rollback_of_deployment_id: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
    completed_at: Optional[datetime] = None
    error_details: Optional[str] = None


@dataclass
class DeploymentHistoryQuery:
    """Query parameters for deployment history."""

    tenant_id: str
    user_id: Optional[str] = None
    app_id: Optional[str] = None
    env_id: Optional[str] = None
    status: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    page: int = 1
    page_size: int = 20


@dataclass
class DeploymentMetrics:
    """Aggregated deployment metrics for dashboard."""

    total_deployments: int
    success_rate: float
    average_deployment_time: float
    deployments_by_status: Dict[str, int]
    deployments_by_day: List[Dict]
    total_cost_this_month: float


@dataclass
class UsageSummary:
    """Current usage for a tenant."""

    tenant_id: str
    current_ecs_instances: int
    deployments_this_month: int
    storage_used_gb: float
    bandwidth_used_gb: float


@dataclass
class TierCheckResult:
    """Result of tier limit check."""

    within_limits: bool
    violations: List[str]
    recommendations: List[str]


class User(FirestoreDocumentModel):
    """User account with MFA support."""

    user_id: str
    tenant_id: str
    email: str
    username: str
    full_name: Optional[str] = None
    role: str = Field(pattern=r"^(admin|devops_engineer|developer|viewer)$")
    status: str = Field(pattern=r"^(active|inactive|suspended|pending_verification)$")
    auth_provider: str = Field(pattern=r"^(email|github|google)$")
    mfa_enabled: bool = False
    mfa_secret: Optional[str] = None
    backup_codes: Optional[List[str]] = None
    total_deployments: int = Field(default=0, ge=0)
    total_cost_spent: float = Field(default=0, ge=0)
    created_at: datetime = Field(default_factory=utcnow)
    last_login_at: Optional[datetime] = None


@dataclass
class MFASetupResult:
    """Result of MFA setup."""

    secret: str
    provisioning_uri: str
    qr_code_base64: str
    backup_codes: List[str]


@dataclass
class TenantAWSCredentials:
    """Temporary credentials for tenant AWS account."""

    access_key_id: str
    secret_access_key: str
    session_token: str
    expiration: datetime
    region: str


class GitHubIntegration(FirestoreDocumentModel):
    """GitHub OAuth integration for a user."""

    integration_id: str
    tenant_id: str
    user_id: str
    installation_id: Optional[str] = None
    token_ref: str
    connected_at: datetime = Field(default_factory=utcnow)
    last_used_at: Optional[datetime] = None


class ChatSession(FirestoreDocumentModel):
    """AI chat session."""

    session_id: str
    tenant_id: str
    user_id: str
    app_id: Optional[str] = None
    env_id: Optional[str] = None
    topic: Optional[str] = None
    status: str = Field(default="active", pattern=r"^(active|archived)$")
    created_at: datetime = Field(default_factory=utcnow)
    last_message_at: datetime = Field(default_factory=utcnow)


class ChatMessage(FirestoreDocumentModel):
    """Individual chat message."""

    message_id: str
    session_id: str
    tenant_id: str
    sender_type: str = Field(pattern=r"^(user|ai|system)$")
    sender_id: str
    content: str = Field(min_length=1)
    role: str = Field(pattern=r"^(user|assistant|system)$")
    created_at: datetime = Field(default_factory=utcnow)
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class ErrorResponse:
    """Standardized error response."""

    error_code: str
    message: str
    details: Optional[str]
    suggestions: List[str]
    timestamp: datetime
