"""Integration: los tres scripts de siembra contra una password con `?`, `#`, `@` y `/`.

EL FALLO QUE ESTO FIJA
----------------------
El 2026-09-05 `reset:dev-seed` murio contra `dev`::

    File "asyncpg/connect_utils.py", line 293, in _parse_connect_dsn_and_args
        query = urllib.parse.parse_qs(parsed.query, strict_parsing=True)
    ValueError: bad query field: 'Ij2S@mobeats-kb-dev-postgres...:5432/mobeats_kb'

La password del master de RDS trae un `?` sin encodear, y `seed_tenant.py`,
`seed_access_matrix.py` y `bootstrap_admin.py` le pasan `DATABASE_URL` DIRECTO a
`asyncpg.connect`. No hay ningun parser propio que pueda absorberlo.

POR QUE ESTE TEST NECESITA UN POSTGRES DE VERDAD
-------------------------------------------------
`tests/unit/test_dsn_credentials_encoding.py` cubre las dos mitades baratas: que
los seis manifiestos encodeen, y que la guarda de `dsn.py` diagnostique. Ninguna
de las dos prueba lo unico que importa operativamente — que el DSN encodeado
CONECTE y los scripts terminen en 0 con esa password. Eso solo se puede medir
contra un servidor real, autenticando de verdad.

LA PASSWORD DEL CONTENEDOR LLEVA LOS CUATRO CARACTERES A PROPOSITO
-------------------------------------------------------------------
La real de dev tiene `?`. Un test que probara solo con `?` verificaria el
incidente y no la clase, y la password del RDS **rota sola**
(`manage_master_user_password = true`), asi que la clase es lo que hay que
cubrir. Medido, cada uno rompe distinto:

* `?` -> `ValueError: bad query field`
* `#` y `/` -> `ValueError: invalid literal for int()`
* `@` -> `socket.gaierror` — NO es un error de DSN a los ojos de nadie: parsea
  un host distinto y parece un problema de red.
"""

from __future__ import annotations

import os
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

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "mobeats_kb"

#: Los CUATRO caracteres que rompen el parseo, en una sola password. `noqa: S105`
#: porque es una credencial de contenedor descartable, no un secreto.
_OWNER_PASSWORD = "pA?s#s@x/y"  # noqa: S105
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
        # Si `PostgresEndpoint.async_url` no encodeara, este `alembic upgrade`
        # ya fallaria: la password del contenedor tiene un `@` y el DSN crudo
        # apunta a otro host. O sea que el fixture mismo es parte del oraculo.
        run_alembic_upgrade(endpoint.owner_url())
        yield endpoint


def _raw_url(endpoint: PostgresEndpoint) -> str:
    """El DSN mal armado: interpolacion cruda, como estaban los templates."""
    return (
        f"postgresql+asyncpg://{endpoint.owner_user}:{endpoint.owner_password}"
        f"@{endpoint.host}:{endpoint.port}/{endpoint.db}"
    )


def _run_script(script: str, database_url: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [sys.executable, f"scripts/{script}", *args],
        cwd=str(_BACKEND_DIR),
        env={**os.environ, "DATABASE_URL": database_url},
        capture_output=True,
        text=True,
        # UTF-8 EXPLICITO. Los tres scripts hacen `sys.stdout.reconfigure(encoding=
        # "utf-8")` y emiten `✓` y acentos; sin esto `subprocess` decodifica con la
        # locale (cp1252 en Windows) y el reader thread muere con UnicodeDecodeError.
        # Las aserciones de abajo leen esa salida: decodificarla mal seria aseverar
        # sobre un texto que no es el que el script emitio.
        encoding="utf-8",
        errors="replace",
        timeout=180,
    )


async def _create_org(owner_url: str, org_id: str, name: str) -> None:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
            {"id": org_id, "n": name},
        )
    await engine.dispose()


async def test_the_three_scripts_run_against_a_password_with_the_four_characters(
    pg_container: PostgresEndpoint,
) -> None:
    """El camino feliz completo: el DSN ENCODEADO conecta y los tres terminan en 0.

    Los tres en un solo test y en este orden porque son un solo camino operativo
    y tienen dependencia real entre si: `seed_access_matrix` necesita la org que
    crea `seed_tenant`, y `bootstrap_admin` necesita las dos cosas. Partirlo en
    tres re-sembraria la matriz (316 sentencias) tres veces sin agregar señal.
    """
    encoded_url = pg_container.owner_url()
    assert "%3F" in encoded_url and "%40" in encoded_url, (
        "el fixture tiene que entregar el DSN ENCODEADO; si no, este test no prueba nada"
    )

    org_id = str(uuid.uuid4())

    tenant = _run_script(
        "seed_tenant.py",
        encoded_url,
        "--org-id",
        org_id,
        "--project-id",
        str(uuid.uuid4()),
        "--org-name",
        "Tekiio",
        "--project-name",
        "Knowledge Base",
    )
    assert tenant.returncode == 0, f"stdout={tenant.stdout}\nstderr={tenant.stderr}"

    matrix = _run_script("seed_access_matrix.py", encoded_url, "--org-id", org_id)
    assert matrix.returncode == 0, f"stdout={matrix.stdout}\nstderr={matrix.stderr}"

    admin = _run_script(
        "bootstrap_admin.py",
        encoded_url,
        "--email",
        "dsn-admin@example.com",
        "--org-id",
        org_id,
    )
    assert admin.returncode == 0, f"stdout={admin.stdout}\nstderr={admin.stderr}"

    # Y las filas estan: un rc 0 sobre una conexion que no escribio nada seria
    # indistinguible de exito real.
    engine = create_async_engine(encoded_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        assert (
            await conn.execute(sa.text("SELECT count(*) FROM orgs WHERE id = :o"), {"o": org_id})
        ).scalar_one() == 1
        assert (
            await conn.execute(
                sa.text("SELECT count(*) FROM areas WHERE org_id = :o"), {"o": org_id}
            )
        ).scalar_one() > 0
        assert (
            await conn.execute(
                sa.text("SELECT is_admin FROM users WHERE email = 'dsn-admin@example.com'")
            )
        ).scalar_one() is True
    await engine.dispose()


@pytest.mark.parametrize(
    "script", ["seed_tenant.py", "seed_access_matrix.py", "bootstrap_admin.py"]
)
async def test_a_raw_unencoded_dsn_fails_with_an_actionable_message_not_a_traceback(
    pg_container: PostgresEndpoint, script: str
) -> None:
    """El DSN CRUDO tiene que fallar, y tiene que decir POR QUE.

    Las dos mitades son necesarias. Que falle sin mas ya pasaba: lo que se
    recibia era un traceback de `parse_qs` (o, con `@`, un `getaddrinfo failed`
    atrapado como "¿Levantaste el port-forward?"). Ninguno de los dos le dice a
    nadie que su password tiene un `?`.
    """
    extra = ["--email", "raw@example.com"] if script == "bootstrap_admin.py" else []
    result = _run_script(script, _raw_url(pg_container), *extra)

    assert result.returncode != 0, f"stdout={result.stdout}\nstderr={result.stderr}"
    output = result.stdout + result.stderr

    assert "Traceback" not in output, (
        f"{script} escupio un traceback en vez de un mensaje accionable:\n{output}"
    )
    assert "port-forward" not in output, (
        f"{script} culpo a la red por un DSN mal armado — es el mensaje que mandaba "
        f"a mirar el lugar equivocado:\n{output}"
    )
    assert "percent-encodear" in output, f"el mensaje no nombra el problema:\n{output}"
    assert "urllib.parse.quote" in output, f"el mensaje no dice como arreglarlo:\n{output}"
    # Los cuatro caracteres de la password del contenedor, nombrados.
    for char in ("`#`", "`/`", "`?`", "`@`"):
        assert char in output, f"el mensaje no nombra {char}:\n{output}"
    # Y nunca la password.
    assert _OWNER_PASSWORD not in output, f"el mensaje filtra la password:\n{output}"
