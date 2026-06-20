"""
Property-based tests for IntentParser round-trip serialization.

This module uses Hypothesis to generate random DeploymentSpecification objects
and verify that serialization followed by deserialization produces equivalent objects.

Property 1: Deployment Specification Round-Trip
Validates: Requirements 2.4, 2.5
"""

import sys
from pathlib import Path

# Add the backend directory to the path for imports
backend_path = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(backend_path))

import pytest
from hypothesis import given, settings, assume, HealthCheck
from hypothesis import strategies as st

from devops_ai_agent.core.models import (
    AppType,
    CostBreakdown,
    DeploymentSpecification,
    Intent,