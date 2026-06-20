"""Credential sanitization utility to prevent credential leakage in logs and outputs."""

import re
from typing import Any, Dict, List, Union


class CredentialSanitizer:
    """
    Sanitizes logs, responses, and errors to prevent credential exposure.
    
    Ensures AWS credentials never appear in any output.
    Requirements: 10.4
    """
    
    # Patterns for detecting AWS credentials
    AWS_ACCESS_KEY_PATTERN = re.compile(r'AKIA[0-9A-Z]{16}')
    AWS_SECRET_KEY_PATTERN = re.compile(r'[A-Za-z0-9/+=]{40}')
    AWS_SESSION_TOKEN_PATTERN = re.compile(r'[A-Za-z0-9/+=]{100,}')
    
    # Common credential field names
    CREDENTIAL_FIELDS = {
        'access_key_id', 'accesskeyid', 'aws_access_key_id', 'awsaccesskeyid',
        'secret_access_key', 'secretaccesskey', 'aws_secret_access_key', 'awssecretaccesskey',
        'session_token', 'sessiontoken', 'aws_session_token', 'awssessiontoken',
        'password', 'passwd', 'pwd',
        'api_key', 'apikey', 'api_secret', 'apisecret',
        'token', 'auth_token', 'authtoken', 'authorization',
        'private_key', 'privatekey',
    }
    
    REDACTED_TEXT = "[REDACTED]"
    
    @classmethod
    def sanitize_string(cls, text: str) -> str:
        """
        Sanitize a string by redacting AWS credentials.
        
        Args:
            text: String to sanitize
            
        Returns:
            Sanitized string with credentials redacted
        """
        if not text:
            return text
        
        # Redact AWS access keys
        text = cls.AWS_ACCESS_KEY_PATTERN.sub(cls.REDACTED_TEXT, text)
        
        # Redact potential secret keys (40 character base64 strings)
        # Be careful not to redact legitimate data
        text = cls.AWS_SECRET_KEY_PATTERN.sub(cls.REDACTED_TEXT, text)
        
        # Redact session tokens (long base64 strings)
        text = cls.AWS_SESSION_TOKEN_PATTERN.sub(cls.REDACTED_TEXT, text)
        
        return text
    
    @classmethod
    def sanitize_dict(cls, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Sanitize a dictionary by redacting credential fields.
        
        Args:
            data: Dictionary to sanitize
            
        Returns:
            Sanitized dictionary with credentials redacted
        """
        if not isinstance(data, dict):
            return data
        
        sanitized = {}
        for key, value in data.items():
            # Check if key is a credential field - if so, redact without pattern matching
            if key.lower().replace('_', '').replace('-', '') in cls.CREDENTIAL_FIELDS:
                sanitized[key] = cls.REDACTED_TEXT
            elif isinstance(value, dict):
                sanitized[key] = cls.sanitize_dict(value)
            elif isinstance(value, list):
                sanitized[key] = cls.sanitize_list(value)
            elif isinstance(value, str):
                sanitized[key] = cls.sanitize_string(value)
            else:
                sanitized[key] = value
        
        return sanitized
    
    @classmethod
    def sanitize_list(cls, data: List[Any]) -> List[Any]:
        """
        Sanitize a list by redacting credentials in elements.
        
        Args:
            data: List to sanitize
            
        Returns:
            Sanitized list with credentials redacted
        """
        if not isinstance(data, list):
            return data
        
        sanitized = []
        for item in data:
            if isinstance(item, dict):
                sanitized.append(cls.sanitize_dict(item))
            elif isinstance(item, list):
                sanitized.append(cls.sanitize_list(item))
            elif isinstance(item, str):
                sanitized.append(cls.sanitize_string(item))
            else:
                sanitized.append(item)
        
        return sanitized
    
    @classmethod
    def sanitize(cls, data: Union[str, Dict, List, Any]) -> Union[str, Dict, List, Any]:
        """
        Sanitize any data type by redacting credentials.
        
        Args:
            data: Data to sanitize (string, dict, list, or other)
            
        Returns:
            Sanitized data with credentials redacted
        """
        if isinstance(data, str):
            return cls.sanitize_string(data)
        elif isinstance(data, dict):
            return cls.sanitize_dict(data)
        elif isinstance(data, list):
            return cls.sanitize_list(data)
        else:
            # For other types, convert to string and sanitize
            return cls.sanitize_string(str(data))
    
    @classmethod
    def sanitize_exception(cls, exception: Exception) -> str:
        """
        Sanitize exception message and traceback.
        
        Args:
            exception: Exception to sanitize
            
        Returns:
            Sanitized exception message
        """
        import traceback
        
        # Get full traceback
        tb_str = ''.join(traceback.format_exception(
            type(exception),
            exception,
            exception.__traceback__
        ))
        
        # Sanitize the traceback
        return cls.sanitize_string(tb_str)
    
    @classmethod
    def sanitize_log_record(cls, record: Dict[str, Any]) -> Dict[str, Any]:
        """
        Sanitize a log record before writing to storage.
        
        Args:
            record: Log record dictionary
            
        Returns:
            Sanitized log record
        """
        sanitized = {}
        for key, value in record.items():
            if key == 'message':
                sanitized[key] = cls.sanitize_string(str(value))
            elif key == 'args' or key == 'kwargs':
                sanitized[key] = cls.sanitize(value)
            elif key == 'exc_info' and value:
                # Sanitize exception info
                sanitized[key] = cls.sanitize_exception(value[1]) if len(value) > 1 else None
            else:
                sanitized[key] = value
        
        return sanitized
    
    @classmethod
    def sanitize_aws_api_call(cls, service: str, operation: str, parameters: Dict) -> Dict:
        """
        Sanitize AWS API call parameters before logging.
        
        Args:
            service: AWS service name
            operation: API operation name
            parameters: API call parameters
            
        Returns:
            Sanitized parameters safe for logging
        """
        return {
            'service': service,
            'operation': operation,
            'parameters': cls.sanitize_dict(parameters)
        }
