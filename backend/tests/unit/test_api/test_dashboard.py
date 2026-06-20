"""
Unit tests for deployment dashboard endpoints.

Tests the three dashboard endpoints:
1. /history - Deployment history with filtering and pagination
2. /metrics - Aggregated deployment metrics
3. /active - Active (in-progress) deployments
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch, MagicMock
from fastapi import HTTPException
import sys
import os

# Add backend/api to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../../api'))

from core.routes.deploy.routes import (
    get_deployment_history,
    get_deployment_metrics,
    get_active_deployments
)


@pytest.fixture
def mock_user():
    """Mock authenticated user."""
    return {
        "uid": "user123",
        "email": "test@example.com"
    }


@pytest.fixture
def mock_user_doc():
    """Mock Firestore user document."""
    doc = Mock()
    doc.exists = True
    doc.to_dict.return_value = {
        "user_id": "user123",
        "tenant_id": "tenant123",
        "email": "test@example.com"
    }
    return doc


@pytest.fixture
def mock_deployment_docs():
    """Mock Firestore deployment documents."""
    now = datetime.utcnow()
    
    deployments = [
        {
            "id": "deploy1",
            "tenant_id": "tenant123",
            "user_id": "user123",
            "app_id": "app1",
            "env_id": "env1",
            "status": "succeeded",
            "progress": 100,
            "current_step": "Completed",
            "aws_region": "us-east-1",
            "created_at": now - timedelta(days=1),
            "updated_at": now - timedelta(days=1),
            "completed_at": now - timedelta(days=1) + timedelta(hours=1),
            "cloudwatch_dashboard_url": "https://console.aws.amazon.com/cloudwatch/...",
            "cost_estimate": {"ec2": 50.0, "rds": 30.0}
        },
        {
            "id": "deploy2",
            "tenant_id": "tenant123",
            "user_id": "user456",
            "app_id": "app2",
            "env_id": "env2",
            "status": "failed",
            "progress": 60,
            "current_step": "Infrastructure provisioning failed",
            "aws_region": "us-west-2",
            "created_at": now - timedelta(days=2),
            "updated_at": now - timedelta(days=2),
            "completed_at": now - timedelta(days=2) + timedelta(minutes=30),
            "error_details": "EC2 instance launch failed",
            "cost_estimate": {"ec2": 25.0}
        },
        {
            "id": "deploy3",
            "tenant_id": "tenant123",
            "user_id": "user123",
            "app_id": "app1",
            "env_id": "env1",
            "status": "applying",
            "progress": 75,
            "current_step": "Configuring monitoring",
            "aws_region": "us-east-1",
            "created_at": now - timedelta(minutes=10),
            "updated_at": now - timedelta(minutes=1),
            "completed_at": None,
            "cost_estimate": {"ec2": 40.0}
        }
    ]
    
    docs = []
    for deployment in deployments:
        doc = Mock()
        doc.to_dict.return_value = deployment
        docs.append(doc)
    
    return docs


class TestDeploymentHistory:
    """Tests for deployment history endpoint."""
    
    @pytest.mark.asyncio
    async def test_get_deployment_history_success(
        self, 
        mock_user, 
        mock_user_doc, 
        mock_deployment_docs
    ):
        """Test successful retrieval of deployment history."""
        with patch('core.routes.deploy.routes.get_db') as mock_db:
            # Setup mocks
            mock_firestore = Mock()
            mock_db.return_value = mock_firestore
            
            # Mock user document
            mock_firestore.collection.return_value.document.return_value.get.return_value = mock_user_doc
            
            # Mock deployment query
            mock_query = Mock()
            mock_query.where.return_value = mock_query
            mock_query.order_by.return_value = mock_query
            mock_query.stream.return_value = mock_deployment_docs
            
            mock_firestore.collection.return_value.where.return_value = mock_query
            
            # Call endpoint
            result = await get_deployment_history(user=mock_user)
            
            # Assertions
            assert "deployments" in result
            assert "total" in result
            assert "page" in result
            assert "page_size" in result
            assert "total_pages" in result
            
            assert result["total"] == 3
            assert result["page"] == 1
            assert result["page_size"] == 20
            assert len(result["deployments"]) == 3
    
    @pytest.mark.asyncio
    async def test_get_deployment_history_with_filters(
        self, 
        mock_user, 
        mock_user_doc, 
        mock_deployment_docs
    ):
        """Test deployment history with status filter."""
        with patch('core.routes.deploy.routes.get_db') as mock_db:
            # Setup mocks
            mock_firestore = Mock()
            mock_db.return_value = mock_firestore
            
            # Mock user document
            mock_firestore.collection.return_value.document.return_value.get.return_value = mock_user_doc
            
            # Mock deployment query with filter
            mock_query = Mock()
            mock_query.where.return_value = mock_query
            mock_query.order_by.return_value = mock_query
            
            # Return only succeeded deployments
            succeeded_docs = [doc for doc in mock_deployment_docs if doc.to_dict()["status"] == "succeeded"]
            mock_query.stream.return_value = succeeded_docs
            
            mock_firestore.collection.return_value.where.return_value = mock_query
            
            # Call endpoint with status filter
            result = await get_deployment_history(
                user=mock_user,
                deployment_status="succeeded"
            )
            
            # Assertions
            assert result["total"] == 1
            assert result["deployments"][0]["status"] == "succeeded"
    
    @pytest.mark.asyncio
    async def test_get_deployment_history_pagination(
        self, 
        mock_user, 
        mock_user_doc
    ):
        """Test deployment history pagination."""
        with patch('core.routes.deploy.routes.get_db') as mock_db:
            # Setup mocks
            mock_firestore = Mock()
            mock_db.return_value = mock_firestore
            
            # Mock user document
            mock_firestore.collection.return_value.document.return_value.get.return_value = mock_user_doc
            
            # Create 25 mock deployments for pagination test
            now = datetime.utcnow()
            mock_docs = []
            for i in range(25):
                doc = Mock()
                doc.to_dict.return_value = {
                    "id": f"deploy{i}",
                    "tenant_id": "tenant123",
                    "user_id": "user123",
                    "app_id": "app1",
                    "env_id": "env1",
                    "status": "succeeded",
                    "progress": 100,
                    "current_step": "Completed",
                    "aws_region": "us-east-1",
                    "created_at": now - timedelta(days=i),
                    "updated_at": now - timedelta(days=i),
                    "completed_at": now - timedelta(days=i) + timedelta(hours=1),
                    "cost_estimate": {"ec2": 50.0}
                }
                mock_docs.append(doc)
            
            # Mock deployment query
            mock_query = Mock()
            mock_query.where.return_value = mock_query
            mock_query.order_by.return_value = mock_query
            mock_query.stream.return_value = mock_docs
            
            mock_firestore.collection.return_value.where.return_value = mock_query
            
            # Call endpoint - page 1
            result_page1 = await get_deployment_history(user=mock_user, page=1)
            
            # Assertions for page 1
            assert result_page1["total"] == 25
            assert result_page1["page"] == 1
            assert result_page1["page_size"] == 20
            assert result_page1["total_pages"] == 2
            assert len(result_page1["deployments"]) == 20
            
            # Call endpoint - page 2
            result_page2 = await get_deployment_history(user=mock_user, page=2)
            
            # Assertions for page 2
            assert result_page2["total"] == 25
            assert result_page2["page"] == 2
            assert len(result_page2["deployments"]) == 5
    
    @pytest.mark.asyncio
    async def test_get_deployment_history_user_not_found(self, mock_user):
        """Test deployment history when user not found."""
        with patch('core.routes.deploy.routes.get_db') as mock_db:
            # Setup mocks
            mock_firestore = Mock()
            mock_db.return_value = mock_firestore
            
            # Mock user document not found
            mock_user_doc = Mock()
            mock_user_doc.exists = False
            mock_firestore.collection.return_value.document.return_value.get.return_value = mock_user_doc
            
            # Call endpoint and expect exception
            with pytest.raises(HTTPException) as exc_info:
                await get_deployment_history(user=mock_user)
            
            assert exc_info.value.status_code == 404
            assert "User not found" in exc_info.value.detail


class TestDeploymentMetrics:
    """Tests for deployment metrics endpoint."""
    
    @pytest.mark.asyncio
    async def test_get_deployment_metrics_success(
        self, 
        mock_user, 
        mock_user_doc, 
        mock_deployment_docs
    ):
        """Test successful retrieval of deployment metrics."""
        with patch('core.routes.deploy.routes.get_db') as mock_db:
            # Setup mocks
            mock_firestore = Mock()
            mock_db.return_value = mock_firestore
            
            # Mock user document
            mock_firestore.collection.return_value.document.return_value.get.return_value = mock_user_doc
            
            # Mock deployment query
            mock_query = Mock()
            mock_query.where.return_value = mock_query
            mock_query.stream.return_value = mock_deployment_docs
            
            mock_firestore.collection.return_value.where.return_value = mock_query
            
            # Call endpoint
            result = await get_deployment_metrics(user=mock_user)
            
            # Assertions
            assert "total_deployments" in result
            assert "success_rate" in result
            assert "average_deployment_time" in result
            assert "deployments_by_status" in result
            assert "deployments_by_day" in result
            assert "total_cost_this_month" in result
            
            assert result["total_deployments"] == 3
            assert result["success_rate"] > 0
            assert isinstance(result["deployments_by_status"], dict)
            assert isinstance(result["deployments_by_day"], list)
    
    @pytest.mark.asyncio
    async def test_get_deployment_metrics_success_rate_calculation(
        self, 
        mock_user, 
        mock_user_doc
    ):
        """Test success rate calculation in metrics."""
        with patch('core.routes.deploy.routes.get_db') as mock_db:
            # Setup mocks
            mock_firestore = Mock()
            mock_db.return_value = mock_firestore
            
            # Mock user document
            mock_firestore.collection.return_value.document.return_value.get.return_value = mock_user_doc
            
            # Create mock deployments: 3 succeeded, 1 failed
            now = datetime.utcnow()
            mock_docs = []
            for i in range(4):
                doc = Mock()
                status = "succeeded" if i < 3 else "failed"
                doc.to_dict.return_value = {
                    "id": f"deploy{i}",
                    "tenant_id": "tenant123",
                    "user_id": "user123",
                    "status": status,
                    "created_at": now - timedelta(days=i),
                    "completed_at": now - timedelta(days=i) + timedelta(hours=1),
                    "cost_estimate": {"ec2": 50.0}
                }
                mock_docs.append(doc)
            
            # Mock deployment query
            mock_query = Mock()
            mock_query.where.return_value = mock_query
            mock_query.stream.return_value = mock_docs
            
            mock_firestore.collection.return_value.where.return_value = mock_query
            
            # Call endpoint
            result = await get_deployment_metrics(user=mock_user)
            
            # Assertions - 3 out of 4 succeeded = 75%
            assert result["success_rate"] == 75.0
            assert result["deployments_by_status"]["succeeded"] == 3
            assert result["deployments_by_status"]["failed"] == 1


class TestActiveDeployments:
    """Tests for active deployments endpoint."""
    
    @pytest.mark.asyncio
    async def test_get_active_deployments_success(
        self, 
        mock_user, 
        mock_user_doc
    ):
        """Test successful retrieval of active deployments."""
        with patch('core.routes.deploy.routes.get_db') as mock_db:
            # Setup mocks
            mock_firestore = Mock()
            mock_db.return_value = mock_firestore
            
            # Mock user document
            mock_firestore.collection.return_value.document.return_value.get.return_value = mock_user_doc
            
            # Create mock active deployments
            now = datetime.utcnow()
            active_docs = []
            for i, status in enumerate(["pending", "applying"]):
                doc = Mock()
                doc.to_dict.return_value = {
                    "id": f"deploy{i}",
                    "tenant_id": "tenant123",
                    "user_id": "user123",
                    "app_id": "app1",
                    "env_id": "env1",
                    "status": status,
                    "progress": 50 + i * 10,
                    "current_step": f"Step {i}",
                    "aws_region": "us-east-1",
                    "created_at": now - timedelta(minutes=i * 5),
                    "updated_at": now - timedelta(minutes=1)
                }
                active_docs.append(doc)
            
            # Mock deployment query
            mock_query = Mock()
            mock_query.where.return_value = mock_query
            mock_query.order_by.return_value = mock_query
            mock_query.stream.return_value = active_docs
            
            mock_firestore.collection.return_value.where.return_value = mock_query
            
            # Call endpoint
            result = await get_active_deployments(user=mock_user)
            
            # Assertions
            assert "deployments" in result
            assert "count" in result
            assert result["count"] == 2
            assert len(result["deployments"]) == 2
            
            # Verify statuses are active
            statuses = [d["status"] for d in result["deployments"]]
            assert "pending" in statuses or "applying" in statuses
    
    @pytest.mark.asyncio
    async def test_get_active_deployments_empty(
        self, 
        mock_user, 
        mock_user_doc
    ):
        """Test active deployments when none are active."""
        with patch('core.routes.deploy.routes.get_db') as mock_db:
            # Setup mocks
            mock_firestore = Mock()
            mock_db.return_value = mock_firestore
            
            # Mock user document
            mock_firestore.collection.return_value.document.return_value.get.return_value = mock_user_doc
            
            # Mock empty deployment query
            mock_query = Mock()
            mock_query.where.return_value = mock_query
            mock_query.order_by.return_value = mock_query
            mock_query.stream.return_value = []
            
            mock_firestore.collection.return_value.where.return_value = mock_query
            
            # Call endpoint
            result = await get_active_deployments(user=mock_user)
            
            # Assertions
            assert result["count"] == 0
            assert len(result["deployments"]) == 0


