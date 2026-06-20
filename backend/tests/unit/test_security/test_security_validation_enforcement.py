"""
Property-Based Test: Security Validation Enforcement

**Property 7: Security Validation Enforcement**
**Validates: Requirements 10.1, 10.2, 10.5**

For any IAM role or security group created by the system, the Security Agent SHALL 
validate that it follows the least privilege principle, and for any security violation 
detected, the deployment SHALL be blocked.
"""

import pytest
from hypothesis import given, strategies as st, settings, assume
from typing import Dict, List, Any
from backend.agents.security_agent import SecurityAgent
from backend.security.security_audit_logger import SecurityAuditLogger, SecurityDecision


# Strategy for generating IAM policies
@st.composite
def iam_policy_strategy(draw):
    """Generate IAM policy configurations."""
    # Generate actions - some overly permissive, some appropriate
    action_choices = [
        ["s3:GetObject"],  # Appropriate
        ["s3:*"],  # Overly permissive
        ["ec2:DescribeInstances"],  # Appropriate
        ["ec2:*"],  # Overly permissive
        ["*:*"],  # Wildcard - violation
        ["rds:DescribeDBInstances"],  # Appropriate
        ["iam:*"],  # Overly permissive
        ["lambda:InvokeFunction"],  # Appropriate
    ]
    
    actions = draw(st.sampled_from(action_choices))
    
    # Generate resources
    resource_choices = [
        ["arn:aws:s3:::my-bucket/*"],  # Specific
        ["*"],  # Wildcard - potential violation
        ["arn:aws:ec2:us-east-1:123456789012:instance/*"],  # Specific
    ]
    
    resources = draw(st.sampled_from(resource_choices))
    
    policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": actions,
                "Resource": resources
            }
        ]
    }
    
    return policy


# Strategy for generating security group rules
@st.composite
def security_group_strategy(draw):
    """Generate security group configurations."""
    # Generate ingress rules - some overly permissive, some appropriate
    cidr_choices = [
        "0.0.0.0/0",  # Open to world - potential violation
        "10.0.0.0/8",  # Private network
        "192.168.1.0/24",  # Specific subnet
    ]
    
    port_choices = [
        22,  # SSH
        80,  # HTTP
        443,  # HTTPS
        3306,  # MySQL
        5432,  # PostgreSQL
    ]
    
    cidr = draw(st.sampled_from(cidr_choices))
    port = draw(st.sampled_from(port_choices))
    
    security_group = {
        "GroupName": draw(st.text(min_size=1, max_size=20, alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd')))),
        "Description": "Test security group",
        "IpPermissions": [
            {
                "IpProtocol": "tcp",
                "FromPort": port,
                "ToPort": port,
                "IpRanges": [{"CidrIp": cidr}]
            }
        ]
    }
    
    return security_group


def has_wildcard_actions(policy: Dict) -> bool:
    """Check if policy has wildcard actions."""
    for statement in policy.get("Statement", []):
        actions = statement.get("Action", [])
        if isinstance(actions, str):
            actions = [actions]
        for action in actions:
            if "*" in action:
                return True
    return False


def has_wildcard_resources(policy: Dict) -> bool:
    """Check if policy has wildcard resources."""
    for statement in policy.get("Statement", []):
        resources = statement.get("Resource", [])
        if isinstance(resources, str):
            resources = [resources]
        for resource in resources:
            if resource == "*":
                return True
    return False


def has_open_to_world(security_group: Dict) -> bool:
    """Check if security group is open to the world."""
    for permission in security_group.get("IpPermissions", []):
        for ip_range in permission.get("IpRanges", []):
            if ip_range.get("CidrIp") == "0.0.0.0/0":
                # Check if it's a sensitive port
                from_port = permission.get("FromPort")
                if from_port in [22, 3389, 3306, 5432]:  # SSH, RDP, MySQL, PostgreSQL
                    return True
    return False


@pytest.mark.property
@given(policy=iam_policy_strategy())
@settings(max_examples=100, deadline=None)
def test_property_iam_policy_validation_enforcement(policy):
    """
    Property: For any IAM policy, if it violates least privilege principle,
    the Security Agent SHALL detect the violation and block deployment.
    
    **Validates: Requirements 10.1, 10.2, 10.5**
    """
    # Arrange
    audit_logger = SecurityAuditLogger(storage_backend=[])
    security_agent = SecurityAgent(audit_logger=audit_logger)
    
    # Act
    validation_result = security_agent.validate_iam_policy(policy)
    
    # Assert: Check if policy has violations
    has_violations = has_wildcard_actions(policy) or has_wildcard_resources(policy)
    
    if has_violations:
        # Property: Violations SHALL be detected
        assert not validation_result["is_valid"], \
            f"Security agent failed to detect IAM policy violations: {policy}"
        assert len(validation_result["violations"]) > 0, \
            "Security agent detected violations but didn't report them"
        
        # Property: Deployment SHALL be blocked
        assert validation_result["decision"] == SecurityDecision.DENIED, \
            "Security agent should block deployment when violations detected"
        
        # Property: Audit log SHALL contain the decision
        audit_logs = audit_logger.query_audit_logs()
        assert len(audit_logs) > 0, "Security decision not logged"
        assert audit_logs[-1].decision == SecurityDecision.DENIED, \
            "Audit log doesn't reflect denial decision"
    else:
        # Property: Valid policies SHALL be approved
        assert validation_result["is_valid"], \
            f"Security agent incorrectly rejected valid IAM policy: {policy}"
        assert validation_result["decision"] == SecurityDecision.APPROVED, \
            "Security agent should approve valid policies"


@pytest.mark.property
@given(security_group=security_group_strategy())
@settings(max_examples=100, deadline=None)
def test_property_security_group_validation_enforcement(security_group):
    """
    Property: For any security group, if it violates minimal access principle,
    the Security Agent SHALL detect the violation and block deployment.
    
    **Validates: Requirements 10.2, 10.5**
    """
    # Arrange
    audit_logger = SecurityAuditLogger(storage_backend=[])
    security_agent = SecurityAgent(audit_logger=audit_logger)
    
    # Act
    validation_result = security_agent.validate_security_group(security_group)
    
    # Assert: Check if security group has violations
    has_violations = has_open_to_world(security_group)
    
    if has_violations:
        # Property: Violations SHALL be detected
        assert not validation_result["is_valid"], \
            f"Security agent failed to detect security group violations: {security_group}"
        assert len(validation_result["violations"]) > 0, \
            "Security agent detected violations but didn't report them"
        
        # Property: Deployment SHALL be blocked
        assert validation_result["decision"] == SecurityDecision.DENIED, \
            "Security agent should block deployment when violations detected"
        
        # Property: Audit log SHALL contain the decision
        audit_logs = audit_logger.query_audit_logs()
        assert len(audit_logs) > 0, "Security decision not logged"
        assert audit_logs[-1].decision == SecurityDecision.DENIED, \
            "Audit log doesn't reflect denial decision"
    else:
        # Property: Valid security groups SHALL be approved
        assert validation_result["is_valid"], \
            f"Security agent incorrectly rejected valid security group: {security_group}"
        assert validation_result["decision"] == SecurityDecision.APPROVED, \
            "Security agent should approve valid security groups"


@pytest.mark.property
@given(
    policy=iam_policy_strategy(),
    security_group=security_group_strategy()
)
@settings(max_examples=100, deadline=None)
def test_property_combined_security_validation(policy, security_group):
    """
    Property: For any deployment with IAM policies and security groups,
    if ANY component violates security principles, the ENTIRE deployment
    SHALL be blocked.
    
    **Validates: Requirements 10.1, 10.2, 10.5**
    """
    # Arrange
    audit_logger = SecurityAuditLogger(storage_backend=[])
    security_agent = SecurityAgent(audit_logger=audit_logger)
    
    deployment_spec = {
        "iam_policies": [policy],
        "security_groups": [security_group]
    }
    
    # Act
    validation_result = security_agent.validate_deployment_security(deployment_spec)
    
    # Assert: Check if any component has violations
    has_policy_violations = has_wildcard_actions(policy) or has_wildcard_resources(policy)
    has_sg_violations = has_open_to_world(security_group)
    has_any_violations = has_policy_violations or has_sg_violations
    
    if has_any_violations:
        # Property: ANY violation SHALL block ENTIRE deployment
        assert not validation_result["is_valid"], \
            "Security agent failed to block deployment with security violations"
        assert validation_result["decision"] == SecurityDecision.DENIED, \
            "Deployment should be blocked when any component has violations"
        
        # Property: All violations SHALL be reported
        assert len(validation_result["violations"]) > 0, \
            "Security agent should report all violations found"
    else:
        # Property: Deployments without violations SHALL be approved
        assert validation_result["is_valid"], \
            "Security agent incorrectly rejected deployment without violations"
        assert validation_result["decision"] == SecurityDecision.APPROVED, \
            "Deployment without violations should be approved"
