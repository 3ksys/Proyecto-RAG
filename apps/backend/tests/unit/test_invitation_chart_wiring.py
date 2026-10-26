"""El chart CABLEA los settings de invitacion y la BASE los embarca apagados.

POR QUE EXISTE
--------------
``usuarios-invitacion-y-borrado`` agrega cinco settings (``api/settings.py``):
el flag ``invitation_email_enabled`` y los cuatro datos de SES. Sin cablearlos en
el chart, prender el envio en dev es editar ``values-dev.yaml`` y que NADA cambie:
el pod nunca recibe la variable, ``get_invitation_mailer`` sigue devolviendo el
mailer deshabilitado y la suite sigue verde. Es el mismo hueco que
``test_drive_chart_wiring.py`` cerro para Drive, y se cierra igual: una guarda que
enumera los settings declarados y exige que cada uno llegue al ConfigMap.

LA PARTICION: ninguno es sensible -- el acceso a SES es por la identidad de la
carga de trabajo (IRSA), sin credenciales --, asi que los cinco van al ConfigMap
``mobeats-kb-app-config`` y ninguno al Secret.

EMBARQUE INERTE: ``invitationEmailEnabled: false`` y el resto vacio en
``values.yaml``. ``values-dev.yaml`` lo enciende (``encender-invitaciones-dev``);
su coherencia con ``dev.tfvars`` la fija ``test_iam_ses_wiring.py``. El flag NO lleva ``default`` en el
template (SCOPED-001: sprig trata ``false`` como vacio, y ``false | default
true`` no se podria apagar).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from mobeats_kb.api.settings import Settings

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/
_REPO_ROOT = _BACKEND_DIR.parents[1]  # repository root
_CHART = _REPO_ROOT / "charts" / "mobeats-kb"
_TEMPLATES = _CHART / "templates"

#: Variable de entorno (``env_prefix=""`` + ``case_sensitive=False`` => nombre de
#: campo en mayusculas) -> clave de ``appConfig`` de la que sale.
_INVITATION_ENV_TO_VALUE = {
    "INVITATION_EMAIL_ENABLED": "invitationEmailEnabled",
    "INVITATION_SENDER": "invitationSender",
    "INVITATION_SENDER_NAME": "invitationSenderName",
    "SES_REGION": "sesRegion",
    "SES_CONFIGURATION_SET": "sesConfigurationSet",
}


def _template(name: str) -> str:
    return (_TEMPLATES / name).read_text(encoding="utf-8")


def _app_configmap() -> str:
    """Solo el documento ``mobeats-kb-app-config`` de ``configmaps.yaml``.

    ``configmaps.yaml`` tiene varios ConfigMaps; una clave en OTRO (el del
    frontend, por ejemplo) no llega a los pods del backend.
    """
    documents = _template("configmaps.yaml").split("\n---")
    matches = [doc for doc in documents if "name: mobeats-kb-app-config" in doc]
    assert len(matches) == 1, "se esperaba exactamente un ConfigMap mobeats-kb-app-config"
    return matches[0]


def _key_line(document: str, env_name: str) -> str:
    lines = [line for line in document.splitlines() if line.strip().startswith(f"{env_name}:")]
    assert len(lines) == 1, f"{env_name} MUST estar cableada exactamente una vez: {lines}"
    return lines[0]


def _declared_invitation_settings() -> set[str]:
    return {
        name.upper()
        for name in Settings.model_fields
        if name.startswith("invitation_") or name.startswith("ses_")
    }


def _app_config(values_file: str) -> dict[str, Any]:
    loaded = yaml.safe_load((_CHART / values_file).read_text(encoding="utf-8"))
    app_config = loaded["appConfig"]
    assert isinstance(app_config, dict)
    return app_config


@pytest.mark.parametrize("env_name", sorted(_INVITATION_ENV_TO_VALUE))
def test_invitation_settings_are_wired_in_the_app_configmap(env_name: str) -> None:
    """Cada setting es una clave del ConfigMap de la app, desde ``appConfig.*``.

    Una fila por variable a proposito: el fallo nombra CUAL falta.
    """
    line = _key_line(_app_configmap(), env_name)
    assert f"(.Values.appConfig).{_INVITATION_ENV_TO_VALUE[env_name]}" in line
    assert "| quote" in line
    if env_name == "INVITATION_EMAIL_ENABLED":
        # SCOPED-001: con `default`, `false` renderiza el default y el flag no
        # se puede apagar.
        assert "default" not in line


def test_no_invitation_setting_travels_by_secret() -> None:
    """Ninguno es sensible: el acceso a SES es por IRSA, sin credenciales."""
    secrets = _template("secrets.yaml")
    # Control de no vacuidad: es el archivo de Secrets de verdad.
    assert "kind: Secret" in secrets
    leaked = sorted(name for name in _INVITATION_ENV_TO_VALUE if name in secrets)
    assert leaked == []


def test_every_invitation_setting_of_settings_py_is_wired_in_the_chart() -> None:
    """La guarda contra el olvido: ningun setting de invitacion queda sin cablear."""
    declared = _declared_invitation_settings()
    # No vacuidad, y deteccion de deriva: si el prefijo dejara de matchear, el set
    # vacio haria pasar el test sin verificar nada; si aparece un sexto setting,
    # tiene que entrar en `_INVITATION_ENV_TO_VALUE` y en el chart.
    assert declared == set(_INVITATION_ENV_TO_VALUE)
    app_configmap = _app_configmap()
    missing = sorted(name for name in declared if f"{name}:" not in app_configmap)
    assert missing == [], (
        f"settings de invitacion declarados en Settings y NO cableados en el chart: {missing}. "
        "Sin cablearlos, prender el envio en values no cambia nada y la suite sigue verde."
    )


def test_invitation_settings_ship_disabled_in_base_values() -> None:
    """La BASE del chart se embarca con el envio apagado y los datos de SES vacios.

    Solo ``values.yaml``: es el default de todo entorno que no lo encienda a
    proposito. ``values-dev.yaml`` puede encenderlo, y su coherencia con el
    permiso IAM la fija
    ``test_iam_ses_wiring.py::test_dev_invitation_config_is_coherent_between_tfvars_and_chart``.
    """
    app_config = _app_config("values.yaml")
    assert app_config.get("invitationEmailEnabled", "<missing>") is False
    for key in ("invitationSender", "invitationSenderName", "sesRegion", "sesConfigurationSet"):
        assert app_config.get(key, "<missing>") == "", f"values.yaml: appConfig.{key}"
