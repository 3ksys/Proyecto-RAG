"""drive-sync-aislar-cambio-y-alertar — ``change_isolated`` joins the event log vocabulary.

Revision ID: f5a6b7c8d9e0
Revises: e4f5a6b7c8d9
Create Date: 2026-09-30

WHAT IT DOES
------------
1. Swaps ``drive_sync_file_events_code_check`` for the same constraint, under
   the SAME generated name, listing 26 codes: the 25 of ``d3e4f5a6b7c8`` plus
   ``change_isolated`` (family "Fallo terminal", after ``too_large``). The drop
   has no ``IF EXISTS`` on purpose: if the name ever differs, the migration
   fails loudly instead of leaving two CHECKs, the old one still rejecting the
   new code.
2. Replaces ``ix_drive_sync_file_events_file`` ``(org_id, file_id, occurred_at
   DESC)`` with ``(org_id, file_id, occurred_at DESC, seq DESC)``, same name: a
   batch shares ``occurred_at`` to the microsecond (it is ``now()``, the
   transaction instant), and the per-file history needs the same ``seq``
   tie-break the listing index already has.
3. Adds ``ix_drive_sync_runs_corpus_health`` ``(org_id, drive_id, started_at
   DESC) WHERE kind = 'corpus'``, PARTIAL: only corpus runs feed
   ``run_health`` and the failure streak, so ``initial`` runs never pay for it.
   The queries write ``kind = 'corpus'`` as a literal so the planner can match
   the predicate.

Plain ``CREATE INDEX``, as everywhere else in this repo. Declared: on a large
table both index statements take a lock for their duration.

IT DOES NOT IMPORT ``EVENT_CODES``
----------------------------------
Same reason as ``d3e4f5a6b7c8``: a migration that imports live application code
RETROACTIVELY changes what an applied revision means. Both lists are frozen
here; ``test_the_event_log_check_lists_exactly_the_python_vocabulary`` keeps the
26 honest against the module, and the downgrade test compares the 25 against
the tuple ``d3e4f5a6b7c8`` froze.

ROLLBACK CONTRACT — DESTRUCTIVE, AND DECLARED
---------------------------------------------
``downgrade()`` DELETES every ``change_isolated`` row: the restored 25-code
CHECK cannot hold them, and there is no other code they could honestly become.
Those rows are history, not state (no state machine reads the log), so what is
lost is the record that some changes were skipped.

In ``dev`` migrations run as the RDS master: owner of the tables, NEITHER
superuser NOR ``BYPASSRLS``. ``FORCE ROW LEVEL SECURITY`` filters it, so a plain
``DELETE`` with no GUC deletes ZERO rows and the re-added CHECK then fails on
rows the DELETE could not see. Hence the ``e4f5a6b7c8d9`` pattern:

1. ``ALTER TABLE drive_sync_file_events NO FORCE ROW LEVEL SECURITY``: the
   OWNER stops being filtered. ``mobeats_app`` and ``mobeats_drive_sync`` are
   not owners, so nothing changes for them (``ENABLE`` stays).
2. ``SET LOCAL row_security = off``: if RLS still applied to the role, Postgres
   RAISES instead of filtering. ``_delete_isolated`` also demands that setting
   before it runs: called outside ``_without_rls`` it raises, never "deletes
   zero".
3. ``row_security = on`` and ``FORCE`` again, in the same transaction.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any

import sqlalchemy as sa
from alembic import op

revision: str = "f5a6b7c8d9e0"
down_revision: str = "e4f5a6b7c8d9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "drive_sync_file_events"

#: The generated name of the inline column CHECK of `d3e4f5a6b7c8`, read from
#: `pg_constraint` (`<table>_<column>_check`), kept verbatim on the way back in.
_CODE_CHECK = "drive_sync_file_events_code_check"

_FILE_INDEX = "ix_drive_sync_file_events_file"
_RUNS_INDEX = "ix_drive_sync_runs_corpus_health"

#: The 25 codes of `d3e4f5a6b7c8`, FROZEN. The downgrade restores exactly these.
_PREVIOUS_EVENT_CODES = (
    # Descubrimiento
    "discovered_initial",
    "discovered_feed",
    "unattributed",
    "tombstoned_skipped",
    # Carpeta
    "folder_listing",
    "folder_active",
    "folder_listing_failed",
    "folder_deferred_lock",
    # Despacho
    "dispatched",
    "skipped_same_hash",
    "repoint_failed",
    "name_collision",
    "budget_starved",
    # Gobierno
    "suspended",
    "lifted",
    "removed_in_drive",
    "access_lost",
    "undetermined",
    "cursor_held",
    "cut_deferred_in_flight",
    # Fallo terminal
    "fetch_failed",
    "export_unsupported",
    "too_large",
    # Chunks
    "chunks_archived",
    "chunks_purged",
)

#: The 26 codes of this revision, FROZEN, in the family order of the spec table.
_EVENT_CODES = (
    # Descubrimiento
    "discovered_initial",
    "discovered_feed",
    "unattributed",
    "tombstoned_skipped",
    # Carpeta
    "folder_listing",
    "folder_active",
    "folder_listing_failed",
    "folder_deferred_lock",
    # Despacho
    "dispatched",
    "skipped_same_hash",
    "repoint_failed",
    "name_collision",
    "budget_starved",
    # Gobierno
    "suspended",
    "lifted",
    "removed_in_drive",
    "access_lost",
    "undetermined",
    "cursor_held",
    "cut_deferred_in_flight",
    # Fallo terminal
    "fetch_failed",
    "export_unsupported",
    "too_large",
    "change_isolated",
    # Chunks
    "chunks_archived",
    "chunks_purged",
)

# Child of `alembic`: inherits its INFO level from `alembic.ini`, so the deleted
# count lands in the migration Job's log.
_log = logging.getLogger("alembic.drive_sync_change_isolated")

_DELETE_ISOLATED_SQL = sa.text(f"DELETE FROM {_TABLE} WHERE code = 'change_isolated'")  # noqa: S608


def _in_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def _swap_code_check(codes: tuple[str, ...]) -> None:
    op.execute(f"ALTER TABLE {_TABLE} DROP CONSTRAINT {_CODE_CHECK}")
    op.execute(
        f"ALTER TABLE {_TABLE} ADD CONSTRAINT {_CODE_CHECK} CHECK (code IN ({_in_list(codes)}))"
    )


@contextmanager
def _without_rls(conn: Any) -> Iterator[None]:
    """Visibility without a GUC for the OWNER, and a loud break if it is not enough.

    No ``try/finally`` on purpose (same as ``e4f5a6b7c8d9``): if the body fails,
    Alembic's single transaction rolls back whole — Postgres DDL is
    transactional — and that already restores ``FORCE``. A ``finally`` running
    SQL on an aborted transaction would bury the original error under "current
    transaction is aborted".
    """
    conn.execute(sa.text(f"ALTER TABLE {_TABLE} NO FORCE ROW LEVEL SECURITY"))
    conn.execute(sa.text("SET LOCAL row_security = off"))
    yield
    conn.execute(sa.text("SET LOCAL row_security = on"))
    conn.execute(sa.text(f"ALTER TABLE {_TABLE} FORCE ROW LEVEL SECURITY"))


def _require_rls_guard(conn: Any) -> None:
    """Raise unless running under ``row_security = off``.

    With ``row_security`` on and ``FORCE`` set, the owner without bypass sees
    zero rows and the DELETE would "succeed" on nothing.
    """
    setting = conn.execute(sa.text("SELECT current_setting('row_security')")).scalar_one()
    if setting != "off":
        raise RuntimeError(
            f"row_security is {setting!r}: run inside _without_rls, or RLS may hide every "
            "change_isolated row and the downgrade would delete zero while reporting success"
        )


def _delete_isolated(conn: Any) -> int:
    """Delete every ``change_isolated`` row, across every org. Returns the count."""
    _require_rls_guard(conn)
    return int(conn.execute(_DELETE_ISOLATED_SQL).rowcount)


def upgrade() -> None:
    _swap_code_check(_EVENT_CODES)

    op.execute(f"DROP INDEX {_FILE_INDEX}")
    op.execute(
        f"CREATE INDEX {_FILE_INDEX} ON {_TABLE} (org_id, file_id, occurred_at DESC, seq DESC)"
    )

    op.execute(
        f"CREATE INDEX {_RUNS_INDEX} ON drive_sync_runs "
        "(org_id, drive_id, started_at DESC) WHERE kind = 'corpus'"
    )


def downgrade() -> None:
    op.execute(f"DROP INDEX {_RUNS_INDEX}")
    op.execute(f"DROP INDEX {_FILE_INDEX}")
    op.execute(f"CREATE INDEX {_FILE_INDEX} ON {_TABLE} (org_id, file_id, occurred_at DESC)")

    conn = op.get_bind()
    with _without_rls(conn):
        deleted = _delete_isolated(conn)
    _log.info("change_isolated rows deleted: total=%d", deleted)

    _swap_code_check(_PREVIOUS_EVENT_CODES)
