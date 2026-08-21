"""Fixture revision: the SECOND of two children sharing one down_revision.

Together with ``0002_fork_left.py`` this makes the fixture tree report exactly
two heads — the state the production guard must refuse.
"""

from __future__ import annotations

revision: str = "f1x7ur3r16h7"
down_revision: str | None = "f1x7ur3ba5e0"
branch_labels: None = None
depends_on: None = None


def upgrade() -> None:
    """Intentionally empty — this tree is never applied to a database."""


def downgrade() -> None:
    """Intentionally empty — this tree is never applied to a database."""
