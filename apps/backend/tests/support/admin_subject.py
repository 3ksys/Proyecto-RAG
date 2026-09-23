"""Un sujeto Admin cuyo acceso de CONTENIDO se resuelve contra Postgres.

Andamiaje de tests, NO codigo de produccion.

POR QUE EXISTE
--------------
Los resolvers de identidad de los tests de escritura (``_ScopedAdminResolver``)
devuelven un ``AccessProfile`` armado a mano, con ``collection_ids`` vacio. Eso
alcanza para probar permisos de administracion, pero es ciego a la pregunta del
cambio ``admin-acceso-completo-y-shell``: si las filas Admin de
``level_area_access`` existen, el area entra en el conjunto resuelto del Admin
(``GET /collections``, ``/query``). Para contestarla el perfil tiene que salir
de la MISMA resolucion que usa produccion: ``PostgresIdentityAdapter._access_profile``.

Los permisos de ADMINISTRACION se reemplazan por los que el test declara: la
cobertura de ``admin_permissions`` es de otros tests, y aca solo importa el eje
de contenido. Sin el reemplazo, ``POST /areas`` dependeria de que la siembra de
permisos de administracion del Admin exista en la org del test.
"""

from __future__ import annotations

import uuid
from dataclasses import replace
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from mobeats_kb.infrastructure.persistence.postgres.identity_adapter import (
    PostgresIdentityAdapter,
)
from mobeats_kb.ports.identity_port import ResolvedIdentity


async def insert_admin_user(owner_engine: AsyncEngine, *, org_id: str) -> str:
    """Una fila ``users`` activa con ``is_admin = true`` y sin Nivel. Devuelve su id."""
    user_id = str(uuid.uuid4())
    async with owner_engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        await conn.execute(
            sa.text(
                "INSERT INTO users (id, org_id, email, display_name, status, is_admin, "
                "idp_subject) VALUES (:id, :o, :email, 'Db Admin', 'active', true, :sub)"
            ),
            {"id": user_id, "o": org_id, "email": f"{user_id}@test.invalid", "sub": user_id},
        )
    return user_id


class DbBackedAdminResolver:
    """Resolver de identidad: el Admin ``user_id``, con su acceso de contenido leido de la base."""

    def __init__(
        self,
        *,
        app_sessionmaker: async_sessionmaker[AsyncSession],
        user_id: str,
        org_id: str,
        admin_permissions: tuple[str, ...],
    ) -> None:
        self._sm = app_sessionmaker
        self._user_id = user_id
        self._org_id = org_id
        self._admin_permissions = admin_permissions

    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
    ) -> ResolvedIdentity:
        del email, sub, iat, raw
        adapter = PostgresIdentityAdapter(identity_sessionmaker=self._sm, app_sessionmaker=self._sm)
        async with self._sm() as session, session.begin():
            conn = await session.connection()
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": self._org_id},
            )
            profile = await adapter._access_profile(conn, self._user_id, self._org_id)  # noqa: SLF001
        assert profile.is_admin, "the seeded users row is not resolved as the Admin subject"
        return ResolvedIdentity(
            user_id=self._user_id,
            org_id=self._org_id,
            status="active",
            email="db-admin@test.invalid",
            display_name="Db Admin",
            access=replace(profile, admin_permissions=self._admin_permissions),
        )
