"""
User Settings Routes - Handle user preferences and configuration
"""

from fastapi import APIRouter, HTTPException, Depends, Request, status
from pydantic import BaseModel
from typing import Optional
from core.database.firebase import initialize_store
from core.dependencies import get_current_user
from models.user import TechnicalLevel
from datetime import datetime
import os

settings_router = APIRouter(tags=["settings"])


class TechnicalLevelUpdate(BaseModel):
    """Model for updating user technical level"""
    technical_level: TechnicalLevel


class SettingsResponse(BaseModel):
    """Response model for settings"""
    technical_level: str
    updated_at: str


class RegionUpdate(BaseModel):
    """Model for updating user default region"""
    default_region: str
    region_auto_detect: bool = False


class RegionResponse(BaseModel):
    """Response model for region settings"""
    default_region: str
    region_auto_detect: bool
    updated_at: str


class CostThresholdUpdate(BaseModel):
    """Model for updating user cost threshold alert"""
    cost_threshold_alert: float


class CostThresholdResponse(BaseModel):
    """Response model for cost threshold"""
    cost_threshold_alert: float
    updated_at: str


class BudgetUpdate(BaseModel):
    """Model for updating monthly budget limit"""
    monthly_budget_limit: Optional[float] = None


class BudgetResponse(BaseModel):
    """Response model for budget settings"""
    monthly_budget_limit: Optional[float] = None
    updated_at: str


class AIModelUpdate(BaseModel):
    """Model for updating preferred AI model"""
    preferred_ai_model: str


class AIModelResponse(BaseModel):
    """Response model for AI model settings"""
    preferred_ai_model: str
    available_models: list[str]
    updated_at: str


@settings_router.get("/technical-level", response_model=SettingsResponse)
async def get_technical_level(current_user: dict = Depends(get_current_user)):
    """
    Get user's technical level setting.
    
    Returns:
        Current technical level (technical or non_technical)
    """
    try:
        db = initialize_store()
        user_doc = db.collection("users").document(current_user["uid"]).get()
        
        if not user_doc.exists:
            raise HTTPException(status_code=404, detail="User not found")
        
        user_data = user_doc.to_dict()
        technical_level = user_data.get("technical_level", "non_technical")
        updated_at = user_data.get("updated_at")
        
        # Convert Firestore datetime to ISO string
        if updated_at and hasattr(updated_at, 'isoformat'):
            updated_at = updated_at.isoformat()
        elif not updated_at:
            updated_at = datetime.utcnow().isoformat()
        
        return SettingsResponse(
            technical_level=technical_level,
            updated_at=updated_at
        )
        
    except Exception as e:
        print(f"✗ Error fetching technical level: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@settings_router.put("/technical-level", response_model=SettingsResponse)
async def update_technical_level(
    update: TechnicalLevelUpdate,
    current_user: dict = Depends(get_current_user)
):
    """
    Update user's technical level setting.
    
    Args:
        update: Technical level update (technical or non_technical)
    
    Returns:
        Updated technical level and timestamp
    """
    try:
        db = initialize_store()
        user_ref = db.collection("users").document(current_user["uid"])
        
        # Check if user exists
        user_doc = user_ref.get()
        if not user_doc.exists:
            raise HTTPException(status_code=404, detail="User not found")
        
        # Update technical level
        now = datetime.utcnow().isoformat()
        user_ref.update({
            "technical_level": update.technical_level.value,
            "updated_at": now
        })
        
        print(f"✓ Updated technical level for user {current_user['uid']}: {update.technical_level.value}")
        
        return SettingsResponse(
            technical_level=update.technical_level.value,
            updated_at=now
        )
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error updating technical level: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# --- Region Settings --- #

@settings_router.get("/region", response_model=RegionResponse)
async def get_region(current_user: dict = Depends(get_current_user)):
    """Get user's default region and auto-detect setting."""
    try:
        db = initialize_store()
        user_doc = db.collection("users").document(current_user["uid"]).get()
        if not user_doc.exists:
            raise HTTPException(status_code=404, detail="User not found")

        user_data = user_doc.to_dict()
        prefs = user_data.get("deployment_preferences", {})
        default_region = prefs.get("default_region", "us-east-1")
        region_auto_detect = prefs.get("region_auto_detect", True)
        updated_at = user_data.get("updated_at")
        if updated_at and hasattr(updated_at, "isoformat"):
            updated_at = updated_at.isoformat()
        elif not updated_at:
            updated_at = datetime.utcnow().isoformat()

        return RegionResponse(
            default_region=default_region,
            region_auto_detect=region_auto_detect,
            updated_at=updated_at,
        )
    except Exception as e:
        print(f"✗ Error fetching region: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@settings_router.put("/region", response_model=RegionResponse)
async def update_region(update: RegionUpdate, current_user: dict = Depends(get_current_user)):
    """Update user's default region and auto-detect setting."""
    try:
        db = initialize_store()
        user_ref = db.collection("users").document(current_user["uid"])
        if not user_ref.get().exists:
            raise HTTPException(status_code=404, detail="User not found")

        now = datetime.utcnow().isoformat()
        user_ref.update({
            "deployment_preferences.default_region": update.default_region,
            "deployment_preferences.region_auto_detect": update.region_auto_detect,
            "updated_at": now,
        })
        return RegionResponse(
            default_region=update.default_region,
            region_auto_detect=update.region_auto_detect,
            updated_at=now,
        )
    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error updating region: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# --- Cost Threshold Settings --- #

@settings_router.get("/cost-threshold", response_model=CostThresholdResponse)
async def get_cost_threshold(current_user: dict = Depends(get_current_user)):
    """Get user's cost threshold alert setting."""
    try:
        db = initialize_store()
        user_doc = db.collection("users").document(current_user["uid"]).get()
        if not user_doc.exists:
            raise HTTPException(status_code=404, detail="User not found")

        user_data = user_doc.to_dict()
        prefs = user_data.get("deployment_preferences", {})
        default = float(os.getenv("DEFAULT_COST_THRESHOLD_USD", "100.0"))
        cost_threshold_alert = prefs.get("cost_threshold_alert", default)
        updated_at = user_data.get("updated_at")
        if updated_at and hasattr(updated_at, "isoformat"):
            updated_at = updated_at.isoformat()
        elif not updated_at:
            updated_at = datetime.utcnow().isoformat()

        return CostThresholdResponse(
            cost_threshold_alert=float(cost_threshold_alert),
            updated_at=updated_at,
        )
    except Exception as e:
        print(f"✗ Error fetching cost threshold: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@settings_router.put("/cost-threshold", response_model=CostThresholdResponse)
async def update_cost_threshold(update: CostThresholdUpdate, current_user: dict = Depends(get_current_user)):
    """Update user's cost threshold alert."""
    if update.cost_threshold_alert < 0:
        raise HTTPException(status_code=400, detail="Cost threshold must be non-negative")

    try:
        db = initialize_store()
        user_ref = db.collection("users").document(current_user["uid"])
        if not user_ref.get().exists:
            raise HTTPException(status_code=404, detail="User not found")

        now = datetime.utcnow().isoformat()
        user_ref.update({
            "deployment_preferences.cost_threshold_alert": update.cost_threshold_alert,
            "updated_at": now,
        })
        return CostThresholdResponse(
            cost_threshold_alert=update.cost_threshold_alert,
            updated_at=now,
        )
    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error updating cost threshold: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# --- Budget Settings --- #

@settings_router.get("/budget", response_model=BudgetResponse)
async def get_budget(current_user: dict = Depends(get_current_user)):
    """Get user's monthly budget limit."""
    try:
        db = initialize_store()
        user_doc = db.collection("users").document(current_user["uid"]).get()
        if not user_doc.exists:
            raise HTTPException(status_code=404, detail="User not found")

        user_data = user_doc.to_dict()
        prefs = user_data.get("deployment_preferences", {})
        monthly_budget_limit = prefs.get("monthly_budget_limit")
        updated_at = user_data.get("updated_at")
        if updated_at and hasattr(updated_at, "isoformat"):
            updated_at = updated_at.isoformat()
        elif not updated_at:
            updated_at = datetime.utcnow().isoformat()

        return BudgetResponse(
            monthly_budget_limit=monthly_budget_limit,
            updated_at=updated_at,
        )
    except Exception as e:
        print(f"✗ Error fetching budget: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@settings_router.put("/budget", response_model=BudgetResponse)
async def update_budget(update: BudgetUpdate, current_user: dict = Depends(get_current_user)):
    """Update user's monthly budget limit."""
    if update.monthly_budget_limit is not None and update.monthly_budget_limit < 0:
        raise HTTPException(status_code=400, detail="Budget limit must be non-negative")

    try:
        db = initialize_store()
        user_ref = db.collection("users").document(current_user["uid"])
        if not user_ref.get().exists:
            raise HTTPException(status_code=404, detail="User not found")

        now = datetime.utcnow().isoformat()
        user_ref.update({
            "deployment_preferences.monthly_budget_limit": update.monthly_budget_limit,
            "updated_at": now,
        })
        return BudgetResponse(
            monthly_budget_limit=update.monthly_budget_limit,
            updated_at=now,
        )
    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error updating budget: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# --- AI Model Settings --- #

_AVAILABLE_AI_MODELS = [
    "anthropic/claude-3.5-sonnet",
    "anthropic/claude-3-haiku",
    "openai/gpt-4-turbo",
    "google/gemini-pro",
    "arcee-ai/trinity-large-preview:free",
]


def _get_available_models() -> list[str]:
    """Return available AI models from env or defaults."""
    env_models = os.getenv("AVAILABLE_AI_MODELS")
    if env_models:
        return [m.strip() for m in env_models.split(",") if m.strip()]
    return _AVAILABLE_AI_MODELS.copy()


@settings_router.get("/ai-model", response_model=AIModelResponse)
async def get_ai_model(current_user: dict = Depends(get_current_user)):
    """Get user's preferred AI model and available options."""
    try:
        db = initialize_store()
        user_doc = db.collection("users").document(current_user["uid"]).get()
        if not user_doc.exists:
            raise HTTPException(status_code=404, detail="User not found")

        user_data = user_doc.to_dict()
        default_model = os.getenv("OPENROUTER_MODEL", "anthropic/claude-3.5-sonnet")
        preferred_ai_model = user_data.get("preferred_ai_model", default_model)
        updated_at = user_data.get("updated_at")
        if updated_at and hasattr(updated_at, "isoformat"):
            updated_at = updated_at.isoformat()
        elif not updated_at:
            updated_at = datetime.utcnow().isoformat()

        return AIModelResponse(
            preferred_ai_model=preferred_ai_model,
            available_models=_get_available_models(),
            updated_at=updated_at,
        )
    except Exception as e:
        print(f"✗ Error fetching AI model: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@settings_router.put("/ai-model", response_model=AIModelResponse)
async def update_ai_model(update: AIModelUpdate, current_user: dict = Depends(get_current_user)):
    """Update user's preferred AI model."""
    available = _get_available_models()
    if update.preferred_ai_model not in available:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid model. Available: {', '.join(available)}"
        )

    try:
        db = initialize_store()
        user_ref = db.collection("users").document(current_user["uid"])
        if not user_ref.get().exists:
            raise HTTPException(status_code=404, detail="User not found")

        now = datetime.utcnow().isoformat()
        user_ref.update({
            "preferred_ai_model": update.preferred_ai_model,
            "updated_at": now,
        })
        return AIModelResponse(
            preferred_ai_model=update.preferred_ai_model,
            available_models=available,
            updated_at=now,
        )
    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error updating AI model: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# --- AWS Tenant Settings --- #

def _get_uid_from_request(request: Request) -> str:
    """Extract user ID from JWT token in cookies or Authorization header."""
    from utils.jwt.index import decode_token

    token = request.cookies.get("auth_token") or request.cookies.get("token")
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]

    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    payload = decode_token(token)
    uid = payload.get("sub")
    if not uid:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    return uid


@settings_router.get("/aws/tenant")
async def get_aws_tenant(request: Request):
    """Get the current user's AWS tenant status."""
    uid = _get_uid_from_request(request)

    try:
        db = initialize_store()
        tenant_doc = db.collection("aws_tenants").document(uid).get()

        if not tenant_doc.exists:
            return {
                "tenant_created": False,
                "account_id": None,
                "account_name": None,
                "status": None,
                "created_at": None,
            }

        tenant_data = tenant_doc.to_dict()
        created_at = tenant_data.get("created_at")
        if created_at and hasattr(created_at, "isoformat"):
            created_at = created_at.isoformat()

        return {
            "tenant_created": True,
            "account_id": tenant_data.get("account_id"),
            "account_name": tenant_data.get("account_name"),
            "status": tenant_data.get("status"),
            "created_at": created_at,
        }
    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error fetching AWS tenant: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@settings_router.post("/aws/tenant/create")
async def create_aws_tenant(request: Request):
    """Create an AWS sub-account tenant for the current user."""
    uid = _get_uid_from_request(request)

    try:
        db = initialize_store()

        # Check if tenant already exists
        existing = db.collection("aws_tenants").document(uid).get()
        if existing.exists:
            tenant_data = existing.to_dict()
            return {
                "success": True,
                "account_id": tenant_data.get("account_id"),
                "account_name": tenant_data.get("account_name"),
                "status": tenant_data.get("status"),
            }

        # Get user email for account creation
        user_doc = db.collection("users").document(uid).get()
        email = ""
        if user_doc.exists:
            email = user_doc.to_dict().get("email", "")

        # Create the AWS account
        from core.services.aws_account_service import AWSAccountService
        aws_service = AWSAccountService()
        result = await aws_service.create_user_account(uid, email)

        # Store tenant record in Firestore
        tenant_data = {
            "account_id": result["account_id"],
            "account_name": result["account_name"],
            "status": result["status"],
            "email": result.get("email", ""),
            "created_at": datetime.utcnow().isoformat(),
            "mock": result.get("mock", False),
        }
        db.collection("aws_tenants").document(uid).set(tenant_data)

        # Also store account_id on user record for easy lookup
        db.collection("users").document(uid).update({
            "aws_account_id": result["account_id"],
        })

        print(f"✓ AWS tenant created for user {uid}: {result['account_id']}")

        return {
            "success": True,
            "account_id": result["account_id"],
            "account_name": result["account_name"],
            "status": result["status"],
        }
    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error creating AWS tenant: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@settings_router.delete("/aws/tenant/delete")
async def delete_aws_tenant(request: Request):
    """Remove the user's AWS tenant configuration (does not delete the actual AWS account)."""
    uid = _get_uid_from_request(request)

    try:
        db = initialize_store()
        tenant_doc = db.collection("aws_tenants").document(uid).get()

        if not tenant_doc.exists:
            raise HTTPException(status_code=404, detail="No tenant found for this user")

        # Remove tenant record
        db.collection("aws_tenants").document(uid).delete()

        # Remove account_id from user record
        from firebase_admin import firestore as _firestore
        db.collection("users").document(uid).update({
            "aws_account_id": _firestore.DELETE_FIELD,
        })

        print(f"✓ AWS tenant configuration removed for user {uid}")
        return {"success": True}
    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error deleting AWS tenant: {e}")
        raise HTTPException(status_code=500, detail=str(e))
