"""
GitHub Webhook Installer — Automatically creates repository webhooks
via the GitHub API, similar to how Vercel auto-configures webhooks
when a user connects a repo.

Usage:
    installer = GitHubWebhookInstaller()
    result = await installer.ensure_webhook(
        github_token="ghp_...",
        owner="saadq",
        repo="my-app",
        app_id="uuid-...",
        webhook_url="https://my-server.com/api/webhooks/github",
    )
"""

import secrets
import httpx
from typing import Optional, Dict, Any


class GitHubWebhookInstaller:
    """
    Installs/updates GitHub repository webhooks automatically.
    Uses the GitHub REST API: POST /repos/{owner}/{repo}/hooks
    """

    GITHUB_API = "https://api.github.com"

    async def ensure_webhook(
        self,
        github_token: str,
        owner: str,
        repo: str,
        app_id: str,
        webhook_url: str,
        webhook_secret: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Ensure a webhook exists on the GitHub repo pointing to our server.
        If one already exists (matching our URL), update it.
        If not, create a new one.

        Args:
            github_token: User's GitHub OAuth token
            owner: Repository owner
            repo: Repository name
            app_id: Our internal application ID (stored in DB)
            webhook_url: Full URL like https://host/api/webhooks/github
            webhook_secret: HMAC secret for signature verification

        Returns:
            Dict with webhook_id, webhook_secret, status
        """
        if not webhook_secret:
            webhook_secret = secrets.token_hex(32)

        headers = {
            "Authorization": f"Bearer {github_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        async with httpx.AsyncClient(timeout=15) as client:
            # 1. Check if webhook already exists
            existing_id = await self._find_existing_webhook(
                client, headers, owner, repo, webhook_url
            )

            if existing_id:
                # Update existing webhook
                print(f"  → Updating existing webhook #{existing_id} on {owner}/{repo}")
                result = await self._update_webhook(
                    client, headers, owner, repo, existing_id,
                    webhook_url, webhook_secret,
                )
                return {
                    "webhook_id": existing_id,
                    "webhook_secret": webhook_secret,
                    "status": "updated",
                    **result,
                }
            else:
                # Create new webhook
                print(f"  → Creating new webhook on {owner}/{repo}")
                result = await self._create_webhook(
                    client, headers, owner, repo,
                    webhook_url, webhook_secret,
                )
                return {
                    "webhook_secret": webhook_secret,
                    "status": "created",
                    **result,
                }

    async def _find_existing_webhook(
        self,
        client: httpx.AsyncClient,
        headers: dict,
        owner: str,
        repo: str,
        webhook_url: str,
    ) -> Optional[int]:
        """Check if a webhook with our URL already exists on the repo."""
        try:
            resp = await client.get(
                f"{self.GITHUB_API}/repos/{owner}/{repo}/hooks",
                headers=headers,
            )
            if resp.status_code != 200:
                print(f"  ⚠ Could not list webhooks: {resp.status_code}")
                return None

            hooks = resp.json()
            for hook in hooks:
                config = hook.get("config", {})
                if config.get("url", "").rstrip("/") == webhook_url.rstrip("/"):
                    return hook.get("id")
        except Exception as e:
            print(f"  ⚠ Error checking existing webhooks: {e}")
        return None

    async def _create_webhook(
        self,
        client: httpx.AsyncClient,
        headers: dict,
        owner: str,
        repo: str,
        webhook_url: str,
        webhook_secret: str,
    ) -> Dict[str, Any]:
        """Create a new webhook on the repository."""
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

        resp = await client.post(
            f"{self.GITHUB_API}/repos/{owner}/{repo}/hooks",
            headers=headers,
            json=payload,
        )

        if resp.status_code == 201:
            data = resp.json()
            print(f"  ✓ Webhook created: #{data.get('id')}")
            return {"webhook_id": data.get("id"), "success": True}
        elif resp.status_code == 422:
            # Hook already exists (race condition)
            print(f"  ⚠ Webhook already exists (422)")
            return {"success": True, "note": "already_exists"}
        elif resp.status_code == 404:
            print(f"  ✗ Repo not found or no admin access: {owner}/{repo}")
            return {"success": False, "error": "Repository not found or insufficient permissions"}
        elif resp.status_code == 403:
            error_data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
            error_msg = error_data.get("message", resp.text[:200])
            print(f"  ✗ Permission denied (403): {error_msg}")
            print(f"     This usually means:")
            print(f"     1. Token doesn't have 'admin:repo_hook' or 'repo' scope")
            print(f"     2. Using GitHub App token instead of OAuth token")
            print(f"     3. User doesn't have admin access to the repository")
            return {"success": False, "error": f"Permission denied: {error_msg}"}
        else:
            error = resp.text[:200]
            print(f"  ✗ Failed to create webhook: {resp.status_code} — {error}")
            return {"success": False, "error": f"GitHub API error: {resp.status_code}"}

    async def _update_webhook(
        self,
        client: httpx.AsyncClient,
        headers: dict,
        owner: str,
        repo: str,
        hook_id: int,
        webhook_url: str,
        webhook_secret: str,
    ) -> Dict[str, Any]:
        """Update an existing webhook."""
        payload = {
            "active": True,
            "events": ["push"],
            "config": {
                "url": webhook_url,
                "content_type": "json",
                "secret": webhook_secret,
                "insecure_ssl": "0",
            },
        }

        resp = await client.patch(
            f"{self.GITHUB_API}/repos/{owner}/{repo}/hooks/{hook_id}",
            headers=headers,
            json=payload,
        )

        if resp.status_code == 200:
            print(f"  ✓ Webhook updated: #{hook_id}")
            return {"success": True}
        else:
            error = resp.text[:200]
            print(f"  ✗ Failed to update webhook: {resp.status_code} — {error}")
            return {"success": False, "error": f"GitHub API error: {resp.status_code}"}


async def auto_install_webhook(app_id: str, user_id: str) -> Optional[Dict[str, Any]]:
    """
    Convenience function to auto-install a webhook for an application.
    Reads app + user data from Firestore and installs the webhook.
    
    Supports both OAuth tokens and GitHub App installations.

    Call this after a successful deployment.
    """
    import os
    from core.database.firebase import initialize_store

    db = initialize_store()

    # Get application data
    app_doc = db.collection("applications").document(app_id).get()
    if not app_doc.exists:
        print(f"  ⚠ App {app_id} not found, skipping webhook install")
        return None

    app_data = app_doc.to_dict()
    source_repo = app_data.get("sourceRepo", {})
    owner = source_repo.get("owner", "")
    repo = source_repo.get("repo", "")

    if not owner or not repo:
        print(f"  ⚠ App {app_id} has no sourceRepo, skipping webhook install")
        return None

    # Get user data
    uid = user_id or app_data.get("createdByUserId", "")
    user_doc = db.collection("users").document(uid).get()
    if not user_doc.exists:
        print(f"  ⚠ User {uid} not found, skipping webhook install")
        return None

    user_data = user_doc.to_dict()
    
    # Determine webhook URL
    base_url = (
        os.getenv("WEBHOOK_BASE_URL")
        or os.getenv("PUBLIC_API_URL")
        or os.getenv("API_URL", "http://localhost:8000")
    )
    webhook_url = f"{base_url.rstrip('/')}/api/webhooks/github"
    webhook_secret = app_data.get("webhook_secret", "")
    if not webhook_secret:
        import secrets
        webhook_secret = secrets.token_hex(32)

    print(f"\n🔗 Auto-installing webhook for {owner}/{repo}")
    print(f"   URL: {webhook_url}")

    # Try GitHub App first, fall back to OAuth token
    installation_id = user_data.get("github_app_installation_id")
    
    if installation_id:
        print(f"  → Using GitHub App (installation_id: {installation_id})")
        try:
            from core.services.github_app_service import GitHubAppService
            app_service = GitHubAppService()
            
            result = await app_service.create_webhook_for_installation(
                installation_id=installation_id,
                owner=owner,
                repo=repo,
                webhook_url=webhook_url,
                webhook_secret=webhook_secret,
            )
            
            if result.get("success"):
                # Store webhook info
                db.collection("applications").document(app_id).update({
                    "webhook_secret": webhook_secret,
                    "webhook_installed": True,
                    "webhook_id": result.get("webhook_id"),
                    "webhook_method": "github_app",
                })
                print(f"   Result: created via GitHub App")
                return {**result, "status": "created", "webhook_secret": webhook_secret}
            else:
                print(f"   GitHub App webhook creation failed: {result.get('error')}")
                # Fall through to OAuth method
        except Exception as e:
            print(f"   GitHub App error: {e}")
            # Fall through to OAuth method
    
    # Fall back to OAuth token method
    github_token = (
        user_data.get("github_access_token")
        or user_data.get("githubAccessToken")
    )

    if not github_token:
        print(f"  ⚠ User {uid} has no GitHub token or App installation, skipping webhook install")
        return None

    print(f"  → Using OAuth token")
    
    # Debug: Check token scopes
    print(f"  → Checking GitHub token scopes...")
    try:
        import httpx
        async with httpx.AsyncClient(timeout=10) as client:
            scope_resp = await client.get(
                "https://api.github.com/user",
                headers={
                    "Authorization": f"Bearer {github_token}",
                    "Accept": "application/vnd.github+json",
                }
            )
            if scope_resp.status_code == 200:
                scopes = scope_resp.headers.get("X-OAuth-Scopes", "")
                print(f"  → Token scopes: {scopes}")
                if "repo" not in scopes and "admin:repo_hook" not in scopes:
                    print(f"  ⚠ WARNING: Token missing 'repo' or 'admin:repo_hook' scope!")
                    print(f"     User needs to re-authenticate to grant webhook permissions")
            else:
                print(f"  ⚠ Could not verify token scopes: {scope_resp.status_code}")
    except Exception as e:
        print(f"  ⚠ Error checking token scopes: {e}")

    installer = GitHubWebhookInstaller()
    result = await installer.ensure_webhook(
        github_token=github_token,
        owner=owner,
        repo=repo,
        app_id=app_id,
        webhook_url=webhook_url,
        webhook_secret=webhook_secret or None,
    )

    # Store the webhook secret in the app document
    if result.get("webhook_secret"):
        db.collection("applications").document(app_id).update({
            "webhook_secret": result["webhook_secret"],
            "webhook_installed": True,
            "webhook_id": result.get("webhook_id"),
            "webhook_method": "oauth_token",
        })

    print(f"   Result: {result.get('status', 'unknown')}")
    return result
