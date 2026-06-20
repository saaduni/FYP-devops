from pydantic import BaseModel, EmailStr
from typing import Optional
from enum import Enum

class AuthProvider(str, Enum):
    """Authentication provider types"""
    EMAIL = "email"
    GITHUB = "github"

class LoginRequest(BaseModel):
    """Email/password login request"""
    email: EmailStr
    password: str

class GitHubLoginRequest(BaseModel):
    """GitHub OAuth login request"""
    code: str  # GitHub OAuth authorization code
    state: Optional[str] = None  # CSRF protection

class RegisterRequest(BaseModel):
    """Email registration request"""
    username: str
    email: EmailStr
    password: str
    full_name: Optional[str] = None
    auth_provider:AuthProvider = AuthProvider.EMAIL

class GitHubRegisterRequest(BaseModel):
    """GitHub registration request"""
    code: str  # GitHub OAuth authorization code
    username: Optional[str] = None  # Optional, can be derived from GitHub
    state: Optional[str] = None

class JWTRequest(BaseModel):
    """JWT token payload"""
    uid: str
    exp: int
    auth_provider: AuthProvider = AuthProvider.EMAIL

class AuthResponse(BaseModel):
    """Authentication response"""
    message: str
    uid: str
    email: str
    username: str
    auth_provider: AuthProvider
    github_connected: bool = False