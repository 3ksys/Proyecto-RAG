"""Unit: ``ConversationScope`` — el eje de SCOPE de consulta, separado del de autorizacion.

Strict TDD — RED primero: ``domain/value_objects/scope.py`` no existe todavia.

Spec: general-query-scope §el-scope-de-conversacion-es-un-valor-persistido
Spec: general-query-scope §la-autorizacion-de-scope-es-explicita-y-fail-closed
Design: `design.md` Addendum 1 (el eje de identidad de `conversations`)
tasks.md: PR3c, unidades 3.4 y 3.5

LO QUE ESTE VALOR EXISTE PARA IMPEDIR
--------------------------------------
Que "General" se represente como una AUSENCIA. Hoy el scope viaja como un
``project_id`` escalar, asi que la unica forma de decir "General" seria
mandarlo vacio — y una ausencia no se distingue de un campo que alguien se
olvido de poblar. El spec lo prohibe explicitamente: General MUST exponerse
"como un valor, no como una ausencia de area", y MUST NOT representarse con una
fila centinela ni con un identificador reservado que finja ser un area (la
misma "fila mentirosa" que ADR-040 rechazo al descartar `subareas`).

LAS DOS FORMAS LEGALES SON LAS DEL CHECK DE LA BASE, NO UNA CONVENCION APARTE
-----------------------------------------------------------------------------
``conversations_scope_shape`` (migracion ``b5c6d7e8f9a0``) dice:

    (scope_kind = 'area'    AND area_id IS NOT NULL)
 OR (scope_kind = 'general' AND area_id IS NULL)

Este valor rechaza EXACTAMENTE las mismas dos combinaciones ilegales, y hay un
test que lo compara contra el texto de la migracion: dos guardas que dicen lo
mismo pueden divergir, y la que se olvidaria de actualizar es la de Python.
"""

from __future__ import annotations

import pathlib
import re

import pytest

from mobeats_kb.domain.exceptions import ValidationError
from mobeats_kb.domain.value_objects.scope import ConversationScope

_AREA = "3f1c9a5e-0b2d-4d7e-9a1f-8c6b5d4e3f21"


def test_general_is_a_value_not_an_absence() -> None:
    """General se nombra; NO es "el area vacia".

    Spec escenario: "la respuesta lo expone como un valor, no como una
    ausencia de area".
    """
    scope = ConversationScope.general()

    assert scope.kind == "general"
    assert scope.area_id is None
    assert scope.is_general is True


def test_an_area_scope_carries_its_area() -> None:
    scope = ConversationScope.area(_AREA)

    assert scope.kind == "area"
    assert scope.area_id == _AREA
    assert scope.is_general is False


def test_an_area_scope_with_a_falsy_area_id_is_rejected() -> None:
    """Una identidad falsy es INVALIDA, no "ausente" — misma postura que
    ``_resolve_collection_id`` le da a ``collection_id=""``.

    Sin esta guarda, ``ConversationScope.area("")`` produciria un scope que se
    lee como de area y no nombra ninguna, o sea la ausencia disfrazada de valor
    que este tipo existe para impedir.
    """
    with pytest.raises(ValidationError):
        ConversationScope.area("")


def test_from_wire_rejects_an_unknown_kind_instead_of_defaulting() -> None:
    """UN SCOPE IRRESOLUBLE SE RECHAZA; NO DEGRADA A GENERAL.

    Spec: "Un request cuyo scope no se pueda resolver MUST rechazarse. Un
    request cuyo scope resuelva a un conjunto vacio MUST aceptarse". Degradar
    un discriminador desconocido a General colapsaria los dos casos que el
    requirement declara distintos — y lo haria del lado permisivo.
    """
    with pytest.raises(ValidationError):
        ConversationScope.from_wire(kind="organizacion", area_id=None)


def test_from_wire_rejects_area_without_an_area_id() -> None:
    with pytest.raises(ValidationError):
        ConversationScope.from_wire(kind="area", area_id=None)


def test_from_wire_rejects_general_carrying_an_area_id() -> None:
    """La mitad que se olvida, y la que produciria la fila mentirosa.

    Una fila ``scope_kind='general'`` con ``area_id`` poblado afirma pertenecer
    a un area que nadie eligio. La base lo rechaza; este tipo tambien, para que
    el rechazo no llegue como un 500 de constraint.
    """
    with pytest.raises(ValidationError):
        ConversationScope.from_wire(kind="general", area_id=_AREA)


def test_from_wire_round_trips_both_legal_shapes() -> None:
    assert ConversationScope.from_wire(kind="general", area_id=None) == (
        ConversationScope.general()
    )
    assert ConversationScope.from_wire(kind="area", area_id=_AREA) == ConversationScope.area(_AREA)


def test_the_scope_is_frozen_and_hashable() -> None:
    """Se usa como clave y se compara por valor; un tipo mutable convertiria
    "el scope de esta conversacion" en algo que un llamador puede reescribir.
    """
    scope = ConversationScope.area(_AREA)

    with pytest.raises(AttributeError):
        scope.area_id = "otra"  # type: ignore[misc]
    assert {ConversationScope.general(), ConversationScope.area(_AREA)} == {
        ConversationScope.general(),
        ConversationScope.area(_AREA),
    }


def test_the_legal_shapes_are_exactly_the_ones_the_database_check_allows() -> None:
    """DOS GUARDAS QUE DICEN LO MISMO PUEDEN DIVERGIR, asi que se comparan.

    Lee el texto de ``conversations_scope_shape`` de la migracion y confirma
    que los dos ``scope_kind`` que nombra son exactamente los que este valor
    acepta. Si alguien agrega un tercer kind al CHECK sin agregarlo aca (o al
    reves), la validacion de Python y la de la base dejan de coincidir y el
    sintoma seria un 500 de constraint en vez de un 422.
    """
    migration = pathlib.Path(
        "src/mobeats_kb/infrastructure/persistence/postgres/versions/"
        "20260903_0002_b5c6d7e8f9a0_mvp1_access_model.py"
    )
    text = migration.read_text(encoding="utf-8")

    # Non-vacuity: si el archivo se renombra, un `findall` vacio dejaria la
    # asercion de igualdad comparando dos conjuntos vacios.
    assert "conversations_scope_shape" in text, (
        f"{migration} ya no declara conversations_scope_shape — este test compara "
        "contra el texto de la migracion, asi que arreglalo antes de confiar en el."
    )
    kinds_in_check = set(re.findall(r"scope_kind = '(\w+)'", text))
    assert kinds_in_check == set(ConversationScope.LEGAL_KINDS)
