"""Optional AWS STS session manager with credential caching."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import logging
from typing import Optional

import boto3

from core.feature_flags import get_feature_flags

logger = logging.getLogger(__name__)

# Global singleton instance
_session_manager_instance: Optional["SessionManager"] = None


def get_session_manager() -> "SessionManager":
    """Get the global SessionManager singleton instance."""
    global _session_manager_instance
    if _session_manager_instance is None:
        _session_manager_instance = SessionManager()
    return _session_manager_instance


class SessionManager:
    """Central session manager for direct and assumed AWS sessions."""

    def __init__(self) -> None:
        self.flags = get_feature_flags()
        self._cache: dict[str, tuple[datetime, boto3.Session]] = {}

    def get_session(
        self,
        *,
        account_id: Optional[str] = None,
        role_arn: Optional[str] = None,
        session_name: str = "devops-ai-agent",
        region_name: Optional[str] = None,
    ) -> boto3.Session:
        """Return a boto3 session, assuming role only when the feature is enabled."""
        if not self.flags.enable_sts_assume_role:
            return boto3.Session(region_name=region_name)

        role_to_assume = role_arn
        if not role_to_assume and account_id:
            role_to_assume = f"arn:aws:iam::{account_id}:role/OrganizationAccountAccessRole"

        if not role_to_assume:
            return boto3.Session(region_name=region_name)

        # Short-circuit: if the calling identity already lives in the target
        # account, AssumeRole is unnecessary and will fail outright when the
        # caller is the root user ("Roles may not be assumed by root accounts").
        if account_id:
            try:
                caller_account = boto3.client("sts", region_name=region_name).get_caller_identity()["Account"]
                if caller_account == account_id:
                    logger.info(
                        "Caller already in target account %s; skipping AssumeRole",
                        account_id,
                    )
                    return boto3.Session(region_name=region_name)
            except Exception as exc:  # noqa: BLE001 - non-fatal best-effort check
                logger.debug("Caller-identity check failed; proceeding with AssumeRole: %s", exc)

        cache_key = f"{role_to_assume}:{session_name}:{region_name or ''}"
        cached = self._cache.get(cache_key)
        now = datetime.now(timezone.utc)
        if cached and cached[0] > now + timedelta(minutes=5):
            return cached[1]

        sts = boto3.client("sts", region_name=region_name)
        response = sts.assume_role(
            RoleArn=role_to_assume,
            RoleSessionName=session_name,
            DurationSeconds=3600,
        )
        creds = response["Credentials"]
        session = boto3.Session(
            aws_access_key_id=creds["AccessKeyId"],
            aws_secret_access_key=creds["SecretAccessKey"],
            aws_session_token=creds["SessionToken"],
            region_name=region_name,
        )
        self._cache[cache_key] = (creds["Expiration"], session)
        logger.info("Assumed AWS role via SessionManager: %s", role_to_assume)
        return session
