"""Property-based test for retry with exponential backoff.

**Property 11: Retry with Exponential Backoff**
**Validates: Requirements 4.6, 5.5**

Property: Transient AWS API failures SHALL be retried with exponential backoff,
with delays increasing exponentially up to a maximum delay.
"""

import pytest
import time
from hypothesis import given, strategies as st, settings, assume
from typing import List
from unittest.mock import AsyncMock, MagicMock
from botocore.exceptions import ClientError

from aws.integration_layer import RetryHandler


# Strategies for retry configuration
max_retries_strategy = st.integers(min_value=1, max_value=5)
base_delay_strategy = st.floats(min_value=0.1, max_value=2.0)
max_delay_strategy = st.floats(min_value=5.0, max_value=60.0)
exponential_base_strategy = st.floats(min_value=1.5, max_value=3.0)


@given(
    max_retries=max_retries_strategy,
    base_delay=base_delay_strategy,
    max_delay=max_delay_strategy,
    exponential_base=exponential_base_strategy
)
@settings(max_examples=100, deadline=None)
def test_retry_exponential_backoff_delay_increases(
    max_retries: int,
    base_delay: float,
    max_delay: float,
    exponential_base: float
):
    """
    Property: Retry delays increase exponentially with each attempt.
    
    For any retry configuration, the delay between retries should
    increase exponentially (delay_n = base_delay * exponential_base^n).
    """
    # Ensure max_delay is greater than base_delay
    assume(max_delay > base_delay)
    
    # Arrange
    retry_handler = RetryHandler(
        max_retries=max_retries,
        base_delay=base_delay,
        max_delay=max_delay,
        exponential_base=exponential_base
    )
    
    # Act: Calculate delays for each attempt
    delays = []
    for attempt in range(max_retries):
        delay = retry_handler._calculate_delay(attempt)
        delays.append(delay)
    
    # Assert: Delays should increase (or stay at max)
    for i in range(1, len(delays)):
        # Either delay increases or we've hit the max
        assert delays[i] >= delays[i-1] or delays[i] == max_delay, \
            f"Delay should increase or be at max: attempt {i-1}={delays[i-1]}, attempt {i}={delays[i]}"


@given(
    max_retries=max_retries_strategy,
    base_delay=base_delay_strategy,
    max_delay=max_delay_strategy,
    exponential_base=exponential_base_strategy
)
@settings(max_examples=100, deadline=None)
def test_retry_exponential_backoff_respects_max_delay(
    max_retries: int,
    base_delay: float,
    max_delay: float,
    exponential_base: float
):
    """
    Property: Retry delays never exceed the maximum delay.
    
    For any retry configuration, no delay should exceed the configured
    maximum delay, even with exponential growth.
    """
    # Ensure max_delay is greater than base_delay
    assume(max_delay > base_delay)
    
    # Arrange
    retry_handler = RetryHandler(
        max_retries=max_retries,
        base_delay=base_delay,
        max_delay=max_delay,
        exponential_base=exponential_base
    )
    
    # Act: Calculate delays for many attempts (more than max_retries)
    for attempt in range(max_retries * 2):
        delay = retry_handler._calculate_delay(attempt)
        
        # Assert: Delay should never exceed max_delay
        assert delay <= max_delay, \
            f"Delay {delay} exceeds max_delay {max_delay} at attempt {attempt}"


@pytest.mark.asyncio
@given(
    max_retries=st.integers(min_value=2, max_value=5),
    failure_count=st.integers(min_value=1, max_value=4)
)
@settings(max_examples=50, deadline=None)
async def test_retry_exponential_backoff_retries_transient_errors(
    max_retries: int,
    failure_count: int
):
    """
    Property: Transient errors are retried up to max_retries times.
    
    For any transient error, the retry handler should attempt the operation
    up to max_retries + 1 times (initial attempt + retries).
    """
    # Ensure failure_count doesn't exceed max_retries
    assume(failure_count <= max_retries)
    
    # Arrange
    retry_handler = RetryHandler(
        max_retries=max_retries,
        base_delay=0.01,  # Small delay for testing
        max_delay=0.1
    )
    
    # Track attempts
    attempt_count = 0
    
    async def failing_operation():
        nonlocal attempt_count
        attempt_count += 1
        
        # Fail for first N attempts, then succeed
        if attempt_count <= failure_count:
            # Simulate throttling error (retryable)
            error_response = {'Error': {'Code': 'Throttling'}}
            raise ClientError(error_response, 'test_operation')
        
        return "success"
    
    # Act
    result = await retry_handler.execute_with_retry(
        failing_operation,
        "test operation"
    )
    
    # Assert: Should succeed after retries
    assert result == "success", "Operation should eventually succeed"
    assert attempt_count == failure_count + 1, \
        f"Should attempt {failure_count + 1} times, but attempted {attempt_count} times"


@pytest.mark.asyncio
@given(max_retries=st.integers(min_value=1, max_value=3))
@settings(max_examples=50, deadline=None)
async def test_retry_exponential_backoff_fails_after_max_retries(max_retries: int):
    """
    Property: Non-transient errors or exhausted retries raise exception.
    
    For any operation that fails more than max_retries times, the retry
    handler should raise the exception after exhausting retries.
    """
    # Arrange
    retry_handler = RetryHandler(
        max_retries=max_retries,
        base_delay=0.01,
        max_delay=0.1
    )
    
    # Track attempts
    attempt_count = 0
    
    async def always_failing_operation():
        nonlocal attempt_count
        attempt_count += 1
        
        # Always fail with retryable error
        error_response = {'Error': {'Code': 'Throttling'}}
        raise ClientError(error_response, 'test_operation')
    
    # Act & Assert: Should raise exception after max_retries
    with pytest.raises(ClientError):
        await retry_handler.execute_with_retry(
            always_failing_operation,
            "test operation"
        )
    
    # Assert: Should attempt max_retries + 1 times (initial + retries)
    assert attempt_count == max_retries + 1, \
        f"Should attempt {max_retries + 1} times, but attempted {attempt_count} times"


@pytest.mark.asyncio
async def test_retry_exponential_backoff_non_retryable_errors_fail_immediately():
    """
    Property: Non-retryable errors fail immediately without retries.
    
    For any non-retryable error (e.g., validation errors), the retry
    handler should raise the exception immediately without retrying.
    """
    # Arrange
    retry_handler = RetryHandler(
        max_retries=3,
        base_delay=0.01,
        max_delay=0.1
    )
    
    # Track attempts
    attempt_count = 0
    
    async def non_retryable_error_operation():
        nonlocal attempt_count
        attempt_count += 1
        
        # Raise non-retryable error (validation error)
        error_response = {'Error': {'Code': 'ValidationException'}}
        raise ClientError(error_response, 'test_operation')
    
    # Act & Assert: Should raise exception immediately
    with pytest.raises(ClientError):
        await retry_handler.execute_with_retry(
            non_retryable_error_operation,
            "test operation"
        )
    
    # Assert: Should only attempt once (no retries for non-retryable errors)
    assert attempt_count == 1, \
        f"Should attempt only once for non-retryable error, but attempted {attempt_count} times"



