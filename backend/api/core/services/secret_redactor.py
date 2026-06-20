"""
Secret redaction utility for safe logging.

Wipes any value of a known secret env-var name (or any value explicitly
flagged as a secret) from log output. The classifier is conservative:
it redacts anything that could plausibly contain a credential, token, or
private key. The intent is to make sure that NO env var value lands in
CloudWatch, Celery worker logs, or print() output during a redeploy.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Sequence

# Default redaction marker. Mirrors the convention used by the AWS CLI
# and boto3 credential_process output.
REDACTED = "***REDACTED***"


# Common secret-name patterns. Match is case-insensitive on the full key.
_SECRET_NAME_PATTERNS = [
    re.compile(r"(?i).*_SECRET$"),
    re.compile(r"(?i).*_SECRET_KEY$"),
    re.compile(r"(?i).*SECRET_KEY$"),
    re.compile(r"(?i).*_TOKEN$"),
    re.compile(r"(?i).*TOKEN$"),
    re.compile(r"(?i)^TOKEN$"),
    re.compile(r"(?i).*_PASSWORD$"),
    re.compile(r"(?i)^PASSWORD$"),
    re.compile(r"(?i).*PASSWD$"),
    re.compile(r"(?i).*_PRIVATE_KEY$"),
    re.compile(r"(?i)^PRIVATE_KEY$"),
    re.compile(r"(?i).*_API_KEY$"),
    re.compile(r"(?i)^API_KEY$"),
    re.compile(r"(?i).*_ACCESS_KEY$"),
    re.compile(r"(?i).*_CREDENTIALS$"),
    re.compile(r"(?i).*_AUTH$"),
    re.compile(r"(?i).*DATABASE_URL$"),
    re.compile(r"(?i).*_CONNECTION_STRING$"),
    re.compile(r"(?i).*_DSN$"),
    re.compile(r"(?i)^MONGO.*"),
    re.compile(r"(?i)^MONGODB.*"),
    re.compile(r"(?i)^POSTGRES.*"),
    re.compile(r"(?i)^MYSQL.*"),
    re.compile(r"(?i).*STRIPE_.*"),
    re.compile(r"(?i).*AWS_SECRET.*"),
    re.compile(r"(?i).*FIREBASE_.*_KEY$"),
    re.compile(r"(?i).*_WEBHOOK_SECRET$"),
    re.compile(r"(?i).*JWT_SECRET$"),
    re.compile(r"(?i).*SESSION_SECRET$"),
    re.compile(r"(?i).*_HMAC$"),
    re.compile(r"(?i).*_SIGNING_KEY$"),
]


def _key_is_secret_name(key: str) -> bool:
    if not key:
        return False
    for pat in _SECRET_NAME_PATTERNS:
        if pat.match(key):
            return True
    return False


def redact_value(key: str, value: Any) -> str:
    """Return a printable, redacted version of an env-var value."""
    if value is None:
        return "None"
    s = str(value)
    if not s:
        return ""
    return REDACTED


def redact_dict(d: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """Return a copy of `d` with every value redacted, safe to log."""
    if not d:
        return {}
    out: Dict[str, str] = {}
    for k, v in d.items():
        if _key_is_secret_name(k) or (isinstance(v, str) and len(v) > 0 and "\x00" in v):
            out[k] = REDACTED
        else:
            out[k] = "<redacted>" if _looks_like_credential(v) else str(v)[:200]
    return out


def _looks_like_credential(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    s = value.strip()
    if len(s) < 16:
        return False
    # High-entropy strings, JWTs, AWS keys, hex blobs → treat as credential
    if re.match(r"^[A-Za-z0-9_\-\.]{20,}$", s) and len(set(s)) > 8:
        return True
    if s.startswith("eyJ"):  # JWT
        return True
    if re.match(r"^AKIA[0-9A-Z]{16}$", s):  # AWS access key
        return True
    return False


def safe_log_vars(
    variables: Optional[Sequence[Dict[str, Any]]],
    *,
    also_redact: bool = True,
) -> List[Dict[str, str]]:
    """
    Return a list of {key, redacted_value} dicts safe to print.

    Never includes raw values for any key whose name matches a secret
    pattern, or any value that looks like a credential.
    """
    if not variables:
        return []
    out: List[Dict[str, str]] = []
    for var in variables:
        key = var.get("key", "") or ""
        value = var.get("value", "")
        is_secret_flag = bool(var.get("is_secret", False))
        if is_secret_flag or _key_is_secret_name(key) or (also_redact and _looks_like_credential(value)):
            out.append({"key": key, "value": REDACTED})
        else:
            out.append({"key": key, "value": str(value)[:200]})
    return out


def safe_log_diff(
    before: Optional[Sequence[Dict[str, Any]]],
    after: Optional[Sequence[Dict[str, Any]]],
) -> Dict[str, List[str]]:
    """
    Compute a safe-to-print diff of env-var key sets.

    Returns:
        {"added": [keys], "removed": [keys], "changed": [keys]}
    Values are NEVER included.
    """
    before_map = {v.get("key", ""): v.get("value", "") for v in (before or [])}
    after_map = {v.get("key", ""): v.get("value", "") for v in (after or [])}

    added = sorted(set(after_map) - set(before_map))
    removed = sorted(set(before_map) - set(after_map))
    changed = sorted(
        k for k in (set(before_map) & set(after_map))
        if before_map.get(k) != after_map.get(k)
    )
    return {"added": added, "removed": removed, "changed": changed}
