"""
GitHub Webhook Routes — Receives push events and triggers build-only pipeline.

Flow:
  1. GitHub sends POST /api/webhooks/github with HMAC-SHA256 signature
  2. We verify the signature against the app's webhook secret
  3. Match the repo to a registered application in Firestore
  4. Trigger build pipeline as a background task (no AI agents)
  5. Return 200 immediately so GitHub doesn't time out
"""

import hashlib
import hmac
import json
import asyncio
import traceback
from typing import Optional
from fastapi import APIRouter, Request, HTTPException, BackgroundTasks, status

webhooks_router = APIRouter()


def _verify_github_signature(payload_body: bytes, signature: str, secret: str) -> bool:
    """
    Verify the GitHub webhook HMAC-SHA256 signature.
    
    GitHub sends the signature in the X-Hub-Signature-256 header as:
        sha256=<hex_digest>
    """
    if not signature or not signature.startswith("sha256="):
        return False
    
    expected = hmac.new(
        secret.encode("utf-8"),
        payload_body,
        hashlib.sha256,
    ).hexdigest()
    
    received = signature.removeprefix("sha256=")
    return hmac.compare_digest(expected, received)


async def _find_app_by_repo(owner: str, repo: str, branch: str) -> Optional[dict]:
    """
    Look up an application in Firestore that matches the pushed repository.
    
    Apps store their repo info as:
        sourceRepo: { owner: "user", repo: "my-app", branch: "main" }
    """
    from core.database.firebase import initialize_store
    
    db = initialize_store()
    apps_ref = db.collection("applications")
    
    # Query all apps — Firestore doesn't support nested field equality queries well,
    # so we fetch all and filter in memory (apps count is small, typically < 100)
    all_apps = apps_ref.stream()
    
    print(f"  🔍 Looking for app matching: {owner}/{repo} (branch: {branch})")
    
    for app_doc in all_apps:
        app_data = app_doc.to_dict()
        source_repo = app_data.get("sourceRepo", {})
        
        app_owner = source_repo.get("owner", "")
        app_repo = source_repo.get("repo", "")
        app_branch = source_repo.get("branch", "main")
        
        print(f"    → Checking app {app_doc.id}: {app_owner}/{app_repo} (branch: {app_branch})")
        
        if (
            app_owner.lower() == owner.lower()
            and app_repo.lower() == repo.lower()
            and app_branch.lower() == branch.lower()
        ):
            print(f"    ✓ Match found!")
            return {"id": app_doc.id, **app_data}
    
    print(f"    ✗ No match found among all apps")
    return None


async def _trigger_build_pipeline(
    app_id: str,
    app_data: dict,
    commit_sha: str,
    commit_message: str,
    branch: str,
    pusher: str,
):
    """
    Background task: run the build-only pipeline for a webhook push.
    """
    try:
        print(f"\n🔨 Build pipeline starting for {app_id} ({commit_sha[:8]})")
        from core.services.webhook_build_service import WebhookBuildService
        
        service = WebhookBuildService()
        result = await service.run_build_pipeline(
            app_id=app_id,
            app_data=app_data,
            commit_sha=commit_sha,
            commit_message=commit_message,
            branch=branch,
            pusher=pusher,
        )
        print(f"✓ Build pipeline completed: {result.get('status', 'unknown')}")
    except Exception as e:
        print(f"✗ Build pipeline FAILED with exception:")
        traceback.print_exc()


@webhooks_router.post("/github")
async def github_webhook(request: Request, background_tasks: BackgroundTasks):
    """
    Receive GitHub push webhook events and trigger build pipeline.
    
    Headers expected:
        X-GitHub-Event: push
        X-Hub-Signature-256: sha256=<hex>
        X-GitHub-Delivery: <uuid>
    """
    # ── 1. Read raw body for signature verification ──────────────────────
    body = await request.body()
    
    event_type = request.headers.get("X-GitHub-Event", "")
    signature = request.headers.get("X-Hub-Signature-256", "")
    delivery_id = request.headers.get("X-GitHub-Delivery", "")
    
    print(f"\n{'='*60}")
    print(f"  🔔 GitHub Webhook Received")
    print(f"  Event: {event_type}")
    print(f"  Delivery: {delivery_id}")
    print(f"  Signature present: {bool(signature)}")
    print(f"{'='*60}")
    
    # Only handle push events
    if event_type == "ping":
        print(f"  → Ping event — responding with pong")
        return {"status": "pong", "message": "Webhook configured successfully"}
    
    if event_type != "push":
        print(f"  → Ignoring event type: {event_type}")
        return {"status": "ignored", "reason": f"Event type '{event_type}' not handled"}
    
    # ── 2. Parse payload ─────────────────────────────────────────────────
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        print(f"  ✗ Invalid JSON payload")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON payload",
        )
    
    # Extract key fields from GitHub push event
    ref = payload.get("ref", "")  # e.g. "refs/heads/main"
    branch = ref.replace("refs/heads/", "") if ref.startswith("refs/heads/") else ref
    
    repo_data = payload.get("repository", {})
    owner = repo_data.get("owner", {}).get("login", "") or repo_data.get("owner", {}).get("name", "")
    repo_name = repo_data.get("name", "")
    
    # Get the head commit info
    head_commit = payload.get("head_commit", {})
    commit_sha = head_commit.get("id", payload.get("after", ""))
    commit_message = (head_commit.get("message", "") or "")[:200]  # Truncate
    
    pusher = payload.get("pusher", {}).get("name", "unknown")
    
    # Skip branch deletion events (after == 0000...)
    if payload.get("deleted", False):
        print(f"  → Ignoring branch deletion event")
        return {"status": "ignored", "reason": "Branch deletion event"}
    
    print(f"  Repo: {owner}/{repo_name}")
    print(f"  Branch: {branch}")
    print(f"  Commit: {commit_sha[:8] if commit_sha else 'N/A'}...")
    print(f"  Message: {commit_message}")
    print(f"  Pusher: {pusher}")
    
    # ── 3. Find matching application ─────────────────────────────────────
    app = await _find_app_by_repo(owner, repo_name, branch)
    
    if not app:
        print(f"  ⚠ No application found for {owner}/{repo_name} (branch: {branch})")
        return {
            "status": "ignored",
            "reason": f"No application registered for {owner}/{repo_name}:{branch}",
        }
    
    app_id = app["id"]
    print(f"  ✓ Matched application: {app_id} (name: {app.get('name', 'unknown')})")
    
    # ── 4. Verify webhook signature ──────────────────────────────────────
    webhook_secret = app.get("webhook_secret", "")
    
    if webhook_secret:
        if not _verify_github_signature(body, signature, webhook_secret):
            print(f"  ✗ Invalid webhook signature")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid webhook signature",
            )
        print(f"  ✓ Webhook signature verified")
    else:
        print(f"  ⚠ No webhook secret configured — skipping signature verification")
    
    # ── 5. Check if app has a successful deployment to rebuild against ───
    # Check multiple field names for the last deployment ID
    last_dep = (
        app.get("last_deployment_id")
        or app.get("lastDeploymentId")
        or app.get("deployment_id")
    )
    
    if not last_dep:
        # Also check if there's ANY deployment for this app in Firestore
        try:
            from core.database.firebase import initialize_store
            db = initialize_store()
            deps = list(
                db.collection("deployments")
                .where("app_id", "==", app_id)
                .where("status", "in", ["succeeded", "completed"])
                .limit(1)
                .stream()
            )
            if deps:
                last_dep = deps[0].id
                print(f"  → Found deployment in Firestore: {last_dep[:8]}...")
            else:
                print(f"  ⚠ App has no previous successful deployment")
                print(f"     App fields: {list(app.keys())}")
                return {
                    "status": "ignored",
                    "reason": "App has no previous deployment. Deploy manually first.",
                }
        except Exception as e:
            print(f"  ⚠ Error checking deployments: {e}")
            return {
                "status": "ignored",
                "reason": "Could not verify previous deployment.",
            }
    
    print(f"  ✓ Previous deployment found: {str(last_dep)[:8]}...")
    
    # ── 6. Trigger build pipeline in background ──────────────────────────
    print(f"  → Triggering build pipeline for {owner}/{repo_name}@{commit_sha[:8]}")
    
    # Use asyncio.create_task instead of background_tasks for async functions
    # FastAPI BackgroundTasks can handle async, but create_task is more reliable
    asyncio.create_task(
        _trigger_build_pipeline(
            app_id=app_id,
            app_data=app,
            commit_sha=commit_sha,
            commit_message=commit_message,
            branch=branch,
            pusher=pusher,
        )
    )
    
    return {
        "status": "accepted",
        "app_id": app_id,
        "commit": commit_sha[:8],
        "message": "Build pipeline triggered",
    }


@webhooks_router.get("/github/info/{app_id}")
async def get_webhook_info(app_id: str, request: Request):
    """
    Get webhook configuration info for an application.
    Returns the webhook URL and instructions for setting up in GitHub.
    """
    from core.database.firebase import initialize_store
    import secrets
    
    # Auth check — support both cookie and Bearer token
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
    
    db = initialize_store()
    app_doc = db.collection("applications").document(app_id).get()
    
    if not app_doc.exists:
        raise HTTPException(status_code=404, detail="Application not found")
    
    app_data = app_doc.to_dict()
    
    # Verify ownership
    if app_data.get("userId") != uid and app_data.get("user_id") != uid and app_data.get("createdByUserId") != uid:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    # Generate webhook secret if not exists
    webhook_secret = app_data.get("webhook_secret")
    if not webhook_secret:
        webhook_secret = secrets.token_hex(32)
        db.collection("applications").document(app_id).update({
            "webhook_secret": webhook_secret,
        })
    
    # Build webhook URL — use the request host, which works with ngrok
    api_host = request.headers.get("host", "localhost:8000")
    scheme = "https" if "ngrok" in api_host or request.url.scheme == "https" else "http"
    webhook_url = f"{scheme}://{api_host}/api/webhooks/github"
    
    source_repo = app_data.get("sourceRepo", {})
    
    return {
        "webhook_url": webhook_url,
        "webhook_secret": webhook_secret,
        "content_type": "application/json",
        "events": ["push"],
        "repo": f"{source_repo.get('owner', '')}/{source_repo.get('repo', '')}",
        "branch": source_repo.get("branch", "main"),
        "webhook_installed": app_data.get("webhook_installed", False),
        "instructions": [
            f"1. Go to https://github.com/{source_repo.get('owner', '')}/{source_repo.get('repo', '')}/settings/hooks",
            f"2. Click 'Add webhook'",
            f"3. Set Payload URL to: {webhook_url}",
            f"4. Set Content type to: application/json",
            f"5. Set Secret to the webhook secret shown above",
            f"6. Select 'Just the push event'",
            f"7. Click 'Add webhook'",
        ],
    }


@webhooks_router.post("/github/install/{app_id}")
async def install_webhook(app_id: str, request: Request):
    """
    Automatically install a GitHub webhook on the repository.
    Uses the user's GitHub OAuth token to create the webhook via GitHub API.
    No need to manually configure it in GitHub Settings.
    """
    # Auth check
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
    
    try:
        from core.services.github_webhook_installer import auto_install_webhook
        
        result = await auto_install_webhook(app_id=app_id, user_id=uid)
        
        if result and result.get("success", result.get("status") in ("created", "updated")):
            return {
                "success": True,
                "status": result.get("status", "installed"),
                "message": "Webhook installed successfully. Future pushes will auto-trigger builds.",
            }
        else:
            return {
                "success": False,
                "error": result.get("error", "Unknown error") if result else "Could not install webhook",
                "message": "Failed to install webhook. Make sure your GitHub account has admin access to the repository.",
            }
    except Exception as e:
        print(f"✗ Webhook install failed: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"Failed to install webhook: {str(e)}",
        )
