"""
Input validation and sanitization for WebSocket messages.
Protects against injection attacks, malformed data, and oversized payloads.
"""
from typing import Dict, Any, Optional, List, Tuple
from pydantic import BaseModel, Field, validator, ValidationError
import re
import json
from enum import Enum


class MessageType(str, Enum):
    """Valid WebSocket message types."""
    SUBSCRIBE = "subscribe"
    UNSUBSCRIBE = "unsubscribe"
    PING = "ping"
    PONG = "pong"
    STATUS_UPDATE = "status_update"
    ERROR = "error"


class ValidationResult:
    """Result of input validation."""
    
    def __init__(self, is_valid: bool, error_message: Optional[str] = None, sanitized_data: Optional[Dict[str, Any]] = None):
        self.is_valid = is_valid
        self.error_message = error_message
        self.sanitized_data = sanitized_data


class WebSocketMessageSchema(BaseModel):
    """Base schema for WebSocket messages."""
    type: MessageType
    payload: Dict[str, Any] = Field(default_factory=dict)
    
    class Config:
        use_enum_values = True


class SubscriptionRequestSchema(BaseModel):
    """Schema for subscription requests."""
    deployment_id: str = Field(..., min_length=1, max_length=100)
    
    @validator('deployment_id')
    def validate_deployment_id(cls, v):
        """Validate deployment_id format (UUID or alphanumeric with hyphens)."""
        # Allow UUID format or alphanumeric with hyphens/underscores
        if not re.match(r'^[a-zA-Z0-9_-]+$', v):
            raise ValueError('deployment_id must contain only alphanumeric characters, hyphens, and underscores')
        return v


class InputValidator:
    """
    Input validator for WebSocket messages.
    
    Provides:
    - Message structure validation against JSON schema
    - deployment_id format validation (UUID format, max length)
    - String sanitization to remove potentially malicious content
    - Message size validation (max 10KB)
    - Descriptive error messages for validation failures
    """
    
    # Maximum message size in bytes (10KB)
    MAX_MESSAGE_SIZE = 10 * 1024
    
    # Patterns for detecting potentially malicious content
    SQL_INJECTION_PATTERNS = [
        r"(\bUNION\b.*\bSELECT\b)",
        r"(\bSELECT\b.*\bFROM\b)",
        r"(\bINSERT\b.*\bINTO\b)",
        r"(\bUPDATE\b.*\bSET\b)",
        r"(\bDELETE\b.*\bFROM\b)",
        r"(\bDROP\b.*\bTABLE\b)",
        r"(--|\#|\/\*|\*\/)",  # SQL comments
        r"(\bOR\b.*=.*)",
        r"(\bAND\b.*=.*)",
    ]
    
    XSS_PATTERNS = [
        r"<script[^>]*>.*?</script>",
        r"javascript:",
        r"on\w+\s*=",  # Event handlers like onclick=
        r"<iframe[^>]*>",
        r"<object[^>]*>",
        r"<embed[^>]*>",
    ]
    
    # Characters to escape in strings
    DANGEROUS_CHARS = ['<', '>', '"', "'", '&', '\x00']
    
    def __init__(self):
        """Initialize the input validator."""
        self._compiled_sql_patterns = [re.compile(pattern, re.IGNORECASE) for pattern in self.SQL_INJECTION_PATTERNS]
        self._compiled_xss_patterns = [re.compile(pattern, re.IGNORECASE) for pattern in self.XSS_PATTERNS]
    
    def validate_message_size(self, message: str) -> Tuple[bool, Optional[str]]:
        """
        Validate message size is within limits.
        
        Args:
            message: Raw message string
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        message_size = len(message.encode('utf-8'))
        
        if message_size > self.MAX_MESSAGE_SIZE:
            return False, f"Message size ({message_size} bytes) exceeds maximum allowed size ({self.MAX_MESSAGE_SIZE} bytes)"
        
        return True, None
    
    def validate_json_structure(self, message: str) -> Tuple[bool, Optional[str], Optional[Dict[str, Any]]]:
        """
        Validate message is valid JSON.
        
        Args:
            message: Raw message string
            
        Returns:
            Tuple of (is_valid, error_message, parsed_data)
        """
        try:
            data = json.loads(message)
            if not isinstance(data, dict):
                return False, "Message must be a JSON object", None
            return True, None, data
        except json.JSONDecodeError as e:
            return False, f"Invalid JSON format: {str(e)}", None
    
    def validate_message_schema(self, data: Dict[str, Any]) -> Tuple[bool, Optional[str], Optional[WebSocketMessageSchema]]:
        """
        Validate message structure against schema.
        
        Args:
            data: Parsed message data
            
        Returns:
            Tuple of (is_valid, error_message, validated_message)
        """
        try:
            validated_message = WebSocketMessageSchema(**data)
            return True, None, validated_message
        except ValidationError as e:
            error_details = "; ".join([f"{err['loc'][0]}: {err['msg']}" for err in e.errors()])
            return False, f"Message schema validation failed: {error_details}", None
    
    def validate_deployment_id(self, deployment_id: str) -> Tuple[bool, Optional[str]]:
        """
        Validate deployment_id format and length.
        
        Args:
            deployment_id: Deployment ID to validate
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        try:
            SubscriptionRequestSchema(deployment_id=deployment_id)
            return True, None
        except ValidationError as e:
            error_details = "; ".join([f"{err['loc'][0]}: {err['msg']}" for err in e.errors()])
            return False, f"Invalid deployment_id: {error_details}"
    
    def sanitize_string(self, value: str) -> str:
        """
        Sanitize string to remove potentially malicious content.
        
        Args:
            value: String to sanitize
            
        Returns:
            Sanitized string
        """
        if not isinstance(value, str):
            return value
        
        sanitized = value
        
        # Remove SQL injection patterns
        for pattern in self._compiled_sql_patterns:
            sanitized = pattern.sub('', sanitized)
        
        # Remove XSS patterns
        for pattern in self._compiled_xss_patterns:
            sanitized = pattern.sub('', sanitized)
        
        # Escape dangerous characters
        for char in self.DANGEROUS_CHARS:
            if char == '<':
                sanitized = sanitized.replace(char, '&lt;')
            elif char == '>':
                sanitized = sanitized.replace(char, '&gt;')
            elif char == '"':
                sanitized = sanitized.replace(char, '&quot;')
            elif char == "'":
                sanitized = sanitized.replace(char, '&#x27;')
            elif char == '&':
                # Do this last to avoid double-escaping
                if '&lt;' not in sanitized and '&gt;' not in sanitized and '&quot;' not in sanitized:
                    sanitized = sanitized.replace(char, '&amp;')
            elif char == '\x00':
                sanitized = sanitized.replace(char, '')
        
        # Limit length to prevent DoS
        max_string_length = 1000
        if len(sanitized) > max_string_length:
            sanitized = sanitized[:max_string_length]
        
        return sanitized
    
    def sanitize_dict(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Recursively sanitize all strings in a dictionary.
        
        Args:
            data: Dictionary to sanitize
            
        Returns:
            Sanitized dictionary
        """
        sanitized = {}
        
        for key, value in data.items():
            # Sanitize the key
            sanitized_key = self.sanitize_string(key) if isinstance(key, str) else key
            
            # Sanitize the value
            if isinstance(value, str):
                sanitized[sanitized_key] = self.sanitize_string(value)
            elif isinstance(value, dict):
                sanitized[sanitized_key] = self.sanitize_dict(value)
            elif isinstance(value, list):
                sanitized[sanitized_key] = [
                    self.sanitize_string(item) if isinstance(item, str)
                    else self.sanitize_dict(item) if isinstance(item, dict)
                    else item
                    for item in value
                ]
            else:
                sanitized[sanitized_key] = value
        
        return sanitized
    
    def validate_and_sanitize(self, message: str) -> ValidationResult:
        """
        Validate and sanitize a WebSocket message.
        
        Performs:
        1. Message size validation
        2. JSON structure validation
        3. Schema validation
        4. String sanitization
        
        Args:
            message: Raw message string
            
        Returns:
            ValidationResult with validation status and sanitized data
        """
        # Step 1: Validate message size
        size_valid, size_error = self.validate_message_size(message)
        if not size_valid:
            return ValidationResult(is_valid=False, error_message=size_error)
        
        # Step 2: Validate JSON structure
        json_valid, json_error, parsed_data = self.validate_json_structure(message)
        if not json_valid:
            return ValidationResult(is_valid=False, error_message=json_error)
        
        # Step 3: Validate message schema
        schema_valid, schema_error, validated_message = self.validate_message_schema(parsed_data)
        if not schema_valid:
            return ValidationResult(is_valid=False, error_message=schema_error)
        
        # Step 4: Sanitize all string content
        sanitized_data = self.sanitize_dict(parsed_data)
        
        # Step 5: Additional validation for subscription requests
        if validated_message.type == MessageType.SUBSCRIBE:
            if 'deployment_id' in sanitized_data.get('payload', {}):
                deployment_id = sanitized_data['payload']['deployment_id']
                deployment_valid, deployment_error = self.validate_deployment_id(deployment_id)
                if not deployment_valid:
                    return ValidationResult(is_valid=False, error_message=deployment_error)
        
        return ValidationResult(
            is_valid=True,
            error_message=None,
            sanitized_data=sanitized_data
        )
    
    def detect_malicious_content(self, value: str) -> List[str]:
        """
        Detect potentially malicious content in a string.
        
        Args:
            value: String to check
            
        Returns:
            List of detected threat types
        """
        threats = []
        
        # Check for SQL injection
        for pattern in self._compiled_sql_patterns:
            if pattern.search(value):
                threats.append("SQL_INJECTION")
                break
        
        # Check for XSS
        for pattern in self._compiled_xss_patterns:
            if pattern.search(value):
                threats.append("XSS")
                break
        
        # Check for null bytes
        if '\x00' in value:
            threats.append("NULL_BYTE")
        
        return threats


# Singleton instance
input_validator = InputValidator()
