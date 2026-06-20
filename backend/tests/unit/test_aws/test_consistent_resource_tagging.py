"""Property-based test for consistent resource tagging.

**Property 12: Consistent Resource Tagging**
**Validates: Requirements 4.2**

Property: All provisioned AWS resources SHALL have consistent tags including
ManagedBy, Platform, DeploymentId, TenantId, Application, Environment, and CreatedAt.
"""

import pytest
from hypothesis import given, strategies as st, settings
from typing import List, Dict
from datetime import datetime

from aws.integration_layer import ResourceTag, ResourceTagger


# Strategies for tag values
deployment_ids = st.text(min_size=10, max_size=50, alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd', 'Pd'), min_codepoint=45, max_codepoint=122))
tenant_ids = st.text(min_size=5, max_size=30, alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd'), min_codepoint=48, max_codepoint=122))
app_names = st.text(min_size=3, max_size=50, alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd', 'Pd'), min_codepoint=45, max_codepoint=122))
environments = st.sampled_from(['dev', 'staging', 'prod', 'test'])
additional_tags_dict = st.dictionaries(
    keys=st.text(min_size=1, max_size=20, alphabet=st.characters(whitelist_categories=('Lu', 'Ll'), min_codepoint=65, max_codepoint=122)),
    values=st.text(min_size=1, max_size=50, alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd', 'Pd'), min_codepoint=45, max_codepoint=122)),
    max_size=5
)


@given(
    deployment_id=deployment_ids,
    tenant_id=tenant_ids,
    app_name=app_names,
    environment=environments,
    additional_tags=additional_tags_dict
)
@settings(max_examples=100)
def test_consistent_tagging_standard_tags_present(
    deployment_id: str,
    tenant_id: str,
    app_name: str,
    environment: str,
    additional_tags: Dict[str, str]
):
    """
    Property: All resources have standard tags (ManagedBy, Platform, etc.).
    
    For any deployment parameters, created tags should always include
    the standard tags defined by the system.
    """
    # Act
    tags = ResourceTagger.create_tags(
        deployment_id=deployment_id,
        tenant_id=tenant_id,
        app_name=app_name,
        environment=environment,
        additional_tags=additional_tags
    )
    
    # Convert to dict for easier assertion
    tag_dict = {tag.key: tag.value for tag in tags}
    
    # Assert: Standard tags are present
    assert 'ManagedBy' in tag_dict, "ManagedBy tag should be present"
    assert tag_dict['ManagedBy'] == 'DevOpsAIAgent', "ManagedBy should be DevOpsAIAgent"
    
    assert 'Platform' in tag_dict, "Platform tag should be present"
    assert tag_dict['Platform'] == 'DevOpsAI', "Platform should be DevOpsAI"
    
    assert 'DeploymentId' in tag_dict, "DeploymentId tag should be present"
    assert tag_dict['DeploymentId'] == deployment_id, "DeploymentId should match input"
    
    assert 'TenantId' in tag_dict, "TenantId tag should be present"
    assert tag_dict['TenantId'] == tenant_id, "TenantId should match input"
    
    assert 'Application' in tag_dict, "Application tag should be present"
    assert tag_dict['Application'] == app_name, "Application should match input"
    
    assert 'Environment' in tag_dict, "Environment tag should be present"
    assert tag_dict['Environment'] == environment, "Environment should match input"
    
    assert 'CreatedAt' in tag_dict, "CreatedAt tag should be present"


@given(
    deployment_id=deployment_ids,
    tenant_id=tenant_ids,
    app_name=app_names,
    environment=environments,
    additional_tags=additional_tags_dict
)
@settings(max_examples=100)
def test_consistent_tagging_additional_tags_preserved(
    deployment_id: str,
    tenant_id: str,
    app_name: str,
    environment: str,
    additional_tags: Dict[str, str]
):
    """
    Property: Additional tags are preserved alongside standard tags.
    
    For any additional tags provided, they should be included in the
    final tag set without overwriting standard tags.
    """
    # Act
    tags = ResourceTagger.create_tags(
        deployment_id=deployment_id,
        tenant_id=tenant_id,
        app_name=app_name,
        environment=environment,
        additional_tags=additional_tags
    )
    
    # Convert to dict
    tag_dict = {tag.key: tag.value for tag in tags}
    
    # Assert: All additional tags are present
    for key, value in additional_tags.items():
        assert key in tag_dict, f"Additional tag {key} should be present"
        assert tag_dict[key] == value, f"Additional tag {key} should have value {value}"


@given(
    deployment_id=deployment_ids,
    tenant_id=tenant_ids,
    app_name=app_names,
    environment=environments
)
@settings(max_examples=100)
def test_consistent_tagging_boto3_format_conversion(
    deployment_id: str,
    tenant_id: str,
    app_name: str,
    environment: str
):
    """
    Property: Tags can be converted to boto3 format correctly.
    
    For any set of tags, conversion to boto3 format should produce
    a list of dicts with 'Key' and 'Value' fields.
    """
    # Arrange
    tags = ResourceTagger.create_tags(
        deployment_id=deployment_id,
        tenant_id=tenant_id,
        app_name=app_name,
        environment=environment
    )
    
    # Act
    boto3_tags = ResourceTagger.tags_to_boto3_format(tags)
    
    # Assert: Boto3 format is correct
    assert isinstance(boto3_tags, list), "Boto3 tags should be a list"
    
    for tag_entry in boto3_tags:
        assert isinstance(tag_entry, dict), "Each tag should be a dict"
        assert 'Key' in tag_entry, "Tag should have 'Key' field"
        assert 'Value' in tag_entry, "Tag should have 'Value' field"
        assert len(tag_entry) == 2, "Tag should only have 'Key' and 'Value' fields"
    
    # Assert: All original tags are represented
    assert len(boto3_tags) == len(tags), "All tags should be converted"


@given(
    deployment_id=deployment_ids,
    tenant_id=tenant_ids,
    app_name=app_names,
    environment=environments
)
@settings(max_examples=100)
def test_consistent_tagging_dict_format_conversion(
    deployment_id: str,
    tenant_id: str,
    app_name: str,
    environment: str
):
    """
    Property: Tags can be converted to dict format correctly.
    
    For any set of tags, conversion to dict format should produce
    a dictionary mapping tag keys to values.
    """
    # Arrange
    tags = ResourceTagger.create_tags(
        deployment_id=deployment_id,
        tenant_id=tenant_id,
        app_name=app_name,
        environment=environment
    )
    
    # Act
    tag_dict = ResourceTagger.tags_to_dict(tags)
    
    # Assert: Dict format is correct
    assert isinstance(tag_dict, dict), "Tag dict should be a dictionary"
    assert len(tag_dict) == len(tags), "All tags should be in dict"
    
    # Assert: All tags are represented correctly
    for tag in tags:
        assert tag.key in tag_dict, f"Tag key {tag.key} should be in dict"
        assert tag_dict[tag.key] == tag.value, f"Tag value should match for {tag.key}"


@given(
    deployment_id=deployment_ids,
    tenant_id=tenant_ids,
    app_name=app_names,
    environment=environments
)
@settings(max_examples=100)
def test_consistent_tagging_created_at_timestamp_valid(
    deployment_id: str,
    tenant_id: str,
    app_name: str,
    environment: str
):
    """
    Property: CreatedAt timestamp is a valid ISO 8601 format.
    
    For any resource tags, the CreatedAt field should be a valid
    ISO 8601 timestamp that can be parsed.
    """
    # Act
    tags = ResourceTagger.create_tags(
        deployment_id=deployment_id,
        tenant_id=tenant_id,
        app_name=app_name,
        environment=environment
    )
    
    # Get CreatedAt value
    tag_dict = {tag.key: tag.value for tag in tags}
    created_at = tag_dict['CreatedAt']
    
    # Assert: CreatedAt is valid ISO 8601 timestamp
    try:
        parsed_time = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
        assert isinstance(parsed_time, datetime), "CreatedAt should parse to datetime"
    except ValueError as e:
        pytest.fail(f"CreatedAt timestamp is not valid ISO 8601: {created_at}, error: {e}")
