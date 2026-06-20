from pydantic import BaseModel, EmailStr, Field, validator
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum
import os

class UserRole(str, Enum):
    """User roles for access control"""
    ADMIN = "admin"
    DEVOPS_ENGINEER = "devops_engineer"
    DEVELOPER = "developer"
    BUSINESS = "business"
    VIEWER = "viewer"

class TechnicalLevel(str, Enum):
    """User technical expertise level for AI recommendations"""
    TECHNICAL = "technical"  # Shows detailed analysis, cost breakdowns, alternatives
    NON_TECHNICAL = "non_technical"  # Asks questions, provides simple recommendations

class UserStatus(str, Enum):
    """User account status"""
    ACTIVE = "active"
    INACTIVE = "inactive"
    SUSPENDED = "suspended"
    PENDING_VERIFICATION = "pending_verification"

class AuthProvider(str, Enum):
    """Authentication provider types"""
    EMAIL = "email"
    GITHUB = "github"

class GitHubProfile(BaseModel):
    """GitHub profile data"""
    github_id: Optional[int] = None
    github_username: Optional[str] = None
    github_avatar_url: Optional[str] = None
    github_name: Optional[str] = None
    github_email: Optional[str] = None
    github_bio: Optional[str] = None
    github_company: Optional[str] = None
    github_location: Optional[str] = None
    github_blog: Optional[str] = None
    github_public_repos: Optional[int] = None
    github_followers: Optional[int] = None
    github_following: Optional[int] = None
    github_created_at: Optional[datetime] = None
    github_updated_at: Optional[datetime] = None

class NotificationPreferences(BaseModel):
    """User notification preferences"""
    email_notifications: bool = True
    deployment_alerts: bool = True
    cost_alerts: bool = True
    security_alerts: bool = True
    maintenance_notifications: bool = False

class AWSAccountType(str, Enum):
    """AWS account management type"""
    PLATFORM_MANAGED = "platform_managed"  # We provide EC2 instances
    USER_MANAGED = "user_managed"  # User connects their own AWS account

class AWSCredentials(BaseModel):
    """AWS credentials for user (only for user_managed accounts)"""
    access_key_id: Optional[str] = None
    secret_access_key: Optional[str] = None  # Should be encrypted in storage
    region: str = "us-east-1"
    role_arn: Optional[str] = None  # For cross-account access
    session_token: Optional[str] = None  # For temporary credentials
    account_type: AWSAccountType = AWSAccountType.PLATFORM_MANAGED

class DeploymentPreferences(BaseModel):
    """User preferences for deployments"""
    default_region: str = "us-east-1"
    region_auto_detect: bool = True
    auto_approve_low_cost: bool = False
    cost_threshold_alert: float = Field(
        default_factory=lambda: float(os.getenv("DEFAULT_COST_THRESHOLD_USD", "100.0"))
    )  # USD
    monthly_budget_limit: Optional[float] = None  # USD - Monthly budget cap (None = unlimited)
    budget_alert_threshold: float = 80.0  # Percentage - Alert when reaching this % of budget
    enable_auto_scaling: bool = True
    backup_retention_days: int = 7

class UserProfile(BaseModel):
    """Complete user profile model"""
    # Basic Information
    uid: str = Field(..., description="Firebase UID")
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    full_name: Optional[str] = Field(None, max_length=100)
    phone_number: Optional[str] = None
    
    # Authentication
    auth_provider: AuthProvider = AuthProvider.EMAIL
    github_profile: Optional[GitHubProfile] = None
    email_verified: bool = False
    github_connected: bool = False
    
    # Account Management
    role: UserRole = UserRole.DEVELOPER
    status: UserStatus = UserStatus.PENDING_VERIFICATION
    is_active: bool = True
    is_verified: bool = False
    
    # Profile Details
    avatar_url: Optional[str] = None
    bio: Optional[str] = Field(None, max_length=500)
    company: Optional[str] = Field(None, max_length=100)
    job_title: Optional[str] = Field(None, max_length=100)
    location: Optional[str] = Field(None, max_length=100)
    
    # AWS Integration
    aws_credentials: Optional[AWSCredentials] = None
    aws_accounts: List[Dict[str, str]] = []  # [{"account_id": "123", "name": "prod"}]
    
    # Preferences
    notification_preferences: NotificationPreferences = NotificationPreferences()
    deployment_preferences: DeploymentPreferences = DeploymentPreferences()
    
    # Usage & Analytics
    total_deployments: int = 0
    successful_deployments: int = 0
    failed_deployments: int = 0
    total_cost_spent: float = 0.0
    current_month_cost_spent: float = 0.0  # Tracks spending for current month
    budget_reset_date: Optional[datetime] = None  # When the monthly budget counter was last reset
    last_deployment_date: Optional[datetime] = None
    
    # AI Agent Interaction
    chat_history_retention_days: int = 30
    preferred_ai_model: str = Field(
        default_factory=lambda: os.getenv("OPENROUTER_MODEL", "anthropic/claude-3.5-sonnet")
    )  # OpenRouter model format
    ai_interaction_count: int = 0
    technical_level: TechnicalLevel = TechnicalLevel.NON_TECHNICAL  # Default to non-technical
    
    # Security & Compliance
    mfa_enabled: bool = False
    last_password_change: Optional[datetime] = None
    failed_login_attempts: int = 0
    account_locked_until: Optional[datetime] = None
    
    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    last_login_at: Optional[datetime] = None
    last_activity_at: Optional[datetime] = None
    
    # Subscription & Billing
    subscription_tier: str = "free"  # free, basic, pro, business, enterprise
    subscription_expires_at: Optional[datetime] = None
    billing_email: Optional[EmailStr] = None
    aws_account_type: AWSAccountType = AWSAccountType.PLATFORM_MANAGED
    
    # Platform Resource Limits (for platform_managed accounts)
    max_ec2_instances: int = 1  # Based on subscription tier
    max_cpu_hours_monthly: int = 100  # CPU hours limit per month
    max_storage_gb: int = 20  # Storage limit in GB
    max_bandwidth_gb: int = 100  # Bandwidth limit in GB
    
    # Usage Tracking (for billing)
    current_month_cpu_hours: float = 0.0
    current_month_storage_gb: float = 0.0
    current_month_bandwidth_gb: float = 0.0
    current_active_instances: int = 0
    
    # Feature Flags & Permissions
    feature_flags: Dict[str, bool] = {}
    custom_permissions: List[str] = []
    
    # Metadata
    metadata: Dict[str, Any] = {}  # For extensibility
    
    @validator('username')
    def validate_username(cls, v):
        if not v.replace('_', '').replace('-', '').isalnum():
            raise ValueError('Username must contain only alphanumeric characters, hyphens, and underscores')
        return v.lower()
    
    @validator('phone_number')
    def validate_phone_number(cls, v):
        if v and not v.startswith('+'):
            raise ValueError('Phone number must include country code (e.g., +1234567890)')
        return v

class UserCreate(BaseModel):
    """Model for creating a new user"""
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    password: Optional[str] = Field(None, min_length=8)  # Optional for GitHub auth
    full_name: Optional[str] = Field(None, max_length=100)
    company: Optional[str] = Field(None, max_length=100)
    job_title: Optional[str] = Field(None, max_length=100)
    auth_provider: AuthProvider = AuthProvider.EMAIL
    github_profile: Optional[GitHubProfile] = None

class UserUpdate(BaseModel):
    """Model for updating user information"""
    full_name: Optional[str] = Field(None, max_length=100)
    phone_number: Optional[str] = None
    bio: Optional[str] = Field(None, max_length=500)
    company: Optional[str] = Field(None, max_length=100)
    job_title: Optional[str] = Field(None, max_length=100)
    location: Optional[str] = Field(None, max_length=100)
    avatar_url: Optional[str] = None
    notification_preferences: Optional[NotificationPreferences] = None
    deployment_preferences: Optional[DeploymentPreferences] = None
    technical_level: Optional[TechnicalLevel] = None

class UserResponse(BaseModel):
    """Model for user response (excludes sensitive data)"""
    uid: str
    username: str
    email: EmailStr
    full_name: Optional[str]
    role: UserRole
    status: UserStatus
    is_active: bool
    is_verified: bool
    avatar_url: Optional[str]
    company: Optional[str]
    job_title: Optional[str]
    location: Optional[str]
    subscription_tier: str
    total_deployments: int
    successful_deployments: int
    created_at: datetime
    last_login_at: Optional[datetime]
    auth_provider: AuthProvider
    github_profile: Optional[GitHubProfile]
    email_verified: bool
    github_connected: bool

class GitHubAuthRequest(BaseModel):
    """Model for GitHub OAuth authentication"""
    code: str  # GitHub OAuth code
    state: Optional[str] = None  # CSRF protection

class GitHubConnectRequest(BaseModel):
    """Model for connecting GitHub to existing account"""
    github_access_token: str
    
class UserAWSConfig(BaseModel):
    """Model for AWS configuration updates"""
    access_key_id: str
    secret_access_key: str
    region: str = "us-east-1"
    role_arn: Optional[str] = None

class SubscriptionTier(BaseModel):
    """Subscription tier configuration"""
    name: str
    price_monthly: float
    max_ec2_instances: int
    max_cpu_hours_monthly: int
    max_storage_gb: int
    max_bandwidth_gb: int
    can_connect_aws: bool = False
    priority_support: bool = False
    advanced_monitoring: bool = False
    custom_integrations: bool = False

class UserStats(BaseModel):
    """Model for user statistics and analytics"""
    total_deployments: int
    successful_deployments: int
    failed_deployments: int
    success_rate: float
    total_cost_spent: float
    avg_deployment_time: Optional[float]  # in minutes
    most_used_services: List[str]
    cost_by_service: Dict[str, float]
    monthly_usage: Dict[str, int]  # {"2024-01": 5, "2024-02": 8}

# Predefined subscription tiers
SUBSCRIPTION_TIERS = {
    "free": SubscriptionTier(
        name="Free",
        price_monthly=0.0,
        max_ec2_instances=1,
        max_cpu_hours_monthly=50,
        max_storage_gb=10,
        max_bandwidth_gb=50,
        can_connect_aws=False
    ),
    "basic": SubscriptionTier(
        name="Basic",
        price_monthly=9.99,
        max_ec2_instances=3,
        max_cpu_hours_monthly=200,
        max_storage_gb=50,
        max_bandwidth_gb=200,
        can_connect_aws=False
    ),
    "pro": SubscriptionTier(
        name="Pro",
        price_monthly=29.99,
        max_ec2_instances=10,
        max_cpu_hours_monthly=500,
        max_storage_gb=200,
        max_bandwidth_gb=500,
        can_connect_aws=True,  # DevOps engineers can connect AWS
        priority_support=True,
        advanced_monitoring=True
    ),
    "business": SubscriptionTier(
        name="Business",
        price_monthly=99.99,
        max_ec2_instances=50,
        max_cpu_hours_monthly=2000,
        max_storage_gb=1000,
        max_bandwidth_gb=2000,
        can_connect_aws=True,  # Businesses can connect their AWS
        priority_support=True,
        advanced_monitoring=True,
        custom_integrations=True
    ),
    "enterprise": SubscriptionTier(
        name="Enterprise",
        price_monthly=299.99,
        max_ec2_instances=-1,  # Unlimited
        max_cpu_hours_monthly=-1,  # Unlimited
        max_storage_gb=-1,  # Unlimited
        max_bandwidth_gb=-1,  # Unlimited
        can_connect_aws=True,
        priority_support=True,
        advanced_monitoring=True,
        custom_integrations=True
    )
}