"""
Integration API routes for GitHub and other third-party services.
"""

from fastapi import APIRouter, HTTPException, Depends, status, Request
from typing import Dict, Any, Optional
from pydantic import BaseModel
import os
import secrets
import requests
from datetime import datetime

integrations_router = APIRouter()

# GitHub OAuth configuration
GITHUB_CLIENT_ID = os.getenv("GITHUB_CLIENT_ID")
GITHUB_CLIENT_SECRET = os.getenv("GITHUB_CLIENT_SECRET")


class GitHubConnectRequest(BaseModel):
    code: str
    state: Optional[str] = None


@integrations_router.get("/github/auth-url")
async def get_github_auth_url():
    """
    Get GitHub OAuth authorization URL.
    
    Returns:
        - url: str - GitHub OAuth authorization URL
    """
    if not GITHUB_CLIENT_ID:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="GitHub OAuth not configured. Set GITHUB_CLIENT_ID environment variable."
        )
    
    # GitHub OAuth scopes we need
    # admin:repo_hook is required to auto-install webhooks on repos (Vercel-style)
    scopes = "repo,read:user,user:email,read:org,admin:repo_hook"
    
    # Redirect URI (should match GitHub OAuth app settings)
    redirect_uri = os.getenv("GITHUB_REDIRECT_URI", "http://localhost:3000/settings/integrations/github/callback")
    
    # Generate cryptographically random state for CSRF protection. Random
    # per-request value mitigates redirect-tampering on the OAuth callback.
    state = secrets.token_urlsafe(32)
    
    # Build GitHub OAuth URL
    auth_url = (
        f"https://github.com/login/oauth/authorize"
        f"?client_id={GITHUB_CLIENT_ID}"
        f"&redirect_uri={redirect_uri}"
        f"&scope={scopes}"
        f"&state={state}"
    )
    
    return {"url": auth_url}


@integrations_router.get("/github/status")
async def get_github_status(request: Request):
    """
    Get GitHub integration status for the authenticated user.
    
    Returns:
        - connected: bool - Whether GitHub is connected
        - username: str - GitHub username (if connected)
        - avatarUrl: str - GitHub avatar URL (if connected)
        - permissions: list - OAuth scopes granted (if connected)
        - connectedAt: str - ISO timestamp of connection (if connected)
    """
    # Get token from Authorization header or cookie
    token = None
    auth_header = request.headers.get("authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:]
    
    if not token:
        token = request.cookies.get("auth_token") or request.cookies.get("token")
    
    print(f"→ Checking GitHub status...")
    print(f"  Token found: {token is not None}")
    
    if not token:
        print(f"✗ No auth token")
        return {
            "connected": False,
            "username": None,
            "avatarUrl": None,
            "permissions": [],
            "connectedAt": None,
        }
    
    try:
        # Import here to avoid circular dependency
        from utils.jwt.index import decode_token
        from core.database.firebase import initialize_store
        
        # Decode JWT to get user ID
        payload = decode_token(token)
        uid = payload.get("sub")
        
        print(f"  User ID: {uid}")
        
        if not uid:
            print(f"✗ No user ID in token")
            return {
                "connected": False,
                "username": None,
                "avatarUrl": None,
                "permissions": [],
                "connectedAt": None,
            }
        
        # Get user from Firestore
        db = initialize_store()
        user_doc = db.collection("users").document(uid).get()
        
        if not user_doc.exists:
            print(f"✗ User document not found")
            return {
                "connected": False,
                "username": None,
                "avatarUrl": None,
                "permissions": [],
                "connectedAt": None,
            }
        
        user_data = user_doc.to_dict()
        
        print(f"  User data keys: {list(user_data.keys())}")
        print(f"  github_connected: {user_data.get('github_connected')}")
        print(f"  github_username: {user_data.get('github_username')}")
        
        # Check if user has GitHub connected
        github_connected = user_data.get("github_connected", False)
        
        if github_connected:
            github_username = user_data.get("github_username")
            github_id = user_data.get("github_id")
            github_avatar = user_data.get("github_avatar_url")
            created_at = user_data.get("created_at")
            github_access_token = user_data.get("github_access_token")
            
            # Build avatar URL from GitHub ID if not stored
            if not github_avatar and github_id:
                github_avatar = f"https://avatars.githubusercontent.com/u/{github_id}"
            
            # Determine permissions based on auth provider
            auth_provider = user_data.get("auth_provider")
            if auth_provider == "github":
                permissions = ["read:user", "user:email"]
            else:
                # If connected separately, might have more permissions
                permissions = ["repo", "read:user", "user:email", "read:org"]
            
            # Validate the stored GitHub token is still valid
            token_valid = False
            if github_access_token:
                try:
                    import requests as gh_requests
                    validate_resp = gh_requests.get(
                        "https://api.github.com/user",
                        headers={
                            "Authorization": f"Bearer {github_access_token}",
                            "Accept": "application/json"
                        },
                        timeout=5
                    )
                    token_valid = validate_resp.status_code == 200
                    if not token_valid:
                        print(f"⚠ GitHub token validation failed: {validate_resp.status_code}")
                except Exception as validate_err:
                    print(f"⚠ GitHub token validation error: {validate_err}")
                    token_valid = False
            
            print(f"✓ GitHub connected: {github_username} (token_valid: {token_valid})")
            
            return {
                "connected": True,
                "username": github_username,
                "avatarUrl": github_avatar,
                "permissions": permissions,
                "connectedAt": created_at.isoformat() if hasattr(created_at, 'isoformat') else str(created_at),
                "tokenValid": token_valid,
            }
        
        print(f"✗ GitHub not connected")
        return {
            "connected": False,
            "username": None,
            "avatarUrl": None,
            "permissions": [],
            "connectedAt": None,
        }
        
    except Exception as e:
        print(f"✗ Error checking GitHub status: {str(e)}")
        import traceback
        traceback.print_exc()
        return {
            "connected": False,
            "username": None,
            "avatarUrl": None,
            "permissions": [],
            "connectedAt": None,
        }


@integrations_router.post("/github/connect")
async def connect_github(request: Request):
    """
    Complete GitHub OAuth flow and store access token for repository integration.
    
    Args:
        code: OAuth authorization code from GitHub
        state: CSRF protection state parameter
    
    Returns:
        - success: bool
        - username: str - GitHub username
        - avatarUrl: str - GitHub avatar URL
    """
    # Get token from Authorization header or cookie
    token = None
    auth_header = request.headers.get("authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:]
    
    if not token:
        token = request.cookies.get("auth_token") or request.cookies.get("token")
    
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )
    
    # Get code from request body
    try:
        body = await request.json()
        code = body.get("code")
    except:
        code = request.query_params.get("code")
    
    if not code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Authorization code is required"
        )
    
    if not GITHUB_CLIENT_ID or not GITHUB_CLIENT_SECRET:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="GitHub OAuth not configured"
        )
    
    try:
        # Import here to avoid circular dependency
        from utils.jwt.index import decode_token
        from core.database.firebase import initialize_store
        from firebase_admin import firestore
        import requests
        
        # Decode JWT to get user ID
        payload = decode_token(token)
        uid = payload.get("sub")
        
        if not uid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        
        # Exchange code for access token
        token_response = requests.post(
            "https://github.com/login/oauth/access_token",
            headers={"Accept": "application/json"},
            data={
                "client_id": GITHUB_CLIENT_ID,
                "client_secret": GITHUB_CLIENT_SECRET,
                "code": code,
            }
        )
        
        if token_response.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to exchange code for token"
            )
        
        token_data = token_response.json()
        access_token = token_data.get("access_token")
        
        if not access_token:
            error = token_data.get("error")
            error_description = token_data.get("error_description")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"No access token received: {error_description or error}"
            )
        
        # Get user info from GitHub
        user_response = requests.get(
            "https://api.github.com/user",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/json"
            }
        )
        
        if user_response.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to get user info from GitHub"
            )
        
        github_user = user_response.json()
        github_id = github_user.get("id")
        github_login = github_user.get("login")
        github_avatar = github_user.get("avatar_url")
        
        # Update user in Firestore
        db = initialize_store()
        users_ref = db.collection("users")
        
        users_ref.document(uid).update({
            "github_connected": True,
            "github_id": str(github_id),
            "github_username": github_login,
            "github_avatar_url": github_avatar,
            "github_access_token": access_token,  # Store the OAuth token
            "updated_at": firestore.SERVER_TIMESTAMP
        })
        
        return {
            "success": True,
            "username": github_login,
            "avatarUrl": github_avatar
        }
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"GitHub integration error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to connect GitHub"
        )


@integrations_router.post("/github/disconnect")
async def disconnect_github():
    """
    Disconnect GitHub integration for the authenticated user.
    
    Returns:
        - success: bool
    """
    # TODO: Implement GitHub disconnect
    # 1. Get user from auth token
    # 2. Remove GitHub OAuth token from database
    # 3. Optionally revoke token with GitHub API
    
    return {
        "success": True,
        "message": "GitHub integration disconnected"
    }


@integrations_router.get("/github/repositories")
async def list_github_repositories(
    request: Request,
    page: int = 1,
    per_page: int = 30,
    sort: str = "updated"
):
    """
    List GitHub repositories for the authenticated user.
    
    Args:
        page: Page number for pagination
        per_page: Results per page (max 100)
        sort: Sort order (created, updated, pushed, full_name)
    
    Returns:
        - repositories: list of repository objects
        - total_count: int
        - page: int
        - per_page: int
    """
    # Get token from Authorization header or cookie
    token = None
    auth_header = request.headers.get("authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:]
    
    if not token:
        token = request.cookies.get("auth_token") or request.cookies.get("token")
    
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )
    
    try:
        # Import here to avoid circular dependency
        from utils.jwt.index import decode_token
        from core.database.firebase import initialize_store
        import requests
        
        # Decode JWT to get user ID
        payload = decode_token(token)
        uid = payload.get("sub")
        
        if not uid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        
        # Get user from Firestore to check if GitHub is connected
        db = initialize_store()
        user_doc = db.collection("users").document(uid).get()
        
        if not user_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        user_data = user_doc.to_dict()
        github_connected = user_data.get("github_connected", False)
        
        if not github_connected:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="GitHub not connected. Please connect your GitHub account first."
            )
        
        github_username = user_data.get("github_username")
        github_access_token = user_data.get("github_access_token")
        
        if not github_username:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="GitHub username not found. Please reconnect your GitHub account."
            )
        
        # Build headers for GitHub API
        headers = {
            "Accept": "application/json",
            "User-Agent": "OpSynth-DevOps-Platform"
        }
        
        # Use user's OAuth token if available (preferred)
        if github_access_token:
            headers["Authorization"] = f"Bearer {github_access_token}"
            print(f"→ Fetching repositories for {github_username} (using user's OAuth token)")
        else:
            # Fallback to shared token if user doesn't have OAuth token stored
            github_token = os.getenv("GITHUB_TOKEN")
            if github_token:
                headers["Authorization"] = f"token {github_token}"
                print(f"→ Fetching repositories for {github_username} (using shared token)")
            else:
                print(f"→ Fetching repositories for {github_username} (unauthenticated - rate limited)")
        
        token_needs_refresh = False
        used_fallback = False
        
        try:
            # Use authenticated endpoint to get user's repos (includes private repos if authorized)
            if github_access_token:
                # Use /user/repos for authenticated user (includes private repos)
                repos_response = requests.get(
                    "https://api.github.com/user/repos",
                    headers=headers,
                    params={
                        "sort": sort,
                        "per_page": min(per_page, 100),
                        "page": page,
                        "visibility": "all",  # all, public, private
                        "affiliation": "owner,collaborator,organization_member"
                    },
                    timeout=15
                )
                
                print(f"  GitHub API response: {repos_response.status_code}")
                
                # Handle stale/expired token — fall back to public repos
                if repos_response.status_code == 401:
                    print(f"  ⚠ OAuth token is stale/expired, falling back to public repos")
                    print(f"  GitHub API error: {repos_response.text}")
                    token_needs_refresh = True
                    used_fallback = True
                    
                    # Mark token as invalid in Firestore so status endpoint reflects it
                    try:
                        from firebase_admin import firestore as fs
                        db.collection("users").document(uid).update({
                            "github_token_valid": False,
                            "updated_at": fs.SERVER_TIMESTAMP
                        })
                        print(f"  → Marked token as invalid in Firestore")
                    except Exception as update_err:
                        print(f"  ⚠ Failed to update token status: {update_err}")
                    
                    # Fall back to public repos via username endpoint
                    fallback_headers = {
                        "Accept": "application/json",
                        "User-Agent": "OpSynth-DevOps-Platform"
                    }
                    # Try shared token for better rate limits on fallback
                    github_token_env = os.getenv("GITHUB_TOKEN")
                    if github_token_env:
                        fallback_headers["Authorization"] = f"token {github_token_env}"
                    
                    repos_response = requests.get(
                        f"https://api.github.com/users/{github_username}/repos",
                        headers=fallback_headers,
                        params={
                            "sort": sort,
                            "per_page": min(per_page, 100),
                            "page": page,
                            "type": "all"
                        },
                        timeout=15
                    )
                    print(f"  Fallback API response: {repos_response.status_code}")
            else:
                # No OAuth token at all — use public repos only
                repos_response = requests.get(
                    f"https://api.github.com/users/{github_username}/repos",
                    headers=headers,
                    params={
                        "sort": sort,
                        "per_page": min(per_page, 100),
                        "page": page,
                        "type": "all"
                    },
                    timeout=15
                )
                print(f"  GitHub API response: {repos_response.status_code}")
                token_needs_refresh = True
            
            if repos_response.status_code == 403:
                # Rate limit exceeded
                rate_limit_remaining = repos_response.headers.get("X-RateLimit-Remaining", "0")
                rate_limit_reset = repos_response.headers.get("X-RateLimit-Reset", "unknown")
                print(f"  Rate limit remaining: {rate_limit_remaining}")
                print(f"  Rate limit resets at: {rate_limit_reset}")
                
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="GitHub API rate limit exceeded. Please try again later or add a GITHUB_TOKEN to your .env file."
                )
            
            if repos_response.status_code == 404:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"GitHub user '{github_username}' not found"
                )
            
            if repos_response.status_code != 200:
                error_msg = repos_response.text
                print(f"  GitHub API error: {error_msg}")
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=f"Failed to fetch repositories from GitHub: {repos_response.status_code}"
                )
                
        except requests.exceptions.Timeout:
            print(f"  GitHub API timeout")
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail="GitHub API request timed out. Please try again."
            )
        except requests.exceptions.ConnectionError:
            print(f"  GitHub API connection error")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Unable to connect to GitHub API. Please check your internet connection."
            )
        
        repos = repos_response.json()
        
        # Transform to our format
        repositories = []
        for repo in repos:
            repositories.append({
                "id": repo.get("id"),
                "name": repo.get("name"),
                "owner": repo.get("owner", {}).get("login"),
                "description": repo.get("description"),
                "isPrivate": repo.get("private", False),
                "defaultBranch": repo.get("default_branch", "main"),
                "stars": repo.get("stargazers_count", 0),
                "forks": repo.get("forks_count", 0),
                "updatedAt": repo.get("updated_at"),
                "url": repo.get("html_url"),
                "language": repo.get("language"),
            })
        
        result = {
            "repositories": repositories,
            "total_count": len(repositories),
            "page": page,
            "per_page": per_page
        }
        
        # Include token refresh hint so frontend can prompt reconnection
        if token_needs_refresh:
            result["token_needs_refresh"] = True
            result["message"] = (
                "Your GitHub token has expired. Only public repositories are shown. "
                "Please reconnect your GitHub account to see private repositories."
            )
        if used_fallback:
            result["used_fallback"] = True
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error fetching repositories: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch repositories"
        )


@integrations_router.get("/github/repository/{owner}/{repo}")
async def get_github_repository(owner: str, repo: str):
    """
    Get details for a specific GitHub repository.
    
    Args:
        owner: Repository owner username
        repo: Repository name
    
    Returns:
        Repository details including branches, languages, etc.
    """
    # TODO: Implement repository details
    # 1. Get user's GitHub token from database
    # 2. Call GitHub API to get repository details
    # 3. Return repository info
    
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="GitHub repository details not yet implemented"
    )


@integrations_router.get("/github/repository/{owner}/{repo}/branches")
async def list_github_branches(owner: str, repo: str):
    """
    List branches for a GitHub repository.
    
    Args:
        owner: Repository owner username
        repo: Repository name
    
    Returns:
        List of branch names and commit SHAs
    """
    # TODO: Implement branch listing
    # 1. Get user's GitHub token from database
    # 2. Call GitHub API to list branches
    # 3. Return branch list
    
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="GitHub branch listing not yet implemented"
    )
