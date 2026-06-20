"""Secure credential storage and retrieval using encryption."""

import os
import json
import base64
from typing import Dict, Optional
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from dataclasses import dataclass
from datetime import datetime


@dataclass
class AWSCredentials:
    """AWS credentials structure."""
    access_key_id: str
    secret_access_key: str
    session_token: Optional[str] = None
    region: str = "us-east-1"
    expiration: Optional[datetime] = None


class CredentialManager:
    """
    Manages secure storage and retrieval of AWS credentials.
    
    Credentials are encrypted at rest using Fernet (symmetric encryption).
    The encryption key is derived from a master password using PBKDF2.
    
    Requirements: 10.3
    """
    
    def __init__(self, master_password: Optional[str] = None):
        """
        Initialize credential manager with encryption key.
        
        Args:
            master_password: Master password for key derivation.
                           If None, uses environment variable CREDENTIAL_MASTER_KEY.
        """
        self.master_password = master_password or os.getenv("CREDENTIAL_MASTER_KEY")
        if not self.master_password:
            raise ValueError(
                "Master password required. Set CREDENTIAL_MASTER_KEY environment variable "
                "or pass master_password parameter."
            )
        
        self._encryption_key = self._derive_key(self.master_password)
        self._cipher = Fernet(self._encryption_key)
    
    def _derive_key(self, password: str, salt: Optional[bytes] = None) -> bytes:
        """
        Derive encryption key from password using PBKDF2.
        
        Args:
            password: Master password
            salt: Salt for key derivation (uses fixed salt for consistency)
            
        Returns:
            Base64-encoded encryption key
        """
        if salt is None:
            # Use fixed salt for consistency (in production, store salt securely)
            salt = b'devops_ai_agent_salt_v1'
        
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
        )
        key = base64.urlsafe_b64encode(kdf.derive(password.encode()))
        return key
    
    def encrypt_credentials(self, credentials: AWSCredentials) -> str:
        """
        Encrypt AWS credentials for secure storage.
        
        Args:
            credentials: AWS credentials to encrypt
            
        Returns:
            Base64-encoded encrypted credentials string
        """
        # Convert credentials to JSON
        cred_dict = {
            "access_key_id": credentials.access_key_id,
            "secret_access_key": credentials.secret_access_key,
            "session_token": credentials.session_token,
            "region": credentials.region,
            "expiration": credentials.expiration.isoformat() if credentials.expiration else None,
        }
        
        cred_json = json.dumps(cred_dict)
        
        # Encrypt
        encrypted_bytes = self._cipher.encrypt(cred_json.encode())
        
        # Return base64-encoded string for storage
        return base64.urlsafe_b64encode(encrypted_bytes).decode()
    
    def decrypt_credentials(self, encrypted_credentials: str) -> AWSCredentials:
        """
        Decrypt AWS credentials from secure storage.
        
        Args:
            encrypted_credentials: Base64-encoded encrypted credentials
            
        Returns:
            Decrypted AWS credentials
            
        Raises:
            ValueError: If decryption fails or credentials are invalid
        """
        try:
            # Decode from base64
            encrypted_bytes = base64.urlsafe_b64decode(encrypted_credentials.encode())
            
            # Decrypt
            decrypted_bytes = self._cipher.decrypt(encrypted_bytes)
            cred_json = decrypted_bytes.decode()
            
            # Parse JSON
            cred_dict = json.loads(cred_json)
            
            # Convert to AWSCredentials object
            return AWSCredentials(
                access_key_id=cred_dict["access_key_id"],
                secret_access_key=cred_dict["secret_access_key"],
                session_token=cred_dict.get("session_token"),
                region=cred_dict.get("region", "us-east-1"),
                expiration=datetime.fromisoformat(cred_dict["expiration"]) 
                           if cred_dict.get("expiration") else None,
            )
        except Exception as e:
            raise ValueError(f"Failed to decrypt credentials: {str(e)}")
    
    def store_credentials(
        self,
        user_id: str,
        credentials: AWSCredentials,
        storage_backend: Dict[str, str]
    ) -> str:
        """
        Encrypt and store credentials in storage backend.
        
        Args:
            user_id: User identifier
            credentials: AWS credentials to store
            storage_backend: Storage backend (e.g., Firebase, file system)
            
        Returns:
            Storage reference/key for the encrypted credentials
        """
        encrypted = self.encrypt_credentials(credentials)
        
        # In production, this would store to Firebase/Secrets Manager
        # For now, return the encrypted string
        storage_key = f"credentials:{user_id}"
        storage_backend[storage_key] = encrypted
        
        return storage_key
    
    def retrieve_credentials(
        self,
        storage_key: str,
        storage_backend: Dict[str, str]
    ) -> AWSCredentials:
        """
        Retrieve and decrypt credentials from storage backend.
        
        Args:
            storage_key: Storage reference/key
            storage_backend: Storage backend (e.g., Firebase, file system)
            
        Returns:
            Decrypted AWS credentials
            
        Raises:
            ValueError: If credentials not found or decryption fails
        """
        encrypted = storage_backend.get(storage_key)
        if not encrypted:
            raise ValueError(f"Credentials not found for key: {storage_key}")
        
        return self.decrypt_credentials(encrypted)
    
    def rotate_credentials(
        self,
        storage_key: str,
        new_credentials: AWSCredentials,
        storage_backend: Dict[str, str]
    ) -> None:
        """
        Rotate stored credentials with new ones.
        
        Args:
            storage_key: Storage reference/key
            new_credentials: New AWS credentials
            storage_backend: Storage backend
        """
        encrypted = self.encrypt_credentials(new_credentials)
        storage_backend[storage_key] = encrypted
    
    def delete_credentials(
        self,
        storage_key: str,
        storage_backend: Dict[str, str]
    ) -> None:
        """
        Securely delete credentials from storage.
        
        Args:
            storage_key: Storage reference/key
            storage_backend: Storage backend
        """
        if storage_key in storage_backend:
            del storage_backend[storage_key]
