"""Unit tests for Cost Threshold Service."""

import pytest
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime

from services.cost_threshold_service import CostThresholdService


class TestCostThresholdService:
    """Test suite for CostThresholdService."""

    @pytest.fixture
    def mock_firestore(self):
        """Create mock Firestore client."""
        mock_client = Mock()
        mock_collection = Mock()
        mock_document = Mock()
        
        mock_client.collection.return_value = mock_collection
        mock_collection.document.return_value = mock_document
        
        return mock_client

    @pytest.fixture
    def service(self, mock_firestore):
        """Create CostThresholdService instance with mock Firestore."""
        return CostThresholdService(firestore_client=mock_firestore)

    @pytest.fixture
    def service_no_firestore(self):
        """Create CostThresholdService instance without Firestore."""
        return CostThresholdService(firestore_client=None)

    @pytest.mark.asyncio
    async def test_get_user_cost_threshold_with_firestore(self, service, mock_firestore):
        """Test getting user cost threshold from Firestore."""
        # Setup mock
        mock_doc = Mock()
        mock_doc.exists = True
        mock_doc.to_dict.return_value = {
            'deployment_preferences': {
                'cost_threshold_alert': 150.0
            }
        }
        
        mock_firestore.collection.return_value.document.return_value.get.return_value = mock_doc

        # Execute
        threshold = await service.get_user_cost_threshold("user123")

        # Assert
        assert threshold == 150.0
        mock_firestore.collection.assert_called_with('users')
        mock_firestore.collection.return_value.document.assert_called_with('user123')

    @pytest.mark.asyncio
    async def test_get_user_cost_threshold_user_not_found(self, service, mock_firestore):
        """Test getting cost threshold when user doesn't exist."""
        # Setup mock
        mock_doc = Mock()
        mock_doc.exists = False
        
        mock_firestore.collection.return_value.document.return_value.get.return_value = mock_doc

        # Execute
        threshold = await service.get_user_cost_threshold("user123")

        # Assert - should return default threshold
        assert threshold == 100.0

    @pytest.mark.asyncio
    async def test_get_user_cost_threshold_no_firestore(self, service_no_firestore):
        """Test getting cost threshold without Firestore."""
        # Execute
        threshold = await service_no_firestore.get_user_cost_threshold("user123")

        # Assert - should return default threshold
        assert threshold == 100.0

    @pytest.mark.asyncio
    async def test_get_user_cost_threshold_with_tenant(self, service, mock_firestore):
        """Test getting user cost threshold with tenant isolation."""
        # Setup mock
        mock_doc = Mock()
        mock_doc.exists = True
        mock_doc.to_dict.return_value = {
            'deployment_preferences': {
                'cost_threshold_alert': 200.0
            }
        }
        
        mock_firestore.collection.return_value.document.return_value.get.return_value = mock_doc

        # Execute
        threshold = await service.get_user_cost_threshold("user123", tenant_id="tenant456")

        # Assert
        assert threshold == 200.0

    @pytest.mark.asyncio
    async def test_set_user_cost_threshold_success(self, service, mock_firestore):
        """Test setting user cost threshold successfully."""
        # Setup mock
        mock_update = Mock()
        mock_firestore.collection.return_value.document.return_value.update = mock_update

        # Execute
        result = await service.set_user_cost_threshold("user123", 250.0)

        # Assert
        assert result is True
        mock_update.assert_called_once()
        call_args = mock_update.call_args[0][0]
        assert call_args['deployment_preferences.cost_threshold_alert'] == 250.0
        assert 'updated_at' in call_args

    @pytest.mark.asyncio
    async def test_set_user_cost_threshold_negative_value(self, service):
        """Test setting negative cost threshold raises ValueError."""
        with pytest.raises(ValueError, match="Cost threshold must be non-negative"):
            await service.set_user_cost_threshold("user123", -50.0)

    @pytest.mark.asyncio
    async def test_set_user_cost_threshold_no_firestore(self, service_no_firestore):
        """Test setting cost threshold without Firestore."""
        # Execute
        result = await service_no_firestore.set_user_cost_threshold("user123", 150.0)

        # Assert - should return False
        assert result is False

    @pytest.mark.asyncio
    async def test_check_approval_required_exceeds_threshold(self, service, mock_firestore):
        """Test approval check when cost exceeds threshold."""
        # Setup mock
        mock_doc = Mock()
        mock_doc.exists = True
        mock_doc.to_dict.return_value = {
            'deployment_preferences': {
                'cost_threshold_alert': 100.0
            }
        }
        
        mock_firestore.collection.return_value.document.return_value.get.return_value = mock_doc

        # Execute
        result = await service.check_approval_required("user123", 150.0)

        # Assert
        assert result["approval_required"] is True
        assert result["threshold"] == 100.0
        assert result["estimated_cost"] == 150.0
        assert "exceeds threshold" in result["message"]

    @pytest.mark.asyncio
    async def test_check_approval_required_within_threshold(self, service, mock_firestore):
        """Test approval check when cost is within threshold."""
        # Setup mock
        mock_doc = Mock()
        mock_doc.exists = True
        mock_doc.to_dict.return_value = {
            'deployment_preferences': {
                'cost_threshold_alert': 200.0
            }
        }
        
        mock_firestore.collection.return_value.document.return_value.get.return_value = mock_doc

        # Execute
        result = await service.check_approval_required("user123", 150.0)

        # Assert
        assert result["approval_required"] is False
        assert result["threshold"] == 200.0
        assert result["estimated_cost"] == 150.0
        assert "within threshold" in result["message"]

    @pytest.mark.asyncio
    async def test_record_approval_decision_success(self, service, mock_firestore):
        """Test recording approval decision successfully."""
        # Setup mock
        mock_collection = Mock()
        mock_doc_ref = Mock()
        mock_firestore.collection.return_value = mock_collection
        mock_collection.document.return_value = mock_doc_ref

        # Execute
        result = await service.record_approval_decision(
            deployment_id="deploy123",
            user_id="user123",
            approved=True,
            estimated_cost=150.0,
            threshold=100.0,
            tenant_id="tenant456"
        )

        # Assert
        assert result is True
        mock_firestore.collection.assert_called_with('approval_decisions')
        mock_doc_ref.set.assert_called_once()
        
        call_args = mock_doc_ref.set.call_args[0][0]
        assert call_args['deployment_id'] == "deploy123"
        assert call_args['user_id'] == "user123"
        assert call_args['approved'] is True
        assert call_args['estimated_cost'] == 150.0
        assert call_args['threshold'] == 100.0
        assert call_args['tenant_id'] == "tenant456"
        assert call_args['decision_type'] == 'cost_threshold'

    @pytest.mark.asyncio
    async def test_record_approval_decision_no_firestore(self, service_no_firestore):
        """Test recording approval decision without Firestore."""
        # Execute
        result = await service_no_firestore.record_approval_decision(
            deployment_id="deploy123",
            user_id="user123",
            approved=True,
            estimated_cost=150.0,
            threshold=100.0
        )

        # Assert - should return False
        assert result is False

    def test_get_default_threshold(self, service):
        """Test getting default threshold."""
        threshold = service.get_default_threshold()
        assert threshold == 100.0

    @pytest.mark.asyncio
    async def test_get_auto_approve_setting_enabled(self, service, mock_firestore):
        """Test getting auto-approve setting when enabled."""
        # Setup mock
        mock_doc = Mock()
        mock_doc.exists = True
        mock_doc.to_dict.return_value = {
            'deployment_preferences': {
                'auto_approve_low_cost': True
            }
        }
        
        mock_firestore.collection.return_value.document.return_value.get.return_value = mock_doc

        # Execute
        auto_approve = await service.get_auto_approve_setting("user123")

        # Assert
        assert auto_approve is True

    @pytest.mark.asyncio
    async def test_get_auto_approve_setting_disabled(self, service, mock_firestore):
        """Test getting auto-approve setting when disabled."""
        # Setup mock
        mock_doc = Mock()
        mock_doc.exists = True
        mock_doc.to_dict.return_value = {
            'deployment_preferences': {
                'auto_approve_low_cost': False
            }
        }
        
        mock_firestore.collection.return_value.document.return_value.get.return_value = mock_doc

        # Execute
        auto_approve = await service.get_auto_approve_setting("user123")

        # Assert
        assert auto_approve is False

    @pytest.mark.asyncio
    async def test_get_auto_approve_setting_user_not_found(self, service, mock_firestore):
        """Test getting auto-approve setting when user doesn't exist."""
        # Setup mock
        mock_doc = Mock()
        mock_doc.exists = False
        
        mock_firestore.collection.return_value.document.return_value.get.return_value = mock_doc

        # Execute
        auto_approve = await service.get_auto_approve_setting("user123")

        # Assert - should return False by default
        assert auto_approve is False

    @pytest.mark.asyncio
    async def test_get_auto_approve_setting_no_firestore(self, service_no_firestore):
        """Test getting auto-approve setting without Firestore."""
        # Execute
        auto_approve = await service_no_firestore.get_auto_approve_setting("user123")

        # Assert - should return False
        assert auto_approve is False

    @pytest.mark.asyncio
    async def test_get_user_cost_threshold_error_handling(self, service, mock_firestore):
        """Test error handling when Firestore query fails."""
        # Setup mock to raise exception
        mock_firestore.collection.return_value.document.return_value.get.side_effect = Exception("Firestore error")

        # Execute
        threshold = await service.get_user_cost_threshold("user123")

        # Assert - should return default threshold on error
        assert threshold == 100.0

    @pytest.mark.asyncio
    async def test_set_user_cost_threshold_error_handling(self, service, mock_firestore):
        """Test error handling when Firestore update fails."""
        # Setup mock to raise exception
        mock_firestore.collection.return_value.document.return_value.update.side_effect = Exception("Firestore error")

        # Execute
        result = await service.set_user_cost_threshold("user123", 150.0)

        # Assert - should return False on error
        assert result is False

    @pytest.mark.asyncio
    async def test_check_approval_required_zero_cost(self, service, mock_firestore):
        """Test approval check with zero cost."""
        # Setup mock
        mock_doc = Mock()
        mock_doc.exists = True
        mock_doc.to_dict.return_value = {
            'deployment_preferences': {
                'cost_threshold_alert': 100.0
            }
        }
        
        mock_firestore.collection.return_value.document.return_value.get.return_value = mock_doc

        # Execute
        result = await service.check_approval_required("user123", 0.0)

        # Assert
        assert result["approval_required"] is False
        assert result["estimated_cost"] == 0.0

    @pytest.mark.asyncio
    async def test_check_approval_required_exact_threshold(self, service, mock_firestore):
        """Test approval check when cost exactly equals threshold."""
        # Setup mock
        mock_doc = Mock()
        mock_doc.exists = True
        mock_doc.to_dict.return_value = {
            'deployment_preferences': {
                'cost_threshold_alert': 100.0
            }
        }
        
        mock_firestore.collection.return_value.document.return_value.get.return_value = mock_doc

        # Execute
        result = await service.check_approval_required("user123", 100.0)

        # Assert - at threshold should not require approval
        assert result["approval_required"] is False
        assert result["estimated_cost"] == 100.0
