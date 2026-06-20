"""Cost Threshold Service for managing user cost preferences."""

from typing import Optional, Dict, Any
from datetime import datetime
import os


class CostThresholdService:
    """Manages cost threshold configuration and approval gates."""

    def __init__(self, firestore_client=None):
        """
        Initialize cost threshold service.

        Args:
            firestore_client: Firebase Firestore client for persistence
        """
        self.firestore = firestore_client
        self.default_threshold = float(os.getenv("DEFAULT_COST_THRESHOLD_USD", "100.0"))

    async def get_user_cost_threshold(
        self,
        user_id: str,
        tenant_id: Optional[str] = None
    ) -> float:
        """
        Get cost threshold for a user.

        Args:
            user_id: User identifier
            tenant_id: Optional tenant identifier for multi-tenant isolation

        Returns:
            Cost threshold in USD
        """
        if not self.firestore:
            return self.default_threshold

        try:
            # Fetch user document from Firestore
            user_ref = self.firestore.collection('users').document(user_id)
            user_doc = user_ref.get()

            if user_doc.exists:
                user_data = user_doc.to_dict()
                deployment_prefs = user_data.get('deployment_preferences', {})
                threshold = deployment_prefs.get('cost_threshold_alert', self.default_threshold)
                return float(threshold)

            return self.default_threshold

        except Exception as e:
            # Log error and return default threshold
            print(f"Error fetching cost threshold for user {user_id}: {e}")
            return self.default_threshold

    async def set_user_cost_threshold(
        self,
        user_id: str,
        threshold: float,
        tenant_id: Optional[str] = None
    ) -> bool:
        """
        Set cost threshold for a user.

        Args:
            user_id: User identifier
            threshold: Cost threshold in USD (must be positive)
            tenant_id: Optional tenant identifier for multi-tenant isolation

        Returns:
            True if successful, False otherwise

        Raises:
            ValueError: If threshold is negative
        """
        if threshold < 0:
            raise ValueError("Cost threshold must be non-negative")

        if not self.firestore:
            return False

        try:
            # Update user document in Firestore
            user_ref = self.firestore.collection('users').document(user_id)
            user_ref.update({
                'deployment_preferences.cost_threshold_alert': threshold,
                'updated_at': datetime.utcnow()
            })
            return True

        except Exception as e:
            print(f"Error setting cost threshold for user {user_id}: {e}")
            return False

    async def check_approval_required(
        self,
        user_id: str,
        estimated_cost: float,
        tenant_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Check if user approval is required for deployment.

        Args:
            user_id: User identifier
            estimated_cost: Estimated monthly cost in USD
            tenant_id: Optional tenant identifier

        Returns:
            Dict containing:
            - approval_required: bool
            - threshold: float
            - estimated_cost: float
            - message: str
        """
        threshold = await self.get_user_cost_threshold(user_id, tenant_id)

        approval_required = estimated_cost > threshold

        return {
            "approval_required": approval_required,
            "threshold": threshold,
            "estimated_cost": estimated_cost,
            "message": (
                f"Approval required: cost ${estimated_cost:.2f} exceeds threshold ${threshold:.2f}"
                if approval_required
                else f"Auto-approved: cost ${estimated_cost:.2f} within threshold ${threshold:.2f}"
            )
        }

    async def record_approval_decision(
        self,
        deployment_id: str,
        user_id: str,
        approved: bool,
        estimated_cost: float,
        threshold: float,
        tenant_id: Optional[str] = None
    ) -> bool:
        """
        Record user's approval decision for audit purposes.

        Args:
            deployment_id: Deployment identifier
            user_id: User who made the decision
            approved: Whether deployment was approved
            estimated_cost: Estimated cost that was presented
            threshold: Threshold at time of decision
            tenant_id: Optional tenant identifier

        Returns:
            True if recorded successfully
        """
        if not self.firestore:
            return False

        try:
            # Create approval record in Firestore
            approval_ref = self.firestore.collection('approval_decisions').document()
            approval_ref.set({
                'deployment_id': deployment_id,
                'user_id': user_id,
                'tenant_id': tenant_id,
                'approved': approved,
                'estimated_cost': estimated_cost,
                'threshold': threshold,
                'decided_at': datetime.utcnow(),
                'decision_type': 'cost_threshold'
            })
            return True

        except Exception as e:
            print(f"Error recording approval decision: {e}")
            return False

    def get_default_threshold(self) -> float:
        """
        Get the default cost threshold.

        Returns:
            Default threshold in USD
        """
        return self.default_threshold

    async def get_auto_approve_setting(
        self,
        user_id: str,
        tenant_id: Optional[str] = None
    ) -> bool:
        """
        Check if user has auto-approve enabled for low-cost deployments.

        Args:
            user_id: User identifier
            tenant_id: Optional tenant identifier

        Returns:
            True if auto-approve is enabled
        """
        if not self.firestore:
            return False

        try:
            user_ref = self.firestore.collection('users').document(user_id)
            user_doc = user_ref.get()

            if user_doc.exists:
                user_data = user_doc.to_dict()
                deployment_prefs = user_data.get('deployment_preferences', {})
                return deployment_prefs.get('auto_approve_low_cost', False)

            return False

        except Exception as e:
            print(f"Error fetching auto-approve setting for user {user_id}: {e}")
            return False
