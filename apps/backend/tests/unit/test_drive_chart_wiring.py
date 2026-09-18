"""El chart CABLEA las settings de Drive (task 5.9, hueco del hallazgo 5).

POR QUE EXISTE
--------------
Hasta esta tarea el hueco estaba cubierto **solo negativamente**: el test
``test_drive_credentials_never_accept_a_service_account_private_key`` barre el
chart y falla si aparece material de clave de Drive. Esa mitad prueba que NO hay
un secreto de mas; no prueba que HAYA una setting cableada. Con la mitad
negativa sola, un deploy produce un worker cuyo cron de Drive se auto-deshabilita
en cada tick -- ``{"status": "disabled"}`` -- **con la suite entera en verde**.
Ese es el peor modo de falla que hay: el sistema es inconfigurable y nada lo dice.

LA GUARDA QUE IMPORTA es la tercera: enumera los campos ``drive_*`` de
``Settings`` y exige que CADA UNO este cableado en algun lado del chart. Una
setting nueva que nadie cablee vuelve rojo este test, que es exactamente lo que
no paso con las nueve de este ciclo.

LA PARTICION NO ES ARBITRARIA: lo no secreto va al ConfigMap y el DSN va al
Secret. Los cuatro campos de WIF son identidad de una federacion, NO material de
clave -- por eso viven en el ConfigMap, y el test negativo sigue vigilando que
ahi no se cuele una clave.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from mobeats_kb.api.settings import Settings

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/
_REPO_ROOT = _BACKEND_DIR.parents[1]  # repository root
_TEMPLATES = _REPO_ROOT / "charts" / "mobeats-kb" / "templates"

#: Las no secretas, tal como ``Settings`` las nombra en el entorno
#: (``env_prefix=""`` + ``case_sensitive=False`` => nombre de campo en mayusculas).
_NON_SECRET_DRIVE_ENV = (
    "DRIVE_SYNC_ENABLED",
    "DRIVE_LINK_VALIDATION_ENFORCED",
    "DRIVE_SYNC_MAX_IN_FLIGHT",
    "DRIVE_SYNC_MAX_ANCESTOR_HOPS",
    "DRIVE_SYNC_LOCK_RETRIES",
    "DRIVE_WIF_PROJECT_NUMBER",
    "DRIVE_WIF_POOL_ID",
    "DRIVE_WIF_PROVIDER_ID",
    "DRIVE_SERVICE_ACCOUNT_EMAIL",
)

#: La unica con credencial adentro: conecta como ``mobeats_drive_sync``.
_SECRET_DRIVE_ENV = "DRIVE_SYNC_DATABASE_URL"


def _read(name: str) -> str:
    return (_TEMPLATES / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("env_name", _NON_SECRET_DRIVE_ENV)
def test_drive_non_secret_settings_are_wired_in_the_app_configmap(env_name: str) -> None:
    """Cada setting no secreta de Drive es una clave del ConfigMap de la app.

    Una fila por setting a proposito: asi el fallo nombra CUAL falta, en vez de
    decir "alguna de nueve".
    """
    configmaps = _read("configmaps.yaml")
    assert f"{env_name}:" in configmaps


def test_drive_sync_database_url_travels_by_secret_and_not_by_configmap() -> None:
    """El DSN del cron lleva password: va al Secret, nunca al ConfigMap."""
    assert f"{_SECRET_DRIVE_ENV}:" in _read("secrets.yaml")
    assert _SECRET_DRIVE_ENV not in _read("configmaps.yaml")


def test_every_drive_setting_of_settings_py_is_wired_somewhere_in_the_chart() -> None:
    """La guarda contra el olvido: ninguna setting ``drive_*`` queda sin cablear.

    Es la que convierte el hallazgo 5 en rojo automatico. Sin ella, agregar una
    setting de Drive y no tocar el chart se ve identico a haberlo hecho.
    """
    wired = _read("configmaps.yaml") + _read("secrets.yaml")
    declared = {name.upper() for name in Settings.model_fields if name.startswith("drive_")}
    # No vacuidad: si el prefijo dejara de matchear, el set vacio haria pasar el
    # test sin verificar nada.
    assert len(declared) >= 10
    missing = sorted(name for name in declared if f"{name}:" not in wired)
    assert missing == [], (
        f"settings de Drive declaradas en Settings y NO cableadas en el chart: {missing}. "
        "Sin cablearlas el cron sale con status=disabled y la suite sigue verde."
    )


def test_the_worker_receives_both_sources_of_drive_config() -> None:
    """El cron corre en el worker: sin estas dos referencias el cableado no llega.

    Poner las claves en el ConfigMap y que el worker no lo monte es el mismo
    fallo silencioso con un paso mas.
    """
    worker = _read("worker-deployment.yaml")
    assert "name: mobeats-kb-app-config" in worker
    assert "name: mobeats-kb-app-secret" in worker
