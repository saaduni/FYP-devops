"""
Secrets Manager Service

This module manages sensitive configuration data including JWT signing keys,
API keys, and other credentials. Implements key rotation and secure storage.
"""

import os
import json
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from pathlib import Path
import hashlib


class SecretsManager:
    """
    Manages sensitive secrets with rotation support and secure storage.
    
    Features:
    - Load secrets from environment variables
    - Secure in-memory storage
    - JWT key rotation with backward compatibility
    - Secret redaction in logs and errors
    """
    
    def __init__(self):
        self._secrets: Dict[str, Any] = {}
        self._key_rotation_info: Dict[str, datetime] = {}
        self._load_secrets()
        
    def _load_secrets(self):
        """Load secrets from environment variables into secure in-memory storage."""
        # JWT signing keys
        self._secrets["jwt_secret_key"] = os.getenv("JWT_SECRET_KEY")
        self._secrets["jwt_algorithm"] = os.getenv("JWT_ALGORITHM", "HS256")
        
        # Previous JWT key for rotation backward compatibility
        self._secrets["jwt_secret_key_previous"] = os.getenv("JWT_SECRET_KEY_PREVIOUS")
        
        # Key rotation timestamp
        rotation_date_str = os.getenv("JWT_KEY_ROTATION_DATE")
        if rotation_date_str:
            try:
                self._key_rotation_info["jwt_key_rotated_at"] = datetime.fromisoformat(rotation_date_str)
            except ValueError:
                self._key_rotation_info["jwt_key_rotated_at"] = None
        
        # Database credentials (if needed)
        self._secrets["db_password"] = os.getenv("DB_PASSWORD")
        
        # API keys
        self._secrets["aws_access_key"] = os.getenv("AWS_ACCESS_KEY_ID")
        self._secrets["aws_secret_key"] = os.getenv("AWS_SECRET_ACCESS_KEY")
        
        # Validate required secrets
        if not self._secrets["jwt_secret_key"]:
            raise ValueError("JWT_SECRET_KEY environment variable is required")
    
    def get_jwt_secret_key(self) -> str:
        """
        Get the current JWT signing key.
        
        Returns:
            Current JWT secret key
        """
        return self._secrets["jwt_secret_key"]
    
    def get_jwt_algorithm(self) -> str:
        """
        Get the JWT algorithm.
        
        Returns:
            JWT algorithm (default: HS256)
        """
        return self._secrets["jwt_algorithm"]
    
    def get_jwt_previous_key(self) -> Optional[str]:
        """
        Get the previous JWT signing key for backward compatibility.
        
        Returns:
            Previous JWT secret key or None if not set
        """
        return self._secrets.get("jwt_secret_key_previous")
    
    def should_rotate_jwt_key(self) -> bool:
        """
        Check if JWT key should be rotated (90-day rotation policy).
        
        Returns:
            True if key should be rotated, False otherwise
        """
        rotation_date = self._key_rotation_info.get("jwt_key_rotated_at")
        if not rotation_date:
            # No rotation date set, assume key is old and should be rotated
            return True
        
        # Check if 90 days have passed since last rotation
        days_since_rotation = (datetime.now() - rotation_date).days
        return days_since_rotation >= 90
    
    def is_in_rotation_grace_period(self) -> bool:
        """
        Check if we're in the 24-hour grace period after key rotation.
        
        During this period, both old and new keys are accepted for
        backward compatibility.
        
        Returns:
            True if in grace period, False otherwise
        """
        rotation_date = self._key_rotation_info.get("jwt_key_rotated_at")
        if not rotation_date:
            return False
        
        hours_since_rotation = (datetime.now() - rotation_date).total_seconds() / 3600
        return hours_since_rotation <= 24
    
    def rotate_jwt_key(self, new_key: str):
        """
        Rotate JWT signing key with backward compatibility.
        
        The current key becomes the previous key, and the new key
        becomes the current key. Both keys are valid for 24 hours.
        
        Args:
            new_key: New JWT signing key
        """
        # Move current key to previous
        self._secrets["jwt_secret_key_previous"] = self._secrets["jwt_secret_key"]
        
        # Set new key as current
        self._secrets["jwt_secret_key"] = new_key
        
        # Record rotation timestamp
        self._key_rotation_info["jwt_key_rotated_at"] = datetime.now()
        
        # Note: In production, you should also update environment variables
        # or secrets manager (AWS Secrets Manager, HashiCorp Vault, etc.)
    
    def get_secret(self, key: str) -> Optional[str]:
        """
        Get a secret by key.
        
        Args:
            key: Secret key name
            
        Returns:
            Secret value or None if not found
        """
        return self._secrets.get(key)
    
    def redact_secret(self, text: str) -> str:
        """
        Redact secrets from text for safe logging.
        
        Replaces any secret values found in the text with [REDACTED].
        
        Args:
            text: Text that may contain secrets
            
        Returns:
            Text with secrets redacted
        """
        redacted_text = text
        
        # Redact all secrets
        for key, value in self._secrets.items():
            if value and isinstance(value, str) and len(value) > 0:
                # Replace the secret with [REDACTED]
                redacted_text = redacted_text.replace(value, "[REDACTED]")
        
        return redacted_text
    
    def mask_secret(self, secret: str, visible_chars: int = 4) -> str:
        """
        Mask a secret showing only the last few characters.
        
        Useful for displaying partial secrets for verification.
        
        Args:
            secret: Secret to mask
            visible_chars: Number of characters to show at the end
            
        Returns:
            Masked secret (e.g., "****abc123")
        """
        if not secret or len(secret) <= visible_chars:
            return "****"
        
        return "*" * (len(secret) - visible_chars) + secret[-visible_chars:]
    
    def get_environment_type(self) -> str:
        """
        Get the current environment type.
        
        Returns:
            Environment type (development, staging, production)
        """
        return os.getenv("ENVIRONMENT", "development").lower()
    
    def is_production(self) -> bool:
        """
        Check if running in production environment.
        
        Returns:
            True if production, False otherwise
        """
        return self.get_environment_type() == "production"
    
    def validate_secrets(self) -> Dict[str, bool]:
        """
        Validate that all required secrets are present.
        
        Returns:
            Dictionary with validation results for each secret
        """
        validation = {
            "jwt_secret_key": bool(self._secrets.get("jwt_secret_key")),
            "jwt_algorithm": bool(self._secrets.get("jwt_algorithm")),
        }
        
        # In production, validate additional secrets
        if self.is_production():
            validation["aws_access_key"] = bool(self._secrets.get("aws_access_key"))
            validation["aws_secret_key"] = bool(self._secrets.get("aws_secret_key"))
        
        return validation
    
    def get_secret_hash(self, secret_key: str) -> Optional[str]:
        """
        Get a hash of a secret for comparison without exposing the secret.
        
        Args:
            secret_key: Key of the secret to hash
            
        Returns:
            SHA256 hash of the secret or None if secret not found
        """
        secret = self._secrets.get(secret_key)
        if not secret:
            return None
        
        return hashlib.sha256(secret.encode()).hexdigest()


# Global secrets manager instance
secrets_manager = SecretsManager()
