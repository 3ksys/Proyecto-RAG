"""Domain exception hierarchy — no external SDKs."""

from __future__ import annotations


class DomainError(Exception):
    """Base class for all domain errors.

    Raised when a domain invariant or business rule is violated.
    """

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message

    def __str__(self) -> str:
        return self.message


class ForbiddenError(DomainError):
    """Raised when an operation is not permitted for the current actor.

    Examples:
    - A user tries to access a project they don't belong to.
    - A role without sufficient permissions attempts a write operation.
    """


class NotFoundError(DomainError):
    """Raised when a requested entity does not exist.

    Examples:
    - Fetching a Project with an ID that doesn't exist in the org.
    - Retrieving a Chunk that was already deleted.
    """


class ValidationError(DomainError):
    """Raised when input data violates domain validation rules.

    Examples:
    - Creating a Source with an unsupported SourceType.
    - Providing an empty text to the chunking service.
    """
