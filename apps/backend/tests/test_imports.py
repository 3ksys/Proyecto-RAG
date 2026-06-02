"""Smoke test: all 6 port interfaces are importable.

This is the architecture smoke test — if any port cannot be imported,
the hexagonal structure is broken.
"""

import abc

from mobeats_kb.ports import (
    AuthPort,
    EmbeddingPort,
    LLMPort,
    QueuePort,
    SearchPort,
    StoragePort,
)


def test_all_ports_importable() -> None:
    """All 6 port ABCs must be importable from mobeats_kb.ports."""
    assert StoragePort is not None
    assert AuthPort is not None
    assert LLMPort is not None
    assert QueuePort is not None
    assert SearchPort is not None
    assert EmbeddingPort is not None


def test_all_ports_are_abstract() -> None:
    """Each port must be an ABC (cannot be instantiated directly)."""
    for port_cls in [StoragePort, AuthPort, LLMPort, QueuePort, SearchPort, EmbeddingPort]:
        assert issubclass(port_cls, abc.ABC), f"{port_cls.__name__} must subclass abc.ABC"


def test_ports_have_abstract_methods() -> None:
    """Each port must declare at least one abstract method."""
    for port_cls in [StoragePort, AuthPort, LLMPort, QueuePort, SearchPort, EmbeddingPort]:
        abstract_methods = getattr(port_cls, "__abstractmethods__", frozenset())
        assert len(abstract_methods) > 0, (
            f"{port_cls.__name__} must have at least one @abc.abstractmethod"
        )
