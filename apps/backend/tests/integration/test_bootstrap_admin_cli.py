"""Integration tests: `scripts/bootstrap_admin.py` — idempotent first-admin CLI.

Spec: identity-provisioning
  §bootstrap-del-primer-admin-por-comando-cli-idempotente
"""

from __future__ import annotations

import math
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine

from mobeats_kb.infrastructure.persistence.postgres.identity_adapter import (
    PostgresIdentityAdapter,
)
from mobeats_kb.ports.identity_port import IdentityResolutionError
from tests.support.postgres_endpoint import PostgresEndpoint, postgres_endpoint, run_alembic_upgrade

if TYPE_CHECKING:
    from collections.abc import Iterator

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/


@pytest.fixture(scope="module")
def pg_container() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())
        yield endpoint


def _run_bootstrap(database_url: str, email: str, org_id: str) -> subprocess.CompletedProcess[str]:
    import os

    return subprocess.run(  # noqa: S603
        [
            sys.executable,
            "scripts/bootstrap_admin.py",
            "--email",
            email,
            "--org-id",
            org_id,
        ],
        cwd=str(_BACKEND_DIR),
        env={**os.environ, "DATABASE_URL": database_url},
        capture_output=True,
        text=True,
        timeout=60,
    )


async def test_bootstrap_cli_creates_first_admin_pending_without_area_or_level(
    pg_container: PostgresEndpoint,
) -> None:
    org_id = str(uuid.uuid4())
    owner_url = pg_container.owner_url()
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
            {"id": org_id, "n": "Bootstrap Org"},
        )
    await engine.dispose()

    email = "first-admin@example.com"
    result = _run_bootstrap(owner_url, email, org_id)
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"

    # The CLI's closing line must name the IdP that is ACTUALLY wired, because an
    # operator who is told the wrong one waits for a login flow that does not exist.
    #
    # FLIPPED 2026-09-01, and the flip is the mechanism working rather than failing.
    # READ-003 originally pinned the opposite — "Google" absent, "Cognito" present —
    # which was correct while S1 shipped Cognito, and it said so: "when S2 lands this
    # assertion is the thing that forces the copy to be updated deliberately instead
    # of drifting." S2 landed on 2026-08-27 (Google Workspace live in dev, Cognito
    # kept only as a commented rollback in `values-dev.yaml`), so the assertion came
    # due. Until this edit it was ENFORCING the stale copy: anyone correcting the
    # script would have been failed by the test, which is the strongest form of stale
    # prose — not merely wrong, but blocking its own fix.
    assert "Cognito" not in result.stdout, (
        "the CLI must not promise a Cognito login now that Google is the live IdP "
        f"(stdout={result.stdout!r})"
    )
    assert "Google" in result.stdout, (
        f"the CLI should name the IdP that is actually wired (stdout={result.stdout!r})"
    )

    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        user_row = (
            await conn.execute(
                sa.text(
                    "SELECT id, status, is_admin, level_id, subarea_id FROM users WHERE email = :e"
                ),
                {"e": email},
            )
        ).first()
        assert user_row is not None
        assert user_row.status == "pending"

        # PR2b (2b.4): el grant `('org', NULL, 'org_admin')` se retiro con la
        # tabla, asi que lo que se asevera es el SUJETO en la propia fila de
        # `users` — que es donde el modelo nuevo lo guarda.
        #
        # Es la misma propiedad, no una mas debil: lo que el grant hacia era
        # "este usuario puede administrar", y eso ahora lo dice `is_admin`.
        # `level_id`/`subarea_id` en NULL es la otra mitad y no es decorativa:
        # §3 declara los tipos de sujeto mutuamente EXCLUYENTES, asi que un
        # administrador con Nivel seria un sujeto de dos tipos a la vez (y
        # `users_subject_shape` lo rechazaria).
        assert user_row.is_admin is True, (
            "el bootstrap MUST marcar al primer usuario como sujeto Admin; sin eso el "
            "modelo nuevo queda sin ningun Admin posible y la pantalla de configuracion "
            "es inalcanzable para siempre"
        )
        assert user_row.level_id is None
        assert user_row.subarea_id is None
        # PR2b (2b.4): SALIERON las aserciones sobre `granted_by` y `granted_via`.
        #
        # Las dos eran de la fila de `role_grants` que el bootstrap escribia, y esa
        # tabla se dropeo. `granted_via` en particular era una asercion VALIOSA —la
        # agrego `sdd-verify` porque el fix que introdujo la columna no tenia
        # ninguna— pero su sujeto ya no existe: no hay ninguna fila de procedencia
        # que el bootstrap escriba.
        #
        # La propiedad de PROCEDENCIA no se perdio del corpus: sigue viva en
        # `level_area_access.granted_by`, que escribe la semilla de la matriz y va a
        # escribir la pantalla de configuracion de accesos (UC-R2). Lo que no tiene
        # es un escritor en ESTE script, asi que aseverarla aca seria aseverar sobre
        # una fila que nadie crea.
    await engine.dispose()


async def test_bootstrap_cli_rerun_on_existing_email_is_idempotent(
    pg_container: PostgresEndpoint,
) -> None:
    org_id = str(uuid.uuid4())
    owner_url = pg_container.owner_url()
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
            {"id": org_id, "n": "Bootstrap Org Rerun"},
        )
    await engine.dispose()

    email = "rerun-admin@example.com"
    first = _run_bootstrap(owner_url, email, org_id)
    assert first.returncode == 0, f"stdout={first.stdout}\nstderr={first.stderr}"

    second = _run_bootstrap(owner_url, email, org_id)
    assert second.returncode == 0, f"stdout={second.stdout}\nstderr={second.stderr}"

    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        user_rows = (
            await conn.execute(
                sa.text("SELECT id, is_admin FROM users WHERE email = :e"), {"e": email}
            )
        ).all()
        assert len(user_rows) == 1, "re-running the bootstrap MUST NOT create a duplicate row"

        # PR2b: la idempotencia del GRANT se volvio la idempotencia de la MARCA.
        # Ya no hay una segunda fila que pueda duplicarse; lo que puede fallar es
        # que la re-corrida deje `is_admin` en otro valor, y eso es lo que se
        # asevera. El `UPDATE ... WHERE is_admin IS DISTINCT FROM true` del
        # script es lo que lo garantiza.
        assert user_rows[0].is_admin is True, (
            "re-correr el bootstrap MUST dejar la marca de Admin intacta"
        )
    await engine.dispose()


async def test_bootstrap_cli_marks_the_first_admin_as_an_admin_subject_without_area_or_level(
    pg_container: PostgresEndpoint,
) -> None:
    """Spec (MODIFIED, areas-niveles-proyectos-mvp1): el bootstrap crea el sujeto Admin.

    POR QUE ESTE TEST APARECE EN PR2a Y NO DESPUES
    -----------------------------------------------
    La unidad 2a.6 retira el grant por default del aprovisionamiento
    self-service. Con eso, el bootstrap CLI pasa a ser el UNICO camino para que
    exista el primer sujeto con capacidad de asignar sujetos: antes era una
    conveniencia, ahora es el arranque en frio. Si el bootstrap no marcara
    ``is_admin``, el modelo nuevo quedaria sin ningun sujeto Admin posible y la
    pantalla de configuracion seria inalcanzable para siempre.

    ``is_admin`` es AHORA la marca completa. En PR2a convivia con un grant
    ``org_admin`` en ``role_grants``, porque esa tabla era la autoridad de los 13
    endpoints con ``require()``; 2b.4 la dropea y este UPDATE queda como el
    unico escritor del sujeto Admin.

    Ni Area ni Sub-area ni Nivel (§3: los tipos de sujeto son mutuamente
    excluyentes). El CHECK ``users_subject_shape`` lo hace imposible de todos
    modos; esto verifica que el script no intente lo contrario y falle en
    tiempo de ejecucion.
    """
    org_id = str(uuid.uuid4())
    owner_url = pg_container.owner_url()
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
            {"id": org_id, "n": "Bootstrap Subject Org"},
        )
    await engine.dispose()

    email = "first-admin-subject@example.com"
    result = _run_bootstrap(owner_url, email, org_id)
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"

    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        row = (
            await conn.execute(
                sa.text(
                    "SELECT is_admin, level_id, subarea_id, status FROM users WHERE email = :e"
                ),
                {"e": email},
            )
        ).first()
    await engine.dispose()

    assert row is not None
    assert row.is_admin is True, "sin esta marca el modelo nuevo no tiene ningun sujeto Admin"
    assert row.level_id is None
    assert row.subarea_id is None
    # `pending` sigue siendo lo correcto y NO cambia con este delta: el
    # bootstrap crea la fila ANTES de que la persona pruebe su identidad ante
    # el IdP, que es exactamente lo que `pending` codifica.
    assert row.status == "pending"


async def test_bootstrap_cli_rerun_keeps_the_admin_subject_mark(
    pg_container: PostgresEndpoint,
) -> None:
    """La marca de Admin es idempotente igual que el resto del script.

    La segunda corrida entra por la rama "el usuario ya existia", que NO pasa
    por el INSERT. Un ``is_admin`` puesto solo en el INSERT dejaria sin marcar
    a cualquier fila creada antes de este cambio — que es el caso real de todo
    entorno ya bootstrapeado.
    """
    org_id = str(uuid.uuid4())
    owner_url = pg_container.owner_url()
    email = "rerun-admin-subject@example.com"

    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
            {"id": org_id, "n": "Bootstrap Rerun Org"},
        )
        # Una fila creada ANTES de este cambio: existe, es 'pending' y NO tiene
        # la marca. Es el estado de todo entorno ya bootstrapeado.
        await conn.execute(
            sa.text(
                "INSERT INTO users (id, org_id, email, display_name, status) "
                "VALUES (:id, :o, :e, 'Legacy Admin', 'pending')"
            ),
            {"id": str(uuid.uuid4()), "o": org_id, "e": email},
        )
    await engine.dispose()

    result = _run_bootstrap(owner_url, email, org_id)
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"

    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        rows = (
            await conn.execute(sa.text("SELECT is_admin FROM users WHERE email = :e"), {"e": email})
        ).fetchall()
    await engine.dispose()

    assert len(rows) == 1, "el rerun no debe duplicar la fila"
    assert rows[0].is_admin is True


async def test_bootstrap_cli_promotes_an_existing_member_with_a_level_clearing_the_subject(
    pg_container: PostgresEndpoint,
) -> None:
    """Un Miembro existente con Area+Sub-area+Nivel se promueve por CLI.

    RESILIENCE-003 del 4R de asignar-rol-administrador. El bootstrap es el
    camino de RECUPERACION cuando una organizacion se queda sin Admins, y en ese
    caso el candidato natural es un Miembro que ya trabaja ahi, o sea con Nivel.
    Un ``UPDATE ... SET is_admin = true`` que no limpiara ``level_id`` chocaria
    con ``users_subject_shape`` (``NOT (is_admin AND level_id IS NOT NULL)``) y el
    script terminaria con error: el camino de recuperacion roto justo cuando hace
    falta. La Sub-area no la cubre el CHECK, asi que su limpieza la sostiene el
    script, igual que ``PUT /users/{user_id}/admin``.

    ``status`` NO cambia: la fila ya era ``active`` y lo sigue siendo.
    """
    org_id = str(uuid.uuid4())
    area_id, level_id, subarea_id = (str(uuid.uuid4()) for _ in range(3))
    user_id = str(uuid.uuid4())
    owner_url = pg_container.owner_url()
    email = "member-to-recover@example.com"

    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n)"),
            {"id": org_id, "n": "Bootstrap Recovery Org"},
        )
        await conn.execute(
            sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :o, 'Tecnologia')"),
            {"id": area_id, "o": org_id},
        )
        await conn.execute(
            sa.text(
                "INSERT INTO area_levels (id, org_id, area_id, level_number, alias) "
                "VALUES (:id, :o, :a, 2, 'Jefatura')"
            ),
            {"id": level_id, "o": org_id, "a": area_id},
        )
        await conn.execute(
            sa.text(
                "INSERT INTO subareas (id, org_id, area_id, name) "
                "VALUES (:id, :o, :a, 'Plataforma')"
            ),
            {"id": subarea_id, "o": org_id, "a": area_id},
        )
        await conn.execute(
            sa.text(
                "INSERT INTO users (id, org_id, email, display_name, status, idp_subject, "
                "is_admin, level_id, subarea_id) "
                "VALUES (:id, :o, :e, 'Miembro', 'active', :idp, false, :lvl, :sa)"
            ),
            {
                "id": user_id,
                "o": org_id,
                "e": email,
                "idp": f"idp|{user_id}",
                "lvl": level_id,
                "sa": subarea_id,
            },
        )
    await engine.dispose()

    result = _run_bootstrap(owner_url, email, org_id)
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"

    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        row = (
            await conn.execute(
                sa.text("SELECT is_admin, level_id, subarea_id, status FROM users WHERE id = :id"),
                {"id": user_id},
            )
        ).one()
    await engine.dispose()

    assert row.is_admin is True
    assert row.level_id is None, "un Admin no lleva Nivel (users_subject_shape)"
    assert row.subarea_id is None, "la Sub-area no la cubre el CHECK: la limpia el script"
    assert row.status == "active"


# ---------------------------------------------------------------------------
# Revocation floor on an `is_admin` flip, and the `admin_role_changed` line
# (drive-sync-aislar-cambio-y-alertar, design D10/D11)
# ---------------------------------------------------------------------------
#
# THE CLI RUNS AS `rls_owner_url`, NOT AS `postgres`. The container's `postgres`
# is a superuser and bypasses `FORCE ROW LEVEL SECURITY`; the master of RDS that
# runs this script in `dev` is neither superuser nor BYPASSRLS. Seeding and
# reading back go through the superuser on purpose: they are not under test.
#
# THE AUDIT LINE IS READ FROM THE SUBPROCESS STDOUT, never from `caplog`. That is
# the real root handler that `configure_logging` builds: a script that forgets to
# call it leaves the INFO record to `logging.lastResort` (WARNING and up only),
# and an `.info` -> `.debug` demotion is filtered by the root's INFO level. Both
# produce zero lines here, which `caplog` would not notice.

_AUDIT_MARKER = "admin_role_changed:"
_LONG_AGO = datetime(2020, 1, 1, tzinfo=UTC)


def _audit_lines(stdout: str) -> list[str]:
    return [line for line in stdout.splitlines() if _AUDIT_MARKER in line]


def _audit_fields(line: str) -> dict[str, str]:
    payload = line.split(_AUDIT_MARKER, 1)[1]
    return dict(pair.split("=", 1) for pair in payload.split())


def _token_passes(iat: int, tokens_valid_from: datetime) -> bool:
    """The production revocation guard, the one `get_current_claims` maps to 401."""
    try:
        PostgresIdentityAdapter._require_iat_after_revocation_floor(iat, tokens_valid_from)
    except IdentityResolutionError:
        return False
    return True


@dataclass(frozen=True)
class _Seeded:
    org_id: str
    user_id: str
    email: str
    level_id: str | None
    subarea_id: str | None


async def _seed(
    owner_url: str,
    *,
    email: str,
    is_admin: bool,
    level: bool,
    subarea: bool,
) -> _Seeded:
    """One org and one `active` user whose floor is far in the past."""
    org_id, area_id, level_id, subarea_id, user_id = (str(uuid.uuid4()) for _ in range(5))
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, 'Bootstrap Floor Org')"),
            {"id": org_id},
        )
        await conn.execute(
            sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :o, 'Tecnologia')"),
            {"id": area_id, "o": org_id},
        )
        await conn.execute(
            sa.text(
                "INSERT INTO area_levels (id, org_id, area_id, level_number, alias) "
                "VALUES (:id, :o, :a, 2, 'Jefatura')"
            ),
            {"id": level_id, "o": org_id, "a": area_id},
        )
        await conn.execute(
            sa.text(
                "INSERT INTO subareas (id, org_id, area_id, name) "
                "VALUES (:id, :o, :a, 'Plataforma')"
            ),
            {"id": subarea_id, "o": org_id, "a": area_id},
        )
        await conn.execute(
            sa.text(
                "INSERT INTO users (id, org_id, email, display_name, status, idp_subject, "
                "is_admin, level_id, subarea_id, tokens_valid_from) "
                "VALUES (:id, :o, :e, 'Persona', 'active', :idp, :adm, :lvl, :sa, :tvf)"
            ),
            {
                "id": user_id,
                "o": org_id,
                "e": email,
                "idp": f"idp|{user_id}",
                "adm": is_admin,
                "lvl": level_id if level else None,
                "sa": subarea_id if subarea else None,
                "tvf": _LONG_AGO,
            },
        )
    await engine.dispose()
    return _Seeded(
        org_id=org_id,
        user_id=user_id,
        email=email,
        level_id=level_id if level else None,
        subarea_id=subarea_id if subarea else None,
    )


async def _new_empty_org(owner_url: str) -> str:
    org_id = str(uuid.uuid4())
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, 'Bootstrap Empty Org')"),
            {"id": org_id},
        )
    await engine.dispose()
    return org_id


async def _read_user(owner_url: str, email: str) -> sa.Row[tuple[object, ...]]:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            row = (
                await conn.execute(
                    sa.text(
                        "SELECT id, is_admin, level_id, subarea_id, tokens_valid_from "
                        "FROM users WHERE email = :e"
                    ),
                    {"e": email},
                )
            ).one()
    finally:
        await engine.dispose()
    return row


async def test_bootstrap_cli_promoting_an_active_member_moves_the_floor_and_audits_once(
    pg_container: PostgresEndpoint, rls_owner_url: str
) -> None:
    """A Member promoted by the CLI loses its Member token: new floor, one audit line.

    Before this change the CLI flipped `is_admin` without touching
    `tokens_valid_from`, so the promoted person kept a live token carrying the
    Member claims: the same hole `PUT /users/{id}/admin` closes with its floor.
    """
    owner_url = pg_container.owner_url()
    seeded = await _seed(
        owner_url, email="promote-floor@example.com", is_admin=False, level=True, subarea=True
    )
    before = time.time()
    old_iat = int(before)
    assert _token_passes(old_iat, _LONG_AGO), "precondition: the current token passes"

    result = _run_bootstrap(rls_owner_url, seeded.email, seeded.org_id)
    after = time.time()
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"

    row = await _read_user(owner_url, seeded.email)
    assert row.is_admin is True
    floor = row.tokens_valid_from
    assert floor.microsecond == 0, "the floor is a whole second (app clock, floor(t) + 1)"
    assert math.floor(before) + 1 <= floor.timestamp() <= math.floor(after) + 1, floor
    assert not _token_passes(old_iat, floor), "the Member token MUST receive 401"
    assert _token_passes(int(floor.timestamp()), floor), "a token at the floor passes"

    lines = _audit_lines(result.stdout)
    assert len(lines) == 1, f"exactly one audit line (stdout={result.stdout!r})"
    assert " INFO mobeats_kb.audit " in lines[0], lines[0]
    assert "@" not in lines[0], f"ids only, never an email: {lines[0]}"
    assert _audit_fields(lines[0]) == {
        "org_id": seeded.org_id,
        "actor_id": "none",
        "target_id": seeded.user_id,
        "before_is_admin": "false",
        "after_is_admin": "true",
        "before_level_id": seeded.level_id,
        "before_subarea_id": seeded.subarea_id,
        "via": "bootstrap_cli",
    }


async def test_bootstrap_cli_rerun_on_an_admin_neither_moves_the_floor_nor_audits(
    pg_container: PostgresEndpoint, rls_owner_url: str
) -> None:
    """Re-running on an Admin is a no-op: no floor (no one is logged out), no line."""
    owner_url = pg_container.owner_url()
    seeded = await _seed(
        owner_url, email="rerun-floor@example.com", is_admin=True, level=False, subarea=False
    )

    result = _run_bootstrap(rls_owner_url, seeded.email, seeded.org_id)
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"

    row = await _read_user(owner_url, seeded.email)
    assert row.is_admin is True
    assert row.tokens_valid_from == _LONG_AGO, "no type change: the floor MUST NOT move"
    assert _audit_lines(result.stdout) == [], "no type change: no admin_role_changed line"


async def test_bootstrap_cli_residual_subarea_cleanup_neither_moves_the_floor_nor_audits(
    pg_container: PostgresEndpoint, rls_owner_url: str
) -> None:
    """An Admin with a leftover Sub-area: the cleanup runs, but it is not a type change.

    This is the row the UPDATE's WHERE still matches (`subarea_id IS NOT NULL`),
    so a floor written on every row change, instead of only on an `is_admin`
    flip, would log this Admin out for nothing. Same as the `PUT` no-op.
    """
    owner_url = pg_container.owner_url()
    seeded = await _seed(
        owner_url, email="residual-floor@example.com", is_admin=True, level=False, subarea=True
    )

    result = _run_bootstrap(rls_owner_url, seeded.email, seeded.org_id)
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"

    row = await _read_user(owner_url, seeded.email)
    assert row.subarea_id is None, "the residual Sub-area is still cleaned"
    assert row.tokens_valid_from == _LONG_AGO, "a cleanup is not a type change: no floor"
    assert _audit_lines(result.stdout) == [], "a cleanup is not a type change: no line"


async def test_bootstrap_cli_creating_the_first_admin_audits_before_is_admin_absent(
    pg_container: PostgresEndpoint, rls_owner_url: str
) -> None:
    """The cold-start path: no row before, so the previous type is `absent`."""
    owner_url = pg_container.owner_url()
    org_id = await _new_empty_org(owner_url)
    email = "created-absent@example.com"

    result = _run_bootstrap(rls_owner_url, email, org_id)
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"

    row = await _read_user(owner_url, email)
    lines = _audit_lines(result.stdout)
    assert len(lines) == 1, f"exactly one audit line (stdout={result.stdout!r})"
    assert " INFO mobeats_kb.audit " in lines[0], lines[0]
    assert _audit_fields(lines[0]) == {
        "org_id": org_id,
        "actor_id": "none",
        "target_id": str(row.id),
        "before_is_admin": "absent",
        "after_is_admin": "true",
        "before_level_id": "none",
        "before_subarea_id": "none",
        "via": "bootstrap_cli",
    }
