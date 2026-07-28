"""Router for POST /auth/logout — revocación server-side del access token.

POR QUÉ EXISTE
--------------
El logout era 100% client-side: el frontend borraba la sesión OIDC del navegador, pero
el access token seguía siendo VÁLIDO hasta expirar. Quien lo hubiera capturado podía
seguir usándolo.

Toda la infraestructura de revocación ya existía y NO se usaba: ``BlacklistPort``,
``ValkeyBlacklistAdapter`` (TTL = exp - now, para que la blacklist no crezca sin límite),
``AuthPort.revoke``, y la consulta fail-closed de ``is_revoked`` que ``verify_token`` ya
hacía en cada request. Faltaba únicamente una ruta HTTP que la disparara — sin ella,
``revoke`` era código muerto. Ver ADR-002 para la estrategia de blacklist.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status

from mobeats_kb.api.dependencies import get_auth_port
from mobeats_kb.api.middleware.auth import get_current_claims
from mobeats_kb.ports.auth_port import AuthPort, Claims

router = APIRouter()


@router.post(
    "/auth/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke the caller's own access token (server-side logout)",
    tags=["auth"],
)
async def logout(
    claims: Claims = Depends(get_current_claims),
    auth: AuthPort = Depends(get_auth_port),
) -> Response:
    """Revoca el token con el que se hizo esta llamada, de forma inmediata.

    Revoca el ``jti`` de los claims YA VERIFICADOS, nunca uno que venga del body: un
    caller sólo puede cerrar su propia sesión, no la de otro. ``exp`` se pasa para que
    la entrada de la blacklist expire junto con el token y no la haga crecer para siempre.

    Sin gate de RBAC a propósito: cerrar tu propia sesión no es una acción privilegiada.
    Gatearla dejaría a un ``viewer`` sin poder cerrar la suya — y viewer es justamente el
    rol con el que accede Tekiio.

    Llamarlo dos veces con el mismo token devuelve **401**, no 204: la segunda vez
    ``verify_token`` ya encuentra el ``jti`` revocado y rechaza antes de llegar acá. Eso
    es correcto — el token está muerto, incluso para pedir su propia revocación.

    Si la blacklist está caída, ``verify_token`` falla-cerrado (401) antes de intentar
    escribir, así que el caller nunca recibe un 204 que en realidad no revocó nada.
    """
    await auth.revoke(claims.jti, claims.exp)
    # Response explícito en vez de `return None`: garantiza cuerpo vacío de verdad.
    return Response(status_code=status.HTTP_204_NO_CONTENT)
