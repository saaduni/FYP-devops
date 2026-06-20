"""
AWS Account Service for managing user AWS sub-accounts via AWS Organizations.
"""

import boto3
import asyncio
import os
import uuid
from typing import Optional, Dict
from botocore.exceptions import ClientError

import sys
from pathlib import Path

# Ensure backend directory is in path for aws module
backend_dir = str(Path(__file__).parent.parent.parent.parent)
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from aws.session_manager import SessionManager, get_session_manager


# Global cache to reuse STS assumed roles efficiently across API requests
_ROLE_SESSION_CACHE = {}

class AWSAccountService:
    """
    Service for creating and managing AWS sub-accounts for users.
    Uses AWS Organizations to create isolated accounts under master account.
    """
    
    def __init__(self):
        """Initialize AWS Organizations client."""
        self.organizations = boto3.client('organizations')
        self.sts = boto3.client('sts')
        self.session_manager = get_session_manager()
        
        # Configuration
        self.billing_email_domain = os.getenv('BILLING_EMAIL_DOMAIN', 'aws-users@opsynth.com')
        self.organizations_enabled = os.getenv('AWS_ORGANIZATIONS_ENABLED', 'false').lower() == 'true'
    
    async def create_user_account(self, user_id: str, email: str) -> Dict:
        """
        Create AWS sub-account for user.
        
        Args:
            user_id: User's Firebase UID
            email: User's email (for reference)
        
        Returns:
            {
                "account_id": "123456789012",
                "account_name": "opsynth-user-abc123",
                "status": "SUCCEEDED",
                "email": "user-abc123@aws-users.opsynth.com"
            }
        
        Raises:
            Exception: If account creation fails
        """
        if not self.organizations_enabled:
            # For development/testing without AWS Organizations
            return self._create_mock_account(user_id)
        
        try:
            # Generate unique account name (max 50 chars)
            account_name = f"opsynth-user-{user_id[:12]}"
            
            # Generate unique email (AWS requires unique email per account)
            # Use Gmail + addressing: base+user-xxx-{unique}@domain
            # The short UUID ensures uniqueness even if previous attempts exist
            base_email = os.getenv('AWS_BASE_EMAIL', 'icecubesaad')
            domain = self.billing_email_domain
            unique_suffix = uuid.uuid4().hex[:6]
            account_email = f"{base_email}+user-{user_id[:12]}-{unique_suffix}@{domain}"
            
            print(f"→ Creating AWS account for user {user_id}")
            print(f"  Account name: {account_name}")
            print(f"  Account email: {account_email}")
            
            # Create account in AWS Organizations
            response = self.organizations.create_account(
                Email=account_email,
                AccountName=account_name,
                RoleName='OrganizationAccountAccessRole',  # Default cross-account role
                IamUserAccessToBilling='ALLOW'
            )
            
            request_id = response['CreateAccountStatus']['Id']
            print(f"  Request ID: {request_id}")
            
            # Wait for account creation to complete
            account_status = await self._wait_for_account_creation(request_id)
            
            print(f"✓ AWS account created: {account_status['AccountId']}")
            
            return {
                "account_id": account_status['AccountId'],
                "account_name": account_name,
                "status": account_status['State'],
                "email": account_email,
                "request_id": request_id
            }
            
        except ClientError as e:
            error_code = e.response['Error']['Code']
            error_message = e.response['Error']['Message']
            print(f"✗ AWS account creation failed: {error_code} - {error_message}")
            if error_code == 'EMAIL_ALREADY_EXISTS':
                print(f"→ Email already exists, retrying with new unique email...")
                new_suffix = uuid.uuid4().hex[:8]
                account_email = f"{base_email}+user-{user_id[:12]}-{new_suffix}@{domain}"
                print(f"  Retry email: {account_email}")
                response = self.organizations.create_account(
                    Email=account_email,
                    AccountName=account_name,
                    RoleName='OrganizationAccountAccessRole',
                    IamUserAccessToBilling='ALLOW'
                )
                request_id = response['CreateAccountStatus']['Id']
                print(f"  Request ID: {request_id}")
                account_status = await self._wait_for_account_creation(request_id)
                print(f"✓ AWS account created: {account_status['AccountId']}")
                return {
                    "account_id": account_status['AccountId'],
                    "account_name": account_name,
                    "status": account_status['State'],
                    "email": account_email,
                    "request_id": request_id
                }
            raise Exception(f"Failed to create AWS account: {error_message}")
        except Exception as e:
            print(f"✗ Unexpected error creating AWS account: {str(e)}")
            raise
    
    async def _wait_for_account_creation(self, request_id: str, max_wait: int = 300) -> Dict:
        """
        Poll account creation status until complete.
        
        Args:
            request_id: CreateAccount request ID
            max_wait: Maximum seconds to wait (default 5 minutes)
        
        Returns:
            CreateAccountStatus dict
        
        Raises:
            Exception: If creation fails or times out
        """
        start_time = asyncio.get_event_loop().time()
        
        while True:
            # Check if we've exceeded max wait time
            elapsed = asyncio.get_event_loop().time() - start_time
            if elapsed > max_wait:
                raise Exception(f"Account creation timed out after {max_wait} seconds")
            
            try:
                response = self.organizations.describe_create_account_status(
                    CreateAccountRequestId=request_id
                )
                
                status = response['CreateAccountStatus']
                state = status['State']
                
                print(f"  Account creation status: {state}")
                
                if state == 'SUCCEEDED':
                    return status
                elif state == 'FAILED':
                    failure_reason = status.get('FailureReason', 'Unknown error')
                    raise Exception(f"Account creation failed: {failure_reason}")
                
                # Still in progress, wait before checking again
                await asyncio.sleep(5)
                
            except ClientError as e:
                error_code = e.response['Error']['Code']
                if error_code == 'CreateAccountStatusNotFoundException':
                    raise Exception(f"Account creation request not found: {request_id}")
                raise
    
    def get_user_account(self, account_id: str) -> Dict:
        """
        Get account details from AWS Organizations.
        
        Args:
            account_id: AWS account ID
        
        Returns:
            Account details dict
        """
        if not self.organizations_enabled:
            return self._get_mock_account(account_id)
        
        try:
            response = self.organizations.describe_account(
                AccountId=account_id
            )
            return response['Account']
        except ClientError as e:
            error_code = e.response['Error']['Code']
            if error_code == 'AccountNotFoundException':
                raise Exception(f"AWS account not found: {account_id}")
            raise
    
    def assume_user_account_role(self, account_id: str, session_name: Optional[str] = None):
        """
        Assume role in user's account to perform operations.
        
        Args:
            account_id: AWS account ID
            session_name: Optional session name
        
        Returns:
            boto3.Session configured with assumed role credentials
        """
        if not self.organizations_enabled:
            # Return default session for development
            return boto3.Session()
        
        try:
            if not session_name:
                session_name = f"opsynth-deployment-{account_id}"
            print(f"→ Assuming role in account {account_id}")
            session = self.session_manager.get_session(
                account_id=account_id,
                session_name=session_name,
            )
            print(f"✓ Successfully assumed role in account {account_id}")
            
            return session
            
        except ClientError as e:
            error_code = e.response['Error']['Code']
            error_message = e.response['Error']['Message']
            print(f"✗ Failed to assume role: {error_code} - {error_message}")
            raise Exception(f"Failed to assume role in account {account_id}: {error_message}")
    
    def list_user_accounts(self) -> list:
        """
        List all accounts in the organization.
        
        Returns:
            List of account dicts
        """
        if not self.organizations_enabled:
            return []
        
        try:
            accounts = []
            paginator = self.organizations.get_paginator('list_accounts')
            
            for page in paginator.paginate():
                accounts.extend(page['Accounts'])
            
            return accounts
        except ClientError as e:
            print(f"✗ Failed to list accounts: {str(e)}")
            return []
    
    # Mock methods for development without AWS Organizations
    
    def _create_mock_account(self, user_id: str) -> Dict:
        """Create mock account for development."""
        import random
        
        mock_account_id = f"{random.randint(100000000000, 999999999999)}"
        account_name = f"opsynth-user-{user_id[:12]}"
        account_email = f"user-{user_id[:12]}@{self.billing_email_domain}"
        
        print(f"→ Creating MOCK AWS account (AWS Organizations not enabled)")
        print(f"  Account ID: {mock_account_id}")
        print(f"  Account name: {account_name}")
        
        return {
            "account_id": mock_account_id,
            "account_name": account_name,
            "status": "SUCCEEDED",
            "email": account_email,
            "request_id": "mock-request-id",
            "mock": True
        }
    
    def _get_mock_account(self, account_id: str) -> Dict:
        """Get mock account details."""
        return {
            "Id": account_id,
            "Name": f"opsynth-user-mock",
            "Email": f"user-mock@{self.billing_email_domain}",
            "Status": "ACTIVE",
            "JoinedMethod": "CREATED",
            "JoinedTimestamp": "2024-01-01T00:00:00Z"
        }
