"""Property-based test for automatic rollback on failure.

**Property 5: Automatic Rollback on Failure**
**Validates: Requirements 3.7, 7.1**

Property: When a deployment fails, all provisioned resources SHALL be automatically
cleaned up in reverse order of creation.
"""

import pytest
from hypothesis import given, strategies as st, settings, assume
from typing import List, Dict, Any
from unittest.mock import AsyncMock, MagicMock, patch

from aws.integration_layer import (
    AWSIntegrationLayer,
    AWSCredentials,
    ProvisioningResult,
    ResourceDeletionManager,
)


# Strategy for generating resource types
resource_types = st.sampled_from([
    "EC2Instance",
    "SecurityGroup",
    "RDSInstance",
    "LambdaFunction",
    "S3Bucket",
    "CloudFormationStack",
])


# Strategy for generating provisioned resources
@st.composite
def provisioned_resource(draw):
    """Generate a ProvisioningResult for testing."""
    resource_type = draw(resource_types)
    resource_id = draw(st.text(min_size=1, max_size=50, alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd'), min_codepoint=48, max_codepoint=122)))
    
    return ProvisioningResult(
        success=True,
        resource_id=resource_id,
        resource_type=resource_type,
        resource_arn=f"arn:aws:{resource_type.lower()}:us-east-1:123456789012:{resource_type.lower()}/{resource_id}",
        details={"created_at": "2024-01-01T00:00:00Z"}
    )


# Strategy for generating lists of provisioned resources
provisioned_resources_list = st.lists(
    provisioned_resource(),
    min_size=1,
    max_size=10
)


@pytest.mark.asyncio
@given(resources=provisioned_resources_list)
@settings(max_examples=100, deadline=None)
async def test_automatic_rollback_deletes_all_resources(resources: List[ProvisioningResult]):
    """
    Property: When rollback is triggered, ALL provisioned resources are deleted.
    
    For any list of provisioned resources, calling delete_resources should
    attempt to delete every resource in the list.
    """
    # Arrange
    credentials = AWSCredentials(
        access_key_id="test_key",
        secret_access_key="test_secret",
        region="us-east-1"
    )
    
    aws_layer = AWSIntegrationLayer(credentials)
    deletion_manager = ResourceDeletionManager(aws_layer)
    
    # Mock the _delete_resource method to track deletions
    deleted_resources = []
    
    async def mock_delete(resource: ProvisioningResult) -> bool:
        deleted_resources.append(resource.resource_id)
        return True
    
    deletion_manager._delete_resource = mock_delete
    
    # Act
    result = await deletion_manager.delete_resources(resources, reverse_order=True)
    
    # Assert: All resources should be deleted
    assert result['total'] == len(resources), "Total count should match input resources"
    assert result['successful'] == len(resources), "All deletions should succeed"
    assert result['failed'] == 0, "No deletions should fail"
    assert len(deleted_resources) == len(resources), "All resources should be deleted"
    
    # Verify all resource IDs were deleted
    resource_ids = {r.resource_id for r in resources}
    deleted_ids = set(deleted_resources)
    assert resource_ids == deleted_ids, "All resource IDs should be deleted"


@pytest.mark.asyncio
@given(resources=provisioned_resources_list)
@settings(max_examples=100, deadline=None)
async def test_automatic_rollback_reverse_order(resources: List[ProvisioningResult]):
    """
    Property: Resources are deleted in REVERSE order of creation.
    
    For any list of provisioned resources, when reverse_order=True,
    resources should be deleted in the opposite order they were created.
    """
    # Assume we have at least 2 resources to test ordering
    assume(len(resources) >= 2)
    
    # Arrange
    credentials = AWSCredentials(
        access_key_id="test_key",
        secret_access_key="test_secret",
        region="us-east-1"
    )
    
    aws_layer = AWSIntegrationLayer(credentials)
    deletion_manager = ResourceDeletionManager(aws_layer)
    
    # Track deletion order
    deletion_order = []
    
    async def mock_delete(resource: ProvisioningResult) -> bool:
        deletion_order.append(resource.resource_id)
        return True
    
    deletion_manager._delete_resource = mock_delete
    
    # Act
    await deletion_manager.delete_resources(resources, reverse_order=True)
    
    # Assert: Deletion order should be reverse of creation order
    expected_order = [r.resource_id for r in reversed(resources)]
    assert deletion_order == expected_order, "Resources should be deleted in reverse order"


@pytest.mark.asyncio
@given(
    resources=provisioned_resources_list,
    failure_index=st.integers(min_value=0, max_value=9)
)
@settings(max_examples=100, deadline=None)
async def test_automatic_rollback_continues_on_failure(
    resources: List[ProvisioningResult],
    failure_index: int
):
    """
    Property: Rollback continues even if individual resource deletions fail.
    
    For any list of resources, if one deletion fails, the rollback process
    should continue attempting to delete remaining resources.
    """
    # Ensure failure_index is within bounds
    assume(failure_index < len(resources))
    
    # Arrange
    credentials = AWSCredentials(
        access_key_id="test_key",
        secret_access_key="test_secret",
        region="us-east-1"
    )
    
    aws_layer = AWSIntegrationLayer(credentials)
    deletion_manager = ResourceDeletionManager(aws_layer)
    
    # Track deletion attempts
    deletion_attempts = []
    failed_resource_id = None
    
    async def mock_delete(resource: ProvisioningResult) -> bool:
        nonlocal failed_resource_id
        deletion_attempts.append(resource.resource_id)
        # Fail at the specified index (in reverse order)
        reversed_resources = list(reversed(resources))
        if len(deletion_attempts) - 1 == failure_index:
            failed_resource_id = resource.resource_id
            return False
        return True
    
    deletion_manager._delete_resource = mock_delete
    
    # Act
    result = await deletion_manager.delete_resources(resources, reverse_order=True)
    
    # Assert: All resources should be attempted, even after failure
    assert len(deletion_attempts) == len(resources), "All resources should be attempted"
    assert result['failed'] >= 1, "At least one deletion should fail"
    assert result['successful'] >= len(resources) - 1, "Most deletions should succeed"


@pytest.mark.asyncio
@given(resources=provisioned_resources_list)
@settings(max_examples=100, deadline=None)
async def test_automatic_rollback_logs_operations(resources: List[ProvisioningResult]):
    """
    Property: All rollback operations are logged.
    
    For any list of resources, the deletion manager should log every
    deletion attempt (success or failure).
    """
    # Arrange
    credentials = AWSCredentials(
        access_key_id="test_key",
        secret_access_key="test_secret",
        region="us-east-1"
    )
    
    aws_layer = AWSIntegrationLayer(credentials)
    deletion_manager = ResourceDeletionManager(aws_layer)
    
    # Mock deletion
    async def mock_delete(resource: ProvisioningResult) -> bool:
        return True
    
    deletion_manager._delete_resource = mock_delete
    
    # Act
    result = await deletion_manager.delete_resources(resources, reverse_order=True)
    
    # Assert: Log should contain entries for all resources
    deletion_log = result['log']
    assert len(deletion_log) == len(resources), "Log should contain entry for each resource"
    
    # Verify log entries have required fields
    for log_entry in deletion_log:
        assert 'timestamp' in log_entry, "Log entry should have timestamp"
        assert 'resource_id' in log_entry, "Log entry should have resource_id"
        assert 'resource_type' in log_entry, "Log entry should have resource_type"
        assert 'success' in log_entry, "Log entry should have success status"


@pytest.mark.asyncio
@given(resources=provisioned_resources_list)
@settings(max_examples=100, deadline=None)
async def test_automatic_rollback_idempotent(resources: List[ProvisioningResult]):
    """
    Property: Rollback is idempotent - can be called multiple times safely.
    
    For any list of resources, calling delete_resources multiple times
    should not cause errors (deletions of already-deleted resources should
    be handled gracefully).
    """
    # Arrange
    credentials = AWSCredentials(
        access_key_id="test_key",
        secret_access_key="test_secret",
        region="us-east-1"
    )
    
    aws_layer = AWSIntegrationLayer(credentials)
    deletion_manager = ResourceDeletionManager(aws_layer)
    
    # Track deletion calls
    deletion_calls = []
    
    async def mock_delete(resource: ProvisioningResult) -> bool:
        deletion_calls.append(resource.resource_id)
        # First call succeeds, subsequent calls return False (already deleted)
        if deletion_calls.count(resource.resource_id) == 1:
            return True
        return False
    
    deletion_manager._delete_resource = mock_delete
    
    # Act: Call delete_resources twice
    result1 = await deletion_manager.delete_resources(resources, reverse_order=True)
    
    # Clear log for second call
    deletion_manager.clear_deletion_log()
    
    result2 = await deletion_manager.delete_resources(resources, reverse_order=True)
    
    # Assert: Both calls should complete without exceptions
    assert result1['total'] == len(resources), "First call should process all resources"
    assert result2['total'] == len(resources), "Second call should process all resources"
    
    # Second call should show all as "failed" (already deleted)
    assert result2['failed'] == len(resources), "Second call should show resources already deleted"
