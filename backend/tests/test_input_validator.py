"""
Unit tests for input validator service.
Tests message validation, sanitization, and security features.
"""
import pytest
import json
from backend.api.core.security.input_validator import (
    InputValidator,
    ValidationResult,
    MessageType,
    WebSocketMessageSchema,
    SubscriptionRequestSchema
)


class TestInputValidator:
    """Test suite for InputValidator class."""
    
    @pytest.fixture
    def validator(self):
        """Create an InputValidator instance."""
        return InputValidator()
    
    # Message Size Validation Tests
    
    def test_validate_message_size_within_limit(self, validator):
        """Test that messages within size limit are accepted."""
        message = json.dumps({"type": "ping", "payload": {}})
        is_valid, error = validator.validate_message_size(message)
        assert is_valid is True
        assert error is None
    
    def test_validate_message_size_exceeds_limit(self, validator):
        """Test that oversized messages are rejected."""
        # Create a message larger than 10KB
        large_payload = "x" * (11 * 1024)
        message = json.dumps({"type": "ping", "payload": {"data": large_payload}})
        is_valid, error = validator.validate_message_size(message)
        assert is_valid is False
        assert "exceeds maximum allowed size" in error
    
    def test_validate_message_size_at_limit(self, validator):
        """Test message exactly at size limit."""
        # Create a message close to 10KB
        payload_size = (10 * 1024) - 100  # Leave room for JSON structure
        payload = "x" * payload_size
        message = json.dumps({"type": "ping", "payload": {"data": payload}})
        is_valid, error = validator.validate_message_size(message)
        assert is_valid is True
        assert error is None
    
    # JSON Structure Validation Tests
    
    def test_validate_json_structure_valid(self, validator):
        """Test valid JSON structure is accepted."""
        message = '{"type": "ping", "payload": {}}'
        is_valid, error, data = validator.validate_json_structure(message)
        assert is_valid is True
        assert error is None
        assert data == {"type": "ping", "payload": {}}
    
    def test_validate_json_structure_invalid(self, validator):
        """Test malformed JSON is rejected."""
        message = '{"type": "ping", "payload": {}'  # Missing closing brace
        is_valid, error, data = validator.validate_json_structure(message)
        assert is_valid is False
        assert "Invalid JSON format" in error
        assert data is None
    
    def test_validate_json_structure_not_object(self, validator):
        """Test non-object JSON is rejected."""
        message = '["array", "not", "object"]'
        is_valid, error, data = validator.validate_json_structure(message)
        assert is_valid is False
        assert "must be a JSON object" in error
    
    def test_validate_json_structure_empty_string(self, validator):
        """Test empty string is rejected."""
        message = ''
        is_valid, error, data = validator.validate_json_structure(message)
        assert is_valid is False
        assert "Invalid JSON format" in error
    
    # Message Schema Validation Tests
    
    def test_validate_message_schema_valid(self, validator):
        """Test valid message schema is accepted."""
        data = {"type": "ping", "payload": {}}
        is_valid, error, validated = validator.validate_message_schema(data)
        assert is_valid is True
        assert error is None
        assert validated.type == MessageType.PING
    
    def test_validate_message_schema_missing_type(self, validator):
        """Test message without type is rejected."""
        data = {"payload": {}}
        is_valid, error, validated = validator.validate_message_schema(data)
        assert is_valid is False
        assert "type" in error
        assert validated is None
    
    def test_validate_message_schema_invalid_type(self, validator):
        """Test message with invalid type is rejected."""
        data = {"type": "invalid_type", "payload": {}}
        is_valid, error, validated = validator.validate_message_schema(data)
        assert is_valid is False
        assert "type" in error
    
    def test_validate_message_schema_default_payload(self, validator):
        """Test message without payload gets default empty dict."""
        data = {"type": "ping"}
        is_valid, error, validated = validator.validate_message_schema(data)
        assert is_valid is True
        assert validated.payload == {}
    
    # Deployment ID Validation Tests
    
    def test_validate_deployment_id_valid_uuid(self, validator):
        """Test valid UUID format deployment_id is accepted."""
        deployment_id = "550e8400-e29b-41d4-a716-446655440000"
        is_valid, error = validator.validate_deployment_id(deployment_id)
        assert is_valid is True
        assert error is None
    
    def test_validate_deployment_id_valid_alphanumeric(self, validator):
        """Test valid alphanumeric deployment_id is accepted."""
        deployment_id = "deployment-123_test"
        is_valid, error = validator.validate_deployment_id(deployment_id)
        assert is_valid is True
        assert error is None
    
    def test_validate_deployment_id_invalid_characters(self, validator):
        """Test deployment_id with invalid characters is rejected."""
        deployment_id = "deployment@123#test"
        is_valid, error = validator.validate_deployment_id(deployment_id)
        assert is_valid is False
        assert "alphanumeric" in error
    
    def test_validate_deployment_id_empty(self, validator):
        """Test empty deployment_id is rejected."""
        deployment_id = ""
        is_valid, error = validator.validate_deployment_id(deployment_id)
        assert is_valid is False
    
    def test_validate_deployment_id_too_long(self, validator):
        """Test deployment_id exceeding max length is rejected."""
        deployment_id = "x" * 101  # Max is 100
        is_valid, error = validator.validate_deployment_id(deployment_id)
        assert is_valid is False
    
    # String Sanitization Tests
    
    def test_sanitize_string_clean_input(self, validator):
        """Test clean string passes through unchanged."""
        clean_string = "This is a clean string"
        sanitized = validator.sanitize_string(clean_string)
        assert sanitized == clean_string
    
    def test_sanitize_string_sql_injection(self, validator):
        """Test SQL injection attempts are sanitized."""
        malicious = "'; DROP TABLE users; --"
        sanitized = validator.sanitize_string(malicious)
        assert "DROP" not in sanitized
        assert "TABLE" not in sanitized
        assert "--" not in sanitized
    
    def test_sanitize_string_xss_script_tag(self, validator):
        """Test XSS script tags are removed."""
        malicious = "<script>alert('XSS')</script>"
        sanitized = validator.sanitize_string(malicious)
        assert "<script>" not in sanitized
        assert "alert" not in sanitized
    
    def test_sanitize_string_xss_event_handler(self, validator):
        """Test XSS event handlers are removed."""
        malicious = '<img src="x" onerror="alert(1)">'
        sanitized = validator.sanitize_string(malicious)
        assert "onerror" not in sanitized
    
    def test_sanitize_string_html_entities(self, validator):
        """Test HTML special characters are escaped."""
        input_str = '<div>"Hello" & \'World\'</div>'
        sanitized = validator.sanitize_string(input_str)
        assert "&lt;" in sanitized
        assert "&gt;" in sanitized
        assert "&quot;" in sanitized
        assert "&#x27;" in sanitized
    
    def test_sanitize_string_null_bytes(self, validator):
        """Test null bytes are removed."""
        malicious = "test\x00string"
        sanitized = validator.sanitize_string(malicious)
        assert "\x00" not in sanitized
        assert sanitized == "teststring"
    
    def test_sanitize_string_length_limit(self, validator):
        """Test strings are truncated to max length."""
        long_string = "x" * 1500
        sanitized = validator.sanitize_string(long_string)
        assert len(sanitized) <= 1000
    
    def test_sanitize_string_non_string_input(self, validator):
        """Test non-string input is returned unchanged."""
        number = 123
        sanitized = validator.sanitize_string(number)
        assert sanitized == number
    
    # Dictionary Sanitization Tests
    
    def test_sanitize_dict_clean_data(self, validator):
        """Test clean dictionary passes through."""
        clean_dict = {"key": "value", "number": 123}
        sanitized = validator.sanitize_dict(clean_dict)
        assert sanitized == clean_dict
    
    def test_sanitize_dict_malicious_values(self, validator):
        """Test malicious values in dict are sanitized."""
        malicious_dict = {
            "name": "John",
            "comment": "<script>alert('XSS')</script>"
        }
        sanitized = validator.sanitize_dict(malicious_dict)
        assert "<script>" not in sanitized["comment"]
        assert sanitized["name"] == "John"
    
    def test_sanitize_dict_nested(self, validator):
        """Test nested dictionaries are sanitized recursively."""
        nested_dict = {
            "user": {
                "name": "John",
                "bio": "<script>alert(1)</script>"
            }
        }
        sanitized = validator.sanitize_dict(nested_dict)
        assert "<script>" not in sanitized["user"]["bio"]
    
    def test_sanitize_dict_with_lists(self, validator):
        """Test lists in dictionaries are sanitized."""
        dict_with_list = {
            "tags": ["clean", "<script>alert(1)</script>", "safe"]
        }
        sanitized = validator.sanitize_dict(dict_with_list)
        assert "<script>" not in sanitized["tags"][1]
    
    def test_sanitize_dict_malicious_keys(self, validator):
        """Test malicious keys are sanitized."""
        malicious_dict = {
            "<script>": "value"
        }
        sanitized = validator.sanitize_dict(malicious_dict)
        assert "<script>" not in list(sanitized.keys())[0]
    
    # Full Validation and Sanitization Tests
    
    def test_validate_and_sanitize_valid_message(self, validator):
        """Test complete validation of valid message."""
        message = json.dumps({
            "type": "ping",
            "payload": {"data": "test"}
        })
        result = validator.validate_and_sanitize(message)
        assert result.is_valid is True
        assert result.error_message is None
        assert result.sanitized_data is not None
    
    def test_validate_and_sanitize_oversized_message(self, validator):
        """Test oversized message is rejected."""
        large_payload = "x" * (11 * 1024)
        message = json.dumps({
            "type": "ping",
            "payload": {"data": large_payload}
        })
        result = validator.validate_and_sanitize(message)
        assert result.is_valid is False
        assert "exceeds maximum allowed size" in result.error_message
    
    def test_validate_and_sanitize_malformed_json(self, validator):
        """Test malformed JSON is rejected."""
        message = '{"type": "ping", invalid}'
        result = validator.validate_and_sanitize(message)
        assert result.is_valid is False
        assert "Invalid JSON format" in result.error_message
    
    def test_validate_and_sanitize_invalid_schema(self, validator):
        """Test invalid schema is rejected."""
        message = json.dumps({
            "payload": {"data": "test"}
            # Missing required 'type' field
        })
        result = validator.validate_and_sanitize(message)
        assert result.is_valid is False
        assert "type" in result.error_message
    
    def test_validate_and_sanitize_with_sanitization(self, validator):
        """Test message with malicious content is sanitized."""
        message = json.dumps({
            "type": "subscribe",
            "payload": {
                "deployment_id": "test-123",
                "comment": "<script>alert('XSS')</script>"
            }
        })
        result = validator.validate_and_sanitize(message)
        assert result.is_valid is True
        assert "<script>" not in result.sanitized_data["payload"]["comment"]
    
    def test_validate_and_sanitize_subscription_invalid_deployment_id(self, validator):
        """Test subscription with invalid deployment_id is rejected."""
        message = json.dumps({
            "type": "subscribe",
            "payload": {
                "deployment_id": "invalid@deployment#id"
            }
        })
        result = validator.validate_and_sanitize(message)
        assert result.is_valid is False
        assert "deployment_id" in result.error_message
    
    def test_validate_and_sanitize_subscription_valid(self, validator):
        """Test valid subscription message."""
        message = json.dumps({
            "type": "subscribe",
            "payload": {
                "deployment_id": "550e8400-e29b-41d4-a716-446655440000"
            }
        })
        result = validator.validate_and_sanitize(message)
        assert result.is_valid is True
        assert result.sanitized_data["payload"]["deployment_id"] == "550e8400-e29b-41d4-a716-446655440000"
    
    # Malicious Content Detection Tests
    
    def test_detect_malicious_content_sql_injection(self, validator):
        """Test SQL injection detection."""
        malicious = "'; DROP TABLE users; --"
        threats = validator.detect_malicious_content(malicious)
        assert "SQL_INJECTION" in threats
    
    def test_detect_malicious_content_xss(self, validator):
        """Test XSS detection."""
        malicious = "<script>alert('XSS')</script>"
        threats = validator.detect_malicious_content(malicious)
        assert "XSS" in threats
    
    def test_detect_malicious_content_null_byte(self, validator):
        """Test null byte detection."""
        malicious = "test\x00string"
        threats = validator.detect_malicious_content(malicious)
        assert "NULL_BYTE" in threats
    
    def test_detect_malicious_content_clean(self, validator):
        """Test clean content returns no threats."""
        clean = "This is a clean string"
        threats = validator.detect_malicious_content(clean)
        assert len(threats) == 0
    
    def test_detect_malicious_content_multiple_threats(self, validator):
        """Test detection of multiple threat types."""
        malicious = "<script>alert('XSS')</script>'; DROP TABLE users; --\x00"
        threats = validator.detect_malicious_content(malicious)
        assert len(threats) >= 2  # Should detect multiple threats
    
    # Edge Cases
    
    def test_validate_empty_payload(self, validator):
        """Test message with empty payload."""
        message = json.dumps({"type": "ping", "payload": {}})
        result = validator.validate_and_sanitize(message)
        assert result.is_valid is True
    
    def test_validate_unicode_content(self, validator):
        """Test message with unicode content."""
        message = json.dumps({
            "type": "ping",
            "payload": {"message": "Hello 世界 🌍"}
        })
        result = validator.validate_and_sanitize(message)
        assert result.is_valid is True
        assert "世界" in result.sanitized_data["payload"]["message"]
    
    def test_validate_special_characters_in_deployment_id(self, validator):
        """Test deployment_id with various special characters."""
        valid_ids = [
            "deployment-123",
            "deployment_456",
            "DEPLOYMENT-789",
            "deploy123",
            "550e8400-e29b-41d4-a716-446655440000"
        ]
        for deployment_id in valid_ids:
            is_valid, error = validator.validate_deployment_id(deployment_id)
            assert is_valid is True, f"Failed for: {deployment_id}"
        
        invalid_ids = [
            "deployment@123",
            "deployment#456",
            "deployment 789",
            "deployment.123",
            "deployment/456"
        ]
        for deployment_id in invalid_ids:
            is_valid, error = validator.validate_deployment_id(deployment_id)
            assert is_valid is False, f"Should fail for: {deployment_id}"
