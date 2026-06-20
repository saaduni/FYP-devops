from fastapi import Request, HTTPException, status
from fastapi.responses import JSONResponse
from jose import jwt, JWTError
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response
from typing import Callable, Awaitable
from datetime import datetime, timedelta, timezone

# --- CONFIGURATION (Should be loaded from environment variables in a real app) ---
# ⚠️ WARNING: Use a long, complex secret in a real application and secure it!
SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = os.getenv("ALGORITHM")


# --- UTILITY FUNCTIONS ---

def get_token_from_header(request: Request) -> str:
    """Extracts the Bearer token from the Authorization header."""
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization header missing or invalid (must be 'Bearer <token>')"
        )
    # Split "Bearer <token>" and return the token part
    return auth_header.split(" ")[1]

def verify_and_get_user_data(token: str):
    """Verifies the JWT, checks claims, and returns the user's data."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid token or credentials"
    )
    
    try:
        # 1. Decode and Verify Signature/Expiration
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        
        # 2. Extract User Identifier (Claim)
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception

        # 3. Optional: Database Check and Status Validation
        # In a real app, you would hit your DB here to get the full user object
        # and check if user.is_active, user.is_banned, etc.
        
        # --- Placeholder for DB Lookup ---
        user_data = {"username": username, "is_active": True}
        
        if not user_data.get("is_active"):
             raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account inactive")
             
        return user_data
    
    except JWTError:
        # Catches bad signature, expiration, and other JOSE errors
        raise credentials_exception

# --- THE MIDDLEWARE CLASS ---

class JWTMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, protected_paths: list[str]):
        """
        Initializes the middleware with the application and a list of URL prefixes to protect.
        :param app: The ASGI application (FastAPI instance).
        :param protected_paths: A list of path prefixes (e.g., ["/api/v1/"]) to secure.
        """
        super().__init__(app)
        self.protected_paths = protected_paths

    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        
        # Check if the current request path starts with any of the protected prefixes
        is_protected = any(request.url.path.startswith(path) for path in self.protected_paths)
        
        if is_protected:
            try:
                # 1. Extract the raw token
                token = get_token_from_header(request)
                
                # 2. Verify the token and get the user data
                user_data = verify_and_get_user_data(token)
                
                # 3. Attach validated user data to the request state
                # This allows your endpoint functions to easily access the current user's info
                request.state.user = user_data 
                
            except HTTPException as exc:
                # If token verification or user validation fails, return an error response
                return JSONResponse(
                    status_code=exc.status_code,
                    content={"detail": exc.detail},
                    headers={"WWW-Authenticate": "Bearer"}
                )

        # If protected and successful, or if not a protected path, proceed to the endpoint
        response = await call_next(request)
        return response

# --- EXAMPLE USAGE (For testing purposes, usually in main.py) ---
if __name__ == '__main__':
    from fastapi import FastAPI
    import uvicorn
    
    app = FastAPI(title="JWT Auth Example")
    
    # Apply the middleware, protecting all paths starting with /protected/
    app.add_middleware(
        JWTMiddleware,
        protected_paths=["/protected/"]
    )
    
    # Example Endpoint for retrieving a token (Login logic)
    @app.post("/token")
    async def login_and_get_token():
        # In a real app: check password, then generate token
        expire_time = datetime.now(timezone.utc) + timedelta(minutes=15)
        test_payload = {"sub": "testuser_123", "exp": expire_time}
        test_token = jwt.encode(test_payload, SECRET_KEY, algorithm=ALGORITHM)
        return {"access_token": test_token, "token_type": "bearer"}

    # Protected Endpoint
    @app.get("/protected/profile")
    async def get_user_profile(request: Request):
        # Access the user data attached by the middleware
        username = request.state.user.get("username")
        return {"message": f"Access granted. Welcome, {username}!"}

    # Unprotected Endpoint
    @app.get("/public/info")
    async def get_public_info():
        return {"message": "This endpoint is open to everyone."}

    # Run the server (Requires uvicorn to be installed: pip install uvicorn)
    # uvicorn.run(app, host="0.0.0.0", port=8000)