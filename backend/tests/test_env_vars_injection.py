"""
Unit tests for environment variable injection
"""

import pytest
from unittest.mock import Mock, patch, AsyncMock
from core.services.secrets_manager_service import SecretsManagerService
from core.routes.applications.env_vars import (
    validate_env_var_key,
    validate_env_var_value,
    check_reserved_keys
)


class TestSecretsManagerService:
    
    @pytest.mark.asyncio
    async def test_store_app_secrets(self):
        """Test storing secrets in AWS Secrets Manager"""
        service = SecretsManagerService()
        
        with patch.object(service.client, 'create_secret') as mock_create:
            mock_create.return_value = {
                'ARN': 'arn:aws:secretsmanager:us-east-1:123:secret:test'
            }
            
            secrets = [
                {'key': 'DB_PASSWORD', 'value': 'secret123'},
                {'key': 'API_KEY', 'value': 'key456'}
            ]
            
            arn = await service.store_app_secrets(
                app_id='test-app',
                user_id='user123',
                secrets=secrets
            )
            
            assert arn.startswith('arn:aws:secretsmanager')
            mock_create.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_retrieve_app_secrets(self):
        """Test retrieving secrets from AWS Secrets Manager"""
        service = SecretsManagerService()
        
        with patch.object(service.client, 'get_secret_value') as mock_get:
            mock_get.return_value = {
                'SecretString': '{"DB_PASSWORD": "secret123", "API_KEY": "key456"}'
            }
            
            secrets = await service.retrieve_app_secrets(
                app_id='test-app',
                user_id='user123'
            )
            
            assert secrets['DB_PASSWORD'] == 'secret123'
            assert secrets['API_KEY'] == 'key456'
    
    @pytest.mark.asyncio
    async def test_delete_app_secrets(self):
        """Test deleting secrets from AWS Secrets Manager"""
        service = SecretsManagerService()
        
        with patch.object(service.client, 'delete_secret') as mock_delete:
            mock_delete.return_value = {}
            
            result = await service.delete_app_secrets(
                app_id='test-app',
                user_id='user123'
            )
            
            assert result is True
            mock_delete.assert_called_once()


class TestEnvVarValidation:
    
    def test_validate_env_var_key_valid(self):
        """Test valid environment variable keys"""
        assert validate_env_var_key('DATABASE_URL') is True
        assert validate_env_var_key('API_KEY') is True
        assert validate_env_var_key('_PRIVATE') is True
        assert validate_env_var_key('VAR_123') is True
    
    def test_validate_env_var_key_invalid(self):
        """Test invalid environment variable keys"""
        assert validate_env_var_key('123_VAR') is False  # Starts with number
        assert validate_env_var_key('VAR-NAME') is False  # Contains hyphen
        assert validate_env_var_key('VAR NAME') is False  # Contains space
        assert validate_env_var_key('') is False  # Empty
    
    def test_check_reserved_keys(self):
        """Test reserved key detection"""
        assert check_reserved_keys('AWS_ACCESS_KEY_ID') is True
        assert check_reserved_keys('PATH') is True
        assert check_reserved_keys('MY_CUSTOM_VAR') is False
    
    def test_validate_env_var_value(self):
        """Test environment variable value validation"""
        assert validate_env_var_value('normal_value') is True
        assert validate_env_var_value('a' * 32768) is True  # Max size
        assert validate_env_var_value('a' * 32769) is False  # Too large
        assert validate_env_var_value('value\x00with_null') is False  # Contains null byte


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
