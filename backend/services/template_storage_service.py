"""Template Storage Service for storing and retrieving infrastructure templates.

This service provides:
- Storage of generated CloudFormation and Terraform templates in Firebase
- Generation of unique download links
- Template retrieval by deployment ID
- Support for both CloudFormation and Terraform formats
"""

from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from uuid import uuid4

try:
    import firebase_admin
    from firebase_admin import credentials, firestore
    FIREBASE_AVAILABLE = True
except ImportError:
    FIREBASE_AVAILABLE = False
    print("Warning: firebase-admin not installed. Template storage will use fallback mode.")


class TemplateStorageService:
    """Service for storing and retrieving infrastructure templates."""
    
    def __init__(
        self,
        firebase_credentials_path: Optional[str] = None,
        collection_name: str = "templates"
    ):
        """
        Initialize template storage service with Firebase.
        
        Args:
            firebase_credentials_path: Path to Firebase service account JSON
            collection_name: Firestore collection name for templates
        """
        self.collection_name = collection_name
        self.db = None
        
        if FIREBASE_AVAILABLE and firebase_credentials_path:
            try:
                # Initialize Firebase if not already initialized
                if not firebase_admin._apps:
                    cred = credentials.Certificate(firebase_credentials_path)
                    firebase_admin.initialize_app(cred)
                
                self.db = firestore.client()
            except Exception as e:
                print(f"Warning: Failed to initialize Firebase: {e}")
                self.db = None
        else:
            print("Warning: Firebase not configured. Templates will not be persisted.")
    
    async def store_template(
        self,
        deployment_id: str,
        template_content: str,
        template_format: str,
        tenant_id: Optional[str] = None,
        app_id: Optional[str] = None,
        env_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Store a generated template in Firebase with deployment reference.
        
        Args:
            deployment_id: ID of the deployment this template belongs to
            template_content: The template content (YAML or HCL)
            template_format: Format of the template ("cloudformation" or "terraform")
            tenant_id: Optional tenant ID for multi-tenant isolation
            app_id: Optional application ID
            env_id: Optional environment ID
            
        Returns:
            Dict containing:
                - template_id: Unique identifier for the template
                - download_token: Secure token for downloading the template
                - download_url: URL to download the template
                - expires_at: When the download link expires
        """
        if not self.db:
            # Fallback mode - return mock data
            template_id = str(uuid4())
            download_token = str(uuid4())
            return {
                "template_id": template_id,
                "download_token": download_token,
                "download_url": f"/api/templates/download/{template_id}?token={download_token}",
                "expires_at": datetime.utcnow() + timedelta(days=7)
            }
        
        # Generate unique IDs
        template_id = str(uuid4())
        download_token = str(uuid4())
        
        # Calculate expiration (7 days from now)
        expires_at = datetime.utcnow() + timedelta(days=7)
        
        # Create template document
        template_doc = {
            "template_id": template_id,
            "deployment_id": deployment_id,
            "tenant_id": tenant_id,
            "app_id": app_id,
            "env_id": env_id,
            "template_content": template_content,
            "template_format": template_format,
            "download_token": download_token,
            "created_at": datetime.utcnow(),
            "expires_at": expires_at,
            "download_count": 0,
            "last_downloaded_at": None
        }
        
        try:
            # Store in Firestore
            self.db.collection(self.collection_name).document(template_id).set(template_doc)
            
            # Return download information
            return {
                "template_id": template_id,
                "download_token": download_token,
                "download_url": f"/api/templates/download/{template_id}?token={download_token}",
                "expires_at": expires_at
            }
        except Exception as e:
            print(f"Error storing template: {e}")
            raise Exception(f"Failed to store template: {str(e)}")
    
    async def get_template(
        self,
        template_id: str,
        download_token: str
    ) -> Optional[Dict[str, Any]]:
        """
        Retrieve a template by ID and validate download token.
        
        Args:
            template_id: Unique identifier for the template
            download_token: Secure token for authentication
            
        Returns:
            Dict containing template data if valid, None otherwise
        """
        if not self.db:
            # Fallback mode
            return None
        
        try:
            # Retrieve template document
            doc_ref = self.db.collection(self.collection_name).document(template_id)
            doc = doc_ref.get()
            
            if not doc.exists:
                return None
            
            template_data = doc.to_dict()
            
            # Validate download token
            if template_data.get("download_token") != download_token:
                return None
            
            # Check if expired
            expires_at = template_data.get("expires_at")
            if expires_at and expires_at < datetime.utcnow():
                return None
            
            # Update download count and last downloaded timestamp
            doc_ref.update({
                "download_count": firestore.Increment(1),
                "last_downloaded_at": datetime.utcnow()
            })
            
            return template_data
        except Exception as e:
            print(f"Error retrieving template: {e}")
            return None
    
    async def get_template_by_deployment(
        self,
        deployment_id: str,
        tenant_id: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Retrieve template by deployment ID.
        
        Args:
            deployment_id: ID of the deployment
            tenant_id: Optional tenant ID for multi-tenant isolation
            
        Returns:
            Dict containing template data if found, None otherwise
        """
        if not self.db:
            return None
        
        try:
            # Query by deployment_id
            query = self.db.collection(self.collection_name).where(
                "deployment_id", "==", deployment_id
            )
            
            # Add tenant filter if provided
            if tenant_id:
                query = query.where("tenant_id", "==", tenant_id)
            
            # Get results
            docs = query.limit(1).stream()
            
            for doc in docs:
                return doc.to_dict()
            
            return None
        except Exception as e:
            print(f"Error retrieving template by deployment: {e}")
            return None
    
    async def delete_template(
        self,
        template_id: str,
        tenant_id: Optional[str] = None
    ) -> bool:
        """
        Delete a template from storage.
        
        Args:
            template_id: Unique identifier for the template
            tenant_id: Optional tenant ID for authorization check
            
        Returns:
            True if deleted successfully, False otherwise
        """
        if not self.db:
            return False
        
        try:
            doc_ref = self.db.collection(self.collection_name).document(template_id)
            doc = doc_ref.get()
            
            if not doc.exists:
                return False
            
            # Check tenant authorization if provided
            if tenant_id:
                template_data = doc.to_dict()
                if template_data.get("tenant_id") != tenant_id:
                    return False
            
            # Delete the document
            doc_ref.delete()
            return True
        except Exception as e:
            print(f"Error deleting template: {e}")
            return False
    
    async def cleanup_expired_templates(self) -> int:
        """
        Clean up expired templates from storage.
        
        Returns:
            Number of templates deleted
        """
        if not self.db:
            return 0
        
        try:
            # Query for expired templates
            query = self.db.collection(self.collection_name).where(
                "expires_at", "<", datetime.utcnow()
            )
            
            docs = query.stream()
            deleted_count = 0
            
            for doc in docs:
                doc.reference.delete()
                deleted_count += 1
            
            return deleted_count
        except Exception as e:
            print(f"Error cleaning up expired templates: {e}")
            return 0
