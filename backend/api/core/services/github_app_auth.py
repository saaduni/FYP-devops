"""
GitHub App Authentication Service

Handles user authentication via GitHub App installation.
When a user installs the GitHub App, we get an installation_id.
From that, we can identify the user and create/login their account.
"""

import httpx
from typing import Optional, Dict, Any


class GitHubAppAuthService:
    """Authenticate users via GitHub App installation."""
    
    def __init__(self):
        from core.services.github_app_service import GitHubAppService
        self.app_service = GitHubAppService()
    
    async def get_user_from_installation(
        self, 
        installation_id: str,
    ) -> Optional[Dict[str, Any]]:
        """
        Get GitHub user info from an installation.
        
        Uses the App JWT to query the installation details,
        which includes the account (user or org) that installed it.
        
        Args:
            installation_id: GitHub App installation ID
            
        Returns:
            User data dict or None
        """
        jwt_token = self.app_service.generate_jwt()
        
        async with httpx.AsyncClient(timeout=15) as client:
            # Get installation details to find the user/org
            resp = await client.get(
                f"https://api.github.com/app/installations/{installation_id}",
                headers={
                    "Authorization": f"Bearer {jwt_token}",
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
            )
            
            if resp.status_code != 200:
                print(f"  ✗ Failed to get installation {installation_id}: {resp.status_code}")
                print(f"    Response: {resp.text[:200]}")
                return None
            
            installation_data = resp.json()
            account = installation_data.get("account", {})
            
            # Try to get email from the user's public profile
            email = None
            login = account.get("login", "")
            
            if account.get("type") == "User":
                # Fetch the user's public profile for email
                user_resp = await client.get(
                    f"https://api.github.com/users/{login}",
                    headers={
                        "Accept": "application/vnd.github+json",
                        "X-GitHub-Api-Version": "2022-11-28",
                    },
                )
                if user_resp.status_code == 200:
                    user_data = user_resp.json()
                    email = user_data.get("email")  # May be None if private
            
            return {
                "id": account.get("id"),
                "login": login,
                "email": email,
                "name": account.get("name") or login,
                "avatar_url": account.get("avatar_url"),
                "type": account.get("type"),  # "User" or "Organization"
                "html_url": account.get("html_url"),
            }
    
    async def get_installation_repos(
        self,
        installation_id: str,
    ) -> list:
        """
        Get repos accessible through this installation.
        
        Args:
            installation_id: GitHub App installation ID
            
        Returns:
            List of repository dicts
        """
        return await self.app_service.get_installation_repositories(installation_id)
