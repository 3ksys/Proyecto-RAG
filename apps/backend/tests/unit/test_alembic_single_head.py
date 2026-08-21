"""Unit guard: the Alembic revision chain has exactly ONE head.

Spec: conversation-persistence §alembic-un-solo-head-verificado-por-test
Design: Decision 12 (the guard is a UNIT test, and its RED is a forked tree)

WHY THIS EXISTS
---------------
There was zero single-head coverage in this repo (``grep`` for ``alembic heads``
returned nothing). ``conversation-domain-backend`` adds the first migration in
months on a branch that will live alongside ``dev`` for a while, and that is
precisely when a second head appears silently: two branches each add a
migration on top of the same tip, both merge, and ``alembic upgrade head`` then
fails in an environment with "Multiple head revisions are present" and no
explanation of which two are fighting.

WHY IT IS A UNIT TEST AND NOT AN INTEGRATION TEST
-------------------------------------------------
It needs no database and no container, so it runs in milliseconds on every
commit — which is the only moment at which it can catch the second head, i.e.
while the person creating it is still looking at their own branch. An
integration test would self-skip whenever Docker is unreachable
(``tests/support/integration_gate.py``), and a guard that skips locally does
not protect the only author who could have fixed it cheaply.

TWO GOTCHAS THIS MODULE ENCODES
-------------------------------
1. ``script_location`` in ``alembic.ini`` is RELATIVE
   (``src/mobeats_kb/infrastructure/persistence/postgres``), and
   ``ScriptDirectory.from_config`` resolves a relative value against the
   PROCESS CWD. Loading it that way makes the result depend on the directory
   ``pytest`` was invoked from — green from ``apps/backend``, an error from the
   repository root. Every path here is derived from ``pathlib.Path(__file__)``.
2. A guard that only inspects the real tree passes on the day it is written
   and keeps passing even if the helper it calls hard-codes a single head.
   ``test_alembic_single_head_guard_reports_the_offending_revisions`` runs the
   SAME helper against ``tests/fixtures/alembic_two_heads/`` — a tree with a
   deliberate fork — so a vacuous implementation fails.

NO Docker, NO Postgres, NO ``env.py`` execution: ``ScriptDirectory`` walks
``versions/`` on disk and never runs the migration environment (which would
build ``Settings()`` and demand a real ``DATABASE_URL``).
"""

from __future__ import annotations

import ast
import pathlib

import pytest
from alembic.script import ScriptDirectory

# ---------------------------------------------------------------------------
# Paths — ALWAYS derived from __file__, never from the CWD (gotcha 1).
# ---------------------------------------------------------------------------

#: ``apps/backend/`` — this file is at ``apps/backend/tests/unit/<name>.py``.
_BACKEND_DIR = pathlib.Path(__file__).resolve().parents[2]

#: The real ``script_location`` from ``alembic.ini``, resolved absolutely.
_SCRIPT_LOCATION = (
    _BACKEND_DIR / "src" / "mobeats_kb" / "infrastructure" / "persistence" / "postgres"
)

#: A revision tree with a deliberate fork — the negative case for the guard.
_TWO_HEADS_FIXTURE = _BACKEND_DIR / "tests" / "fixtures" / "alembic_two_heads"

_ENV_PY = _SCRIPT_LOCATION / "env.py"


# ---------------------------------------------------------------------------
# The helper under test. Both head tests call THIS function — that is what
# stops a vacuous implementation from passing forever (gotcha 2).
# ---------------------------------------------------------------------------


def resolve_alembic_heads(script_location: pathlib.Path) -> tuple[str, ...]:
    """Return the head revision ids of the chain rooted at ``script_location``.

    Uses Alembic's ``ScriptDirectory`` API directly with an ABSOLUTE path, so
    the answer does not depend on the process CWD, and does NOT execute
    ``env.py``.

    Deliberately does NOT swallow exceptions. ``tests/support/postgres_endpoint``'s
    ``_alembic_head_revision`` returns ``None`` on any failure because it only
    wants a cheap "is this database already migrated" hint; a GUARD that
    degrades to a default answer on error is exactly the vacuous guard this
    module exists to avoid, so a corrupt or unreadable tree must raise here.
    """
    script = ScriptDirectory(str(script_location))
    return tuple(script.get_heads())


def assert_single_alembic_head(script_location: pathlib.Path) -> None:
    """Raise ``AssertionError`` unless ``script_location`` has exactly one head.

    The message ENUMERATES the offending revision ids. A count alone
    ("expected 1, got 2") tells the reader that the chain forked but not where,
    which leaves them grepping every file under ``versions/`` for the two
    ``down_revision`` values that collide — the single most useful fact is the
    pair of ids, so it goes in the message.
    """
    heads = resolve_alembic_heads(script_location)
    if len(heads) != 1:
        listed = ", ".join(sorted(heads)) if heads else "<none>"
        raise AssertionError(
            f"Expected exactly ONE Alembic head under {script_location}, found "
            f"{len(heads)}: {listed}. Two heads mean two migrations share a "
            f"down_revision; `alembic upgrade head` will refuse to run. Merge "
            f"the branches (`alembic merge`) or re-parent the newer revision "
            f"onto the other one."
        )


# ---------------------------------------------------------------------------
# Requirement: alembic-un-solo-head-verificado-por-test
# ---------------------------------------------------------------------------


def test_alembic_has_exactly_one_head() -> None:
    """Spec §Scenario: la cadena de migraciones tiene exactamente un head."""
    assert_single_alembic_head(_SCRIPT_LOCATION)


def test_alembic_single_head_guard_reports_the_offending_revisions() -> None:
    """Spec §Scenario: dos heads hacen fallar el guard con los heads enumerados.

    Runs the SAME helper against the forked fixture tree. Asserts BOTH the count
    and that each offending revision id appears in the failure message — the
    second assertion is what a hard-coded ``return ("something",)`` cannot fake.
    """
    heads = resolve_alembic_heads(_TWO_HEADS_FIXTURE)
    assert set(heads) == {"f1x7ur3l3f70", "f1x7ur3r16h7"}, (
        f"the fixture tree must report exactly its two forked heads, got {heads!r}"
    )

    with pytest.raises(AssertionError) as excinfo:
        assert_single_alembic_head(_TWO_HEADS_FIXTURE)

    message = str(excinfo.value)
    assert "found 2" in message, f"the failure must state the count: {message!r}"
    for revision in ("f1x7ur3l3f70", "f1x7ur3r16h7"):
        assert revision in message, (
            f"the failure message MUST enumerate the offending revision {revision!r}, "
            f"not just their count: {message!r}"
        )


# ---------------------------------------------------------------------------
# Requirement: puerto-de-conversacion-corre-dentro-de-transaccion-ajena
# §Scenario: no se agregan modelos declarativos
#
# This assertion lives HERE and not in the integration suite on purpose: it is a
# statement about Alembic CONFIGURATION, needs no database, and in
# tests/integration/** it would self-skip whenever Docker is unreachable — a
# skippable guard guards nothing.
# ---------------------------------------------------------------------------


def test_alembic_env_target_metadata_stays_none() -> None:
    """``env.py`` MUST keep ``target_metadata = None`` — no declarative models.

    Parsed with ``ast`` rather than imported: importing ``env.py`` executes it,
    and it builds ``Settings()`` at module level (it needs a real
    ``DATABASE_URL``). Parsed rather than string-matched so a comment mentioning
    the rule cannot satisfy it.

    Why it matters: every migration in this repo is hand-written DDL. The moment
    ``target_metadata`` points at real ``MetaData``, ``alembic revision
    --autogenerate`` starts emitting diffs against models that describe none of
    the RLS policies, grants, triggers or composite FKs the hand-written
    migrations create — and autogenerate would happily propose DROPping them.
    """
    tree = ast.parse(_ENV_PY.read_text(encoding="utf-8"), filename=str(_ENV_PY))

    assignments = [
        node
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "target_metadata"
            for target in node.targets
        )
    ]
    assert len(assignments) == 1, (
        f"expected exactly one module-level `target_metadata` assignment in {_ENV_PY}, "
        f"found {len(assignments)}"
    )

    value = assignments[0].value
    assert isinstance(value, ast.Constant) and value.value is None, (
        f"`target_metadata` in {_ENV_PY} MUST stay literally None (found "
        f"{ast.dump(value)}). Migrations here are hand-written DDL; pointing this at "
        f"MetaData turns on autogenerate diffs against models that do not describe "
        f"the RLS policies, grants, triggers or composite FKs."
    )
