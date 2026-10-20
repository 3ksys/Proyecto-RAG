"""Fixtures compartidos por los modulos de integracion.

``rls_owner_url`` — EL ROL QUE REPRODUCE AL MASTER DE RDS
---------------------------------------------------------
Movido desde ``test_reset_dev_wipe.py`` (cambio ``admin-acceso-completo-y-shell``,
tarea 1A.1) porque ahora lo usan dos modulos: el vaciado de ``dev`` y el test de
la migracion que completa los grants del Admin. Las dos cosas corren en ``dev``
con el master de RDS, que es ``rds_superuser`` y **no** superusuario ni
``BYPASSRLS``: ``FORCE ROW LEVEL SECURITY`` lo filtra. El contenedor de tests
arranca con ``postgres``, que SI bypassea, asi que un test corrido con el
superusuario pasa exactamente donde produccion falla en silencio.

POR QUE NO ALTERA A OTROS MODULOS (verificado, no asumido)
----------------------------------------------------------
``tests/support/postgres_endpoint.py`` reusa UN servidor Postgres por sesion,
pero cada modulo recibe **su propia base** clonada del template, y la dropea al
terminar. El traspaso de propiedad es ``ALTER TABLE public.<t> OWNER TO ...``
dentro de la base del modulo que pidio el fixture: no toca el template ni la
base de ningun otro modulo. Lo unico cluster-wide es el ROL, creado con
``IF NOT EXISTS`` — el mismo patron que el rol ``mobeats_app`` de la migracion
de RLS. ``scope="module"`` y la dependencia de ``pg_container`` del modulo que
lo pide son las que atan el traspaso a esa base.

Requiere que el modulo defina ``pg_container`` (cada modulo de integracion
define el suyo).
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine

from tests.support.postgres_endpoint import PostgresEndpoint


@pytest.fixture(autouse=True)
def in_flight_turns_registry() -> Iterator[None]:
    """Instalar en ``api.main.app`` el registro de turnos en vuelo que pone el lifespan.

    ``streaming-e-hilo-de-conversacion`` D4: el registro lo crea el lifespan, y
    ``get_in_flight_turns`` falla fuerte si falta, para que un servidor sin lifespan
    no sirva turnos que nadie drena. Los modulos de integracion hablan con la app
    del modulo por ``httpx.ASGITransport`` o por uvicorn con ``lifespan="off"``,
    que NO corren el lifespan; este fixture hace de lifespan para ellos con un
    registro nuevo por test, y lo retira al terminar.
    """
    from mobeats_kb.api.in_flight import InFlightTurns
    from mobeats_kb.api.main import app

    app.state.in_flight_turns = InFlightTurns()
    try:
        yield
    finally:
        del app.state.in_flight_turns


#: Rol que reproduce al master de RDS: dueno de las tablas, SIN superusuario y
#: SIN BYPASSRLS. Es el unico shape en el que `FORCE ROW LEVEL SECURITY` muerde.
RLS_OWNER = "kb_reset_rls_owner"
RLS_OWNER_PASSWORD = "kb_reset_rls_owner"  # noqa: S105 - throwaway test container credential


@pytest.fixture(scope="module")
async def rls_owner_url(pg_container: PostgresEndpoint) -> str:
    """Crear el rol NOSUPERUSER y transferirle la propiedad de todo `public`.

    Sin la transferencia de propiedad el rol no es dueno: la RLS lo filtraria
    igual, pero `ANALYZE`, `TRUNCATE` y `ALTER TABLE` fallarian por permisos y
    el test estaria midiendo otra cosa.
    """
    owner_url = pg_container.owner_url()
    engine = create_async_engine(
        owner_url, poolclass=sa.pool.NullPool, isolation_level="AUTOCOMMIT"
    )
    try:
        async with engine.connect() as conn:
            await conn.execute(
                sa.text(
                    "DO $$ BEGIN "
                    f"IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{RLS_OWNER}') THEN "
                    f"CREATE ROLE {RLS_OWNER} LOGIN NOSUPERUSER NOBYPASSRLS "
                    f"PASSWORD '{RLS_OWNER_PASSWORD}'; END IF; END $$"
                )
            )
            await conn.execute(sa.text(f"GRANT ALL ON SCHEMA public TO {RLS_OWNER}"))
            tables = (
                await conn.execute(
                    sa.text(
                        "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1"
                    )
                )
            ).scalars()
            for table in list(tables):
                await conn.execute(sa.text(f'ALTER TABLE public."{table}" OWNER TO {RLS_OWNER}'))
    finally:
        await engine.dispose()

    return pg_container.async_url(RLS_OWNER, RLS_OWNER_PASSWORD)
