"""Shared helpers for Firestore-backed Pydantic models."""

from __future__ import annotations

from datetime import datetime
from typing import Any, TypeVar

from pydantic import BaseModel, ConfigDict

FirestoreModelT = TypeVar("FirestoreModelT", bound="FirestoreDocumentModel")


class FirestoreDocumentModel(BaseModel):
    """Base model for Firestore documents with validation-friendly defaults."""

    model_config = ConfigDict(
        extra="allow",
        populate_by_name=True,
        validate_assignment=True,
        use_enum_values=True,
        str_strip_whitespace=True,
    )

    def to_firestore(self, *, exclude_none: bool = True) -> dict[str, Any]:
        """Serialize model data using Python-native types for Firestore writes."""
        return self.model_dump(mode="python", exclude_none=exclude_none)


def validate_firestore_document(
    model_cls: type[FirestoreModelT],
    data: dict[str, Any],
) -> FirestoreModelT:
    """Validate raw Firestore data into a strongly-typed model."""
    return model_cls.model_validate(data)


def utcnow() -> datetime:
    """Centralized timestamp factory for schema defaults."""
    return datetime.utcnow()
