"""Fixture revision: the shared base both forks descend from.

No DDL — the guard under test reads the revision GRAPH from disk and never
executes these scripts against a database.
"""

from __future__ import annotations

revision: str = "f1x7ur3ba5e0"
down_revision: str | None = None
branch_labels: None = None
depends_on: None = None


def upgrade() -> None:
    """Intentionally empty — this tree is never applied to a database."""


def downgrade() -> None:
    """Intentionally empty — this tree is never applied to a database."""
