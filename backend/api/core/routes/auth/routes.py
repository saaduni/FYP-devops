from fastapi import APIRouter, Response, Depends, HTTPException, status, Request
from models.auth import LoginRequest, RegisterRequest, AuthProvider, JWTRequest
from firebase_admin import auth, firestore
from ...database.firebase import initialize_store
import os
import secrets
import requests
from utils.jwt.index import sign_token, decode_token
from fastapi.security import OAuth2PasswordBearer
from core.utils.blocking_io import run_blocking

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

auth_router = APIRouter()

FIREBASE_WEB_API_KEY = os.environ.get("FIREBASE_WEB_API_KEY", os.getenv("FIREBASE_WEB_API_KEY"))
FIREBASE_LOGIN_URL = os.getenv("FIREBASE_LOGIN_URL")
def get_db():
    return initialize_store()


def _build_fallback_user(uid: str) -> dict:
    """Return a minimal authenticated user shape when profile storage is unavailable."""
    short_uid = uid[:8] if uid else "user"
    return {
        "uid": uid,
        "email": "",
        "username": f"user-{short_uid}",
        "role": "developer",
        "auth_provider": "email",
        "email_verified": False,
        "github_connected": False,
        "status": "active",
        "subscription_tier": "free",
        "profile_degraded": True,
    }

@auth_router.post("/login")
async def login(request: LoginRequest, response: Response):
    """
    Authenticate user with email and password.
    
    Returns JWT token without exposing sensitive information on failure.
    """
    # Get Firebase config (load here to ensure .env is loaded first)
    firebase_login_url = os.getenv("FIREBASE_LOGIN_URL")
    firebase_api_key = os.getenv("FIREBASE_WEB_API_KEY")
    
    if not firebase_login_url:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Authentication service configuration error"
        )
    
    payload = {
        "email": request.email,
        "password": request.password,
        "returnSecureToken": True
    }

    try:
        firebase_response = requests.post(firebase_login_url, json=payload)
        
        if firebase_response.status_code == 200:
            data = firebase_response.json()
            id_token = data.get("idToken")  # Firebase returns "idToken", not "id_token"
            uid = data.get("localId")
            
            if not id_token:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Authentication service error"
                )
            
            # Verify the token
            auth.verify_id_token(id_token)

            # Generate custom JWT
            token = sign_token(JWTRequest(uid=uid, exp=60*24*7))

            # Set both cookies so admin routes (which check auth_token first) work
            for cookie_name in ("auth_token", "token"):
                response.set_cookie(
                    key=cookie_name,
                    value=token,
                    httponly=True,
                    max_age=60*24*7*60,  # Convert minutes to seconds
                    path="/",
                    secure=False,  # Set to True only in production with HTTPS
                    samesite="lax"
                )
            
            return {
                "message": "Login successful",
                "uid": uid,
                "email": data.get("email"),
                "username": data.get("displayName"),
                "token": token  # Return token for frontend to set its own cookie
            }
        else:
            # Don't expose specific error details
            error_data = firebase_response.json().get("error", {})
            error_message = error_data.get("message", "")
            
            # Map Firebase errors to generic messages
            if "EMAIL_NOT_FOUND" in error_message or "INVALID_PASSWORD" in error_message:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid email or password"
                )
            elif "USER_DISABLED" in error_message:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Account has been disabled"
                )
            else:
                # Generic error without exposing details
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication failed"
                )
    except requests.RequestException as e:
        # Network error - log details for debugging
        print(f"Firebase authentication request failed: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service temporarily unavailable"
        )
    except Exception as e:
        # Catch-all for unexpected errors - log for debugging
        print(f"Unexpected authentication error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication failed"
        )

@auth_router.post("/register")
async def register(request: RegisterRequest):
    try:
        # Create Firebase user (password optional for GitHub auth)
        user_data = {
            "email": request.email,
            "display_name": request.username,
        }
        
        # Only add password if using email auth
        if request.auth_provider == AuthProvider.EMAIL and request.password:
            user_data["password"] = request.password
            
        firebase_user = auth.create_user(**user_data)
        user_uid = firebase_user.uid

        # Base profile data for all auth providers
        user_profile_data = {
            "uid": user_uid,
            "username": request.username,
            "email": request.email,
            "auth_provider": request.auth_provider,
            "created_at": firestore.SERVER_TIMESTAMP,
            "updated_at": firestore.SERVER_TIMESTAMP,
            "email_verified": request.auth_provider == AuthProvider.GITHUB,
            "github_connected": request.auth_provider == AuthProvider.GITHUB,
            "status": "pending_verification" if request.auth_provider == AuthProvider.EMAIL else "active",
            "is_active": True,
            "is_verified": request.auth_provider == AuthProvider.GITHUB,
            "role": "developer",
            "subscription_tier": "free"
        }

        # Additional GitHub-specific data if needed
        if request.auth_provider == AuthProvider.GITHUB and hasattr(request, 'github_profile'):
            user_profile_data["github_profile"] = request.github_profile.dict()

        db = get_db()
        user_doc_ref = db.collection("users").document(user_uid)
        user_doc_ref.set(user_profile_data)
        
        return {
            "message": "User successfully created",
            "uid": user_uid,
            "auth_provider": request.auth_provider
        }
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"Registration failed: {str(e)}"
        )


@auth_router.post("/logout")
async def logout():
    return {"message": "Logout successful"}

@auth_router.get("/me")
async def get_current_user(request: Request):
    """Get current authenticated user's profile."""
    try:
        # Get token from Authorization header first (for server-side proxied requests)
        token = None
        auth_header = request.headers.get("authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
        
        # Fall back to cookie
        if not token:
            token = request.cookies.get("auth_token") or request.cookies.get("token")
        
        if not token:
            # Don't log this - it's expected for unauthenticated requests
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Not authenticated"
            )
        
        # Decode JWT token to get user ID
        try:
            payload = decode_token(token)
        except HTTPException as jwt_error:
            print(f"[Auth /me] JWT decode failed: {jwt_error.detail}")
            raise
        
        uid = payload.get("sub")
        
        if not uid:
            print(f"[Auth /me] Token missing 'sub' claim")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        
        # Fetch user profile from Firestore
        db = get_db()
        try:
            user_doc = await run_blocking(
                lambda: db.collection("users").document(uid).get(),
                timeout=15.0,
                operation="Firestore user lookup",
            )
        except HTTPException as firestore_error:
            if firestore_error.status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
                print(f"[Auth /me] Firestore lookup timed out for uid: {uid}. Returning degraded auth profile.")
                return _build_fallback_user(uid)
            raise
        
        if not user_doc.exists:
            print(f"[Auth /me] User document not found for uid: {uid}. Returning degraded auth profile.")
            return _build_fallback_user(uid)
        
        user_data = user_doc.to_dict()
        
        return {
            "uid": uid,
            "email": user_data.get("email") or "",
            "username": user_data.get("username") or f"user-{uid[:8]}",
            "role": user_data.get("role") or "developer",
            "auth_provider": user_data.get("auth_provider") or "email",
            "email_verified": bool(user_data.get("email_verified", False)),
            "github_connected": bool(user_data.get("github_connected", False)),
            "status": user_data.get("status") or "active",
            "subscription_tier": user_data.get("subscription_tier") or "free",
            "profile_degraded": False,
        }
    except HTTPException:
        raise
    except Exception as e:
        print(f"[Auth /me] Unexpected error fetching user profile: {str(e)}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch user profile"
        )

@auth_router.get("/get_user")
async def get_user(token: str = Depends(oauth2_scheme)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"}
    )
    try:
        payload = decode_token(token)
        return payload
    except Exception as e:
        return {"message":"Invalid token", "error":e}

@auth_router.post("/github-connect")
async def githubConnect():
    return {"message":"GitHub connect successful"}


@auth_router.get("/github/authorize")
async def github_authorize():
    """
    Get GitHub OAuth authorization URL for authentication (login/signup).
    """
    github_client_id = os.getenv("GITHUB_CLIENT_ID")
    
    if not github_client_id:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="GitHub OAuth not configured"
        )
    
    # GitHub OAuth scopes for authentication
    # user:email is required to read email addresses
    # repo is required to access repositories
    # admin:repo_hook is required to auto-install webhooks (Vercel-style)
    scopes = "read:user user:email repo admin:repo_hook"
    
    # Redirect URI for authentication (different from integrations)
    redirect_uri = os.getenv("GITHUB_AUTH_REDIRECT_URI", "http://localhost:3000/github/callback")
    
    # Generate cryptographically random state for CSRF protection on the
    # GitHub OAuth callback. The callback handler must compare this against
    # the value GitHub echoes back to detect tampered redirects.
    state = secrets.token_urlsafe(32)
    
    # Build GitHub OAuth URL
    auth_url = (
        f"https://github.com/login/oauth/authorize"
        f"?client_id={github_client_id}"
        f"&redirect_uri={redirect_uri}"
        f"&scope={scopes}"
        f"&state={state}"
    )
    
    print(f"Generated GitHub OAuth URL with scopes: {scopes}")
    
    return {"url": auth_url}


@auth_router.post("/github/callback")
async def github_callback(request: Request, response: Response):
    """
    Handle GitHub OAuth callback and create/login user.
    Accepts code as JSON body or query parameter.
    """
    # Try to get code from JSON body first, then query params
    code = None
    error_detail = None
    
    try:
        body = await request.json()
        code = body.get("code")
        if code:
            print(f"✓ Received code from JSON body (length: {len(code)})")
        else:
            error_detail = "Code field missing in JSON body"
            print(f"✗ {error_detail}")
    except Exception as e:
        error_detail = f"Failed to parse JSON: {str(e)}"
        print(f"✗ {error_detail}")
        # Try query params as fallback
        code = request.query_params.get("code")
        if code:
            print(f"✓ Received code from query params (length: {len(code)})")
    
    if not code:
        print(f"ERROR: No authorization code provided. Detail: {error_detail}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Authorization code is required. {error_detail or ''}"
        )
    
    github_client_id = os.getenv("GITHUB_CLIENT_ID")
    github_client_secret = os.getenv("GITHUB_CLIENT_SECRET")
    
    if not github_client_id or not github_client_secret:
        print("ERROR: GitHub OAuth credentials not configured")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="GitHub OAuth not configured"
        )
    
    print(f"✓ Starting GitHub OAuth token exchange")
    
    try:
        # Exchange code for access token
        print(f"→ Exchanging code with GitHub...")
        token_response = requests.post(
            "https://github.com/login/oauth/access_token",
            headers={"Accept": "application/json"},
            data={
                "client_id": github_client_id,
                "client_secret": github_client_secret,
                "code": code,
            }
        )
        
        print(f"← GitHub token response status: {token_response.status_code}")
        
        if token_response.status_code != 200:
            error_text = token_response.text
            print(f"✗ GitHub token exchange failed: {error_text}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Failed to exchange code for token: {error_text}"
            )
        
        token_data = token_response.json()
        print(f"← Token data keys: {list(token_data.keys())}")
        
        access_token = token_data.get("access_token")
        
        if not access_token:
            error = token_data.get("error")
            error_description = token_data.get("error_description")
            print(f"✗ No access token. Error: {error}, Description: {error_description}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"No access token received: {error_description or error}"
            )
        
        # Get user info from GitHub
        print(f"→ Fetching user info from GitHub...")
        try:
            user_response = requests.get(
                "https://api.github.com/user",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/json"
                },
                timeout=10
            )
        except requests.exceptions.RequestException as e:
            print(f"✗ Network error fetching user info: {str(e)}")
            print(f"→ Retrying...")
            try:
                user_response = requests.get(
                    "https://api.github.com/user",
                    headers={
                        "Authorization": f"Bearer {access_token}",
                        "Accept": "application/json"
                    },
                    timeout=10
                )
            except requests.exceptions.RequestException as retry_error:
                print(f"✗ Retry failed: {str(retry_error)}")
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Unable to connect to GitHub. Please try again."
                )
        
        print(f"← GitHub user response status: {user_response.status_code}")
        
        if user_response.status_code != 200:
            error_text = user_response.text
            print(f"✗ Failed to get user info: {error_text}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Failed to get user info from GitHub: {error_text}"
            )
        
        github_user = user_response.json()
        github_id = github_user.get("id")
        github_login = github_user.get("login")
        github_email = github_user.get("email")
        
        print(f"✓ GitHub user: {github_login} (ID: {github_id})")
        print(f"  Email from profile: {github_email or 'None (private)'}")
        
        # IMPORTANT: GitHub OAuth Apps cannot access /user/emails endpoint
        # even with user:email scope. The user must make their email public
        # or we need to use a different identifier.
        
        if not github_email:
            # Try to fetch emails anyway (will fail for OAuth Apps but worth trying)
            print(f"→ Attempting to fetch email addresses...")
            try:
                emails_response = requests.get(
                    "https://api.github.com/user/emails",
                    headers={
                        "Authorization": f"Bearer {access_token}",
                        "Accept": "application/json"
                    },
                    timeout=10
                )
                print(f"← Email response status: {emails_response.status_code}")
                
                if emails_response.status_code == 200:
                    emails = emails_response.json()
                    print(f"  Found {len(emails)} email(s)")
                    primary_email = next((e for e in emails if e.get("primary")), None)
                    if primary_email:
                        github_email = primary_email.get("email")
                        print(f"✓ Primary email: {github_email}")
                elif emails_response.status_code == 403:
                    print(f"✗ Email endpoint not accessible (OAuth App limitation)")
                    # Use a synthetic email based on GitHub username
                    # This is a common workaround for OAuth Apps
                    github_email = f"{github_login}@users.noreply.github.com"
                    print(f"→ Using GitHub noreply email: {github_email}")
                else:
                    print(f"✗ Failed to fetch emails: {emails_response.text}")
            except requests.exceptions.RequestException as e:
                print(f"✗ Network error fetching emails: {str(e)}")
                # Fallback to noreply email
                github_email = f"{github_login}@users.noreply.github.com"
                print(f"→ Using GitHub noreply email: {github_email}")
        
        if not github_email:
            # Last resort: use noreply email
            github_email = f"{github_login}@users.noreply.github.com"
            print(f"→ Using GitHub noreply email as fallback: {github_email}")
        
        # Check if user exists in Firebase
        print(f"→ Checking if user exists in Firestore...")
        db = get_db()
        users_ref = db.collection("users")
        
        # Try to find user by email in Firestore
        existing_users = users_ref.where("email", "==", github_email).limit(1).get()
        
        # Also check by GitHub ID (more reliable than email)
        existing_by_github_id = users_ref.where("github_id", "==", str(github_id)).limit(1).get()
        
        if existing_users or existing_by_github_id:
            # User exists - login
            print(f"✓ Existing user found")
            if existing_by_github_id:
                user_doc = existing_by_github_id[0]
            else:
                user_doc = existing_users[0]
            uid = user_doc.id
            
            # Update GitHub connection info and store access token
            print(f"→ Updating user GitHub info...")
            users_ref.document(uid).update({
                "github_connected": True,
                "github_id": str(github_id),
                "github_username": github_login,
                "github_access_token": access_token,  # Store OAuth token
                "github_avatar_url": github_user.get("avatar_url"),
                "updated_at": firestore.SERVER_TIMESTAMP
            })
            print(f"✓ User updated with OAuth token")
        else:
            # Create new user
            print(f"→ Creating new Firebase user...")
            try:
                firebase_user = auth.create_user(
                    email=github_email,
                    display_name=github_login,
                    email_verified=True
                )
                uid = firebase_user.uid
                print(f"✓ Firebase user created: {uid}")
            except Exception as create_error:
                # User might exist in Firebase Auth but not in Firestore
                error_msg = str(create_error)
                print(f"✗ Firebase user creation error: {error_msg}")
                
                if "EMAIL_EXISTS" in error_msg or "email already exists" in error_msg.lower():
                    print(f"→ User exists in Firebase Auth, fetching UID...")
                    try:
                        # Get user by email from Firebase Auth
                        firebase_user = auth.get_user_by_email(github_email)
                        uid = firebase_user.uid
                        print(f"✓ Found existing Firebase user: {uid}")
                    except Exception as fetch_error:
                        print(f"✗ Failed to fetch existing user: {str(fetch_error)}")
                        raise HTTPException(
                            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="User exists but could not be retrieved"
                        )
                else:
                    # Some other error
                    raise HTTPException(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        detail=f"Failed to create user: {error_msg}"
                    )
            
            # Create user profile in Firestore (or update if exists)
            print(f"→ Creating/updating user profile in Firestore...")
            user_profile = {
                "uid": uid,
                "username": github_login,
                "email": github_email,
                "auth_provider": "github",
                "github_connected": True,
                "github_id": str(github_id),
                "github_username": github_login,
                "github_access_token": access_token,  # Store OAuth token
                "github_avatar_url": github_user.get("avatar_url"),
                "email_verified": True,
                "status": "active",
                "is_active": True,
                "is_verified": True,
                "role": "developer",
                "subscription_tier": "free",
                "updated_at": firestore.SERVER_TIMESTAMP
            }
            
            # Check if profile already exists
            existing_profile = users_ref.document(uid).get()
            if existing_profile.exists:
                # Update existing profile
                print(f"→ Profile exists, updating...")
                users_ref.document(uid).update(user_profile)
                print(f"✓ User profile updated with OAuth token")
            else:
                # Create new profile
                user_profile["created_at"] = firestore.SERVER_TIMESTAMP
                users_ref.document(uid).set(user_profile)
                print(f"✓ User profile created with OAuth token")
        
        # Generate JWT token
        print(f"→ Generating JWT token...")
        token = sign_token(JWTRequest(uid=uid, exp=60*24*7))
        print(f"✓ JWT token generated")
        
        # Set cookie
        print(f"→ Setting auth cookie...")
        response.set_cookie(
            key="auth_token",
            value=token,
            httponly=True,
            max_age=60*24*7*60,
            path="/",
            secure=False,
            samesite="lax"
        )
        print(f"✓ Cookie set")
        
        # Auto-discover GitHub App installation (for webhook support)
        # If the user has installed the GitHub App, we can find their
        # installation_id and store it for later webhook creation.
        try:
            user_doc = users_ref.document(uid).get()
            user_data_current = user_doc.to_dict() if user_doc.exists else {}
            if not user_data_current.get("github_app_installation_id"):
                print(f"→ Looking up GitHub App installation...")
                try:
                    from core.services.github_app_service import GitHubAppService
                    app_service = GitHubAppService()
                    installations = await app_service.get_user_installations(access_token)
                    if installations:
                        install_id = str(installations[0].get("id", ""))
                        print(f"  ✓ Found installation: {install_id}")
                        users_ref.document(uid).update({
                            "github_app_installation_id": install_id,
                            "github_app_installed": True,
                        })
                    else:
                        print(f"  ℹ No GitHub App installation found")
                except Exception as install_err:
                    print(f"  ⚠ Could not look up installation: {install_err}")
        except Exception:
            pass
        
        print(f"✓✓✓ GitHub authentication successful for {github_login}")
        
        return {
            "message": "GitHub authentication successful",
            "uid": uid,
            "email": github_email,
            "username": github_login,
            "token": token
        }
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"GitHub OAuth error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="GitHub authentication failed"
        )


# ── GitHub App Installation Flow (Vercel-style) ────────────────────────


@auth_router.get("/github-app/authorize")
async def github_app_authorize():
    """
    Get GitHub App installation URL for signup/login.
    
    This replaces/supplements the OAuth flow:
    - User clicks "Continue with GitHub"
    - Redirected to GitHub App installation page
    - User selects which repos to grant access
    - GitHub redirects back with installation_id
    - We create/login the user
    """
    import secrets
    
    app_slug = os.getenv("GITHUB_APP_SLUG", "opsynthapp")
    
    # GitHub App installation URL
    install_url = f"https://github.com/apps/{app_slug}/installations/new"
    
    # State for CSRF protection
    state = secrets.token_urlsafe(32)
    
    return {
        "url": install_url,
        "state": state,
    }


@auth_router.post("/github-app/callback")
async def github_app_callback(request: Request, response: Response):
    """
    Handle GitHub App installation callback.
    
    After user installs the app, GitHub redirects to our callback page with:
      ?installation_id=12345&setup_action=install
    
    The frontend sends these to us, we:
      1. Look up the user from the installation
      2. Create/update user in Firestore
      3. Store the installation_id
      4. Return JWT token
    """
    from core.services.github_app_auth import GitHubAppAuthService
    
    body = await request.json()
    installation_id = body.get("installation_id")
    setup_action = body.get("setup_action", "install")
    
    if not installation_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="installation_id is required",
        )
    
    print(f"\n🔗 GitHub App callback: installation_id={installation_id}, action={setup_action}")
    
    # Get user info from the installation
    try:
        auth_service = GitHubAppAuthService()
        github_user = await auth_service.get_user_from_installation(installation_id)
    except Exception as e:
        print(f"  ✗ GitHubAppService init failed: {e}")
        print(f"  ℹ Make sure GITHUB_APP_ID and GITHUB_APP_PRIVATE_KEY are set in .env")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"GitHub App not configured: {str(e)}",
        )
    
    if not github_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not get user from installation. The installation may be invalid.",
        )
    
    github_id = github_user["id"]
    github_login = github_user["login"]
    github_email = github_user.get("email")
    
    print(f"  GitHub user: {github_login} (ID: {github_id})")
    
    db = initialize_store()
    users_ref = db.collection("users")
    
    # Check if user already exists (by github_id)
    existing_by_github = list(
        users_ref.where("github_id", "==", str(github_id)).limit(1).stream()
    )
    
    # Also check by email if we have one
    existing_by_email = []
    if github_email:
        existing_by_email = list(
            users_ref.where("email", "==", github_email).limit(1).stream()
        )
    
    if existing_by_github or existing_by_email:
        # ── Existing user — login ─────────────────────────────────
        user_doc = (existing_by_github or existing_by_email)[0]
        uid = user_doc.id
        
        print(f"  ✓ Existing user found: {uid}")
        
        # Update installation info
        users_ref.document(uid).update({
            "github_app_installation_id": str(installation_id),
            "github_app_installed": True,
            "github_username": github_login,
            "github_avatar_url": github_user.get("avatar_url"),
            "updated_at": firestore.SERVER_TIMESTAMP,
        })
    else:
        # ── New user — signup ─────────────────────────────────────
        print(f"  → Creating new user for {github_login}")
        
        # Use real email if available, otherwise noreply
        if not github_email:
            github_email = f"{github_login}@users.noreply.github.com"
        
        # Create Firebase Auth user
        try:
            firebase_user = auth.create_user(
                email=github_email,
                display_name=github_user.get("name") or github_login,
                email_verified=True,
            )
            uid = firebase_user.uid
            print(f"  ✓ Firebase user created: {uid}")
        except Exception as create_err:
            error_msg = str(create_err)
            if "EMAIL_EXISTS" in error_msg or "email already exists" in error_msg.lower():
                print(f"  → Email exists in Firebase Auth, fetching...")
                try:
                    firebase_user = auth.get_user_by_email(github_email)
                    uid = firebase_user.uid
                    print(f"  ✓ Found existing Firebase user: {uid}")
                except Exception as fetch_err:
                    print(f"  ✗ Could not fetch existing user: {fetch_err}")
                    raise HTTPException(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        detail="User exists but could not be retrieved",
                    )
            else:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Failed to create user: {error_msg}",
                )
        
        # Create/update Firestore profile
        user_profile = {
            "uid": uid,
            "username": github_login,
            "email": github_email,
            "auth_provider": "github_app",
            "github_connected": True,
            "github_id": str(github_id),
            "github_username": github_login,
            "github_app_installation_id": str(installation_id),
            "github_app_installed": True,
            "github_avatar_url": github_user.get("avatar_url"),
            "email_verified": True,
            "status": "active",
            "is_active": True,
            "is_verified": True,
            "role": "developer",
            "subscription_tier": "free",
            "created_at": firestore.SERVER_TIMESTAMP,
            "updated_at": firestore.SERVER_TIMESTAMP,
        }
        
        existing_profile = users_ref.document(uid).get()
        if existing_profile.exists:
            users_ref.document(uid).update(user_profile)
            print(f"  ✓ Profile updated")
        else:
            users_ref.document(uid).set(user_profile)
            print(f"  ✓ Profile created")
    
    # Generate JWT token (same as OAuth flow)
    token = sign_token(JWTRequest(uid=uid, exp=60*24*7))
    
    # Set cookie
    response.set_cookie(
        key="auth_token",
        value=token,
        httponly=True,
        max_age=60*24*7*60,
        path="/",
        secure=False,
        samesite="lax",
    )
    
    print(f"  ✓✓✓ GitHub App auth successful for {github_login}")
    
    return {
        "success": True,
        "token": token,
        "uid": uid,
        "username": github_login,
        "email": github_email,
        "installation_id": str(installation_id),
        "is_new_user": not (existing_by_github or existing_by_email),
    }
