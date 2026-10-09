"""streaming-e-hilo-de-conversacion — the owner's vote on a turn, and nothing else updatable.

Revision ID: b7c8d9e0f1a2
Revises: a6b7c8d9e0f1
Create Date: 2026-10-09

DDL written by hand (no autogenerate; ``env.py`` has ``target_metadata=None``).
ONE revision, ONE transaction (``env.py`` runs the whole run inside a single
``context.begin_transaction()``), so a failure leaves nothing half-applied.

WHAT IT DOES (design D6, conversation-persistence
§las-columnas-de-feedback-son-lo-unico-actualizable-del-turno)
---------------------------------------------------------------------------
1. ``conversation_messages`` gains three NULLABLE columns — ``feedback_value``
   (``'up'`` | ``'down'``), ``feedback_comment`` (1..1000 chars) and
   ``feedback_updated_at`` — with three CHECKs, the third one being
   comment-only-with-down. Existing turns get NULL in all three: no vote.
   Adding a nullable column without a default is catalogue-only; the CHECKs
   scan a table whose new values are all NULL.
2. ``REVOKE UPDATE`` (table) from ``mobeats_app``, then ``GRANT UPDATE`` on the
   three feedback columns only. Before this migration no runtime code updated
   ``conversation_messages`` (grepped in design); the feedback endpoint is the
   first writer, and with table-level UPDATE a bug in it could rewrite
   ``answer`` or ``source_collection_ids`` — rewriting the provenance is a D8
   bypass. With the privilege narrowed, that bug is a permission error instead
   of corrupted data. ORDER MATTERS: a table-level ``REVOKE`` also revokes the
   column privileges of every column, so the column ``GRANT`` comes after.

No RLS policy is created or altered: the two-axis ``FOR ALL`` policy of the
table already covers ``UPDATE``. No other table, FK or index is touched.

EVERY LOCK WAIT IS BOUNDED: ``lock_timeout = 5s`` — same reasoning and same
value as ``a6b7c8d9e0f1`` (RESILIENCE-001): ``ALTER TABLE`` takes ACCESS
EXCLUSIVE on ``conversation_messages`` and must not queue the whole API behind
a long ``/query`` transaction.

CONTRACT OF ROLLBACK — DECLARED LOSS
------------------------------------
``downgrade()`` drops the three columns (their CHECKs fall with them) and
restores the table-level ``GRANT UPDATE`` of ``a6b7c8d9e0f1``. Every vote and
comment is LOST; nothing dumps them elsewhere. Reversibility is verified to the
EXPLICIT revision ``a6b7c8d9e0f1``, never ``-1``.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "b7c8d9e0f1a2"
down_revision: str = "a6b7c8d9e0f1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "conversation_messages"
_APP_ROLE = "mobeats_app"

#: Same bound as ``a6b7c8d9e0f1``; repeated, not imported: a migration is
#: immutable history.
_SET_LOCK_TIMEOUT_SQL = "SET LOCAL lock_timeout = '5s'"

#: The comment limit, repeated here on purpose instead of imported from the API
#: schema (immutable history). ``test_conversation_feedback_migration.py`` reads
#: the constraint back, so the two copies are tied by a test, not by an import.
_COMMENT_MAX_CHARS = 1000

_FEEDBACK_COLUMNS = "feedback_value, feedback_comment, feedback_updated_at"


def upgrade() -> None:
    op.execute(_SET_LOCK_TIMEOUT_SQL)
    op.execute(
        f"ALTER TABLE {_TABLE} "
        "ADD COLUMN feedback_value text NULL "
        "CONSTRAINT conversation_messages_feedback_value_check "
        "CHECK (feedback_value IN ('up', 'down')), "
        "ADD COLUMN feedback_comment text NULL "
        "CONSTRAINT conversation_messages_feedback_comment_length_check "
        f"CHECK (char_length(feedback_comment) BETWEEN 1 AND {_COMMENT_MAX_CHARS}), "
        "ADD COLUMN feedback_updated_at timestamptz NULL, "
        "ADD CONSTRAINT conversation_messages_feedback_comment_only_on_down_check "
        "CHECK (feedback_comment IS NULL OR feedback_value = 'down')"
    )
    op.execute(f"REVOKE UPDATE ON {_TABLE} FROM {_APP_ROLE}")
    op.execute(f"GRANT UPDATE ({_FEEDBACK_COLUMNS}) ON {_TABLE} TO {_APP_ROLE}")


def downgrade() -> None:
    op.execute(_SET_LOCK_TIMEOUT_SQL)
    # Dropping a column drops its column-level privileges and every CHECK that
    # references it, the table-level one (comment-only-on-down) included.
    op.execute(
        f"ALTER TABLE {_TABLE} "
        "DROP COLUMN feedback_value, "
        "DROP COLUMN feedback_comment, "
        "DROP COLUMN feedback_updated_at"
    )
    op.execute(f"GRANT UPDATE ON {_TABLE} TO {_APP_ROLE}")
