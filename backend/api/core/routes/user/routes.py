from fastapi import APIRouter, HTTPException, Depends, status, Request
from pydantic import BaseModel
from typing import Optional
from core.database.firebase import initialize_store
from core.dependencies import get_current_user
from core.routes.auth.routes import get_current_user as _auth_get_current_user
from datetime import datetime

user_router = APIRouter()


class ProfileUpdate(BaseModel):
    fullName: Optional[str] = None
    phone: Optional[str] = None
    company: Optional[str] = None
    jobTitle: Optional[str] = None
    location: Optional[str] = None


class ProfileResponse(BaseModel):
    success: bool
    message: str


@user_router.put("/profile", response_model=ProfileResponse)
async def update_profile(update: ProfileUpdate, current_user: dict = Depends(get_current_user)):
    """Update the authenticated user's profile fields."""
    try:
        db = initialize_store()
        user_ref = db.collection("users").document(current_user["uid"])
        user_doc = user_ref.get()

        if not user_doc.exists:
            raise HTTPException(status_code=404, detail="User not found")

        update_data = {}
        if update.fullName is not None:
            update_data["full_name"] = update.fullName
        if update.phone is not None:
            update_data["phone"] = update.phone
        if update.company is not None:
            update_data["company"] = update.company
        if update.jobTitle is not None:
            update_data["job_title"] = update.jobTitle
        if update.location is not None:
            update_data["location"] = update.location

        update_data["updated_at"] = datetime.utcnow().isoformat()

        user_ref.update(update_data)

        return ProfileResponse(success=True, message="Profile updated")

    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error updating profile: {e}")
        raise HTTPException(status_code=500, detail="Failed to update profile")


@user_router.get("/me")
async def get_me(request: Request):
    """Get current authenticated user's profile (mirrors auth /me)."""
    return await _auth_get_current_user(request)
