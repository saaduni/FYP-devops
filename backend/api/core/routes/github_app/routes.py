"""
GitHub App Installation Routes

Handles GitHub App repository access and management:
1. List repositories the app is installed on
2. Get installation status
3. Handle uninstall
"""

from fastapi import APIRouter, Request, HTTPException, status
from core.database.firebase import initialize_store
from firebase_admin import firestore
import os

github_app_router = APIRouter()


def _get_user_id(request: Request) -> str:
    """Extract user ID from auth token (cookie or Bearer header)."""
    token = request.cookies.get("auth_token") or request.cookies.get("token")
    if not token:
        auth_header = request.headers.get("authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header.removeprefix("Bearer ").strip()
    
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    from utils.jwt.index import decode_token
    payload = decode_token(token)
    uid = payload.get("sub")
    if not uid:
        raise HTTPException(status_code=401, detail="Invalid token")
    return uid


@github_app_router.get("/install-url")
async def get_github_app_install_url():
    """
    Get the GitHub App installation URL.
    User clicks this to install the app on their repos.
    """
    app_slug = os.getenv("GITHUB_APP_SLUG", "opsynthapp")
    
    return {
        "url": f"https://github.com/apps/{app_slug}/installations/new",
        "app_slug": app_slug,
    }


@github_app_router.get("/status")
async def get_github_app_status(request: Request):
    """
    Get GitHub App installation status for the current user.
    Returns whether the app is installed and the installation_id.
    """
    uid = _get_user_id(request)
    
    db = initialize_store()
    user_doc = db.collection("users").document(uid).get()
    
    if not user_doc.exists:
        return {"installed": False}
    
    user_data = user_doc.to_dict()
    installation_id = user_data.get("github_app_installation_id")
    
    return {
        "installed": bool(installation_id),
        "installation_id": installation_id,
        "github_username": user_data.get("github_username"),
        "github_avatar_url": user_data.get("github_avatar_url"),
    }


@github_app_router.get("/repositories")
async def get_github_app_repositories(request: Request):
    """
    Get repositories the GitHub App is installed on for this user.
    Uses the installation token — no OAuth needed.
    """
    uid = _get_user_id(request)
    
    db = initialize_store()
    user_doc = db.collection("users").document(uid).get()
    
    if not user_doc.exists:
        raise HTTPException(status_code=404, detail="User not found")
    
    user_data = user_doc.to_dict()
    installation_id = user_data.get("github_app_installation_id")
    
    if not installation_id:
        return {
            "installed": False,
            "message": "GitHub App not installed. Please install the app first.",
            "install_url": f"https://github.com/apps/{os.getenv('GITHUB_APP_SLUG', 'opsynthapp')}/installations/new",
            "repositories": [],
        }
    
    try:
        from core.services.github_app_service import GitHubAppService
        
        app_service = GitHubAppService()
        repos = await app_service.get_installation_repositories(installation_id)
        
        return {
            "installed": True,
            "installation_id": installation_id,
            "total_count": len(repos),
            "repositories": [
                {
                    "id": repo.get("id"),
                    "name": repo.get("name"),
                    "full_name": repo.get("full_name"),
                    "private": repo.get("private"),
                    "owner": repo.get("owner", {}).get("login", ""),
                    "html_url": repo.get("html_url"),
                    "default_branch": repo.get("default_branch", "main"),
                    "description": repo.get("description"),
                    "language": repo.get("language"),
                    "updated_at": repo.get("updated_at"),
                }
                for repo in repos
            ],
        }
        
    except Exception as e:
        print(f"Error fetching repositories: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch repositories: {str(e)}",
        )


@github_app_router.post("/setup")
async def github_app_setup_callback(request: Request):
    """
    GitHub App installation callback (for already logged-in users).
    
    Called when a logged-in user installs/updates the app from the settings page.
    Stores the installation_id for the user.
    """
    uid = _get_user_id(request)
    
    body = await request.json()
    installation_id = body.get("installation_id")
    setup_action = body.get("setup_action", "install")
    
    if not installation_id:
        raise HTTPException(status_code=400, detail="installation_id required")
    
    print(f"GitHub App setup: user={uid}, installation_id={installation_id}, action={setup_action}")
    
    db = initialize_store()
    
    try:
        from core.services.github_app_service import GitHubAppService
        
        app_service = GitHubAppService()
        repos = await app_service.get_installation_repositories(installation_id)
        
        print(f"  → App installed on {len(repos)} repositories")
        
        # Store in user document
        db.collection("users").document(uid).update({
            "github_app_installation_id": str(installation_id),
            "github_app_installed": True,
            "github_app_installed_at": firestore.SERVER_TIMESTAMP,
            "github_app_repo_count": len(repos),
            "updated_at": firestore.SERVER_TIMESTAMP,
        })
        
        print(f"  ✓ Stored installation_id for user {uid}")
        
        return {
            "success": True,
            "message": f"GitHub App installed on {len(repos)} repositories",
            "installation_id": installation_id,
            "repo_count": len(repos),
        }
        
    except Exception as e:
        print(f"  ✗ Error processing installation: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"Failed to process installation: {str(e)}",
        )


@github_app_router.delete("/uninstall")
async def uninstall_github_app(request: Request):
    """
    Remove GitHub App installation from user account.
    """
    uid = _get_user_id(request)
    
    db = initialize_store()
    db.collection("users").document(uid).update({
        "github_app_installation_id": firestore.DELETE_FIELD,
        "github_app_installed": False,
        "updated_at": firestore.SERVER_TIMESTAMP,
    })
    
    return {
        "success": True,
        "message": "GitHub App uninstalled",
    }
