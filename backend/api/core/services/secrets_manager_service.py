"""
AWS Secrets Manager Service for Environment Variables
Handles secure storage and retrieval of sensitive application secrets
"""

import boto3
import json
from typing import Dict, List, Optional
from botocore.exceptions import ClientError


class SecretsManagerService:
    """Manages application secrets in AWS Secrets Manager"""
    
    def __init__(self, session: boto3.Session = None, region: str = "us-east-1"):
        """
        Initialize Secrets Manager client
        
        Args:
            session: AWS session (for cross-account access)
            region: AWS region
        """
        if session:
            self.client = session.client('secretsmanager', region_name=region)
        else:
            self.client = boto3.client('secretsmanager', region_name=region)
    
    async def store_app_secrets(
        self,
        app_id: str,
        user_id: str,
        secrets: List[Dict[str, str]]
    ) -> str:
        """
        Store application secrets in AWS Secrets Manager
        
        Args:
            app_id: Application ID
            user_id: User ID (for namespacing)
            secrets: List of {key, value} dicts
        
        Returns:
            Secret ARN
        """
        secret_name = f"opsynth/app/{user_id}/{app_id}/env-vars"
        
        # Convert list to dict for storage
        secret_dict = {s['key']: s['value'] for s in secrets}
        
        try:
            # Try to create new secret
            response = self.client.create_secret(
                Name=secret_name,
                Description=f"Environment variables for app {app_id}",
                SecretString=json.dumps(secret_dict),
                Tags=[
                    {'Key': 'app_id', 'Value': app_id},
                    {'Key': 'user_id', 'Value': user_id},
                    {'Key': 'managed_by', 'Value': 'opsynth'}
                ]
            )
            return response['ARN']
        
        except ClientError as e:
            if e.response['Error']['Code'] == 'ResourceExistsException':
                # Secret exists, update it
                response = self.client.update_secret(
                    SecretId=secret_name,
                    SecretString=json.dumps(secret_dict)
                )
                return response['ARN']
            else:
                raise
    
    async def retrieve_app_secrets(
        self,
        app_id: str,
        user_id: str
    ) -> Dict[str, str]:
        """
        Retrieve application secrets from AWS Secrets Manager
        
        Args:
            app_id: Application ID
            user_id: User ID
        
        Returns:
            Dict of environment variables
        """
        secret_name = f"opsynth/app/{user_id}/{app_id}/env-vars"
        
        try:
            response = self.client.get_secret_value(SecretId=secret_name)
            return json.loads(response['SecretString'])
        except ClientError as e:
            if e.response['Error']['Code'] == 'ResourceNotFoundException':
                return {}
            else:
                raise
    
    async def delete_app_secrets(
        self,
        app_id: str,
        user_id: str
    ) -> bool:
        """
        Delete application secrets from AWS Secrets Manager
        
        Args:
            app_id: Application ID
            user_id: User ID
        
        Returns:
            True if deleted successfully
        """
        secret_name = f"opsynth/app/{user_id}/{app_id}/env-vars"
        
        try:
            self.client.delete_secret(
                SecretId=secret_name,
                ForceDeleteWithoutRecovery=True
            )
            return True
        except ClientError as e:
            if e.response['Error']['Code'] == 'ResourceNotFoundException':
                return True  # Already deleted
            else:
                raise
