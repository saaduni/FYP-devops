"""Property-based tests for comprehensive audit logging.

**Property 9: Comprehensive Audit Logging**
**Validates: Requirements 13.1, 13.2, 13.3**

For any sequence of operations (commands, agent decisions, AWS calls),
the logging service SHALL record all operations with complete information
and credentials properly redacted.
"""

import pytest
import asyncio
from datetime import datetime
from hypothesis import given, strategies as st, settings
from unittest.mock import Mock, MagicMock, patch
from backend.services.logging_service import LoggingService
from backend.core.models import AgentType


# Strategies for generating test data
@st.composite
def user_command_strategy(draw):
    """Generate random user commands."""
    commands = [
        "Deploy a Node.js app to AWS",
        "Create an RDS database",
        "Set up a Lambda function",
        "Deploy a Python application with PostgreSQL",
        "Create an S3 bucket for static website"
    ]
    return {
        "user_id": draw(st.uuids()).hex,
        "command": draw(st.sampled_from(commands)),
        "timestamp": datetime.utcnow()
    }


@st.composite
def agent_decision_strategy(draw):
    """Generate random agent decisions."""
    decisions = [
        "Approved deployment plan",
        "Rejected due to security violation",
        "Recommended cost optimization",
        "Configured CloudWatch monitoring",
        "Validated IAM policies"
    ]
    reasonings = [
        "All security checks passed",
        "Security group allows unrestricted access",
        "Smaller instance type meets requirements",
        "Critical metrics identified",
        "Least privilege principle enforced"
    ]
    return {
        "agent": draw(st.sampled_from(list(AgentType))),
        "decision": draw(st.sampled_from(decisions)),
        "reasoning": draw(st.sampled_from(reasonings)),
        "context": {"deployment_id": draw(st.uuids()).hex}
    }


@st.composite
def aws_call_strategy(draw):
    """Generate random AWS API calls."""
    services = ["ec2", "rds", "s3", "lambda", "iam"]
    operations = {
        "ec2": ["RunInstances", "DescribeInstances", "TerminateInstances"],
        "rds": ["CreateDBInstance", "DescribeDBInstances", "DeleteDBInstance"],
        "s3": ["CreateBucket", "PutObject", "DeleteBucket"],
        "lambda": ["CreateFunction", "InvokeFunction", "DeleteFunction"],
        "iam": ["CreateRole", "AttachRolePolicy", "DeleteRole"]
    }
    
    service = draw(st.sampled_from(services))
    operation = draw(st.sampled_from(operations[service]))
    
    # Include sensitive data that should be redacted
    parameters = {
        "InstanceType": "t2.micro",
        "AccessKeyId": "AKIAIOSFODNN7EXAMPLE",  # Should be redacted
        "SecretAccessKey": "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",  # Should be redacted
        "SessionToken": "FwoGZXIvYXdzEBYaDH...",  # Should be redacted
        "Password": "MySecretPassword123",  # Should be redacted
        "Region": "us-east-1"
    }
    
    result = {
        "InstanceId": f"i-{draw(st.text(alphabet='0123456789abcdef', min_size=17, max_size=17))}",
        "Status": "running"
    }
    
    return {
        "service": service,
        "operation": operation,
        "parameters": parameters,
        "result": result,
        "duration_ms": draw(st.floats(min_value=10.0, max_value=5000.0))
    }


@st.composite
def error_context_strategy(draw):
    """Generate random error contexts."""
    error_types = [ValueError, RuntimeError, ConnectionError, TimeoutError]
    error_messages = [
        "Invalid deployment specification",
        "AWS API call failed",
        "Database connection timeout",
        "Resource not found"
    ]
    
    return {
        "error": draw(st.sampled_from(error_types))(draw(st.sampled_from(error_messages))),
        "context": {
            "deployment_id": draw(st.uuids()).hex,
            "operation": "provision_resources",
            "aws_access_key": "AKIAIOSFODNN7EXAMPLE",  # Should be redacted
            "timestamp": datetime.utcnow()
        },
        "user_id": draw(st.uuids()).hex
    }


class TestComprehensiveAuditLogging:
    """Test comprehensive audit logging property."""
    
    def create_logging_service(self):
        """Create logging service with mocked Firebase."""
        mock_client = MagicMock()
        mock_collection = MagicMock()
        mock_document = MagicMock()
        mock_document.set = MagicMock()
        mock_collection.document.return_value = mock_document
        mock_client.collection.return_value = mock_collection
        
        service = LoggingService()
        service.db = mock_client
        return service, mock_client
    
    @given(command_data=user_command_strategy())
    @settings(max_examples=50)
    def test_command_logging_completeness(self, command_data):
        """
        Property: All user commands are logged with complete information.
        
        For any user command, the logging service SHALL:
        1. Record the user_id
        2. Record the command text
        3. Record the timestamp
        4. Assign a unique log_id
        """
        logging_service, mock_firestore = self.create_logging_service()
        
        # Execute
        asyncio.run(logging_service.log_command(
            user_id=command_data["user_id"],
            command=command_data["command"],
            timestamp=command_data["timestamp"]
        ))
        
        # Verify
        mock_firestore.collection.assert_called_once_with("logs")
        call_args = mock_firestore.collection().document().set.call_args
        
        assert call_args is not None, "Log entry was not written"
        log_entry = call_args[0][0]
        
        # Verify completeness
        assert "log_id" in log_entry, "Missing log_id"
        assert log_entry["log_type"] == "command", "Incorrect log_type"
        assert log_entry["user_id"] == command_data["user_id"], "User ID not recorded"
        assert log_entry["command"] == command_data["command"], "Command not recorded"
        assert "timestamp" in log_entry, "Missing timestamp"
        assert "created_at" in log_entry, "Missing created_at"
    
    @given(decision_data=agent_decision_strategy())
    @settings(max_examples=50)
    def test_agent_decision_logging_with_reasoning(self, decision_data):
        """
        Property: All agent decisions are logged with reasoning.
        
        For any agent decision, the logging service SHALL:
        1. Record the agent type
        2. Record the decision
        3. Record the reasoning
        4. Record the context
        5. Sanitize any credentials in context
        """
        logging_service, mock_firestore = self.create_logging_service()
        
        # Execute
        asyncio.run(logging_service.log_agent_decision(
            agent=decision_data["agent"],
            decision=decision_data["decision"],
            reasoning=decision_data["reasoning"],
            context=decision_data["context"]
        ))
        
        # Verify
        call_args = mock_firestore.collection().document().set.call_args
        assert call_args is not None, "Log entry was not written"
        log_entry = call_args[0][0]
        
        # Verify completeness
        assert log_entry["log_type"] == "agent_decision", "Incorrect log_type"
        assert log_entry["agent_type"] == decision_data["agent"].value, "Agent type not recorded"
        assert log_entry["decision"] == decision_data["decision"], "Decision not recorded"
        assert log_entry["reasoning"] == decision_data["reasoning"], "Reasoning not recorded"
        assert "context" in log_entry, "Context not recorded"
        assert "timestamp" in log_entry, "Missing timestamp"
    
    @given(aws_data=aws_call_strategy())
    @settings(max_examples=50)
    def test_aws_call_logging_with_credential_redaction(self, aws_data):
        """
        Property: All AWS API calls are logged with credentials redacted.
        
        For any AWS API call, the logging service SHALL:
        1. Record the service name
        2. Record the operation name
        3. Record the parameters (with credentials redacted)
        4. Record the result (with credentials redacted)
        5. NEVER log actual credentials
        """
        logging_service, mock_firestore = self.create_logging_service()
        
        # Execute
        asyncio.run(logging_service.log_aws_call(
            service=aws_data["service"],
            operation=aws_data["operation"],
            parameters=aws_data["parameters"],
            result=aws_data["result"],
            duration_ms=aws_data["duration_ms"]
        ))
        
        # Verify
        call_args = mock_firestore.collection().document().set.call_args
        assert call_args is not None, "Log entry was not written"
        log_entry = call_args[0][0]
        
        # Verify completeness
        assert log_entry["log_type"] == "aws_call", "Incorrect log_type"
        assert log_entry["service"] == aws_data["service"], "Service not recorded"
        assert log_entry["operation"] == aws_data["operation"], "Operation not recorded"
        assert "parameters" in log_entry, "Parameters not recorded"
        assert "result" in log_entry, "Result not recorded"
        assert "duration_ms" in log_entry, "Duration not recorded"
        
        # Verify credential redaction
        log_str = str(log_entry)
        assert "AKIAIOSFODNN7EXAMPLE" not in log_str, "AccessKeyId not redacted"
        assert "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY" not in log_str, "SecretAccessKey not redacted"
        assert "FwoGZXIvYXdzEBYaDH" not in log_str, "SessionToken not redacted"
        assert "MySecretPassword123" not in log_str, "Password not redacted"
        assert "[REDACTED]" in log_str or "***" in log_str, "Credentials not properly redacted"
    
    @given(error_data=error_context_strategy())
    @settings(max_examples=50)
    def test_error_logging_with_sanitized_context(self, error_data):
        """
        Property: All errors are logged with sanitized context.
        
        For any error, the logging service SHALL:
        1. Record the error type
        2. Record the error message
        3. Record the stack trace
        4. Record the context (with credentials redacted)
        5. NEVER log actual credentials
        """
        logging_service, mock_firestore = self.create_logging_service()
        
        # Execute
        try:
            raise error_data["error"]
        except Exception as e:
            asyncio.run(logging_service.log_error(
                error=e,
                context=error_data["context"],
                user_id=error_data["user_id"]
            ))
        
        # Verify
        call_args = mock_firestore.collection().document().set.call_args
        assert call_args is not None, "Log entry was not written"
        log_entry = call_args[0][0]
        
        # Verify completeness
        assert log_entry["log_type"] == "error", "Incorrect log_type"
        assert "error_type" in log_entry, "Error type not recorded"
        assert "error_message" in log_entry, "Error message not recorded"
        assert "stack_trace" in log_entry, "Stack trace not recorded"
        assert "context" in log_entry, "Context not recorded"
        assert log_entry["user_id"] == error_data["user_id"], "User ID not recorded"
        
        # Verify credential redaction in context
        context_str = str(log_entry["context"])
        assert "AKIAIOSFODNN7EXAMPLE" not in context_str, "AWS access key not redacted in context"
    
    @given(
        commands=st.lists(user_command_strategy(), min_size=1, max_size=10),
        decisions=st.lists(agent_decision_strategy(), min_size=1, max_size=10),
        aws_calls=st.lists(aws_call_strategy(), min_size=1, max_size=10)
    )
    @settings(max_examples=20)
    def test_comprehensive_logging_sequence(self, commands, decisions, aws_calls):
        """
        Property: All operations in a sequence are logged.
        
        For any sequence of operations (commands, decisions, AWS calls),
        the logging service SHALL record all operations without loss.
        """
        logging_service, mock_firestore = self.create_logging_service()
        expected_log_count = len(commands) + len(decisions) + len(aws_calls)
        
        # Execute all operations
        for cmd in commands:
            asyncio.run(logging_service.log_command(
                user_id=cmd["user_id"],
                command=cmd["command"],
                timestamp=cmd["timestamp"]
            ))
        
        for dec in decisions:
            asyncio.run(logging_service.log_agent_decision(
                agent=dec["agent"],
                decision=dec["decision"],
                reasoning=dec["reasoning"],
                context=dec["context"]
            ))
        
        for aws in aws_calls:
            asyncio.run(logging_service.log_aws_call(
                service=aws["service"],
                operation=aws["operation"],
                parameters=aws["parameters"],
                result=aws["result"],
                duration_ms=aws["duration_ms"]
            ))
        
        # Verify all operations were logged
        actual_log_count = mock_firestore.collection().document().set.call_count
        assert actual_log_count == expected_log_count, \
            f"Expected {expected_log_count} log entries, but got {actual_log_count}"
