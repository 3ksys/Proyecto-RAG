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
class CollectionId:
    """Identifier for a Collection."""

    value: str

    def __post_init__(self) -> None:
        if not self.value:
            raise ValueError("CollectionId cannot be empty")

    @classmethod
    def generate(cls) -> CollectionId:
        """Generate a new random CollectionId."""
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


@dataclass(frozen=True)
class ConversationId:
    """Identifier for a Conversation (a per-person Q/A thread inside a project)."""

    value: str

    def __post_init__(self) -> None:
        if not self.value:
            raise ValueError("ConversationId cannot be empty")

    @classmethod
    def generate(cls) -> ConversationId:
        """Generate a new random ConversationId."""
        return cls(value=str(uuid.uuid4()))

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True)
class ConversationMessageId:
    """Identifier for a single turn (one question + its answer) of a Conversation.

    A SEPARATE id type from ``ConversationId`` even though both are UUID v4
    strings: ``ConversationMessage.id`` and ``ConversationMessage.conversation_id``
    sit next to each other in the same INSERT, and the composite foreign key
    ``(conversation_id, org_id, owner_user_id)`` only rejects a swap when the parent
    id is wrong — swapping the two in a WHERE clause would silently match
    nothing. Distinct types make the swap a type error instead.

    Deliberately NOT covered by the change's task list, which mentions only
    ``ConversationId``; see the recorded deviation. It exists because every other
    entity in ``domain/entities/`` types its own id with its own value object
    (``Chunk.id: ChunkId``), and ``owner_user_id`` is the ONE id-shaped field left
    untyped, for the separate reason recorded in ``Conversation``'s docstring.
    """

    value: str

    def __post_init__(self) -> None:
        if not self.value:
            raise ValueError("ConversationMessageId cannot be empty")

    @classmethod
    def generate(cls) -> ConversationMessageId:
        """Generate a new random ConversationMessageId."""
        return cls(value=str(uuid.uuid4()))

    def __str__(self) -> str:
        return self.value
