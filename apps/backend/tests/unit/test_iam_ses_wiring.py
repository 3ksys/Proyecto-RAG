"""El permiso de SES del backend existe solo si se configura, y solo para el remitente.

POR QUE EXISTE
--------------
El envio de invitaciones (``usuarios-invitacion-y-borrado``, design D8) se embarca
INERTE en la BASE: el flag de ``values.yaml`` apagado y las variables ``ses_*`` del
root vacias por defecto, asi que el rol IRSA del backend no tiene ningun permiso de
SES. Un entorno lo enciende por configuracion (dev: ``encender-invitaciones-dev``),
y entonces lo que se exige es COHERENCIA entre ``dev.tfvars`` y ``values-dev.yaml``.
Las dos mitades importan. Un flag apagado con el permiso puesto deja una
capacidad de mandar mail desde la cuenta que nadie usa y nadie vigila; un permiso
amplio (``ses:*``, o ``SendEmail`` sin condicion) deja que un bug -- o una inyeccion
-- mande mail como CUALQUIER identidad verificada de la cuenta.

Por eso el statement ``SesSendInvitation`` es un ``dynamic`` sobre
``ses_identity_arn``: vacia => cero instancias. Configurada => exactamente una, con
``ses:SendEmail`` como unica accion y la condicion ``ses:FromAddress`` atada al
remitente. Una identidad sin remitente es una politica sin condicion, y la
``precondition`` la rechaza en el plan, antes de que llegue a IAM.

Son tests TEXTUALES (molde ``test_drive_chart_wiring.py``): leen el ``.tf`` real y
no una copia, porque una copia envejece en silencio. ``terraform validate`` (gates)
es la otra mitad: prueba que el HCL es valido, cosa que un test textual no puede.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/
_REPO_ROOT = _BACKEND_DIR.parents[1]  # repository root
_TERRAFORM = _REPO_ROOT / "infra" / "terraform"
_CHART = _REPO_ROOT / "charts" / "mobeats-kb"
_IAM_MODULE = _TERRAFORM / "modules" / "iam"

_SES_VARIABLES = ("ses_identity_arn", "ses_configuration_set_arn", "ses_from_address")


def _strip_comments(source: str) -> str:
    """Cortar los comentarios ``#``: una MENCION en prosa no es una CONCESION.

    Ninguna linea de estos archivos lleva ``#`` dentro de un string, asi que el
    corte por linea alcanza.
    """
    return "\n".join(line.split("#")[0] for line in source.splitlines())


def _read(path: Path) -> str:
    return _strip_comments(path.read_text(encoding="utf-8"))


def _block(source: str, anchor: str) -> str:
    """Devolver el bloque HCL que abre ``anchor``, llaves balanceadas incluidas."""
    start = source.find(anchor)
    assert start != -1, f"no se encontro {anchor!r}"
    depth = 0
    for offset in range(start, len(source)):
        if source[offset] == "{":
            depth += 1
        elif source[offset] == "}":
            depth -= 1
            if depth == 0:
                return source[start : offset + 1]
    raise AssertionError(f"el bloque {anchor!r} no cierra")


def _squash(text: str) -> str:
    """Colapsar el espacio en blanco, para comparar sin depender de ``terraform fmt``."""
    return re.sub(r"\s+", " ", text).strip()


def _backend_policy() -> str:
    return _block(_read(_IAM_MODULE / "main.tf"), 'data "aws_iam_policy_document" "backend" {')


def _ses_statement() -> str:
    return _block(_backend_policy(), 'dynamic "statement" {')


def test_iam_ses_statement_exists_only_when_the_identity_arn_is_set() -> None:
    """Identidad vacia => cero statements de SES; configurada => exactamente uno."""
    variables = _read(_IAM_MODULE / "variables.tf")
    for name in _SES_VARIABLES:
        declared = _squash(_block(variables, f'variable "{name}" {{'))
        assert "type = string" in declared, name
        assert 'default = ""' in declared, f"{name} MUST nacer vacia"

    policy = _backend_policy()
    statement = _ses_statement()
    assert _squash('for_each = var.ses_identity_arn == "" ? [] : [1]') in _squash(statement)
    assert 'sid = "SesSendInvitation"' in _squash(statement)

    # Ningun permiso de SES fuera del statement dinamico: si existiera un
    # `ses:` estatico, la variable vacia no apagaria nada.
    outside = policy.replace(statement, "")
    assert re.findall(r'"ses:[A-Za-z*]+"', outside) == []
    assert "SesSendInvitation" not in outside

    outputs = _squash(_read(_IAM_MODULE / "outputs.tf"))
    assert 'output "ses_send_enabled"' in outputs
    assert _squash('value = var.ses_identity_arn != ""') in outputs


def test_iam_ses_statement_is_conditioned_on_the_from_address() -> None:
    """Unica accion ``ses:SendEmail``, condicion ``ses:FromAddress`` y precondicion."""
    statement = _squash(_ses_statement())
    # Solo las listas `actions`: `ses:FromAddress` es una clave de CONDICION, no
    # una accion, y un regex sobre todo el bloque las confunde.
    assert re.findall(r"actions = \[([^\]]*)\]", statement) == ['"ses:SendEmail"']
    assert "resources = compact([var.ses_identity_arn, var.ses_configuration_set_arn])" in statement

    condition = _squash(_block(_ses_statement(), "condition {"))
    assert 'test = "StringEquals"' in condition
    assert 'variable = "ses:FromAddress"' in condition
    assert "values = [var.ses_from_address]" in condition

    # La identidad sin remitente es una politica SIN condicion efectiva: el plan
    # MUST fallar antes de que llegue a IAM.
    role_policy = _block(
        _read(_IAM_MODULE / "main.tf"), 'resource "aws_iam_role_policy" "backend" {'
    )
    precondition = _squash(_block(role_policy, "precondition {"))
    assert (
        _squash('condition = var.ses_identity_arn == "" || var.ses_from_address != ""')
        in precondition
    )
    assert "error_message" in precondition


def _dev_tfvars_ses() -> dict[str, str]:
    """Las tres ``ses_*`` de ``envs/dev.tfvars``, cada una asignada UNA vez a un literal."""
    tfvars = _read(_TERRAFORM / "envs" / "dev.tfvars")
    values: dict[str, str] = {}
    for name in _SES_VARIABLES:
        assigned = re.findall(rf'^\s*{name}\s*=\s*"([^"]*)"\s*$', tfvars, flags=re.MULTILINE)
        assert len(assigned) == 1, f"{name} MUST asignarse una vez, a un string, en dev.tfvars"
        values[name] = assigned[0]
    return values


def _dev_values() -> dict[str, Any]:
    loaded = yaml.safe_load((_CHART / "values-dev.yaml").read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def _dev_chart_invitation() -> dict[str, Any]:
    app_config = _dev_values()["appConfig"]
    assert isinstance(app_config, dict)
    return app_config


def _dev_irsa_account() -> str:
    """La cuenta del rol IRSA del backend: la que recibe el statement ``SesSendInvitation``."""
    role_arn = _dev_values()["serviceAccount"]["annotations"]["eks.amazonaws.com/role-arn"]
    role = re.fullmatch(r"arn:aws:iam::(\d{12}):role/.+", role_arn)
    assert role, f"el role-arn IRSA de values-dev.yaml no es un ARN de rol IAM: {role_arn!r}"
    return role.group(1)


def test_dev_invitation_config_is_coherent_between_tfvars_and_chart() -> None:
    """Dev PUEDE encender el envio, pero solo con permiso y chart coherentes.

    El permiso (``dev.tfvars``) y el flag (``values-dev.yaml``) viven en dos
    archivos que se aplican por pipelines distintos, y una incoherencia entre
    ellos no la detecta ni ``terraform validate`` ni el validador de settings:
    aparece en runtime como ``AccessDeniedException`` en cada envio. Con el flag
    prendido, este test exige:

    - remitente con ``@`` e IGUAL a ``ses_from_address`` (la condicion IAM
      ``ses:FromAddress`` compara la direccion sola segun la documentacion de AWS
      -- clave aparte ``ses:FromDisplayName`` --; se confirma en el primer envio);
    - ``ses_identity_arn`` con forma ``arn:aws:ses:<region>:<cuenta>:identity/<x>``,
      donde ``<x>`` es el dominio del remitente, un dominio padre, o la
      direccion misma (identidad de direccion);
    - ``sesRegion`` no vacia e igual a la region del ARN (identidades y sandbox
      son por region);
    - la cuenta del ARN de la identidad igual a la del rol IRSA del backend
      (``serviceAccount.annotations`` de ``values-dev.yaml``): una identidad de
      otra cuenta exige un rol cross-account que el modulo no implementa;
    - configuration set: los dos vacios, o el ARN terminado en
      ``configuration-set/<sesConfigurationSet>`` (el chart lleva el NOMBRE), con
      la region de ``sesRegion`` y la cuenta del rol IRSA.

    Con el flag apagado las ``ses_*`` pueden quedar vacias: es el estado inerte.

    Y en los dos casos el root declara las tres vacias por defecto y las PASA al
    modulo: un ``ses_identity_arn`` completado que el root no reenvia se ve
    configurado y no concede nada -- AccessDenied con el sintoma apuntando a SES.
    """
    tfvars = _dev_tfvars_ses()
    chart = _dev_chart_invitation()
    enabled = chart.get("invitationEmailEnabled", "<missing>")
    assert isinstance(enabled, bool), f"invitationEmailEnabled MUST ser booleano: {enabled!r}"

    if enabled:
        sender = chart.get("invitationSender", "")
        assert "@" in sender, f"invitationSender sin '@': {sender!r}"
        assert sender == tfvars["ses_from_address"], (
            f"invitationSender ({sender!r}) != ses_from_address "
            f"({tfvars['ses_from_address']!r}): la condicion ses:FromAddress lo rechaza"
        )

        arn = re.fullmatch(
            r"arn:aws:ses:([a-z0-9-]+):(\d{12}):identity/(.+)", tfvars["ses_identity_arn"]
        )
        assert arn, (
            f"ses_identity_arn no es un ARN de identidad SES: {tfvars['ses_identity_arn']!r}"
        )
        arn_region, arn_account, identity = arn.groups()

        region = chart.get("sesRegion", "")
        assert region, "sesRegion vacia con el flag prendido"
        assert region == arn_region, (
            f"sesRegion ({region!r}) != region del ARN de la identidad ({arn_region!r})"
        )

        irsa_account = _dev_irsa_account()
        assert arn_account == irsa_account, (
            f"cuenta del ARN de la identidad ({arn_account!r}) != cuenta del rol IRSA "
            f"({irsa_account!r}): una identidad de otra cuenta exige un rol cross-account"
        )

        domain = sender.rsplit("@", 1)[1]
        assert identity in (sender, domain) or domain.endswith(f".{identity}"), (
            f"la identidad {identity!r} no cubre al remitente {sender!r}"
        )

        config_set = chart.get("sesConfigurationSet", "")
        config_set_arn = tfvars["ses_configuration_set_arn"]
        if config_set or config_set_arn:
            assert config_set_arn.endswith(f":configuration-set/{config_set}") and config_set, (
                f"sesConfigurationSet ({config_set!r}) no corresponde a "
                f"ses_configuration_set_arn ({config_set_arn!r})"
            )
            config_set_parts = re.fullmatch(
                r"arn:aws:ses:([a-z0-9-]+):(\d{12}):configuration-set/.+", config_set_arn
            )
            assert config_set_parts, (
                f"ses_configuration_set_arn no es un ARN de configuration set SES: "
                f"{config_set_arn!r}"
            )
            config_set_region, config_set_account = config_set_parts.groups()
            assert config_set_region == region, (
                f"region del ARN del configuration set ({config_set_region!r}) != "
                f"sesRegion ({region!r})"
            )
            assert config_set_account == irsa_account, (
                f"cuenta del ARN del configuration set ({config_set_account!r}) != cuenta "
                f"del rol IRSA ({irsa_account!r})"
            )

    root_variables = _read(_TERRAFORM / "variables.tf")
    module_call = _squash(_block(_read(_TERRAFORM / "main.tf"), 'module "iam" {'))
    for name in _SES_VARIABLES:
        declared = _squash(_block(root_variables, f'variable "{name}" {{'))
        assert 'default = ""' in declared, name
        assert f"{name} = var.{name}" in module_call, f"el root no pasa {name} al modulo iam"
