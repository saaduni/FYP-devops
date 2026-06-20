"""
TLS/SSL Configuration Module

This module provides TLS configuration for production environments.
Enforces TLS 1.2+, strong cipher suites, and certificate validation.
"""

import os
import ssl
from pathlib import Path
from typing import Optional


class TLSConfig:
    """
    TLS configuration manager for WebSocket and HTTP connections.
    
    Provides environment-aware TLS configuration:
    - Development: Relaxed settings for local testing
    - Production: Strict TLS 1.2+ with strong ciphers
    """
    
    def __init__(self):
        self.environment = os.getenv("ENVIRONMENT", "development").lower()
        self.cert_path = os.getenv("TLS_CERT_PATH")
        self.key_path = os.getenv("TLS_KEY_PATH")
        self.ca_cert_path = os.getenv("TLS_CA_CERT_PATH")
        
        # Certificate pinning configuration (production only)
        self.enable_cert_pinning = os.getenv("TLS_CERT_PINNING", "false").lower() == "true"
        self.pinned_cert_hash = os.getenv("TLS_PINNED_CERT_HASH")
        
    def is_production(self) -> bool:
        """Check if running in production environment."""
        return self.environment == "production"
    
    def get_ssl_context(self) -> Optional[ssl.SSLContext]:
        """
        Create and configure SSL context based on environment.
        
        Returns:
            ssl.SSLContext for production, None for development
        """
        if not self.is_production():
            # Development: No TLS enforcement
            return None
        
        # Production: Create strict SSL context
        context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        
        # Enforce TLS 1.2 or higher
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        
        # Disable weak protocols
        context.options |= ssl.OP_NO_SSLv2
        context.options |= ssl.OP_NO_SSLv3
        context.options |= ssl.OP_NO_TLSv1
        context.options |= ssl.OP_NO_TLSv1_1
        
        # Configure strong cipher suites (disable weak ciphers)
        # This cipher suite list prioritizes forward secrecy and strong encryption
        context.set_ciphers(
            "ECDHE+AESGCM:ECDHE+CHACHA20:DHE+AESGCM:DHE+CHACHA20:!aNULL:!MD5:!DSS:!RC4"
        )
        
        # Load server certificate and private key
        if self.cert_path and self.key_path:
            if not Path(self.cert_path).exists():
                raise FileNotFoundError(f"TLS certificate not found: {self.cert_path}")
            if not Path(self.key_path).exists():
                raise FileNotFoundError(f"TLS private key not found: {self.key_path}")
            
            context.load_cert_chain(
                certfile=self.cert_path,
                keyfile=self.key_path
            )
        else:
            raise ValueError(
                "TLS_CERT_PATH and TLS_KEY_PATH must be set in production environment"
            )
        
        # Load CA certificate for client verification (if provided)
        if self.ca_cert_path:
            if Path(self.ca_cert_path).exists():
                context.load_verify_locations(cafile=self.ca_cert_path)
                context.verify_mode = ssl.CERT_REQUIRED
        
        return context
    
    def validate_certificate_exists(self) -> bool:
        """
        Validate that required certificates exist in production.
        
        Returns:
            True if certificates are valid or not required (dev), False otherwise
        """
        if not self.is_production():
            return True
        
        if not self.cert_path or not self.key_path:
            return False
        
        return Path(self.cert_path).exists() and Path(self.key_path).exists()
    
    def get_uvicorn_ssl_config(self) -> dict:
        """
        Get SSL configuration for Uvicorn server.
        
        Returns:
            Dictionary with ssl_keyfile and ssl_certfile for production,
            empty dict for development
        """
        if not self.is_production():
            return {}
        
        if not self.validate_certificate_exists():
            raise ValueError(
                "TLS certificates not found. Set TLS_CERT_PATH and TLS_KEY_PATH "
                "environment variables or disable production mode."
            )
        
        config = {
            "ssl_keyfile": self.key_path,
            "ssl_certfile": self.cert_path,
            "ssl_version": ssl.PROTOCOL_TLS_SERVER,
            "ssl_cert_reqs": ssl.CERT_NONE,  # Client cert not required by default
        }
        
        # Add CA cert if provided
        if self.ca_cert_path and Path(self.ca_cert_path).exists():
            config["ssl_ca_certs"] = self.ca_cert_path
            config["ssl_cert_reqs"] = ssl.CERT_REQUIRED
        
        return config
    
    def should_reject_ws_connections(self) -> bool:
        """
        Check if unencrypted WS connections should be rejected.
        
        Returns:
            True in production (only WSS allowed), False in development
        """
        return self.is_production()


# Global TLS configuration instance
tls_config = TLSConfig()
