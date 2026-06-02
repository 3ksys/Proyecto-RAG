"""Typed identifier value objects for the domain layer.

Only stdlib imports. No external SDKs.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class OrgId:
    """Identifier for an Organization."""

    value: str

    def __post_init__(self) -> None:
        if not self.value:
            raise ValueError("OrgId cannot be empty")

    @classmethod
    def generate(cls) -> OrgId:
        """Generate a new random OrgId."""
        return cls(value=str(uuid.uuid4()))

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True)
class ProjectId:
    """Identifier for a Project."""

    value: str

    def __post_init__(self) -> None:
        if not self.value:
            raise ValueError("ProjectId cannot be empty")

    @classmethod
    def generate(cls) -> ProjectId:
        """Generate a new random ProjectId."""
        return cls(value=str(uuid.uuid4()))

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True)
class SourceId:
    """Identifier for a Source (document/integration)."""

    value: str

    def __post_init__(self) -> None:
        if not self.value:
            raise ValueError("SourceId cannot be empty")

    @classmethod
    def generate(cls) -> SourceId:
        """Generate a new random SourceId."""
        return cls(value=str(uuid.uuid4()))

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True)
class ChunkId:
    """Identifier for a text Chunk."""

    value: str

    def __post_init__(self) -> None:
        if not self.value:
            raise ValueError("ChunkId cannot be empty")

    @classmethod
    def generate(cls) -> ChunkId:
        """Generate a new random ChunkId."""
        return cls(value=str(uuid.uuid4()))

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True)
class UserId:
    """Identifier for a User."""

    value: str

    def __post_init__(self) -> None:
        if not self.value:
            raise ValueError("UserId cannot be empty")

    @classmethod
    def generate(cls) -> UserId:
        """Generate a new random UserId."""
        return cls(value=str(uuid.uuid4()))

    def __str__(self) -> str:
        return self.value
