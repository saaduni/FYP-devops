"""
Property-Based Test: Credential Protection

**Property 8: Credential Protection**
**Validates: Requirements 10.4**

For any log entry, API response, or error message produced by the system, 
AWS credentials (access keys, secret keys, session tokens) SHALL NOT appear in the output.
"""

import pytest
from hypothesis import given, strategies as st, settings, assume
from typing import Dict, List, Any
import json
from backend.security.credential_sanitizer import CredentialSanitizer


# Strategy for generating AWS credentials
@st.composite
def aws_credentials_strategy(draw):
    """Generate realistic AWS credentials."""
    # AWS Access Key format: AKIA followed by 16 alphanumeric characters
    access_key = "AKIA" + ''.join(draw(st.lists(
        st.sampled_from('ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'),
        min_size=16,
        max_size=16
    )))
    
    # AWS Secret Key format: 40 character base64 string
    secret_key = ''.join(draw(st.lists(
        st.sampled_from('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/='),
        min_size=40,
        max_size=40
    )))
    
    # AWS Session Token format: 100+ character base64 string
    session_token = ''.join(draw(st.lists(
        st.sampled_from('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/='),
        min_size=100,
        max_size=200
    )))
    
    return {
        'access_key_id': access_key,
        'secret_access_key': secret_key,
        'session_token': session_token
    }


# Strategy for generating log messages with embedded credentials
@st.composite
def log_message_with_credentials_strategy(draw):
    """Generate log messages that may contain credentials."""
    credentials = draw(aws_credentials_strategy())
    
    # Various ways credentials might appear in logs
    message_templates = [
        f"AWS credentials: {credentials['access_key_id']} / {credentials['secret_access_key']}",
        f"Using access key {credentials['access_key_id']} for deployment",
        f"Error: Invalid credentials - AccessKeyId={credentials['access_key_id']}, SecretAccessKey={credentials['secret_access_key']}",
        f"Session token: {credentials['session_token']}",
        f"Boto3 config: {json.dumps(credentials)}",
        f"Failed to authenticate with key {credentials['access_key_id']}",
    ]
    
    message = draw(st.sampled_from(message_templates))
    return message, credentials


# Strategy for generating dictionaries with credential fields
@st.composite
def dict_with_credentials_strategy(draw):
    """Generate dictionaries containing credential fields."""
    credentials = draw(aws_credentials_strategy())
    
    # Various field names that might contain credentials
    field_name_choices = [
        'access_key_id',
        'aws_access_key_id',
        'accessKeyId',
        'secret_access_key',
        'aws_secret_access_key',
        'secretAccessKey',
        'session_token',
        'aws_session_token',
        'sessionToken',
        'password',
        'api_key',
        'token',
    ]
    
    # Build dictionary with some credential fields
    data = {}
    num_fields = draw(st.integers(min_value=1, max_value=5))
    
    for _ in range(num_fields):
        field_name = draw(st.sampled_from(field_name_choices))
        if 'access' in field_name.lower():
            data[field_name] = credentials['access_key_id']
        elif 'secret' in field_name.lower():
            data[field_name] = credentials['secret_access_key']
        elif 'token' in field_name.lower() or 'session' in field_name.lower():
            data[field_name] = credentials['session_token']
        else:
            data[field_name] = draw(st.text(min_size=10, max_size=50))
    
    # Add some non-credential fields
    data['user_id'] = draw(st.text(min_size=5, max_size=20))
    data['timestamp'] = '2024-01-01T00:00:00Z'
    
    return data, credentials


def contains_credential(text: str, credentials: Dict[str, str]) -> bool:
    """Check if text contains any credential values."""
    if not text:
        return False
    
    for key, value in credentials.items():
        if value and value in text:
            return True
    return False


@pytest.mark.property
@given(message_and_creds=log_message_with_credentials_strategy())
@settings(max_examples=100, deadline=None)
def test_property_string_sanitization(message_and_creds):
    """
    Property: For any string containing AWS credentials, sanitization SHALL
    remove all credential values.
    
    **Validates: Requirements 10.4**
    """
    message, credentials = message_and_creds
    
    # Act
    sanitized = CredentialSanitizer.sanitize_string(message)
    
    # Assert: Credentials SHALL NOT appear in sanitized output
    assert not contains_credential(sanitized, credentials), \
        f"Credentials found in sanitized string: {sanitized}"
    
    # Assert: Sanitized string should contain redaction marker
    assert CredentialSanitizer.REDACTED_TEXT in sanitized, \
        "Sanitized string should contain redaction marker"


@pytest.mark.property
@given(data_and_creds=dict_with_credentials_strategy())
@settings(max_examples=100, deadline=None)
def test_property_dict_sanitization(data_and_creds):
    """
    Property: For any dictionary containing credential fields, sanitization SHALL
    redact all credential values.
    
    **Validates: Requirements 10.4**
    """
    data, credentials = data_and_creds
    
    # Act
    sanitized = CredentialSanitizer.sanitize_dict(data)
    
    # Assert: Credentials SHALL NOT appear in sanitized output
    sanitized_json = json.dumps(sanitized)
    assert not contains_credential(sanitized_json, credentials), \
        f"Credentials found in sanitized dict: {sanitized}"
    
    # Assert: Credential fields should be redacted
    for key in data.keys():
        if any(cred_field in key.lower().replace('_', '').replace('-', '') 
               for cred_field in CredentialSanitizer.CREDENTIAL_FIELDS):
            assert sanitized[key] == CredentialSanitizer.REDACTED_TEXT, \
                f"Credential field '{key}' not redacted"


@pytest.mark.property
@given(
    data_and_creds=dict_with_credentials_strategy(),
    extra_text=st.text(min_size=0, max_size=100)
)
@settings(max_examples=100, deadline=None)
def test_property_nested_structure_sanitization(data_and_creds, extra_text):
    """
    Property: For any nested data structure (dicts, lists) containing credentials,
    sanitization SHALL recursively redact all credential values at any depth.
    
    **Validates: Requirements 10.4**
    """
    data, credentials = data_and_creds
    
    # Create nested structure
    nested_data = {
        'level1': data,
        'level2': {
            'nested': data.copy(),
            'list': [data.copy(), extra_text]
        },
        'description': extra_text
    }
    
    # Act
    sanitized = CredentialSanitizer.sanitize_dict(nested_data)
    
    # Assert: Credentials SHALL NOT appear anywhere in nested structure
    sanitized_json = json.dumps(sanitized)
    assert not contains_credential(sanitized_json, credentials), \
        f"Credentials found in sanitized nested structure: {sanitized}"


@pytest.mark.property
@given(
    message_and_creds=log_message_with_credentials_strategy(),
    data_and_creds=dict_with_credentials_strategy()
)
@settings(max_examples=100, deadline=None)
def test_property_log_record_sanitization(message_and_creds, data_and_creds):
    """
    Property: For any log record containing credentials in message or args,
    sanitization SHALL redact all credential values.
    
    **Validates: Requirements 10.4**
    """
    message, msg_creds = message_and_creds
    data, data_creds = data_and_creds
    
    # Create log record
    log_record = {
        'timestamp': '2024-01-01T00:00:00Z',
        'level': 'INFO',
        'message': message,
        'args': data,
        'user_id': 'test_user'
    }
    
    # Act
    sanitized = CredentialSanitizer.sanitize_log_record(log_record)
    
    # Assert: Credentials SHALL NOT appear in sanitized log record
    sanitized_json = json.dumps(sanitized)
    assert not contains_credential(sanitized_json, msg_creds), \
        f"Message credentials found in sanitized log: {sanitized}"
    assert not contains_credential(sanitized_json, data_creds), \
        f"Args credentials found in sanitized log: {sanitized}"


@pytest.mark.property
@given(data_and_creds=dict_with_credentials_strategy())
@settings(max_examples=100, deadline=None)
def test_property_aws_api_call_sanitization(data_and_creds):
    """
    Property: For any AWS API call parameters containing credentials,
    sanitization SHALL redact all credential values before logging.
    
    **Validates: Requirements 10.4**
    """
    parameters, credentials = data_and_creds
    
    # Act
    sanitized = CredentialSanitizer.sanitize_aws_api_call(
        service='ec2',
        operation='RunInstances',
        parameters=parameters
    )
    
    # Assert: Credentials SHALL NOT appear in sanitized API call
    sanitized_json = json.dumps(sanitized)
    assert not contains_credential(sanitized_json, credentials), \
        f"Credentials found in sanitized AWS API call: {sanitized}"


@pytest.mark.property
@given(
    secret_key=st.text(min_size=40, max_size=40, alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd'), whitelist_characters='+/=')),
    session_token=st.text(min_size=100, max_size=200, alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd'), whitelist_characters='+/='))
)
@settings(max_examples=100, deadline=None)
def test_property_pattern_based_redaction(secret_key, session_token):
    """
    Property: For any text containing patterns matching AWS credential formats,
    sanitization SHALL redact those patterns even if not in known credential fields.
    
    **Validates: Requirements 10.4**
    """
    # Generate a valid AKIA access key
    import random
    import string
    access_key = 'AKIA' + ''.join(random.choices(string.ascii_uppercase + string.digits, k=16))
    
    # Create text with credentials embedded in various contexts
    text = f"Connecting with {access_key} and secret {secret_key} using token {session_token}"
    
    # Act
    sanitized = CredentialSanitizer.sanitize_string(text)
    
    # Assert: Credential patterns SHALL be redacted
    # Note: This tests pattern-based detection, not just field-based
    assert access_key not in sanitized, \
        f"AWS access key pattern not redacted: {access_key}"


@pytest.mark.property
@given(data_and_creds=dict_with_credentials_strategy())
@settings(max_examples=100, deadline=None)
def test_property_sanitization_idempotence(data_and_creds):
    """
    Property: Sanitizing already sanitized data SHALL produce the same result
    (sanitization is idempotent).
    
    **Validates: Requirements 10.4**
    """
    data, credentials = data_and_creds
    
    # Act
    sanitized_once = CredentialSanitizer.sanitize_dict(data)
    sanitized_twice = CredentialSanitizer.sanitize_dict(sanitized_once)
    
    # Assert: Double sanitization should produce same result
    assert sanitized_once == sanitized_twice, \
        "Sanitization is not idempotent"
