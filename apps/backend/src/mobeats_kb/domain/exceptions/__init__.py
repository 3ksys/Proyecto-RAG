"""Domain exceptions — no external SDKs, no framework dependencies."""

from mobeats_kb.domain.exceptions.base import (
    DomainError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)

__all__ = [
    "DomainError",
    "ForbiddenError",
    "NotFoundError",
    "ValidationError",
]
