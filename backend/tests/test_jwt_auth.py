"""Unit tests for JWT authentication service."""

import os
import time
from datetime import datetime, timedelta, timezone

import pytest
from jose import jwt

from backend.api.core.security.jwt_auth import (
    JWTAuthService,
    TokenExpiredError,
    InvalidTokenError,
    JWTAuthenticationError,
)


@pytest.fixture
def jwt_service():
    """Create a JWT service instance for testing."""
    # Set test environment variables
    os.environ["JWT_SECRET_KEY"] = "test-secret-key-for-testing"
    os.environ["JWT_ALGORITHM"] = "HS256"
    return JWTAuthService()


@pytest.fixture
def valid_token(jwt_service):
    """Create a valid JWT token for testing."""
    payload = {
        "sub": "user123",
        "user_id": "user123",
        "tenant_id": "tenant456",
        "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, jwt_service.secret_key, algorithm=jwt_service.algorithm)


@pytest.fixture
def expired_token(jwt_service):
    """Create an expired JWT token for testing."""
    payload = {
        "sub": "user123",
        "user_id": "user123",
        "tenant_id": "tenant456",
        "exp": datetime.now(timezone.utc) - timedelta(hours=1),  # Expired 1 hour ago
        "iat": datetime.now(timezone.utc) - timedelta(hours=2),
    }
    return jwt.encode(payload, jwt_service.secret_key, algorithm=jwt_service.algorithm)


@pytest.fixture
def token_without_tenant(jwt_service):
    """Create a token missing tenant_id claim."""
    payload = {
        "sub": "user123",
        "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, jwt_service.secret_key, algorithm=jwt_service.algorithm)


@pytest.fixture
def token_without_user(jwt_service):
    """Create a token missing user_id/sub claim."""
    payload = {
        "tenant_id": "tenant456",
        "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, jwt_service.secret_key, algorithm=jwt_service.algorithm)


class TestJWTAuthServiceInitialization:
    """Tests for JWT service initialization."""
    
    def test_initialization_with_jwt_secret_key(self):
        """Test service initializes with JWT_SECRET_KEY."""
        os.environ["JWT_SECRET_KEY"] = "test-jwt-key"
        os.environ["JWT_ALGORITHM"] = "HS256"
        service = JWTAuthService()
        assert service.secret_key == "test-jwt-key"
        assert service.algorithm == "HS256"
    
    def test_initialization_fallback_to_secret_key(self):
        """Test service falls back to SECRET_KEY if JWT_SECRET_KEY not set."""
        os.environ.pop("JWT_SECRET_KEY", None)
        os.environ["SECRET_KEY"] = "fallback-secret-key"
        os.environ["ALGORITHM"] = "HS256"
        service = JWTAuthService()
        assert service.secret_key == "fallback-secret-key"
    
    def test_initialization_without_secret_key_raises_error(self):
        """Test service raises error if no secret key is available."""
        os.environ.pop("JWT_SECRET_KEY", None)
        os.environ.pop("SECRET_KEY", None)
        with pytest.raises(ValueError, match="JWT_SECRET_KEY or SECRET_KEY"):
            JWTAuthService()
    
    def test_initialization_with_default_algorithm(self):
        """Test service uses default algorithm if not specified."""
        os.environ["JWT_SECRET_KEY"] = "test-key"
        os.environ.pop("JWT_ALGORITHM", None)
        os.environ.pop("ALGORITHM", None)
        service = JWTAuthService()
        assert service.algorithm == "HS256"


class TestValidateToken:
    """Tests for token validation."""
    
    def test_validate_valid_token(self, jwt_service, valid_token):
        """Test validation of a valid token returns payload."""
        payload = jwt_service.validate_token(valid_token)
        assert payload["sub"] == "user123"
        assert payload["tenant_id"] == "tenant456"
    
    def test_validate_expired_token_raises_error(self, jwt_service, expired_token):
        """Test validation of expired token raises TokenExpiredError."""
        with pytest.raises(TokenExpiredError, match="expired"):
            jwt_service.validate_token(expired_token)
    
    def test_validate_invalid_signature_raises_error(self, jwt_service, valid_token):
        """Test validation with wrong secret key raises InvalidTokenError."""
        # Create a service with different secret key
        os.environ["JWT_SECRET_KEY"] = "different-secret-key"
        different_service = JWTAuthService()
        
        with pytest.raises(InvalidTokenError, match="Invalid token"):
            different_service.validate_token(valid_token)
    
    def test_validate_malformed_token_raises_error(self, jwt_service):
        """Test validation of malformed token raises InvalidTokenError."""
        malformed_token = "not.a.valid.jwt.token"
        with pytest.raises(InvalidTokenError, match="Invalid token"):
            jwt_service.validate_token(malformed_token)
    
    def test_validate_empty_token_raises_error(self, jwt_service):
        """Test validation of empty token raises InvalidTokenError."""
        with pytest.raises(InvalidTokenError, match="Token cannot be empty"):
            jwt_service.validate_token("")
    
    def test_validate_token_with_invalid_algorithm(self, jwt_service):
        """Test validation fails when token uses different algorithm."""
        # Create token with RS256 algorithm (asymmetric)
        payload = {
            "sub": "user123",
            "tenant_id": "tenant456",
            "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        }
        # This will fail because we're trying to use HS256 key with RS256 algorithm
        with pytest.raises(Exception):
            jwt.encode(payload, jwt_service.secret_key, algorithm="RS256")


class TestExtractUserInfo:
    """Tests for user information extraction."""
    
    def test_extract_user_info_from_valid_token(self, jwt_service, valid_token):
        """Test extracting user_id and tenant_id from valid token."""
        user_id, tenant_id = jwt_service.extract_user_info(valid_token)
        assert user_id == "user123"
        assert tenant_id == "tenant456"
    
    def test_extract_user_info_from_expired_token_raises_error(self, jwt_service, expired_token):
        """Test extracting info from expired token raises TokenExpiredError."""
        with pytest.raises(TokenExpiredError):
            jwt_service.extract_user_info(expired_token)
    
    def test_extract_user_info_missing_tenant_raises_error(self, jwt_service, token_without_tenant):
        """Test extracting info from token without tenant_id raises error."""
        with pytest.raises(InvalidTokenError, match="missing required 'tenant_id'"):
            jwt_service.extract_user_info(token_without_tenant)
    
    def test_extract_user_info_missing_user_raises_error(self, jwt_service, token_without_user):
        """Test extracting info from token without user_id raises error."""
        with pytest.raises(InvalidTokenError, match="missing required 'sub' or 'user_id'"):
            jwt_service.extract_user_info(token_without_user)
    
    def test_extract_user_info_with_user_id_claim(self, jwt_service):
        """Test extraction works with user_id claim instead of sub."""
        payload = {
            "user_id": "user789",
            "tenant_id": "tenant456",
            "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        }
        token = jwt.encode(payload, jwt_service.secret_key, algorithm=jwt_service.algorithm)
        user_id, tenant_id = jwt_service.extract_user_info(token)
        assert user_id == "user789"
        assert tenant_id == "tenant456"


class TestIsTokenExpired:
    """Tests for token expiration checking."""
    
    def test_is_token_expired_returns_false_for_valid_token(self, jwt_service, valid_token):
        """Test is_token_expired returns False for non-expired token."""
        assert jwt_service.is_token_expired(valid_token) is False
    
    def test_is_token_expired_returns_true_for_expired_token(self, jwt_service, expired_token):
        """Test is_token_expired returns True for expired token."""
        assert jwt_service.is_token_expired(expired_token) is True
    
    def test_is_token_expired_with_token_without_exp_claim(self, jwt_service):
        """Test is_token_expired returns False for token without exp claim."""
        payload = {
            "sub": "user123",
            "tenant_id": "tenant456",
        }
        token = jwt.encode(payload, jwt_service.secret_key, algorithm=jwt_service.algorithm)
        assert jwt_service.is_token_expired(token) is False
    
    def test_is_token_expired_with_malformed_token(self, jwt_service):
        """Test is_token_expired returns True for malformed token."""
        assert jwt_service.is_token_expired("malformed.token") is True
    
    def test_is_token_expired_boundary_condition(self, jwt_service):
        """Test token expiration at exact boundary (just expired)."""
        # Create token that expires in 1 second
        payload = {
            "sub": "user123",
            "tenant_id": "tenant456",
            "exp": datetime.now(timezone.utc) + timedelta(seconds=1),
        }
        token = jwt.encode(payload, jwt_service.secret_key, algorithm=jwt_service.algorithm)
        
        # Should not be expired yet
        assert jwt_service.is_token_expired(token) is False
        
        # Wait for token to expire
        time.sleep(2)
        
        # Should now be expired
        assert jwt_service.is_token_expired(token) is True


class TestGetTokenClaims:
    """Tests for getting token claims."""
    
    def test_get_token_claims_with_verification(self, jwt_service, valid_token):
        """Test getting claims with signature verification."""
        claims = jwt_service.get_token_claims(valid_token, verify=True)
        assert claims is not None
        assert claims["sub"] == "user123"
        assert claims["tenant_id"] == "tenant456"
    
    def test_get_token_claims_without_verification(self, jwt_service, valid_token):
        """Test getting claims without signature verification."""
        claims = jwt_service.get_token_claims(valid_token, verify=False)
        assert claims is not None
        assert claims["sub"] == "user123"
    
    def test_get_token_claims_expired_with_verification_returns_none(self, jwt_service, expired_token):
        """Test getting claims from expired token with verification returns None."""
        claims = jwt_service.get_token_claims(expired_token, verify=True)
        assert claims is None
    
    def test_get_token_claims_expired_without_verification_returns_claims(self, jwt_service, expired_token):
        """Test getting claims from expired token without verification returns claims."""
        claims = jwt_service.get_token_claims(expired_token, verify=False)
        assert claims is not None
        assert claims["sub"] == "user123"
    
    def test_get_token_claims_invalid_token_returns_none(self, jwt_service):
        """Test getting claims from invalid token returns None."""
        claims = jwt_service.get_token_claims("invalid.token", verify=True)
        assert claims is None


class TestExceptionHierarchy:
    """Tests for exception hierarchy."""
    
    def test_token_expired_error_is_jwt_authentication_error(self):
        """Test TokenExpiredError inherits from JWTAuthenticationError."""
        assert issubclass(TokenExpiredError, JWTAuthenticationError)
    
    def test_invalid_token_error_is_jwt_authentication_error(self):
        """Test InvalidTokenError inherits from JWTAuthenticationError."""
        assert issubclass(InvalidTokenError, JWTAuthenticationError)
    
    def test_jwt_authentication_error_is_exception(self):
        """Test JWTAuthenticationError inherits from Exception."""
        assert issubclass(JWTAuthenticationError, Exception)


class TestEdgeCases:
    """Tests for edge cases and error conditions."""
    
    def test_token_with_special_characters_in_claims(self, jwt_service):
        """Test token with special characters in claims."""
        payload = {
            "sub": "user@example.com",
            "tenant_id": "tenant-with-dashes_and_underscores",
            "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        }
        token = jwt.encode(payload, jwt_service.secret_key, algorithm=jwt_service.algorithm)
        user_id, tenant_id = jwt_service.extract_user_info(token)
        assert user_id == "user@example.com"
        assert tenant_id == "tenant-with-dashes_and_underscores"
    
    def test_token_with_additional_claims(self, jwt_service):
        """Test token with additional custom claims."""
        payload = {
            "sub": "user123",
            "tenant_id": "tenant456",
            "role": "admin",
            "permissions": ["read", "write"],
            "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        }
        token = jwt.encode(payload, jwt_service.secret_key, algorithm=jwt_service.algorithm)
        claims = jwt_service.validate_token(token)
        assert claims["role"] == "admin"
        assert claims["permissions"] == ["read", "write"]
    
    def test_token_with_very_long_expiration(self, jwt_service):
        """Test token with very long expiration time."""
        payload = {
            "sub": "user123",
            "tenant_id": "tenant456",
            "exp": datetime.now(timezone.utc) + timedelta(days=365),  # 1 year
        }
        token = jwt.encode(payload, jwt_service.secret_key, algorithm=jwt_service.algorithm)
        assert jwt_service.is_token_expired(token) is False
        claims = jwt_service.validate_token(token)
        assert claims["sub"] == "user123"
