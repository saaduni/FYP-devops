"""
Admin authentication middleware.

Verifies that the user is an admin before allowing access to admin routes.
"""

from fastapi import HTTPException, Request, status
from typing import Optional


def verify_admin(request: Request) -> str:
    """
    Verify that the authenticated user is an admin.
    
    Returns:
        user_id: The admin user's ID
        
    Raises:
        HTTPException: If user is not authenticated or not an admin
    """
    from utils.jwt.index import decode_token
    from core.database.firebase import initialize_store
    
    # Get token from cookies or Authorization header
    auth_token = request.cookies.get("auth_token")
    token_cookie = request.cookies.get("token")
    token = auth_token or token_cookie
    
    # Also check Authorization: Bearer header (used by Next.js server-side fetch)
    auth_header = request.headers.get("authorization", "")
    if not token and auth_header.startswith("Bearer "):
        token = auth_header[7:]  # Strip "Bearer " prefix
    
    print(f"[verify_admin] auth_token present: {bool(auth_token)}, token present: {bool(token_cookie)}, auth_header present: {bool(auth_header)}")
    print(f"[verify_admin] all cookies: {list(request.cookies.keys())}")
    
    if not token:
        print(f"[verify_admin] FAIL: No token in cookies or Authorization header")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )
    
    try:
        # Decode JWT token
        payload = decode_token(token)
        user_id = payload.get("sub")
        print(f"[verify_admin] Decoded JWT sub={user_id}")
        
        if not user_id:
            print(f"[verify_admin] FAIL: No sub in token")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        
        # Check if user is admin
        db = initialize_store()
        user_doc = db.collection("users").document(user_id).get()
        
        if not user_doc.exists:
            print(f"[verify_admin] FAIL: Firestore doc not found for user_id={user_id}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found"
            )
        
        user_data = user_doc.to_dict()
        print(f"[verify_admin] Firestore doc found: is_admin={user_data.get('is_admin')}, email={user_data.get('email')}, role={user_data.get('role')}")
        
        # Check admin flag
        is_admin = user_data.get("is_admin", False)
        email = user_data.get("email", "")
        
        # Admin must have is_admin flag OR be admin@gmail.com
        if not is_admin and email != "admin@gmail.com":
            print(f"[verify_admin] FAIL: Not admin. is_admin={is_admin}, email={email}")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied. Admin privileges required."
            )
        
        print(f"[verify_admin] SUCCESS: user_id={user_id}")
        return user_id
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"[verify_admin] FAIL: Exception: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authentication failed: {str(e)}"
        )


async def log_admin_action(
    admin_id: str,
    action: str,
    target_user_id: Optional[str] = None,
    target_user_email: Optional[str] = None,
    details: Optional[dict] = None
):
    """
    Log admin action to audit trail.
    
    Args:
        admin_id: Admin user ID
        action: Action performed (e.g., "suspend_tenant", "cleanup_resources")
        target_user_id: Target user ID (if applicable)
        target_user_email: Target user email (if applicable)
        details: Additional details about the action
    """
    from core.database.firebase import initialize_store
    from datetime import datetime
    
    db = initialize_store()
    
    # Get admin email
    admin_doc = db.collection("users").document(admin_id).get()
    admin_email = admin_doc.to_dict().get("email", "unknown") if admin_doc.exists else "unknown"
    
    # Create audit log entry
    audit_log = {
        "admin_id": admin_id,
        "admin_email": admin_email,
        "action": action,
        "target_user_id": target_user_id,
        "target_user_email": target_user_email,
        "timestamp": datetime.utcnow().isoformat(),
        "details": details or {}
    }
    
    db.collection("admin_audit_logs").add(audit_log)
    
    print(f"📋 Admin action logged: {admin_email} -> {action}")
