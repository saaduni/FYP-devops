"""Unit tests for Template Download Endpoint.

Tests cover:
- Template download with valid token
- Token validation
- Expired template handling
- CloudFormation and Terraform format support
- Proper HTTP headers and content types
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch, AsyncMock
from fastapi.testclient import TestClient
from fastapi import FastAPI
from api.core.routes.templates.routes import templates_router


@pytest.fixture
def app():
    """Create FastAPI test app."""
    app = FastAPI()
    app.include_router(templates_router, prefix="/api/templates")
    return app


@pytest.fixture
def client(app):
    """Create test client."""
    return TestClient(app)


@pytest.fixture
def mock_template_storage():
    """Mock template storage service."""
    with patch('api.core.routes.templates.routes.template_storage') as mock:
        yield mock


def test_download_template_with_valid_token(client, mock_template_storage):
    """Test downloading template with valid token."""
    # Setup mock
    mock_template_storage.get_template = AsyncMock(return_value={
        "template_id": "template-123",
        "deployment_id": "deploy-456",
        "template_content": "resource 'aws_instance' 'example' {\n  ami = 'ami-12345'\n}",
        "template_format": "terraform",
        "expires_at": datetime.utcnow() + timedelta(days=1)
    })
    
    # Download template
    response = client.get("/api/templates/download/template-123?token=valid-token")
    
    # Verify response
    assert response.status_code == 200
    assert "aws_instance" in response.text
    assert response.headers["content-type"] == "text/plain; charset=utf-8"
    assert "attachment" in response.headers["content-disposition"]
    assert "infrastructure-deploy-456.tf" in response.headers["content-disposition"]


def test_download_cloudformation_template(client, mock_template_storage):
    """Test downloading CloudFormation template with correct content type."""
    # Setup mock
    mock_template_storage.get_template = AsyncMock(return_value={
        "template_id": "template-789",
        "deployment_id": "deploy-789",
        "template_content": "AWSTemplateFormatVersion: '2010-09-09'\nResources:\n  MyBucket:\n    Type: AWS::S3::Bucket",
        "template_format": "cloudformation",
        "expires_at": datetime.utcnow() + timedelta(days=1)
    })
    
    # Download template
    response = client.get("/api/templates/download/template-789?token=valid-token")
    
    # Verify response
    assert response.status_code == 200
    assert "AWSTemplateFormatVersion" in response.text
    assert "application/x-yaml" in response.headers["content-type"]
    assert "infrastructure-deploy-789.yaml" in response.headers["content-disposition"]


def test_download_template_with_invalid_token(client, mock_template_storage):
    """Test that invalid token returns 404."""
    # Setup mock - returns None for invalid token
    mock_template_storage.get_template = AsyncMock(return_value=None)
    
    # Attempt download with invalid token
    response = client.get("/api/templates/download/template-123?token=invalid-token")
    
    # Verify response
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_download_expired_template(client, mock_template_storage):
    """Test that expired template returns 410 Gone."""
    # Setup mock - expired template
    mock_template_storage.get_template = AsyncMock(return_value={
        "template_id": "template-expired",
        "deployment_id": "deploy-expired",
        "template_content": "resource {}",
        "template_format": "terraform",
        "expires_at": datetime.utcnow() - timedelta(days=1)  # Expired
    })
    
    # Attempt download
    response = client.get("/api/templates/download/template-expired?token=valid-token")
    
    # Verify response
    assert response.status_code == 410
    assert "expired" in response.json()["detail"].lower()


def test_download_template_without_token(client, mock_template_storage):
    """Test that missing token parameter returns 422."""
    # Attempt download without token
    response = client.get("/api/templates/download/template-123")
    
    # Verify response
    assert response.status_code == 422  # Unprocessable Entity


def test_download_template_cache_headers(client, mock_template_storage):
    """Test that response includes proper cache control headers."""
    # Setup mock
    mock_template_storage.get_template = AsyncMock(return_value={
        "template_id": "template-123",
        "deployment_id": "deploy-456",
        "template_content": "resource {}",
        "template_format": "terraform",
        "expires_at": datetime.utcnow() + timedelta(days=1)
    })
    
    # Download template
    response = client.get("/api/templates/download/template-123?token=valid-token")
    
    # Verify cache headers
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-cache, no-store, must-revalidate"
    assert response.headers["pragma"] == "no-cache"
    assert response.headers["expires"] == "0"


def test_get_template_info_with_valid_token(client, mock_template_storage):
    """Test getting template metadata without downloading."""
    # Setup mock
    created_at = datetime.utcnow() - timedelta(hours=2)
    expires_at = datetime.utcnow() + timedelta(days=6, hours=22)
    last_downloaded = datetime.utcnow() - timedelta(hours=1)
    
    mock_template_storage.get_template = AsyncMock(return_value={
        "template_id": "template-info",
        "deployment_id": "deploy-info",
        "template_format": "terraform",
        "created_at": created_at,
        "expires_at": expires_at,
        "download_count": 3,
        "last_downloaded_at": last_downloaded
    })
    
    # Get template info
    response = client.get("/api/templates/info/template-info?token=valid-token")
    
    # Verify response
    assert response.status_code == 200
    data = response.json()
    assert data["template_id"] == "template-info"
    assert data["deployment_id"] == "deploy-info"
    assert data["template_format"] == "terraform"
    assert data["download_count"] == 3
    assert "created_at" in data
    assert "expires_at" in data
    assert "last_downloaded_at" in data


def test_get_template_info_with_invalid_token(client, mock_template_storage):
    """Test that invalid token returns 404 for info endpoint."""
    # Setup mock - returns None for invalid token
    mock_template_storage.get_template = AsyncMock(return_value=None)
    
    # Attempt to get info with invalid token
    response = client.get("/api/templates/info/template-info?token=invalid-token")
    
    # Verify response
    assert response.status_code == 404


def test_download_template_handles_service_error(client, mock_template_storage):
    """Test that service errors are handled gracefully."""
    # Setup mock to raise exception
    mock_template_storage.get_template = AsyncMock(side_effect=Exception("Database error"))
    
    # Attempt download
    response = client.get("/api/templates/download/template-123?token=valid-token")
    
    # Verify response
    assert response.status_code == 500
    assert "Failed to retrieve template" in response.json()["detail"]


def test_download_template_content_disposition_filename(client, mock_template_storage):
    """Test that filename in Content-Disposition is properly formatted."""
    # Setup mock
    mock_template_storage.get_template = AsyncMock(return_value={
        "template_id": "template-special",
        "deployment_id": "deploy-with-special-chars",
        "template_content": "resource {}",
        "template_format": "terraform",
        "expires_at": datetime.utcnow() + timedelta(days=1)
    })
    
    # Download template
    response = client.get("/api/templates/download/template-special?token=valid-token")
    
    # Verify filename
    assert response.status_code == 200
    content_disposition = response.headers["content-disposition"]
    assert 'attachment; filename="infrastructure-deploy-with-special-chars.tf"' == content_disposition
