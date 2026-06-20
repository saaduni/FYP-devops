"""
GitHub App Integration Service

Handles GitHub App installation flow and token generation.
Different from OAuth - uses JWT + installation tokens.
"""

import os
import time
import jwt
import httpx
from typing import Optional, Dict, Any
from datetime import datetime, timedelta


class GitHubAppService:
    """
    Manages GitHub App authentication and installation tokens.
    
    Flow:
    1. User installs GitHub App on their repos
    2. GitHub redirects to callback with installation_id
    3. We generate JWT using App private key
    4. Exchange JWT for installation access token
    5. Use installation token for API calls
    """
    
    GITHUB_API = "https://api.github.com"
    
    def __init__(self):
        self.app_id = os.getenv("GITHUB_APP_ID")
        self.private_key = os.getenv("GITHUB_APP_PRIVATE_KEY")
        
        if not self.app_id or not self.private_key:
            print("⚠ GITHUB_APP_ID and/or GITHUB_APP_PRIVATE_KEY not set")
            print("  GitHub App features (Vercel-style webhooks) will not work")
            print("  Set these in .env to enable GitHub App integration")
    
    def _check_configured(self):
        """Raise if the GitHub App is not configured."""
        if not self.app_id or not self.private_key:
            raise ValueError(
                "GitHub App not configured. Set GITHUB_APP_ID and GITHUB_APP_PRIVATE_KEY in .env"
            )
    
    def generate_jwt(self) -> str:
        """
        Generate JWT for GitHub App authentication.
        Valid for 10 minutes.
        """
        self._check_configured()
        now = int(time.time())
        payload = {
            "iat": now - 60,  # Issued 60 seconds in the past to account for clock drift
            "exp": now + (10 * 60),  # Expires in 10 minutes
            "iss": self.app_id,
        }
        
        # Decode private key if it's base64 encoded (common in env vars)
        private_key = self.private_key
        if not private_key.startswith("-----BEGIN"):
            import base64
            private_key = base64.b64decode(private_key).decode()
        
        return jwt.encode(payload, private_key, algorithm="RS256")
    
    async def get_installation_token(self, installation_id: str) -> Optional[str]:
        """
        Get an installation access token for API calls.
        These tokens expire after 1 hour.
        
        Args:
            installation_id: GitHub App installation ID
            
        Returns:
            Access token string or None
        """
        jwt_token = self.generate_jwt()
        
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                f"{self.GITHUB_API}/app/installations/{installation_id}/access_tokens",
                headers={
                    "Authorization": f"Bearer {jwt_token}",
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
            )
            
            if resp.status_code == 201:
                data = resp.json()
                return data.get("token")
            else:
                print(f"Failed to get installation token: {resp.status_code} - {resp.text}")
                return None
    
    async def get_installation_repositories(self, installation_id: str) -> list:
        """
        Get all repositories the app is installed on.
        
        Args:
            installation_id: GitHub App installation ID
            
        Returns:
            List of repository objects
        """
        token = await self.get_installation_token(installation_id)
        if not token:
            return []
        
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(
                f"{self.GITHUB_API}/installation/repositories",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
            )
            
            if resp.status_code == 200:
                data = resp.json()
                return data.get("repositories", [])
            else:
                print(f"Failed to get repositories: {resp.status_code}")
                return []
    
    async def create_webhook_for_installation(
        self,
        installation_id: str,
        owner: str,
        repo: str,
        webhook_url: str,
        webhook_secret: str,
    ) -> Dict[str, Any]:
        """
        Create a webhook using GitHub App installation token.
        
        Args:
            installation_id: GitHub App installation ID
            owner: Repository owner
            repo: Repository name
            webhook_url: Webhook endpoint URL
            webhook_secret: Webhook secret for HMAC verification
            
        Returns:
            Dict with success status and webhook_id
        """
        token = await self.get_installation_token(installation_id)
        if not token:
            return {"success": False, "error": "Could not get installation token"}
        
        payload = {
            "name": "web",
            "active": True,
            "events": ["push"],
            "config": {
                "url": webhook_url,
                "content_type": "json",
                "secret": webhook_secret,
                "insecure_ssl": "0",
            },
        }
        
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                f"{self.GITHUB_API}/repos/{owner}/{repo}/hooks",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
                json=payload,
            )
            
            if resp.status_code == 201:
                data = resp.json()
                print(f"  ✓ Webhook created: #{data.get('id')}")
                return {"success": True, "webhook_id": data.get("id")}
            elif resp.status_code == 422:
                print(f"  ⚠ Webhook already exists")
                return {"success": True, "note": "already_exists"}
            else:
                error = resp.text[:200]
                print(f"  ✗ Failed to create webhook: {resp.status_code} - {error}")
                return {"success": False, "error": f"GitHub API error: {resp.status_code}"}
    
    async def get_user_installations(self, user_access_token: str) -> list:
        """
        Get all GitHub App installations accessible to a user.
        
        Args:
            user_access_token: User's OAuth token (from device flow or OAuth)
            
        Returns:
            List of installation objects
        """
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(
                f"{self.GITHUB_API}/user/installations",
                headers={
                    "Authorization": f"Bearer {user_access_token}",
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
            )
            
            if resp.status_code == 200:
                data = resp.json()
                return data.get("installations", [])
            else:
                print(f"Failed to get user installations: {resp.status_code}")
                return []
