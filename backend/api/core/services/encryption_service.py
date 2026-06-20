"""
Encryption Service for Firestore Data
Encrypts sensitive data before storing in Firestore
"""

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2
import base64
import os


class EncryptionService:
    """Handles encryption/decryption of sensitive data"""
    
    def __init__(self):
        # Get encryption key from environment
        # In production, use AWS KMS or Secrets Manager
        master_key = os.getenv("FIRESTORE_ENCRYPTION_KEY")
        if not master_key:
            raise ValueError("FIRESTORE_ENCRYPTION_KEY not set")
        
        # Derive encryption key using PBKDF2
        kdf = PBKDF2(
            algorithm=hashes.SHA256(),
            length=32,
            salt=b'opsynth-salt-change-in-production',  # In production, use unique salt per deployment
            iterations=100000,
        )
        key = base64.urlsafe_b64encode(kdf.derive(master_key.encode()))
        self.cipher = Fernet(key)
    
    def encrypt(self, plaintext: str) -> str:
        """Encrypt plaintext string"""
        if not plaintext:
            return ""
        return self.cipher.encrypt(plaintext.encode()).decode()
    
    def decrypt(self, ciphertext: str) -> str:
        """Decrypt ciphertext string"""
        if not ciphertext:
            return ""
        return self.cipher.decrypt(ciphertext.encode()).decode()
