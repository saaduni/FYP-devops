"""Property-based test for resource cleanup completeness.

**Property 6: Resource Cleanup Completeness**
**Validates: Requirements 7.3**

Property: All provisioned resources SHALL be cleaned up completely, with no orphaned
resources remaining after rollback.
"""

import pytest
from hypothesis import given, strategies as st, settings, assume
from typing import List, Dict, Any, Set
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
    "IAMRole",
    "S3Bucket",
    "CloudFormationStack",
])


# Strategy for generating unique resource IDs
@st.composite
def unique_resource_id(draw):
    """Generate a unique resource ID."""
    prefix = draw(st.sampled_from(['i-', 'sg-', 'db-', 'lambda-', 'role-', 'bucket-', 'stack-']))
    suffix = draw(st.text(min_size=8, max_size=16, alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd'), min_codepoint=48, max_codepoint=122)))
    return f"{prefix}{suffix}"


# Strategy for generating provisioned resources with unique IDs
@st.composite
def provisioned_resource_unique(draw):
    """Generate a ProvisioningResult with unique ID for testing."""
    resource_type = draw(resource_types)
    resource_id = draw(unique_resource_id())
    
    return ProvisioningResult(
        success=True,
        resource_id=resource_id,
        resource_type=resource_type,
        resource_arn=f"arn:aws:{resource_type.lower()}:us-east-1:123456789012:{resource_type.lower()}/{resource_id}",
        details={"created_at": "2024-01-01T00:00:00Z"}
    )


# Strategy for generating lists of unique provisioned resources
unique_provisioned_resources_list = st.lists(
    provisioned_resource_unique(),
    min_size=1,
    max_size=10,
    unique_by=lambda r: r.resource_id
)


@pytest.mark.asyncio
@given(resources=unique_provisioned_resources_list)
@settings(max_examples=100, deadline=None)
async def test_resource_cleanup_completeness_all_deleted(resources: List[ProvisioningResult]):
    """
    Property: After cleanup, ALL resources are deleted with no orphans.
    
    For any list of provisioned resources, after calling delete_resources,
    every resource should be deleted (no orphaned resources).
    """
    # Arrange
    credentials = AWSCredentials(
        access_key_id="test_key",
        secret_access_key="test_secret",
        region="us-east-1"
    )
    
    aws_layer = AWSIntegrationLayer(credentials)
    deletion_manager = ResourceDeletionManager(aws_layer)
    
    # Track which resources still exist (simulated)
    existing_resources: Set[str] = {r.resource_id for r in resources}
    
    async def mock_delete(resource: ProvisioningResult) -> bool:
        # Remove from existing resources when deleted
        if resource.resource_id in existing_resources:
            existing_resources.remove(resource.resource_id)
            return True
        return False
    
    deletion_manager._delete_resource = mock_delete
    
    # Act
    result = await deletion_manager.delete_resources(resources, reverse_order=True)
    
    # Assert: No resources should remain (complete cleanup)
    assert len(existing_resources) == 0, f"Orphaned resources remain: {existing_resources}"
    assert result['successful'] == len(resources), "All deletions should succeed"


@pytest.mark.asyncio
@given(resources=unique_provisioned_resources_list)
@settings(max_examples=100, deadline=None)
async def test_resource_cleanup_completeness_no_duplicates(resources: List[ProvisioningResult]):
    """
    Property: Each resource is deleted exactly once (no duplicate deletions).
    
    For any list of unique resources, each resource should be deleted
    exactly one time during cleanup.
    """
    # Arrange
    credentials = AWSCredentials(
        access_key_id="test_key",
        secret_access_key="test_secret",
        region="us-east-1"
    )
    
    aws_layer = AWSIntegrationLayer(credentials)
    deletion_manager = ResourceDeletionManager(aws_layer)
    
    # Track deletion counts per resource
    deletion_counts: Dict[str, int] = {}
    
    async def mock_delete(resource: ProvisioningResult) -> bool:
        resource_id = resource.resource_id
        deletion_counts[resource_id] = deletion_counts.get(resource_id, 0) + 1
        return True
    
    deletion_manager._delete_resource = mock_delete
    
    # Act
    await deletion_manager.delete_resources(resources, reverse_order=True)
    
    # Assert: Each resource should be deleted exactly once
    for resource in resources:
        assert deletion_counts.get(resource.resource_id, 0) == 1, \
            f"Resource {resource.resource_id} deleted {deletion_counts.get(resource.resource_id, 0)} times, expected 1"


@pytest.mark.asyncio
@given(
    resources=unique_provisioned_resources_list,
    partial_failure_count=st.integers(min_value=0, max_value=5)
)
@settings(max_examples=100, deadline=None)
async def test_resource_cleanup_completeness_with_failures(
    resources: List[ProvisioningResult],
    partial_failure_count: int
):
    """
    Property: Cleanup attempts all resources even with partial failures.
    
    For any list of resources, even if some deletions fail, the cleanup
    process should attempt to delete all resources (best-effort cleanup).
    """
    # Ensure failure count doesn't exceed resource count
    assume(partial_failure_count <= len(resources))
    
    # Arrange
    credentials = AWSCredentials(
        access_key_id="test_key",
        secret_access_key="test_secret",
        region="us-east-1"
    )
    
    aws_layer = AWSIntegrationLayer(credentials)
    deletion_manager = ResourceDeletionManager(aws_layer)
    
    # Select resources to fail (first N in reverse order)
    reversed_resources = list(reversed(resources))
    resources_to_fail = {r.resource_id for r in reversed_resources[:partial_failure_count]}
    
    # Track deletion attempts
    attempted_deletions: Set[str] = set()
    successful_deletions: Set[str] = set()
    
    async def mock_delete(resource: ProvisioningResult) -> bool:
        attempted_deletions.add(resource.resource_id)
        
        # Fail specific resources
        if resource.resource_id in resources_to_fail:
            return False
        
        successful_deletions.add(resource.resource_id)
        return True
    
    deletion_manager._delete_resource = mock_delete
    
    # Act
    result = await deletion_manager.delete_resources(resources, reverse_order=True)
    
    # Assert: All resources should be attempted
    all_resource_ids = {r.resource_id for r in resources}
    assert attempted_deletions == all_resource_ids, "All resources should be attempted"
    
    # Assert: Successful deletions should be all except failed ones
    expected_successful = all_resource_ids - resources_to_fail
    assert successful_deletions == expected_successful, "Only non-failed resources should succeed"
    
    # Assert: Result counts should match
    assert result['total'] == len(resources), "Total should match resource count"
    assert result['successful'] == len(expected_successful), "Successful count should match"
    assert result['failed'] == partial_failure_count, "Failed count should match"


@pytest.mark.asyncio
@given(resources=unique_provisioned_resources_list)
@settings(max_examples=100, deadline=None)
async def test_resource_cleanup_completeness_log_completeness(resources: List[ProvisioningResult]):
    """
    Property: Cleanup log contains entries for ALL resources.
    
    For any list of resources, the deletion log should contain an entry
    for every resource (complete audit trail).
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
    
    # Assert: Log should have entry for each resource
    deletion_log = result['log']
    assert len(deletion_log) == len(resources), "Log should have entry for each resource"
    
    # Verify all resource IDs are in log
    logged_resource_ids = {entry['resource_id'] for entry in deletion_log}
    expected_resource_ids = {r.resource_id for r in resources}
    assert logged_resource_ids == expected_resource_ids, "All resource IDs should be logged"
    
    # Verify log entries have complete information
    for entry in deletion_log:
        assert 'timestamp' in entry, "Log entry should have timestamp"
        assert 'resource_id' in entry, "Log entry should have resource_id"
        assert 'resource_type' in entry, "Log entry should have resource_type"
        assert 'resource_arn' in entry, "Log entry should have resource_arn"
        assert 'success' in entry, "Log entry should have success status"


@pytest.mark.asyncio
@given(resources=unique_provisioned_resources_list)
@settings(max_examples=100, deadline=None)
async def test_resource_cleanup_completeness_no_side_effects(resources: List[ProvisioningResult]):
    """
    Property: Cleanup only affects specified resources (no side effects).
    
    For any list of resources, cleanup should only delete those specific
    resources and not affect any other resources.
    """
    # Arrange
    credentials = AWSCredentials(
        access_key_id="test_key",
        secret_access_key="test_secret",
        region="us-east-1"
    )
    
    aws_layer = AWSIntegrationLayer(credentials)
    deletion_manager = ResourceDeletionManager(aws_layer)
    
    # Simulate other resources that should NOT be deleted
    other_resources = {f"other-resource-{i}" for i in range(5)}
    all_resources = {r.resource_id for r in resources} | other_resources
    
    # Track which resources were deleted
    deleted_resources: Set[str] = set()
    
    async def mock_delete(resource: ProvisioningResult) -> bool:
        deleted_resources.add(resource.resource_id)
        return True
    
    deletion_manager._delete_resource = mock_delete
    
    # Act
    await deletion_manager.delete_resources(resources, reverse_order=True)
    
    # Assert: Only specified resources should be deleted
    expected_deleted = {r.resource_id for r in resources}
    assert deleted_resources == expected_deleted, "Only specified resources should be deleted"
    
    # Assert: Other resources should remain untouched
    remaining_resources = all_resources - deleted_resources
    assert other_resources.issubset(remaining_resources), "Other resources should not be affected"
