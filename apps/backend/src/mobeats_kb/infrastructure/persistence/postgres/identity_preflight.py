"""Deploy-time preflight for the ``mobeats_identity`` role (RESI-002).

WHY THIS EXISTS
---------------
``.gitlab/ci/deploy.yml``'s original preflight grepped the Kubernetes Secret
for a non-empty ``IDENTITY_DATABASE_URL`` key and called that "the identity
role is wired". Presence is not connectivity: a wrong host, a wrong database,
a ``NOLOGIN`` role, a wrong password or missing column grants all pass a
non-emptiness check, and every one of them produces an API that starts, fails
its own ``SELECT 1`` probe (``api/main.py``'s lifespan) and takes the rollout
down. By then the migration has already run, and ``helm upgrade --atomic``
restores the PREVIOUS image against the ALREADY-MIGRATED schema — old code
reading ``conversations.owner_sub``, a column ``b9c0d1e2f3a4`` renamed away.
That is the exact state the preflight was written to prevent, and it did not.

WHY IT RUNS INSIDE THE MIGRATION JOB AND NOT IN THE GITLAB RUNNER
--------------------------------------------------------------------
The runner has no route to RDS. It reaches the EKS API server through an SSM
port-forward and nothing else — that is the whole reason ``deploy.yml`` opens a
tunnel. The migration Job already runs the API image inside the VPC, with the
owner DSN and (now) the identity DSN in its environment, and ``deploy.yml``
already applies it, polls it and aborts the deploy when it fails, BEFORE the
``helm upgrade``. Putting the probe there costs no new chart surface and no new
polling loop, and its failure lands on exactly the branch that skips the
``--atomic`` trap.

TWO PHASES, AND WHY THE PRE-MIGRATION ONE CANNOT SIMPLY LOG IN
-----------------------------------------------------------------
``preflight`` runs BEFORE ``alembic upgrade head``; ``verify`` runs after.

The obvious prescription — "log in as ``mobeats_identity`` before migrating" —
is unsatisfiable on the deploy that matters most: the role is CREATED by
``20260824_0002``, so on any database that has not applied that revision yet
(dev today, and every fresh environment) the pre-migration login is guaranteed
to fail. A gate that must fail on first use is not a gate, it is an outage.

So ``preflight`` proves what is provable at that moment:

* the Secret's DSN parses, names ``mobeats_identity``, and carries a password;
* its host/port/database are the SAME ones the migration is about to touch (a
  DSN pointing at another cluster is the "wrong host" case, caught here);
* the database is reachable and accepting connections, proven with the owner
  DSN the Job already holds;
* and IF the role already exists, that logging in as it with the Secret's
  password actually works.

That last clause is the wrong-password / ``NOLOGIN`` / missing-grants gate on
every deploy after the first, and it fires with the schema still untouched.
On the first deploy it reports "the role does not exist yet" and defers to
``verify``, which runs after the migration created it — still before
``helm upgrade``, so the ``--atomic`` trap never springs.

One failure mode is closed by construction rather than by this probe: the
migration takes the role's password from this same ``IDENTITY_DATABASE_URL``
(see ``20260824_0002_c0d1e2f3a4b5``), so "migration set one password, the
Secret carries another" is no longer representable.

USAGE (see charts/mobeats-kb/templates/migration-job.yaml)::

    python -m mobeats_kb.infrastructure.persistence.postgres.identity_preflight preflight
    alembic upgrade head
    python -m mobeats_kb.infrastructure.persistence.postgres.identity_preflight verify

Both read ``IDENTITY_DATABASE_URL``; ``preflight`` also reads ``DATABASE_URL``
(the owner DSN). Exit code 0 on success, 1 with a legible message otherwise —
no traceback, because the reader of that message is an operator staring at
``kubectl logs`` at three in the morning.
"""

from __future__ import annotations

import asyncio
import os
import sys

import sqlalchemy as sa
from sqlalchemy.engine import make_url
from sqlalchemy.engine.url import URL
from sqlalchemy.ext.asyncio import create_async_engine

IDENTITY_DSN_ENV = "IDENTITY_DATABASE_URL"
OWNER_DSN_ENV = "DATABASE_URL"
IDENTITY_ROLE = "mobeats_identity"

_ROLE_EXISTS_SQL = sa.text("SELECT rolcanlogin FROM pg_roles WHERE rolname = :role")


class IdentityPreflightError(Exception):
    """A preflight check failed. The message is written FOR an operator."""


def parse_identity_dsn(dsn: str) -> URL:
    """Validate the identity DSN's SHAPE and return it parsed.

    Rejects, with a message naming the fix: an empty value, an unparseable
    DSN, a username that is not ``mobeats_identity``, a missing password, a
    missing host and a missing database. Each of those is a real mis-wiring
    that the previous ``grep -q .`` accepted.
    """
    if not dsn.strip():
        raise IdentityPreflightError(
            f"{IDENTITY_DSN_ENV} is empty. It must be the DSN of the "
            f"`{IDENTITY_ROLE}` role, in the same mould as APP_DATABASE_URL: "
            f"postgresql+asyncpg://{IDENTITY_ROLE}:<password>@<host>:5432/<db>"
        )
    try:
        url = make_url(dsn.strip())
    except Exception as exc:
        raise IdentityPreflightError(f"{IDENTITY_DSN_ENV} is not a parseable DSN: {exc}") from exc

    if url.username != IDENTITY_ROLE:
        raise IdentityPreflightError(
            f"{IDENTITY_DSN_ENV} connects as {url.username!r}, not {IDENTITY_ROLE!r}. "
            "The whole point of this DSN is that it is the ONLY one allowed to read "
            "`users` before an org GUC exists; pointing it at another role either "
            "grants that reader more than it should have, or breaks identity "
            "resolution on every protected request."
        )
    if not url.password:
        raise IdentityPreflightError(
            f"{IDENTITY_DSN_ENV} carries no password. The migration derives the "
            f"role's password from this DSN, so a password-less value would create "
            f"a role nobody can authenticate as."
        )
    if not url.host:
        raise IdentityPreflightError(f"{IDENTITY_DSN_ENV} has no host component.")
    if not url.database:
        raise IdentityPreflightError(f"{IDENTITY_DSN_ENV} names no database.")
    return url


def assert_same_target(identity_url: URL, owner_url: URL) -> None:
    """Refuse an identity DSN that points somewhere else than the migration does.

    Without this, the migration happily creates the role in database A while
    the API authenticates against database B, and the only symptom is a 401
    per request after a green deploy — the failure this whole module exists to
    convert into a red job.
    """
    identity_target = (identity_url.host, identity_url.port or 5432, identity_url.database)
    owner_target = (owner_url.host, owner_url.port or 5432, owner_url.database)
    if identity_target != owner_target:
        raise IdentityPreflightError(
            f"{IDENTITY_DSN_ENV} points at {identity_target} but the migration runs "
            f"against {owner_target}. The role would be created in one database and "
            "authenticated against another."
        )


async def _identity_role_can_login(owner_url: URL) -> bool | None:
    """Return ``rolcanlogin`` for the identity role, or ``None`` if absent.

    Connects as the OWNER, which the migration Job already holds. A failure to
    connect here is raised, not swallowed: if the owner cannot reach the
    database, the migration that follows cannot either.
    """
    # The `URL` object, NEVER `str(url)`: SQLAlchemy's `__str__` renders the
    # password as `***`, so a stringified DSN would try to authenticate with
    # the literal three asterisks and report "wrong password" for a correct one.
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as connection:
            row = (await connection.execute(_ROLE_EXISTS_SQL, {"role": IDENTITY_ROLE})).first()
    except Exception as exc:
        raise IdentityPreflightError(
            f"cannot connect to the database as the owner role: {exc}. The migration "
            "that follows would fail the same way; aborting before it runs."
        ) from exc
    finally:
        await engine.dispose()
    if row is None:
        return None
    return bool(row.rolcanlogin)


async def _probe_identity_login(identity_url: URL) -> None:
    """Connect AS ``mobeats_identity`` and run the same ``SELECT 1`` the API does.

    Deliberately the same statement as ``api/main.py``'s lifespan probe: if
    this succeeds and that one then fails, the difference is the API's own
    configuration, not the database.
    """
    engine = create_async_engine(identity_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as connection:
            await connection.execute(sa.text("SELECT 1"))
    except Exception as exc:
        raise IdentityPreflightError(
            f"cannot connect as `{IDENTITY_ROLE}`: {exc}. This is exactly the check "
            "api/main.py runs at startup, so shipping past it would mean a rollout "
            "that goes green and then answers 401 to every user. Check that the role "
            "has LOGIN, that the password in "
            f"{IDENTITY_DSN_ENV} matches the one the migration set, and that its "
            "column grants on `users` are in place."
        ) from exc
    finally:
        await engine.dispose()


async def run_preflight() -> None:
    """Pre-migration phase. See the module docstring for what it can and cannot prove."""
    identity_url = parse_identity_dsn(os.environ.get(IDENTITY_DSN_ENV, ""))
    owner_dsn = os.environ.get(OWNER_DSN_ENV, "").strip()
    if not owner_dsn:
        raise IdentityPreflightError(f"{OWNER_DSN_ENV} is empty; nothing to migrate against.")
    try:
        owner_url = make_url(owner_dsn)
    except Exception as exc:
        # Same treatment the identity DSN gets: an operator reading `kubectl logs`
        # needs a sentence, not a SQLAlchemy traceback. `set -e` in the Job would
        # fail either way; only the legibility differs, and that is the point.
        raise IdentityPreflightError(f"{OWNER_DSN_ENV} is not a parseable DSN: {exc}") from exc
    assert_same_target(identity_url, owner_url)

    can_login = await _identity_role_can_login(owner_url)
    if can_login is None:
        print(
            f"   preflight: DSN shape OK and {owner_url.host}/{owner_url.database} reachable; "
            f"`{IDENTITY_ROLE}` does not exist yet — the migration creates it, and "
            "`verify` below proves it can be used BEFORE the app is rolled out."
        )
        return
    if not can_login:
        raise IdentityPreflightError(
            f"`{IDENTITY_ROLE}` exists but is NOLOGIN. The API cannot authenticate as "
            "it, so every protected request would 401. Aborting with the schema "
            "untouched."
        )
    await _probe_identity_login(identity_url)
    print(f"   preflight: connected as `{IDENTITY_ROLE}` (SELECT 1) — safe to migrate")


async def run_verify() -> None:
    """Post-migration phase: the role MUST now be usable, or the deploy stops."""
    identity_url = parse_identity_dsn(os.environ.get(IDENTITY_DSN_ENV, ""))
    await _probe_identity_login(identity_url)
    print(f"   verify: connected as `{IDENTITY_ROLE}` (SELECT 1) — safe to roll out the app")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point. Returns a process exit code; never raises for a check failure."""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1 or args[0] not in {"preflight", "verify"}:
        print("usage: python -m ...identity_preflight {preflight|verify}", file=sys.stderr)
        return 2
    try:
        asyncio.run(run_preflight() if args[0] == "preflight" else run_verify())
    except IdentityPreflightError as exc:
        print("", file=sys.stderr)
        print(f"ERROR: identity {args[0]} failed — {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised through main()
    raise SystemExit(main())
