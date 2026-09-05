"""Unit: la mitad PURA del camino de remediacion de colecciones sin clasificar.

Spec: level-access-grants §grants-de-contenido-dispersos-por-sujeto-area-sensibilidad
      (la sensibilidad es lo que decide quien ve que)
Spec: areas-folders-levels §area-con-tres-carpetas-y-tres-niveles-creados-automaticamente
      (cambiar la sensibilidad de una carpeta VIA API MUST ser rechazado)

Aca solo vive lo que se puede afirmar sin base: la traduccion `P`/`R`/`C` y la
FORMA de las sentencias. El comportamiento —que la guarda impide reclasificar,
que el indice unico rechaza la adopcion de una carpeta ya existente— se prueba
contra Postgres real en `tests/integration/test_collection_classification.py`,
porque una asercion sobre una cadena de SQL no distingue un WHERE que funciona
de uno que compila.
"""

from __future__ import annotations

import ast
import inspect

import pytest

from mobeats_kb.application.services import collection_classification as module
from mobeats_kb.application.services.collection_classification import (
    classification_statement,
    diagnosis_statement,
    parse_sensitivity,
    report_statement,
)
from mobeats_kb.domain.value_objects.access import Sensitivity

_ORG = "00000000-0000-0000-0000-0000000000a1"
_COLLECTION = "11111111-1111-1111-1111-111111111111"
_AREA = "22222222-2222-2222-2222-222222222222"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("P", Sensitivity.PUBLICO_INTERNO),
        ("R", Sensitivity.RESTRINGIDO),
        ("C", Sensitivity.CONFIDENCIAL),
        ("p", Sensitivity.PUBLICO_INTERNO),
        ("publico_interno", Sensitivity.PUBLICO_INTERNO),
        ("restringido", Sensitivity.RESTRINGIDO),
        ("confidencial", Sensitivity.CONFIDENCIAL),
        ("  Confidencial  ", Sensitivity.CONFIDENCIAL),
    ],
)
def test_parse_sensitivity_accepts_the_matrix_code_and_the_ddl_literal(
    raw: str, expected: Sensitivity
) -> None:
    """Los dos vocabularios, porque el operador tiene los dos delante.

    La matriz de origen habla `P`/`R`/`C` y la base habla los literales del
    DDL. Traducir aca —y no en el script— es la misma decision que ya tomo
    `SENSITIVITY_BY_MATRIX_CODE`: el sentido de `P` es del dominio, no de un
    archivo en `scripts/`.
    """
    assert parse_sensitivity(raw) is expected


@pytest.mark.parametrize("raw", ["", "   ", "X", "publico", "PUBLICO INTERNO", "confidential"])
def test_parse_sensitivity_rejects_anything_else_before_touching_the_database(raw: str) -> None:
    """Un valor desconocido MUST morir en Python, no en el CHECK de la columna.

    No es cosmetica. `sensitivity` decide quien ve que: un valor que llega
    hasta la base y rebota con `violates check constraint
    "collections_sensitivity_check"` le dice al operador que rompio algo, no
    QUE tenia que escribir — y el intento siguiente es a ciegas sobre una
    operacion de privilegio.
    """
    with pytest.raises(ValueError, match="sensibilidad"):
        parse_sensitivity(raw)


def test_parse_sensitivity_error_names_every_accepted_value() -> None:
    """El mensaje MUST enumerar lo aceptado; si no, el operador adivina."""
    with pytest.raises(ValueError) as excinfo:
        parse_sensitivity("X")
    message = str(excinfo.value)
    for accepted in ("P", "R", "C", *(member.value for member in Sensitivity)):
        assert accepted in message


def test_the_classification_statement_refuses_to_reclassify_by_construction() -> None:
    """`sensitivity IS NULL` en el WHERE, y es la propiedad load-bearing.

    `areas-folders-levels §area-con-tres-carpetas-y-tres-niveles-creados-automaticamente`
    exige que cambiar la sensibilidad de una carpeta sea RECHAZADO. Este camino
    no es la API, pero seria absurdo cerrar la puerta y dejar la ventana: la
    sentencia solo puede tocar una coleccion que hoy no cae en ninguna carpeta.
    """
    sql, params = classification_statement(
        org_id=_ORG,
        collection_id=_COLLECTION,
        area_id=_AREA,
        sensitivity=Sensitivity.CONFIDENCIAL,
    )
    assert "sensitivity IS NULL" in sql
    assert "org_id = :org" in sql
    assert "RETURNING" in sql
    assert params == {
        "org": _ORG,
        "collection": _COLLECTION,
        "area": _AREA,
        "sensitivity": "confidencial",
    }


def test_the_report_predicate_is_the_exact_complement_of_the_resolver_predicate() -> None:
    """Lo que el reporte lista MUST ser exactamente lo que el resolver descarta.

    El resolver lee `sensitivity IS NOT NULL AND area_id IS NOT NULL`. Si el
    reporte usara solo `sensitivity IS NULL`, una coleccion clasificada pero sin
    area quedaria invisible en las dos puntas: inalcanzable para el resolver y
    ausente de la lista de lo que hay que arreglar.
    """
    sql, params = report_statement(org_id=_ORG)
    assert "sensitivity IS NULL OR c.area_id IS NULL" in sql
    assert params == {"org": _ORG}


def test_the_diagnosis_statement_reads_and_does_not_write() -> None:
    sql, params = diagnosis_statement(org_id=_ORG, collection_id=_COLLECTION)
    assert sql.strip().upper().startswith("SELECT")
    assert params == {"org": _ORG, "collection": _COLLECTION}


def test_collection_classification_is_pure_without_io() -> None:
    """Sin I/O, igual que `access_resolution` y `access_matrix`.

    El contrato de `lint-imports` ("Domain/application/ports/rag are pure") ya
    prohibe importar `infrastructure`, pero no prohibe `asyncpg`, `os` ni
    `pathlib`. Esta asercion mira el AST de ESTE modulo y falla dentro de la
    suite dirigida, que es donde alguien esta trabajando cuando agrega el
    import.
    """
    tree = ast.parse(inspect.getsource(module))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            imported.add(node.module.split(".")[0])

    forbidden = {"asyncpg", "sqlalchemy", "os", "pathlib", "socket", "subprocess", "requests"}
    assert imported & forbidden == set(), (
        f"el modulo de clasificacion dejo de ser puro: importa {sorted(imported & forbidden)}"
    )
