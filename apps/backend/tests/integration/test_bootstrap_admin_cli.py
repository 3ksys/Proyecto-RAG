"""Integration tests: `scripts/bootstrap_admin.py` — idempotent first-admin CLI.

Spec: identity-provisioning
  §bootstrap-del-primer-admin-por-comando-cli-idempotente
"""

from __future__ import annotations

import subprocess
import sys
import uuid
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine

from tests.support.postgres_endpoint import PostgresEndpoint, postgres_endpoint, run_alembic_upgrade

if TYPE_CHECKING:
    from collections.abc import Iterator

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:pg16"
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
