"""The admin-role audit line and the revocation floor, shared by their three writers.

Design D10 (``drive-sync-aislar-cambio-y-alertar``). ``PUT /users/{id}/admin``,
``POST /users`` with ``is_admin=true`` and ``scripts/bootstrap_admin.py`` change
the TYPE of a subject, and the spec requires the three to leave the same line
and write the same floor (``api-endpoints``,
``§la-linea-de-auditoria-de-cambio-de-rol-tiene-una-sola-forma-para-sus-tres-origenes``).
One implementation is the only way that "same" survives an edit.

Why here and not in the router: ``application`` sits below ``api`` in the
import-linter layers and imports no FastAPI. A script importing
``api/routers/users.py`` would drag in ``HTTPException`` and the whole router
just to format one line.

Stdlib only, on purpose: it must stay importable from a CLI with no app running.
"""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Literal

#: The three writers of a subject-type change. ``bootstrap_cli`` is the only one
#: without an authenticated caller, hence the only one that logs ``actor_id=none``.
AdminRoleChangeVia = Literal["put_admin_role", "post_users", "bootstrap_cli"]

#: Auditoria del cambio de TIPO de sujeto (asignar-rol-administrador D8). Un
#: logger propio y no el del modulo: ``mobeats_kb.audit`` se puede filtrar o
#: enrutar aparte sin tocar el resto del arbol ``mobeats_kb``.
_audit_logger = logging.getLogger("mobeats_kb.audit")

#: El reloj de la app, el MISMO que pone el `iat` del token de sesion
#: (`int(time.time())` en `session_token_adapter.py`). Es el punto de inyeccion
#: del test del techo: se lee en cada llamada, no se captura como default.
_app_clock: Callable[[], float] = time.time


def revocation_floor() -> datetime:
    """El piso de revocacion de un cambio de tipo: el SEGUNDO SIGUIENTE, en UTC.

    Design N1/D3 (asignar-rol-administrador). La guarda de revocacion trunca:
    rechaza ``iat < int(tokens_valid_from.timestamp())``. Un piso igual al
    instante del cambio dejaria vivo un token emitido en ese mismo segundo; con
    ``floor(t) + 1``, todo token emitido hasta ese segundo inclusive recibe 401.

    Sale del reloj de la app y viaja como parametro, NUNCA de ``now()`` de
    Postgres: el ``iat`` lo pone el proceso, y dos relojes desfasados un segundo
    ya rechazaron tokens validos (``identity-provisioning``). Un re-login en
    menos de un segundo recibiria 401; pasando por el IdP, no ocurre.
    """
    return datetime.fromtimestamp(math.floor(_app_clock()) + 1, tz=UTC)


def log_admin_role_change(
    *,
    org_id: str,
    actor_id: str | None,
    target_id: str,
    before_is_admin: bool | None,
    after_is_admin: bool,
    before_level_id: str | None,
    before_subarea_id: str | None,
    via: AdminRoleChangeVia,
) -> None:
    """Emitir la UNICA linea de auditoria de un cambio de tipo. Design D8.

    SE LLAMA DESPUES DEL COMMIT, nunca adentro de la transaccion: una linea por
    un cambio que despues se revierte seria un registro de auditoria falso. Por
    eso ni el 409, ni el no-op, ni el alta de un Miembro la emiten.

    Solo identificadores, nunca email ni nombre: el log no se vuelve un deposito
    de PII. Formato ``key=value`` en una linea, el del repo (``sources.py``),
    sobre el handler raiz de ``logging_config.py``. Los booleanos van en
    minuscula; ``before_is_admin=absent`` en el alta (no habia "antes"), y un id
    ausente es ``none``.

    ``actor_id=None`` es SOLO del bootstrap CLI, que no tiene sujeto autenticado:
    la linea dice ``none`` en vez de fabricar un actor (ni el objetivo ni un
    usuario de sistema). Los otros dos origenes pasan el ``sub`` del llamante.

    Nivel ``INFO``: depende de que el nivel raiz siga en ``INFO`` (el default de
    ``configure_logging``). Si sube a ``WARNING``, la auditoria se pierde; la
    tabla persistente es un no-goal declarado.
    """
    _audit_logger.info(
        "admin_role_changed: org_id=%s actor_id=%s target_id=%s before_is_admin=%s "
        "after_is_admin=%s before_level_id=%s before_subarea_id=%s via=%s",
        org_id,
        actor_id or "none",
        target_id,
        "absent" if before_is_admin is None else str(before_is_admin).lower(),
        str(after_is_admin).lower(),
        before_level_id or "none",
        before_subarea_id or "none",
        via,
    )
