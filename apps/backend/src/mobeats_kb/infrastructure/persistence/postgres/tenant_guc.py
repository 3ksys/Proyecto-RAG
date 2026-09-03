"""Tenant GUC propagation for RLS — PERSISTENCE layer (B2 §6.4).

THE R7-critical helper. It lives in the persistence layer (not in
``api/middleware/``) because pushing ``text()``/``AsyncSession`` SQL into the API
layer would leak persistence concerns upward; the hexagonal contract keeps the
``sqlalchemy``/``asyncpg`` SDKs confined to ``infrastructure``.

How it mitigates R7 (cross-tenant leakage through a reused pooled connection):

    The GUC is set with ``set_config('app.current_org_id', :org, is_local=true)``,
    which is the function form of ``SET LOCAL``. ``is_local=true`` scopes the
    setting to the CURRENT TRANSACTION — Postgres resets it automatically at
    COMMIT/ROLLBACK. We NEVER use a session-global ``SET`` (``is_local=false``):
    with a connection pool the next request would inherit the previous tenant's
    GUC on a reused physical connection → a query would silently return another
    org's rows. That is the exact failure ``test_guc_does_not_leak_across_pooled_
    connections`` guards against.

The ``org_id`` comes from already-verified ``Claims`` (signature + iss + aud), not
from raw user input — but it is still passed as a bound parameter (never string-
interpolated) so a hostile claim value cannot break out of the statement.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import text

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncConnection

    from mobeats_kb.ports.auth_port import Claims

# is_local=true → SET LOCAL semantics: the value lives only inside the current
# transaction and is discarded at COMMIT/ROLLBACK. This is the whole point.
_SET_ORG = text("SELECT set_config('app.current_org_id', :org, true)")

# PR2b (2b.4): SALIO `app.current_project_ids`, Y LO ENCONTRO UN GUARD.
#
# El comentario de mas abajo ya lo llamaba DECORATIVO por su nombre: "se setea
# en TODO request y NINGUNA politica lo lee". Era estructura inerte, tolerada.
#
# Con el drop de `role_grants` dejo de ser solo inerte y paso a ser MENTIROSA:
# su valor salia de `claims.project_ids`, que ya no es un eje de autorizacion.
# Un GUC que se setea en cada request, que nadie lee, y cuyo contenido ya no
# significa nada, es la peor de las tres cosas juntas — el dia que alguien
# escriba una politica que lo lea, va a filtrar o cerrar por un dato del token.
#
# No lo encontro una revision de codigo: lo encontro
# `test_no_production_module_authorizes_on_claims_project_ids`, en su PRIMERA
# corrida. Es exactamente el modo de falla que ese guard existe para atrapar, y
# valida la decision de escribirlo en vez de confiar en un comentario.

# THE THIRD AXIS: WHO, not just WHICH TENANT (conversation-domain-backend, D5).
#
# `conversations` and `conversation_messages` are isolated per ORGANIZATION AND
# PER PERSON, so their policies compare `owner_user_id` against this GUC. Without it
# every colleague inside one organization could read every other colleague's
# conversations, which is the whole point of the capability.
#
# IT SHIPS WITH A POLICY THAT CONSUMES IT, AND THAT IS DELIBERATE. El precedente
# que esta regla existia para no repetir era `app.current_project_ids`: se seteaba
# en TODO request y ninguna politica lo leia. PR2b lo retiro (ver arriba), asi que
# el precedente ya no es una advertencia sino un caso CERRADO. La migracion que
# agrega `owner_user_id` trae la politica que compara contra ESTE GUC en la misma
# revision, y un test negativo de RLS falla si esa politica se cae — asi que este
# no puede volverse decorativo en silencio.
#
# DECLARED CONSEQUENCE: this helper has ONE caller shape, so the ingest worker's
# transactions now set `app.current_user_id = 'worker'`
# (`infrastructure/workers/ingest.py` builds `Claims(sub="worker", ...)`). That
# is inert — no `sources`/`chunks` policy reads this GUC and the worker never
# touches a conversation table — and it is exactly why the empty-`sub` REJECTION
# does NOT live here: raising in this helper would couple the worker to an HTTP
# concern. The 403 belongs to the edge (`api/dependencies/rbac.py`).
_SET_USER_ID = text("SELECT set_config('app.current_user_id', :sub, true)")


async def set_tenant_guc(connection: AsyncConnection, claims: Claims) -> None:
    """Propagate the tenant from verified claims to Postgres session GUCs.

    MUST be called at the start of each request's transaction, BEFORE any
    business query, so the RLS policies (``org_id = current_setting(
    'app.current_org_id', true)::uuid``) see the right tenant.

    Args:
        connection: the live async connection/session bound to the request's
            transaction. The caller owns the transaction lifecycle; the
            ``SET LOCAL`` resets when that transaction commits or rolls back.
        claims: verified JWT claims carrying ``org_id`` and ``sub``.
            (``project_ids`` figuraba aca hasta PR2b, cuando su GUC decorativo
            se retiro — ver el comentario sobre ``app.current_project_ids``
            arriba.) The signature is UNCHANGED by the third GUC: ``Claims.sub``
            already existed (``ports/auth_port.py``) and already reaches every
            caller, so no router and no worker had to be edited to arm the new
            axis. A ``set_user_guc(...)`` helper alongside this one, or an
            ``include_user: bool = False`` flag, would both mean the next
            endpoint that touches ``conversations`` gets 0 rows in silence when
            somebody forgets it — having ONE call arm ALL the GUCs is the reason
            this helper exists.

    Note:
        Both statements use ``is_local=true`` (SET LOCAL). Using a global ``SET``
        here would reintroduce R7 on pooled connections. (Eran TRES hasta PR2b:
        el tercero, ``app.current_project_ids``, se retiro por decorativo.)
    """
    await connection.execute(_SET_ORG, {"org": claims.org_id})
    await connection.execute(_SET_USER_ID, {"sub": claims.sub})
