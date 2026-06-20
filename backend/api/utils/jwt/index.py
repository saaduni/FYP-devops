from jose import jwt, JWTError
from datetime import datetime, timedelta, timezone
import os
from models.auth import JWTRequest

def _get_secret_key():
    """Get SECRET_KEY from environment, with validation."""
    secret_key = os.getenv("SECRET_KEY") or os.getenv("JWT_SECRET_KEY")
    if not secret_key:
        raise ValueError("SECRET_KEY or JWT_SECRET_KEY must be set in environment")
    return secret_key

def _get_algorithm():
    """Get ALGORITHM from environment, with default."""
    return os.getenv("ALGORITHM") or os.getenv("JWT_ALGORITHM") or "HS256"

def sign_token(request: JWTRequest):
    # Calculate expiration timestamp
    # request.exp is expected to be in minutes
    expiration = datetime.now(timezone.utc) + timedelta(minutes=request.exp)
    
    payload = {
        "exp": expiration,
        "iat": datetime.now(timezone.utc),
        "sub": request.uid,
    }
    return jwt.encode(payload, _get_secret_key(), algorithm=_get_algorithm())

def decode_token(token: str):
    from fastapi import HTTPException
    try:
        payload = jwt.decode(token, _get_secret_key(), algorithms=[_get_algorithm()])
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")