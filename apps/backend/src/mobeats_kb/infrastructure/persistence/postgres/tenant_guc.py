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
_SET_PROJECT_IDS = text("SELECT set_config('app.current_project_ids', :pids, true)")


async def set_tenant_guc(connection: AsyncConnection, claims: Claims) -> None:
    """Propagate the tenant from verified claims to Postgres session GUCs.

    MUST be called at the start of each request's transaction, BEFORE any
    business query, so the RLS policies (``org_id = current_setting(
    'app.current_org_id', true)::uuid``) see the right tenant.

    Args:
        connection: the live async connection/session bound to the request's
            transaction. The caller owns the transaction lifecycle; the
            ``SET LOCAL`` resets when that transaction commits or rolls back.
        claims: verified JWT claims carrying ``org_id`` and ``project_ids``.

    Note:
        Both statements use ``is_local=true`` (SET LOCAL). Using a global ``SET``
        here would reintroduce R7 on pooled connections.
    """
    await connection.execute(_SET_ORG, {"org": claims.org_id})
    await connection.execute(
        _SET_PROJECT_IDS,
        {"pids": ",".join(claims.project_ids)},
    )
