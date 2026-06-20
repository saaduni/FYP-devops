# Security Module

This module provides security services for the DevOps AI Agent backend, including JWT authentication, rate limiting, input validation, and security logging.

## JWT Authentication Service

The JWT authentication service (`jwt_auth.py`) provides secure token validation and user information extraction for WebSocket and API authentication.

### Features

- JWT token signature verification
- Token expiration checking
- User ID and Tenant ID extraction
- Configurable via environment variables
- Comprehensive error handling

### Environment Variables

```bash
# JWT Settings
JWT_SECRET_KEY=your-secret-key-here  # Required (falls back to SECRET_KEY)
JWT_ALGORITHM=HS256                   # Optional (defaults to HS256)
```

### Usage Examples

#### Basic Token Validation

```python
from backend.api.core.security.jwt_auth import get_jwt_auth_service

# Get the JWT service instance
jwt_service = get_jwt_auth_service()

# Validate a token
try:
    payload = jwt_service.validate_token(token)
    print(f"Token is valid. User: {payload['sub']}")
except TokenExpiredError:
    print("Token has expired")
except InvalidTokenError as e:
    print(f"Invalid token: {e}")
```

#### Extract User Information

```python
from backend.api.core.security.jwt_auth import get_jwt_auth_service

jwt_service = get_jwt_auth_service()

try:
    user_id, tenant_id = jwt_service.extract_user_info(token)
    print(f"User ID: {user_id}, Tenant ID: {tenant_id}")
except JWTAuthenticationError as e:
    print(f"Authentication failed: {e}")
```

#### Check Token Expiration

```python
from backend.api.core.security.jwt_auth import get_jwt_auth_service

jwt_service = get_jwt_auth_service()

if jwt_service.is_token_expired(token):
    print("Token has expired")
else:
    print("Token is still valid")
```

#### Get Token Claims

```python
from backend.api.core.security.jwt_auth import get_jwt_auth_service

jwt_service = get_jwt_auth_service()

# Get claims with verification
claims = jwt_service.get_token_claims(token, verify=True)
if claims:
    print(f"User role: {claims.get('role')}")

# Get claims without verification (useful for debugging)
claims = jwt_service.get_token_claims(token, verify=False)
```

### Exception Hierarchy

```
Exception
└── JWTAuthenticationError (base exception for JWT errors)
    ├── TokenExpiredError (token has expired)
    └── InvalidTokenError (invalid signature or malformed token)
```

### Token Requirements

For the JWT service to successfully extract user information, tokens must include:

- `sub` or `user_id`: User identifier
- `tenant_id`: Tenant identifier for multi-tenant isolation
- `exp`: Expiration timestamp (Unix timestamp)

Example token payload:

```json
{
  "sub": "user123",
  "tenant_id": "tenant456",
  "exp": 1735689600,
  "iat": 1735686000,
  "role": "admin"
}
```

### Security Considerations

1. **Secret Key Management**: Always use strong, randomly generated secret keys
2. **Environment Variables**: Never commit secret keys to version control
3. **Token Expiration**: Set appropriate expiration times (recommended: 1-24 hours)
4. **HTTPS Only**: Always use HTTPS/WSS in production to prevent token interception
5. **Token Storage**: Store tokens securely on the client (httpOnly cookies or secure storage)

### Testing

Comprehensive unit tests are available in `backend/tests/test_jwt_auth.py`:

```bash
# Run JWT authentication tests
pytest backend/tests/test_jwt_auth.py -v

# Run with coverage
pytest backend/tests/test_jwt_auth.py --cov=backend.api.core.security.jwt_auth
```

### Integration with WebSocket

The JWT service is designed to work seamlessly with WebSocket authentication:

```python
from fastapi import WebSocket, WebSocketDisconnect
from backend.api.core.security.jwt_auth import get_jwt_auth_service, TokenExpiredError, InvalidTokenError

jwt_service = get_jwt_auth_service()

@app.websocket("/ws/{deployment_id}")
async def websocket_endpoint(websocket: WebSocket, deployment_id: str, token: str):
    try:
        # Validate token and extract user info
        user_id, tenant_id = jwt_service.extract_user_info(token)
        
        # Accept connection
        await websocket.accept()
        
        # Register connection with user and tenant info
        # ... connection handling logic ...
        
    except TokenExpiredError:
        await websocket.close(code=1008, reason="Token expired")
    except InvalidTokenError:
        await websocket.close(code=1008, reason="Invalid token")
```

## Security Logger

The security logger (`security_logger.py`) provides comprehensive structured logging for security-relevant events including authentication failures, rate limit violations, invalid input detection, and connection lifecycle tracking.

### Features

- Structured JSON logging with consistent format
- Automatic sensitive data filtering (passwords, tokens, API keys)
- Suspicious pattern detection (repeated failures)
- Alert mechanism for critical security events
- Connection lifecycle tracking
- In-memory event tracking for pattern analysis

### Security Event Types

```python
class SecurityEventType(str, Enum):
    AUTH_FAILURE = "auth_failure"
    RATE_LIMIT_VIOLATION = "rate_limit_violation"
    INVALID_INPUT = "invalid_input"
    CONNECTION_ESTABLISHED = "connection_established"
    CONNECTION_TERMINATED = "connection_terminated"
    SUSPICIOUS_PATTERN = "suspicious_pattern"
    TOKEN_EXPIRED = "token_expired"
    UNAUTHORIZED_ACCESS = "unauthorized_access"
```

### Alert Levels

```python
class AlertLevel(str, Enum):
    INFO = "info"          # Normal operations
    WARNING = "warning"    # Potential security concerns
    CRITICAL = "critical"  # Serious security threats
```

### Usage Examples

#### Log Authentication Failure

```python
from backend.api.core.security import get_security_logger

security_logger = get_security_logger()

security_logger.log_auth_failure(
    ip_address="192.168.1.100",
    reason="Invalid credentials",
    user_id="user123",
    tenant_id="tenant456",
    additional_details={"attempt_count": 3}
)
```

#### Log Rate Limit Violation

```python
security_logger.log_rate_limit_violation(
    user_id="user123",
    violation_type="message_rate",
    ip_address="192.168.1.100",
    connection_id="conn_789",
    tenant_id="tenant456",
    additional_details={"messages_per_minute": 150}
)
```

#### Log Invalid Input Detection

```python
security_logger.log_invalid_input(
    input_sample="<script>alert('xss')</script>",
    reason="XSS attempt detected",
    ip_address="192.168.1.100",
    user_id="user123",
    tenant_id="tenant456",
    threat_types=["XSS"]
)
```

#### Log Connection Lifecycle

```python
# Connection established
security_logger.log_connection_established(
    user_id="user123",
    tenant_id="tenant456",
    connection_id="conn_789",
    ip_address="192.168.1.100",
    additional_details={"deployment_id": "deploy_456"}
)

# Connection terminated
security_logger.log_connection_terminated(
    connection_id="conn_789",
    reason="Client disconnected",
    additional_details={"duration_seconds": 3600}
)
```

#### Log Unauthorized Access Attempt

```python
security_logger.log_unauthorized_access(
    user_id="user123",
    tenant_id="tenant456",
    resource="deployment_789",
    reason="Cross-tenant access denied",
    ip_address="192.168.1.100",
    additional_details={"requested_tenant": "tenant999"}
)
```

#### Log Token Expiration

```python
security_logger.log_token_expired(
    user_id="user123",
    tenant_id="tenant456",
    ip_address="192.168.1.100",
    additional_details={"expired_at": "2024-01-01T00:00:00Z"}
)
```

### Suspicious Pattern Detection

The security logger automatically detects suspicious patterns and sends critical alerts:

#### Authentication Failure Patterns

- **By IP Address**: 5+ failures within 5 minutes
- **By User ID**: 3+ failures within 5 minutes

When detected, a `SUSPICIOUS_PATTERN` event is logged with `CRITICAL` alert level.

#### Rate Limit Violation Patterns

- **Repeated Violations**: 3+ violations within 5 minutes

### Sensitive Data Protection

The logger automatically filters sensitive data from all log entries:

- Passwords
- JWT tokens (masked to first 10 chars + "[REDACTED]")
- API keys
- Authorization headers
- Any field containing: "password", "token", "jwt", "secret", "api_key", "authorization"

Example:

```python
# Input data
data = {
    "username": "john",
    "password": "secret123",
    "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.payload.signature"
}

# Logged data (automatically sanitized)
{
    "username": "john",
    "password": "[REDACTED]",
    "token": "[REDACTED]"
}
```

### Log Format

All security events are logged in structured JSON format:

```json
{
  "event_type": "auth_failure",
  "timestamp": "2024-01-01T12:00:00.000000+00:00",
  "ip_address": "192.168.1.100",
  "user_id": "user123",
  "tenant_id": "tenant456",
  "reason": "Invalid credentials",
  "details": {
    "attempt_count": 3
  },
  "alert_level": "warning"
}
```

### Monitoring and Metrics

Get real-time security metrics:

```python
# Get count of active connections
active_count = security_logger.get_active_connections_count()

# Get recent authentication failures by IP
failures_by_ip = security_logger.get_recent_auth_failures(ip_address="192.168.1.100")

# Get recent authentication failures by user
failures_by_user = security_logger.get_recent_auth_failures(user_id="user123")
```

### Pattern Detection Configuration

Thresholds can be customized by modifying class constants:

```python
class SecurityLogger:
    MAX_AUTH_FAILURES_PER_IP = 5        # Failures within time window
    MAX_AUTH_FAILURES_PER_USER = 3      # Failures within time window
    PATTERN_DETECTION_WINDOW_SECONDS = 300  # 5 minutes
    MAX_RATE_LIMIT_VIOLATIONS = 3       # Violations within time window
```

### Integration with WebSocket

Example integration with WebSocket authentication:

```python
from fastapi import WebSocket
from backend.api.core.security import get_jwt_auth_service, get_security_logger
from backend.api.core.security import TokenExpiredError, InvalidTokenError

jwt_service = get_jwt_auth_service()
security_logger = get_security_logger()

@app.websocket("/ws/{deployment_id}")
async def websocket_endpoint(websocket: WebSocket, deployment_id: str, token: str):
    client_ip = websocket.client.host
    
    try:
        # Validate token
        user_id, tenant_id = jwt_service.extract_user_info(token)
        
        # Accept connection
        await websocket.accept()
        
        # Log successful connection
        connection_id = f"conn_{user_id}_{deployment_id}"
        security_logger.log_connection_established(
            user_id=user_id,
            tenant_id=tenant_id,
            connection_id=connection_id,
            ip_address=client_ip,
            additional_details={"deployment_id": deployment_id}
        )
        
        # ... handle messages ...
        
    except TokenExpiredError:
        security_logger.log_token_expired(
            ip_address=client_ip,
            additional_details={"deployment_id": deployment_id}
        )
        await websocket.close(code=1008, reason="Token expired")
        
    except InvalidTokenError as e:
        security_logger.log_auth_failure(
            ip_address=client_ip,
            reason=f"Invalid token: {str(e)}",
            additional_details={"deployment_id": deployment_id}
        )
        await websocket.close(code=1008, reason="Invalid token")
        
    finally:
        # Log connection termination
        if 'connection_id' in locals():
            security_logger.log_connection_terminated(
                connection_id=connection_id,
                reason="Connection closed"
            )
```

### Testing

Comprehensive unit tests are available in `backend/tests/test_security_logger.py`:

```bash
# Run security logger tests
pytest backend/tests/test_security_logger.py -v

# Run with coverage
pytest backend/tests/test_security_logger.py --cov=backend.api.core.security.security_logger
```

### Best Practices

1. **Always log security events**: Authentication failures, rate limits, invalid input
2. **Include context**: IP address, user_id, tenant_id when available
3. **Never log sensitive data**: The logger filters automatically, but be cautious
4. **Monitor alerts**: Set up monitoring for CRITICAL alert level events
5. **Review patterns**: Regularly review suspicious pattern alerts
6. **Audit trails**: Use logs for security audits and incident response

### Performance Considerations

- In-memory tracking uses deques with max size (100 events per key)
- Old events are automatically cleaned from tracking queues
- Pattern detection window is 5 minutes (configurable)
- Minimal performance impact on normal operations

## Future Enhancements

- JWT key rotation mechanism (90-day rotation)
- Support for multiple signing keys (backward compatibility)
- Integration with secrets manager (AWS Secrets Manager, HashiCorp Vault)
- Token refresh mechanism
- Blacklist/revocation support
- Security logger integration with external SIEM systems
- Configurable alert destinations (email, Slack, PagerDuty)
- Long-term log storage and analysis
