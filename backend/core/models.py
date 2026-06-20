"""Core data models and enums for the DevOps AI Agent platform."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, TypedDict

from pydantic import Field

# Use importlib to explicitly import from backend/models, not backend/api/models
import importlib.util
import sys
from pathlib import Path

_backend_models_path = Path(__file__).resolve().parent.parent / "models"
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


# Enums
class AppType(Enum):
    """Supported application types for deployment."""
    NODEJS = "nodejs"
    PYTHON = "python"
    JAVA = "java"
    DOCKER = "docker"
    STATIC = "static"
    SERVERLESS = "serverless"
    GO = "go"
    RUST = "rust"
    PHP = "php"
    RUBY = "ruby"
    DOTNET = "dotnet"


class AgentType(Enum):
    """Types of specialized agents in the orchestration engine."""
    DEPLOYMENT_PLANNER = "deployment_planner"
    INFRASTRUCTURE = "infrastructure"
    SECURITY = "security"
    COST_OPTIMIZER = "cost_optimizer"
    MONITORING = "monitoring"


class RepoMode(Enum):
    """Repository structure classification modes."""
    SINGLE_APP = "single_app"
    FULLSTACK_COUPLED = "fullstack_coupled"
    MONOREPO_MULTI_APP = "monorepo_multi_app"
    AMBIGUOUS = "ambiguous"


class DeploymentModeType(Enum):
    """How a deployment is executed."""
    FULLSTACK_BUNDLE = "fullstack_bundle"
    SINGLE = "single"
    COMPONENT = "component"


@dataclass
class ComponentInfo:
    """Detected deployable component within an application."""
    id: str
    path: str
    type: str  # "frontend" | "backend" | "fullstack" | "mobile" | "unknown"
    framework: str
    confidence: str = "medium"
    has_api: bool = False
    has_database: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "path": self.path,
            "type": self.type,
            "framework": self.framework,
            "confidence": self.confidence,
            "hasApi": self.has_api,
            "hasDatabase": self.has_database,
        }


@dataclass
class ComponentRun:
    """Per-component state within a deployment."""
    component_id: str
    path: str
    type: str
    status: str = "pending"  # pending | running | succeeded | failed | rolled_back
    url: Optional[str] = None
    logs_ref: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    error_details: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "componentId": self.component_id,
            "path": self.path,
            "type": self.type,
            "status": self.status,
            "url": self.url,
            "logsRef": self.logs_ref,
            "startedAt": self.started_at,
            "completedAt": self.completed_at,
            "errorDetails": self.error_details,
        }


# Intent and Deployment Specification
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


# Agent Context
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


# LangGraph State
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


# Deployment Record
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


# Deployment History Query
@dataclass
class DeploymentHistoryQuery:
    """Query parameters for deployment history."""
    tenant_id: str  # Required for multi-tenant isolation
    user_id: Optional[str] = None
    app_id: Optional[str] = None
    env_id: Optional[str] = None
    status: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    page: int = 1
    page_size: int = 20  # Fixed at 20 per requirement


# Aggregated Metrics
@dataclass
class DeploymentMetrics:
    """Aggregated deployment metrics for dashboard."""
    total_deployments: int
    success_rate: float  # Percentage
    average_deployment_time: float  # Seconds
    deployments_by_status: Dict[str, int]
    deployments_by_day: List[Dict]  # Last 30 days
    total_cost_this_month: float


# Tenant and Subscription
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


# User with MFA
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
    current_month_cost_spent: float = Field(default=0, ge=0)
    monthly_budget_limit: Optional[float] = None  # USD - Monthly budget cap
    budget_alert_threshold: float = Field(default=80.0, ge=0, le=100)  # Percentage
    budget_reset_date: Optional[datetime] = None
    created_at: datetime = Field(default_factory=utcnow)
    last_login_at: Optional[datetime] = None


# MFA Setup Result
@dataclass
class MFASetupResult:
    """Result of MFA setup."""
    secret: str
    provisioning_uri: str
    qr_code_base64: str
    backup_codes: List[str]


# Tenant AWS Credentials
@dataclass
class TenantAWSCredentials:
    """Temporary credentials for tenant AWS account."""
    access_key_id: str
    secret_access_key: str
    session_token: str
    expiration: datetime
    region: str


# GitHub Integration
class GitHubIntegration(FirestoreDocumentModel):
    """GitHub OAuth integration for a user."""
    integration_id: str
    tenant_id: str
    user_id: str
    installation_id: Optional[str] = None
    token_ref: str
    connected_at: datetime = Field(default_factory=utcnow)
    last_used_at: Optional[datetime] = None


# Chat Session and Messages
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


# Error Response
@dataclass
class ErrorResponse:
    """Standardized error response."""
    error_code: str
    message: str  # User-friendly message
    details: Optional[str]  # Technical details (no credentials)
    suggestions: List[str]
    timestamp: datetime
