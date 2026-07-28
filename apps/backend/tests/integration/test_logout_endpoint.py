"""Integration tests for POST /auth/logout — revocación server-side del JTI.

POR QUÉ ESTE ENDPOINT
---------------------
El logout era 100% client-side: el frontend borraba la sesión OIDC del navegador,
pero el access token seguía siendo VÁLIDO hasta expirar. Cualquiera que lo hubiera
capturado podía seguir usándolo.

La infraestructura de revocación ya existía completa y sin usar: ``BlacklistPort``,
``ValkeyBlacklistAdapter`` (con TTL = exp - now), ``AuthPort.revoke`` y la consulta
fail-closed de ``is_revoked`` dentro de ``verify_token``. Lo único que faltaba era una
ruta HTTP que la disparara, así que ``oidc_adapter.revoke`` era código muerto.

QUÉ SE VERIFICA ACÁ
-------------------
Que el endpoint revoque **el jti del propio caller** (no uno arbitrario) y que no exija
ningún rol: cerrar tu sesión no es una acción privilegiada, y gatearla por RBAC dejaría
a un viewer sin poder cerrar la suya.

La propiedad de seguridad de punta a punta —que el MISMO token deje de servir después
del logout— la cubre ``test_auth_e2e.py`` contra el adapter y la blacklist reales.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from mobeats_kb.api.dependencies import get_auth_port
from mobeats_kb.ports.auth_port import Claims

pytestmark = pytest.mark.integration

_ORG_ID = "11111111-1111-1111-1111-111111111111"
_PROJECT_ID = "22222222-2222-2222-2222-222222222222"
_JTI = "jti-del-caller"
_EXP = 4102444800  # 2100-01-01, lejos en el futuro


class _RecordingAuth:
    """AuthPort duck-typed que registra las llamadas a revoke().

    Devuelve claims fijos desde verify_token, así el test se concentra en el contrato
    del endpoint (a quién revoca) sin depender de firmar un JWT real.
    """

    def __init__(self, *, role: str = "viewer") -> None:
        self.revoked: list[tuple[str, int]] = []
        self._role = role

    async def verify_token(self, token: str) -> Claims:
        return Claims(
            sub="user-1",
            org_id=_ORG_ID,
            project_ids=(_PROJECT_ID,),
            roles={_PROJECT_ID: self._role},
            jti=_JTI,
            exp=_EXP,
        )

    async def revoke(self, jti: str, exp: int) -> None:
        self.revoked.append((jti, exp))


@pytest.fixture
def auth() -> _RecordingAuth:
    return _RecordingAuth()


@pytest.fixture
def client(auth: _RecordingAuth) -> Iterator[TestClient]:
    """TestClient sobre la app REAL, con el AuthPort reemplazado por el recorder."""
    from mobeats_kb.api.main import app

    app.dependency_overrides[get_auth_port] = lambda: auth
    try:
        yield TestClient(app, raise_server_exceptions=False)
    finally:
        app.dependency_overrides.clear()


def _bearer() -> dict[str, str]:
    return {"Authorization": "Bearer cualquier-cosa-el-auth-esta-mockeado"}


def test_logout_returns_204_no_content(client: TestClient) -> None:
    """204: la revocación no tiene nada que devolver."""
    response = client.post("/auth/logout", headers=_bearer())
    assert response.status_code == 204
    assert response.content == b""


def test_logout_revokes_the_callers_own_jti(client: TestClient, auth: _RecordingAuth) -> None:
    """EL contrato: revoca el jti de los claims verificados, no uno que venga del body."""
    client.post("/auth/logout", headers=_bearer())
    assert auth.revoked == [(_JTI, _EXP)]


def test_logout_passes_exp_so_the_blacklist_entry_can_expire(
    client: TestClient, auth: _RecordingAuth
) -> None:
    """El TTL de la blacklist es exp - now; sin exp la entrada quedaría para siempre."""
    client.post("/auth/logout", headers=_bearer())
    assert auth.revoked[0][1] == _EXP


def test_logout_without_token_returns_401(client: TestClient) -> None:
    """Sin autenticar no hay jti que revocar."""
    response = client.post("/auth/logout")
    assert response.status_code == 401


def test_logout_without_token_does_not_revoke_anything(
    client: TestClient, auth: _RecordingAuth
) -> None:
    """Un 401 no debe tocar la blacklist."""
    client.post("/auth/logout")
    assert auth.revoked == []


def test_viewer_can_log_out(client: TestClient, auth: _RecordingAuth) -> None:
    """Cerrar tu propia sesión NO es una acción privilegiada.

    Gatear el logout por RBAC dejaría a un viewer sin poder cerrar la suya — que es
    justamente el rol con el que accede Tekiio.
    """
    response = client.post("/auth/logout", headers=_bearer())
    assert response.status_code == 204
    assert auth.revoked == [(_JTI, _EXP)]


def test_logout_appears_in_the_openapi_schema(client: TestClient) -> None:
    """Contrato público: el frontend tiene que poder descubrirlo."""
    schema: dict[str, Any] = client.get("/openapi.json").json()
    assert "/auth/logout" in schema["paths"]
    assert "post" in schema["paths"]["/auth/logout"]
