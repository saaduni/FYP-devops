"""Unit tests for Template Storage Service.

Tests cover:
- Template storage with deployment reference
- Unique download link generation
- Template retrieval with token validation
- Template expiration handling
- Multi-tenant isolation
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch, MagicMock
from services.template_storage_service import TemplateStorageService


@pytest.fixture
def mock_firestore():
    """Mock Firestore client."""
    with patch('services.template_storage_service.firestore') as mock_fs:
        mock_client = Mock()
        mock_fs.client.return_value = mock_client
        yield mock_client


@pytest.fixture
def template_storage_service(mock_firestore):
    """Create template storage service with mocked Firebase."""
    with patch('services.template_storage_service.firebase_admin'):
        service = TemplateStorageService(
            firebase_credentials_path="mock_credentials.json"
        )
        service.db = mock_firestore
        return service


@pytest.mark.asyncio
async def test_store_template_creates_unique_ids(template_storage_service, mock_firestore):
    """Test that storing a template generates unique IDs and tokens."""
    # Setup mock
    mock_collection = Mock()
    mock_document = Mock()
    mock_firestore.collection.return_value = mock_collection
    mock_collection.document.return_value = mock_document
    
    # Store template
    result = await template_storage_service.store_template(
        deployment_id="deploy-123",
        template_content="resource 'aws_instance' 'example' {}",
        template_format="terraform",
        tenant_id="tenant-1",
        app_id="app-1",
        env_id="env-1"
    )
    
    # Verify unique IDs generated
    assert "template_id" in result
    assert "download_token" in result
    assert "download_url" in result
    assert "expires_at" in result
    
    # Verify download URL format
    assert result["download_url"].startswith("/api/templates/download/")
    assert "token=" in result["download_url"]
    
    # Verify expiration is 7 days from now
    expires_at = result["expires_at"]
    expected_expiry = datetime.utcnow() + timedelta(days=7)
    time_diff = abs((expires_at - expected_expiry).total_seconds())
    assert time_diff < 5  # Within 5 seconds tolerance


@pytest.mark.asyncio
async def test_store_template_saves_to_firestore(template_storage_service, mock_firestore):
    """Test that template is correctly saved to Firestore."""
    # Setup mock
    mock_collection = Mock()
    mock_document = Mock()
    mock_firestore.collection.return_value = mock_collection
    mock_collection.document.return_value = mock_document
    
    template_content = "AWSTemplateFormatVersion: '2010-09-09'"
    
    # Store template
    result = await template_storage_service.store_template(
        deployment_id="deploy-456",
        template_content=template_content,
        template_format="cloudformation",
        tenant_id="tenant-2"
    )
    
    # Verify Firestore operations
    mock_firestore.collection.assert_called_once_with("templates")
    mock_collection.document.assert_called_once()
    mock_document.set.assert_called_once()
    
    # Verify document structure
    call_args = mock_document.set.call_args[0][0]
    assert call_args["deployment_id"] == "deploy-456"
    assert call_args["template_content"] == template_content
    assert call_args["template_format"] == "cloudformation"
    assert call_args["tenant_id"] == "tenant-2"
    assert call_args["download_count"] == 0
    assert call_args["last_downloaded_at"] is None


@pytest.mark.asyncio
async def test_get_template_validates_token(template_storage_service, mock_firestore):
    """Test that template retrieval validates download token."""
    # Setup mock - valid token
    mock_collection = Mock()
    mock_document_ref = Mock()
    mock_document = Mock()
    
    mock_firestore.collection.return_value = mock_collection
    mock_collection.document.return_value = mock_document_ref
    mock_document_ref.get.return_value = mock_document
    
    mock_document.exists = True
    mock_document.to_dict.return_value = {
        "template_id": "template-123",
        "download_token": "valid-token",
        "template_content": "resource {}",
        "expires_at": datetime.utcnow() + timedelta(days=1)
    }
    
    # Retrieve with valid token
    result = await template_storage_service.get_template("template-123", "valid-token")
    
    assert result is not None
    assert result["template_id"] == "template-123"


@pytest.mark.asyncio
async def test_get_template_rejects_invalid_token(template_storage_service, mock_firestore):
    """Test that template retrieval rejects invalid tokens."""
    # Setup mock - invalid token
    mock_collection = Mock()
    mock_document_ref = Mock()
    mock_document = Mock()
    
    mock_firestore.collection.return_value = mock_collection
    mock_collection.document.return_value = mock_document_ref
    mock_document_ref.get.return_value = mock_document
    
    mock_document.exists = True
    mock_document.to_dict.return_value = {
        "template_id": "template-123",
        "download_token": "valid-token",
        "template_content": "resource {}",
        "expires_at": datetime.utcnow() + timedelta(days=1)
    }
    
    # Retrieve with invalid token
    result = await template_storage_service.get_template("template-123", "invalid-token")
    
    assert result is None


@pytest.mark.asyncio
async def test_get_template_rejects_expired_template(template_storage_service, mock_firestore):
    """Test that expired templates cannot be retrieved."""
    # Setup mock - expired template
    mock_collection = Mock()
    mock_document_ref = Mock()
    mock_document = Mock()
    
    mock_firestore.collection.return_value = mock_collection
    mock_collection.document.return_value = mock_document_ref
    mock_document_ref.get.return_value = mock_document
    
    mock_document.exists = True
    mock_document.to_dict.return_value = {
        "template_id": "template-123",
        "download_token": "valid-token",
        "template_content": "resource {}",
        "expires_at": datetime.utcnow() - timedelta(days=1)  # Expired
    }
    
    # Retrieve expired template
    result = await template_storage_service.get_template("template-123", "valid-token")
    
    assert result is None


@pytest.mark.asyncio
async def test_get_template_updates_download_count(template_storage_service, mock_firestore):
    """Test that download count is incremented on retrieval."""
    # Setup mock
    mock_collection = Mock()
    mock_document_ref = Mock()
    mock_document = Mock()
    
    mock_firestore.collection.return_value = mock_collection
    mock_collection.document.return_value = mock_document_ref
    mock_document_ref.get.return_value = mock_document
    
    mock_document.exists = True
    mock_document.to_dict.return_value = {
        "template_id": "template-123",
        "download_token": "valid-token",
        "template_content": "resource {}",
        "expires_at": datetime.utcnow() + timedelta(days=1)
    }
    
    # Mock Increment
    with patch('services.template_storage_service.firestore.Increment') as mock_increment:
        mock_increment.return_value = "INCREMENT_MOCK"
        
        # Retrieve template
        result = await template_storage_service.get_template("template-123", "valid-token")
        
        # Verify update was called
        mock_document_ref.update.assert_called_once()
        update_args = mock_document_ref.update.call_args[0][0]
        assert "download_count" in update_args
        assert "last_downloaded_at" in update_args


@pytest.mark.asyncio
async def test_get_template_by_deployment(template_storage_service, mock_firestore):
    """Test retrieving template by deployment ID."""
    # Setup mock
    mock_collection = Mock()
    mock_query = Mock()
    mock_doc = Mock()
    
    mock_firestore.collection.return_value = mock_collection
    mock_collection.where.return_value = mock_query
    mock_query.where.return_value = mock_query
    mock_query.limit.return_value = mock_query
    
    mock_doc.to_dict.return_value = {
        "template_id": "template-789",
        "deployment_id": "deploy-789",
        "template_content": "resource {}"
    }
    mock_query.stream.return_value = [mock_doc]
    
    # Retrieve by deployment ID
    result = await template_storage_service.get_template_by_deployment(
        "deploy-789",
        tenant_id="tenant-1"
    )
    
    assert result is not None
    assert result["deployment_id"] == "deploy-789"


@pytest.mark.asyncio
async def test_delete_template_with_authorization(template_storage_service, mock_firestore):
    """Test template deletion with tenant authorization."""
    # Setup mock
    mock_collection = Mock()
    mock_document_ref = Mock()
    mock_document = Mock()
    
    mock_firestore.collection.return_value = mock_collection
    mock_collection.document.return_value = mock_document_ref
    mock_document_ref.get.return_value = mock_document
    
    mock_document.exists = True
    mock_document.to_dict.return_value = {
        "template_id": "template-999",
        "tenant_id": "tenant-1"
    }
    
    # Delete with correct tenant
    result = await template_storage_service.delete_template("template-999", tenant_id="tenant-1")
    
    assert result is True
    mock_document_ref.delete.assert_called_once()


@pytest.mark.asyncio
async def test_delete_template_rejects_wrong_tenant(template_storage_service, mock_firestore):
    """Test template deletion rejects wrong tenant."""
    # Setup mock
    mock_collection = Mock()
    mock_document_ref = Mock()
    mock_document = Mock()
    
    mock_firestore.collection.return_value = mock_collection
    mock_collection.document.return_value = mock_document_ref
    mock_document_ref.get.return_value = mock_document
    
    mock_document.exists = True
    mock_document.to_dict.return_value = {
        "template_id": "template-999",
        "tenant_id": "tenant-1"
    }
    
    # Delete with wrong tenant
    result = await template_storage_service.delete_template("template-999", tenant_id="tenant-2")
    
    assert result is False
    mock_document_ref.delete.assert_not_called()


@pytest.mark.asyncio
async def test_cleanup_expired_templates(template_storage_service, mock_firestore):
    """Test cleanup of expired templates."""
    # Setup mock
    mock_collection = Mock()
    mock_query = Mock()
    
    # Create mock expired documents
    mock_doc1 = Mock()
    mock_doc1.reference = Mock()
    mock_doc2 = Mock()
    mock_doc2.reference = Mock()
    
    mock_firestore.collection.return_value = mock_collection
    mock_collection.where.return_value = mock_query
    mock_query.stream.return_value = [mock_doc1, mock_doc2]
    
    # Cleanup expired templates
    deleted_count = await template_storage_service.cleanup_expired_templates()
    
    assert deleted_count == 2
    mock_doc1.reference.delete.assert_called_once()
    mock_doc2.reference.delete.assert_called_once()


@pytest.mark.asyncio
async def test_store_template_fallback_mode():
    """Test template storage in fallback mode (no Firebase)."""
    # Create service without Firebase
    service = TemplateStorageService()
    
    # Store template in fallback mode
    result = await service.store_template(
        deployment_id="deploy-fallback",
        template_content="resource {}",
        template_format="terraform"
    )
    
    # Should still return valid structure
    assert "template_id" in result
    assert "download_token" in result
    assert "download_url" in result
    assert "expires_at" in result
