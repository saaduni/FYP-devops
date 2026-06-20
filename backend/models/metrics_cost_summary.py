"""Metrics and cost summary Firestore schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field, model_validator

from .base import FirestoreDocumentModel


class MetricsCostSummary(FirestoreDocumentModel):
    """Aggregated metrics and cost document for an application environment."""

    summary_id: str = Field(..., min_length=1)
    tenant_id: str = Field(..., min_length=1)
    app_id: str = Field(..., min_length=1)
    env_id: str = Field(..., min_length=1)
    period_start: datetime
    period_end: datetime
    cpu_avg: float = Field(..., ge=0)
    memory_avg: float = Field(..., ge=0)
    requests: int = Field(..., ge=0)
    error_rate: float = Field(..., ge=0, le=100)
    cost_usd: float = Field(..., ge=0)

    @model_validator(mode="after")
    def validate_period(self) -> "MetricsCostSummary":
        """Ensure reporting windows are well-formed."""
        if self.period_end < self.period_start:
            raise ValueError("period_end must be greater than or equal to period_start")
        return self
