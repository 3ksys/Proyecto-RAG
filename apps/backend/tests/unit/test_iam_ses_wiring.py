"""El permiso de SES del backend existe solo si se configura, y solo para el remitente.

POR QUE EXISTE
--------------
El envio de invitaciones (``usuarios-invitacion-y-borrado``, design D8) se embarca
INERTE: el flag del chart apagado, y el rol IRSA del backend SIN ningun permiso de
SES. Las dos mitades importan. Un flag apagado con el permiso puesto deja una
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

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/
_REPO_ROOT = _BACKEND_DIR.parents[1]  # repository root
_TERRAFORM = _REPO_ROOT / "infra" / "terraform"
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


def test_dev_tfvars_ships_the_ses_variables_empty() -> None:
    """Dev embarca las tres vacias, y el root las lleva hasta el modulo.

    Que el root las PASE importa tanto como que dev las deje vacias: un
    `ses_identity_arn` completado en `dev.tfvars` que el root no reenvia al
    modulo se ve configurado y no concede nada -- el envio falla con
    AccessDenied y el sintoma apunta a SES, no al cableado.
    """
    tfvars = _read(_TERRAFORM / "envs" / "dev.tfvars")
    for name in _SES_VARIABLES:
        assigned = re.findall(rf"^\s*{name}\s*=\s*(.+?)\s*$", tfvars, flags=re.MULTILINE)
        assert assigned == ['""'], f"{name} MUST embarcarse vacia en dev.tfvars: {assigned}"

    root_variables = _read(_TERRAFORM / "variables.tf")
    module_call = _squash(_block(_read(_TERRAFORM / "main.tf"), 'module "iam" {'))
    for name in _SES_VARIABLES:
        declared = _squash(_block(root_variables, f'variable "{name}" {{'))
        assert 'default = ""' in declared, name
        assert f"{name} = var.{name}" in module_call, f"el root no pasa {name} al modulo iam"
