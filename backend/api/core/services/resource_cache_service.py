"""
Resource Cache Service - Firestore-backed cache for tenant AWS resource inventories.

Stores scanned resources and cost estimates so admin panel reads are instant.
Background Celery tasks refresh the cache; admin routes read from it.
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional


class ResourceCacheService:
    """Manages Firestore-cached resource inventories for tenants."""

    CACHE_COLLECTION = "tenant_resource_cache"
    CACHE_TTL_MINUTES = 30  # Consider cache stale after 30 minutes

    def __init__(self):
        from core.database.firebase import initialize_store
        self.db = initialize_store()

    # ── Read operations ────────────────────────────────────────────────

    def get_tenant_cache(self, user_id: str) -> Optional[Dict]:
        """
        Get cached resources for a tenant.

        Returns:
            Cached data dict or None if no cache exists.
            Includes 'scanned_at', 'scan_status', 'costs', 'resources'.
        """
        doc = self.db.collection(self.CACHE_COLLECTION).document(user_id).get()
        if doc.exists:
            return doc.to_dict()
        return None

    def is_cache_stale(self, user_id: str) -> bool:
        """Check if cached data is older than TTL."""
        cache = self.get_tenant_cache(user_id)
        if not cache:
            return True
        scanned_at = cache.get("scanned_at")
        if not scanned_at:
            return True
        # Parse ISO timestamp
        try:
            scanned_time = datetime.fromisoformat(scanned_at.replace("Z", "+00:00"))
            age = datetime.utcnow() - scanned_time.replace(tzinfo=None)
            return age > timedelta(minutes=self.CACHE_TTL_MINUTES)
        except Exception:
            return True

    def get_all_tenant_caches(self) -> List[Dict]:
        """Get all tenant caches (for global summary)."""
        docs = self.db.collection(self.CACHE_COLLECTION).stream()
        caches = []
        for doc in docs:
            data = doc.to_dict()
            data["user_id"] = doc.id
            caches.append(data)
        return caches

    def get_global_summary_from_cache(self) -> Dict:
        """
        Aggregate global summary from cached tenant data.

        Returns:
            Global stats dict with totals across all tenants.
        """
        caches = self.get_all_tenant_caches()

        total_tenants = len(caches)
        total_monthly_cost = 0.0
        resource_counts = {
            "s3_buckets": 0,
            "cloudfront_distributions": 0,
            "ec2_instances": 0,
            "rds_databases": 0,
            "lambda_functions": 0,
            "ecs_clusters": 0,
            "ecs_services": 0,
            "ecr_repositories": 0,
            "load_balancers": 0,
        }
        cost_by_tenant = []

        for cache in caches:
            resources = cache.get("resources", {})
            costs = cache.get("costs", {})

            # Aggregate resource counts
            for key in resource_counts:
                resource_counts[key] += len(resources.get(key, []))

            # Aggregate costs
            tenant_cost = costs.get("total_monthly_cost", 0)
            total_monthly_cost += tenant_cost

            cost_by_tenant.append({
                "user_id": cache.get("user_id"),
                "email": cache.get("email"),
                "cost": tenant_cost,
            })

        cost_by_tenant.sort(key=lambda x: x["cost"], reverse=True)

        return {
            "total_tenants": total_tenants,
            "resources": resource_counts,
            "total_cost_monthly": round(total_monthly_cost, 2),
            "cost_by_tenant": cost_by_tenant[:10],
            "generated_at": datetime.utcnow().isoformat(),
            "from_cache": True,
        }

    # ── Write operations ────────────────────────────────────────────────

    def set_scan_pending(self, user_id: str, task_id: str):
        """Mark that a scan is in progress for this tenant."""
        self.db.collection(self.CACHE_COLLECTION).document(user_id).set({
            "scan_status": "running",
            "scan_task_id": task_id,
            "scan_started_at": datetime.utcnow().isoformat(),
        }, merge=True)

    def update_tenant_cache(
        self,
        user_id: str,
        resources: Dict,
        costs: Dict,
        email: Optional[str] = None,
        aws_account_id: Optional[str] = None,
    ):
        """Write scanned resources and costs to cache."""
        self.db.collection(self.CACHE_COLLECTION).document(user_id).set({
            "resources": resources,
            "costs": costs,
            "scanned_at": datetime.utcnow().isoformat(),
            "scan_status": "completed",
            "email": email,
            "aws_account_id": aws_account_id,
        }, merge=True)

    def set_scan_failed(self, user_id: str, error: str):
        """Mark scan as failed."""
        self.db.collection(self.CACHE_COLLECTION).document(user_id).set({
            "scan_status": "failed",
            "scan_error": error,
            "scan_failed_at": datetime.utcnow().isoformat(),
        }, merge=True)

    def delete_tenant_cache(self, user_id: str):
        """Remove cache entry (e.g. after tenant cleanup)."""
        self.db.collection(self.CACHE_COLLECTION).document(user_id).delete()

    # ── Task status helpers ────────────────────────────────────────────

    def get_task_status(self, user_id: str) -> Dict:
        """Get current scan task status for a tenant."""
        cache = self.get_tenant_cache(user_id)
        if not cache:
            return {"status": "never_scanned", "task_id": None}
        return {
            "status": cache.get("scan_status", "unknown"),
            "task_id": cache.get("scan_task_id"),
            "scanned_at": cache.get("scanned_at"),
            "error": cache.get("scan_error"),
        }
