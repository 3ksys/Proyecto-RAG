"""Shared env-flag parsing for the test-support helpers.

Extracted because the dual-mode service helpers (Postgres, Valkey, and the
MinIO/OpenSearch ones still to come) plus the integration gate all need the same
"is this environment variable switched on?" question, and four private copies of
the same frozenset is the kind of drift this codebase already paid for once.
"""

from __future__ import annotations

_TRUTHY = frozenset({"1", "true", "yes", "on"})


def is_truthy(value: str | None) -> bool:
    """Return whether an env-var value means "on".

    Absent, blank, and unrecognised values are all False — a flag must never be
    enabled by accident, only by an explicit affirmative.
    """
    if value is None:
        return False
    return value.strip().lower() in _TRUTHY
