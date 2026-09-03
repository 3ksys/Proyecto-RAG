"""Unit guard: ningun modulo de produccion autoriza con ``claims.project_ids``.

Spec: rbac-authorization §verificacion-de-membresia-al-proyecto
      (*"El conjunto MUST resolverse desde la base por request y MUST NOT leerse
      de claims del token (ADR-038)"*).

POR QUE ESTE GUARD EXISTE
--------------------------
PR2b movio la decision de autorizacion de ``claims.project_ids``/``claims.roles``
al ``AccessProfile`` resuelto en Postgres. Los dos campos de ``Claims`` NO se
retiraron del dataclass en la misma unidad: siguen ahi, como passthrough de lo
que el token dijo, porque sacarlos es un barrido mecanico de ~29 archivos y ~49
sitios de construccion que enterraria el cambio de autorizacion en churn.

Esa deuda tiene un modo de falla concreto y silencioso: ``claims`` sigue
PARECIENDO la fuente de autoridad —el nombre lo sugiere y la firma de todo
handler lo recibe— asi que alguien puede volver a escribir
``if pid in claims.project_ids`` y no romper ningun test. El sintoma no seria un
error: seria autorizacion contra un dato del TOKEN, o sea exactamente el
fail-open que ADR-038 cerro, con la suite verde.

Un comentario no lo impide. Este test si.

POR QUE UN GUARD DE AST Y NO UN GREP
--------------------------------------
Un grep de ``project_ids`` da falsos positivos con la prosa (los docstrings
explican largo POR QUE el campo se retiro del eje de autorizacion, y esa
explicacion es lo que evita que alguien lo reintroduzca). El AST solo ve
ACCESOS A ATRIBUTO, asi que la prosa no puede volverlo rojo — y un acceso real
no puede esconderse en un comentario.

POR QUE UNIT Y NO INTEGRACION
-------------------------------
Misma razon que ``test_alembic_has_exactly_one_head``: no necesita base ni
container, asi que corre en cada commit — el unico momento en que puede frenar
la reintroduccion antes de que mergee. Un guard que se auto-saltea localmente no
protege a nadie.
"""

from __future__ import annotations

import ast
import pathlib

#: Los dos atributos de ``Claims`` que dejaron de ser entrada de autorizacion.
_RETIRED_ATTRS = frozenset({"project_ids", "roles"})

#: Sitios de produccion donde leerlos es LEGITIMO, cada uno con su razon. Un
#: allowlist sin razon escrita es indistinguible de un guard olvidado.
_ALLOWED: dict[str, str] = {
    # El middleware es quien CONSTRUYE `Claims`, asi que lee los dos campos del
    # objeto que el adapter parseo del token para copiarlos al passthrough. Es
    # el unico escritor, y no toma ninguna decision con ellos.
    "api/middleware/auth.py": (
        "construye Claims copiando el passthrough del token; no autoriza con ellos"
    ),
    # El adapter OIDC los PARSEA del token. Es autenticacion —validar la forma
    # de un claim que el IdP mando— no autorizacion.
    "infrastructure/adapters/auth/oidc_adapter.py": (
        "parsea los custom claims del token: autenticacion, no autorizacion"
    ),
    # El adapter de token de sesion los deja VACIOS por contrato (design D4).
    # Escribirlos en `()`/`{}` es lo contrario de leerlos para decidir.
    "infrastructure/adapters/auth/session_token_adapter.py": (
        "los deja vacios por contrato (design D4); no los lee para decidir"
    ),
    # `ports/auth_port.py` los DECLARA. Un dataclass que declara un campo no lo
    # esta leyendo.
    "ports/auth_port.py": "declara el dataclass; no lee nada",
}

_SRC = pathlib.Path(__file__).resolve().parents[2] / "src" / "mobeats_kb"


def _authorization_reads_of_claims(tree: ast.AST) -> list[str]:
    """Todo ``<algo>.project_ids`` / ``<algo>.roles`` donde ``<algo>`` sea ``claims``.

    Se exige que la BASE del acceso se llame ``claims``, no cualquier objeto con
    un atributo homonimo: ``AccessProfile`` no tiene estos campos, pero
    ``ResolvedIdentity`` tuvo ``project_ids`` hasta esta misma unidad y otros
    objetos podrian tener un ``roles`` legitimo. Estrechar por nombre de base
    mantiene el guard sobre lo que le importa —el objeto que PARECE autoridad— y
    lo deja libre de falsos positivos.
    """
    hits: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Attribute) or node.attr not in _RETIRED_ATTRS:
            continue
        base = node.value
        if isinstance(base, ast.Name) and base.id in {"claims", "token_claims"}:
            hits.append(f"line {node.lineno}: {base.id}.{node.attr}")
    return hits


def test_no_production_module_authorizes_on_claims_project_ids() -> None:
    """Ningun modulo de `src/` fuera del allowlist lee `claims.project_ids`/`.roles`.

    El mensaje de fallo NOMBRA archivo y linea, no solo la cantidad: un guard que
    dice "hay 1 ofensor" obliga a buscarlo, y el que lo busca es quien menos
    contexto tiene.
    """
    offenders: dict[str, list[str]] = {}
    for path in sorted(_SRC.rglob("*.py")):
        rel = path.relative_to(_SRC).as_posix()
        if rel in _ALLOWED:
            continue
        hits = _authorization_reads_of_claims(ast.parse(path.read_text(encoding="utf-8")))
        if hits:
            offenders[rel] = hits

    assert not offenders, (
        "estos modulos de produccion leen `claims.project_ids`/`claims.roles`, que "
        "DEJARON de ser entrada de autorizacion en PR2b: la decision se toma contra el "
        "`AccessProfile` resuelto en Postgres por request (ADR-038). Si el acceso es "
        "legitimo, agregalo a `_ALLOWED` CON SU RAZON escrita.\n"
        + "\n".join(f"  {name} -> {', '.join(hits)}" for name, hits in offenders.items())
    )


def test_the_guard_would_catch_a_reintroduction() -> None:
    """NO-VACUIDAD: el mismo detector, sobre codigo que SI reintroduce el acceso.

    El test de arriba pasa hoy por construccion —acabamos de retirar todos los
    accesos— y un verde asi no prueba que el guard pueda atrapar nada. Este corre
    el detector contra una fuente sintetica que reintroduce exactamente el
    patron, y exige que lo encuentre.

    Es el mismo par que `test_alembic_single_head.py` usa con su fixture de dos
    heads, y la razon es identica: un guard cuya unica evidencia es "paso contra
    el estado actual" no es evidencia.
    """
    reintroduced = ast.parse(
        "def handler(claims, project_id):\n"
        "    if project_id not in claims.project_ids:\n"
        "        raise ForbiddenError('Forbidden')\n"
        "    return claims.roles.get(project_id)\n"
    )
    hits = _authorization_reads_of_claims(reintroduced)
    assert len(hits) == 2, (
        "el detector MUST encontrar los DOS accesos reintroducidos "
        f"(`claims.project_ids` y `claims.roles`); encontro {hits!r}"
    )
    assert any("project_ids" in h for h in hits)
    assert any("roles" in h for h in hits)


def test_the_guard_does_not_fire_on_the_access_profile() -> None:
    """Contraparte: leer el eje NUEVO no es ofensa.

    Sin este caso, un detector que marcara cualquier `.project_ids`/`.roles`
    —incluido `profile.collection_ids`, o un `roles` de otro objeto— pasaria el
    test de arriba solo porque el allowlist tapa los cuatro sitios reales. El
    guard tiene que distinguir el objeto que PARECE autoridad de los demas.
    """
    legitimate = ast.parse(
        "def handler(profile, collection_id):\n"
        "    if collection_id not in profile.collection_ids:\n"
        "        raise ForbiddenError('Forbidden')\n"
        "    return profile.platform_permissions\n"
        "\n"
        "def other(realm):\n"
        "    return realm.roles\n"
    )
    assert _authorization_reads_of_claims(legitimate) == [], (
        "el guard NO debe marcar la lectura del AccessProfile ni un `roles` de otro "
        "objeto — si lo hiciera, gritaria lobo y alguien lo desactivaria"
    )
