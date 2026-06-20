"""
FastAPI dependencies for authentication and authorization.
"""
from typing import Dict, Any
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from utils.jwt.index import decode_token
from core.database.firebase import initialize_store
from services.tenant_service import TenantService


security = HTTPBearer()


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> Dict[str, Any]:
    """
    Dependency to get current authenticated user.
    
    Args:
        credentials: HTTP Bearer credentials from request
        
    Returns:
        Dict containing user information
        
    Raises:
        HTTPException: If authentication fails
        
    Usage:
        @app.get("/protected")
        async def protected_route(user: Dict = Depends(get_current_user)):
            return {"user_id": user["uid"]}
    """
    token = credentials.credentials
    tenant_service = TenantService()
    
    try:
        # Decode custom JWT token
        payload = decode_token(token)
        uid = payload.get("sub")
        
        if not uid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token",
                headers={"WWW-Authenticate": "Bearer"}
            )
        
        # Fetch user from Firestore to get email and other info
        db = initialize_store()
        user_doc = db.collection("users").document(uid).get()
        
        if not user_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        user_data = user_doc.to_dict()
        
        return {
            "uid": uid,
            "email": user_data.get("email"),
            "email_verified": user_data.get("email_verified", True),
            "tenant_id": tenant_service.resolve_tenant_id(
                header_tenant_id=getattr(request.state, "tenant_id", None),
                user_data=user_data,
            ),
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication failed",
            headers={"WWW-Authenticate": "Bearer"}
        )


async def get_current_active_user(
    user: Dict[str, Any] = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Dependency to get current active user (email verified).
    
    Args:
        user: User from get_current_user dependency
        
    Returns:
        Dict containing user information
        
    Raises:
        HTTPException: If user is not active
    """
    if not user.get("email_verified"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email not verified. Please verify your email to access this resource."
        )
    
    return user


async def check_user_rate_limit(
    user: Dict[str, Any] = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Dependency to check rate limit for authenticated user.
    
    Args:
        user: User from get_current_user dependency
        
    Returns:
        Dict containing user information
        
    Raises:
        HTTPException: If rate limit exceeded
    """
    user_id = user["uid"]
    
    if not await api_gateway.check_rate_limit(user_id):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please try again later.",
            headers={"Retry-After": "60"}
        )
    
    return user
