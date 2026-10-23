"""usuarios-invitacion-y-borrado — the invitation state lives in the user's row.

Revision ID: c8d9e0f1a2b3
Revises: b7c8d9e0f1a2
Create Date: 2026-10-22

DDL written by hand (no autogenerate; ``env.py`` has ``target_metadata=None``).
ONE revision, ONE transaction (``env.py`` runs the whole run inside a single
``context.begin_transaction()``), so a failure leaves nothing half-applied.

WHAT IT DOES (design D1, user-invitations
§el-estado-de-invitacion-vive-en-la-fila-del-usuario)
---------------------------------------------------------------------------
``users`` gains three columns:

- ``invitation_last_sent_at timestamptz NULL`` — the instant of the last
  CLAIMED send (the cooldown reads it).
- ``invitation_recent_sends timestamptz[] NOT NULL DEFAULT '{}'`` — the sends of
  the last 24 h, an exact sliding window (design D4: a counter with a fixed
  window lets ~10 sends through across the border). ``CHECK cardinality <= 5``
  is the backstop of the claim's own ``< 5`` predicate.
- ``invitation_last_error text NULL`` — the closed code of the last failed
  send; the CHECK is the same closed set the SES adapter maps every error to.

A constant default is catalogue-only (PG >= 11): existing rows get ``'{}'``
without a rewrite. No index: every read is by primary key.

NO NEW GRANT, ON PURPOSE. ``mobeats_app`` holds table-level ``SELECT, INSERT,
UPDATE, DELETE`` on ``users`` (``20260603_0001``), which already covers new
columns. ``mobeats_identity`` holds COLUMN-level grants (``20260824_0002``,
``20260901_0001``) and receives none of these: the pre-GUC identity read has no
business with invitation state.

``status`` does not change: ``('pending', 'active', 'inactive')`` already exists.

EVERY LOCK WAIT IS BOUNDED: ``lock_timeout = 5s`` — same value and reasoning as
``b7c8d9e0f1a2``: ``ALTER TABLE`` takes ACCESS EXCLUSIVE on ``users``, which
every authenticated request reads, and must not queue the API behind a long
transaction.

CONTRACT OF ROLLBACK — DECLARED LOSS
------------------------------------
``downgrade()`` drops the three columns (their CHECKs fall with them). The send
history and the last error are LOST; nothing dumps them elsewhere. Rows are
never dropped. Reversibility is verified to the EXPLICIT revision
``b7c8d9e0f1a2``, never ``-1``.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "c8d9e0f1a2b3"
down_revision: str = "b7c8d9e0f1a2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SET_LOCK_TIMEOUT_SQL = "SET LOCAL lock_timeout = '5s'"

#: The backstop of the claim's "fewer than five sends in the last 24 h".
_MAX_RECENT_SENDS = 5

#: The closed set of ``user-invitations``; the SES adapter maps every error here.
_ERROR_CODES = "'timeout', 'rejected', 'throttled', 'unavailable', 'unexpected'"


def upgrade() -> None:
    op.execute(_SET_LOCK_TIMEOUT_SQL)
    op.execute(
        "ALTER TABLE users "
        "ADD COLUMN invitation_last_sent_at timestamptz NULL, "
        "ADD COLUMN invitation_recent_sends timestamptz[] NOT NULL DEFAULT '{}' "
        "CONSTRAINT users_invitation_recent_sends_max_check "
        f"CHECK (cardinality(invitation_recent_sends) <= {_MAX_RECENT_SENDS}), "
        "ADD COLUMN invitation_last_error text NULL "
        "CONSTRAINT users_invitation_last_error_check "
        f"CHECK (invitation_last_error IN ({_ERROR_CODES}))"
    )


def downgrade() -> None:
    op.execute(_SET_LOCK_TIMEOUT_SQL)
    # Dropping a column drops every CHECK that references it.
    op.execute(
        "ALTER TABLE users "
        "DROP COLUMN invitation_last_sent_at, "
        "DROP COLUMN invitation_recent_sends, "
        "DROP COLUMN invitation_last_error"
    )
