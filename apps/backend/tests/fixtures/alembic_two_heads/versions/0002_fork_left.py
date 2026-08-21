"""Fixture revision: the FIRST of two children sharing one down_revision."""

from __future__ import annotations

revision: str = "f1x7ur3l3f70"
down_revision: str | None = "f1x7ur3ba5e0"
branch_labels: None = None
depends_on: None = None


def upgrade() -> None:
    """Intentionally empty — this tree is never applied to a database."""


def downgrade() -> None:
    """Intentionally empty — this tree is never applied to a database."""
