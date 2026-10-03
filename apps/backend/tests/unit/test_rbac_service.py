"""Unit tests for RbacService — pura, sin I/O (PR2b, unidad 2b.1).

REESCRITO por el retiro del enum ``Role`` y de la matriz ``rol x accion``
(ADR-040 dec. 3). La matriz vieja tenia 6 filas x 4 acciones y era una escalera
MONOTONA; el modelo nuevo separa las dos preguntas que esa matriz conflaba:

| Pregunta | Antes | Ahora |
|---|---|---|
| Que contenido puede leer | ``Action.READ`` segun el tier | la coleccion esta en el conjunto resuelto del sujeto |
| Que capacidad puede ejercer | ``WRITE``/``DELETE``/``ADMIN`` segun el tier | un ``permission_key`` nombrado |

Traza a spec ``rbac-authorization``:
- §verificacion-de-membresia-al-proyecto (MODIFIED — el conjunto resuelto, no ``claims.project_ids``)
- §autorizacion-por-sujeto-y-permiso-nombrado (ADDED)
- §cobertura-de-la-resolucion-de-permisos (ADDED — la matriz completa vive en
  ``tests/unit/services/test_access_resolution.py``, que es donde vive la funcion
  de decision; aca se cubre la traduccion a ``ForbiddenError`` y el ORDEN de los
  dos chequeos)
- §forbidden-error-bien-definido (MODIFIED — la no-fuga se enuncia sobre area,
  nivel y permiso, ya no sobre "el rol")

EL ORDEN DE LOS DOS CHEQUEOS ES NORMATIVO, NO UN DETALLE
---------------------------------------------------------
El requirement dice: *"La autorizacion MUST verificar, **antes** que cualquier
otra cosa, que la coleccion solicitada pertenece al conjunto"*, y *"MUST lanzar
ForbiddenError sin importar que permisos nombrados tenga el sujeto"*. Invertir
el orden no cambia el codigo de estado —los dos caminos son 403— pero SI cambia
lo que el sistema afirma: con el permiso chequeado primero, un Admin con todos
los permisos pasaria la primera puerta sobre una coleccion que no puede ver, y
la unica cosa que lo detendria seria la segunda. ``test_membership_is_checked_before_the_named_permission``
fija el orden con un caso donde los dos chequeos discrepan.
"""

from __future__ import annotations

import pytest

from mobeats_kb.application.services.rbac import RbacService, ScopeRevokedError
from mobeats_kb.domain.exceptions import ForbiddenError
from mobeats_kb.domain.value_objects.access import (
    ADMIN_PERMISSION_KEYS,
    MINIMUM_ADMIN_PERMISSION_KEY,
    Sensitivity,
)
from mobeats_kb.domain.value_objects.scope import ConversationScope, ScopeEntry
from mobeats_kb.ports.identity_port import AccessProfile

_COL_A = "col-A"
_COL_B = "col-B"

# PR3c: el eje de SCOPE necesita dos areas con carpetas distintas. Con una sola
# area, "devolver el area pedida" y "devolver todo" son indistinguibles.
_TEC = "area-tecnologia"
_MKT = "area-marketing"
_TEC_P = "col-tec-P"
_TEC_R = "col-tec-R"
_MKT_C = "col-mkt-C"


@pytest.fixture
def rbac() -> RbacService:
    return RbacService()


def _member(
    *,
    collection_ids: tuple[str, ...] = (_COL_A,),
    platform_permissions: tuple[str, ...] = (),
    area_collection_ids: dict[str, tuple[str, ...]] | None = None,
    folder_collection_ids: dict[tuple[str, Sensitivity], tuple[str, ...]] | None = None,
) -> AccessProfile:
    """Un sujeto Area+Nivel: ``is_admin=False``, con su conjunto y sus permisos."""
    return AccessProfile(
        is_admin=False,
        collection_ids=collection_ids,
        platform_permissions=platform_permissions,
        area_collection_ids={} if area_collection_ids is None else area_collection_ids,
        folder_collection_ids={} if folder_collection_ids is None else folder_collection_ids,
    )


def _whole_area_scope(area_id: str) -> ConversationScope:
    """A one-entry selection naming a whole area — what an `area` scope used to be."""
    return ConversationScope.selection((ScopeEntry(area_id=area_id, sensitivities=None),))


def _admin(
    *,
    collection_ids: tuple[str, ...] = (_COL_A,),
    admin_permissions: tuple[str, ...] = ADMIN_PERMISSION_KEYS,
    area_collection_ids: dict[str, tuple[str, ...]] | None = None,
) -> AccessProfile:
    """El sujeto Admin. Sus permisos de administracion van sembrados por default."""
    return AccessProfile(
        is_admin=True,
        collection_ids=collection_ids,
        admin_permissions=admin_permissions,
        area_collection_ids={} if area_collection_ids is None else area_collection_ids,
    )


# --------------------------------------------------------------------------- #
# §verificacion-de-membresia-al-proyecto — el conjunto resuelto decide primero  #
# --------------------------------------------------------------------------- #


def test_non_member_raises_forbidden(rbac: RbacService) -> None:
    """Reapuntado: la coleccion fuera del CONJUNTO RESUELTO -> 403.

    Antes miraba ``project_id in claims.project_ids``, un campo que el token
    transportaba. Ahora mira ``AccessProfile.collection_ids``, resuelto en
    Postgres por request (ADR-038). La propiedad probada es la misma; lo que
    cambio es de donde sale el conjunto.
    """
    with pytest.raises(ForbiddenError):
        rbac.authorize(profile=_member(collection_ids=(_COL_A,)), collection_id=_COL_B)


def test_non_member_message_does_not_leak(rbac: RbacService) -> None:
    """Reapuntado: el mensaje no filtra la coleccion, el area, el nivel ni el permiso.

    El escenario del delta lo enumera explicitamente: *"el mensaje MUST NOT
    contener el identificador de la coleccion solicitada, el numero de Nivel ni
    el nombre del permiso"*. Se asevera sobre `str(exc)`, que es lo que el
    handler de errores traduce a `{"detail": "Forbidden"}`.
    """
    with pytest.raises(ForbiddenError) as excinfo:
        rbac.authorize(
            profile=_member(collection_ids=(_COL_A,), platform_permissions=("crear_proyectos",)),
            collection_id=_COL_B,
            permission="compartir_conversaciones",
        )
    message = str(excinfo.value)
    assert message == "Forbidden"
    for leak in (_COL_B, "compartir_conversaciones", "crear_proyectos", "nivel", "area"):
        assert leak.lower() not in message.lower(), f"el mensaje filtra {leak!r}: {message!r}"


def test_empty_resolved_set_forbids_everything(rbac: RbacService) -> None:
    """Conjunto vacio = sin acceso, nunca "sin restriccion".

    Es la direccion en la que un fail-open se cuela: un conjunto vacio tratado
    como "no hay filtro" abre la organizacion entera. Este repo ya cerro esa
    misma confusion del lado del retrieval (`ANY('{}')` devuelve 0 filas).
    """
    with pytest.raises(ForbiddenError):
        rbac.authorize(profile=_member(collection_ids=()), collection_id=_COL_A)


def test_subject_with_grant_is_authorized(rbac: RbacService) -> None:
    """Reescribe `test_member_with_sufficient_role_no_exception`.

    Coleccion en el conjunto + el permiso que la operacion exige -> no lanza.
    Sin este positivo, los negativos de arriba los satisfaria un `authorize` que
    lanza siempre.
    """
    rbac.authorize(
        profile=_member(
            collection_ids=(_COL_A,), platform_permissions=("gestionar_fuentes_propias",)
        ),
        collection_id=_COL_A,
        permission="gestionar_fuentes_propias",
    )


def test_collection_in_set_without_permission_is_forbidden(rbac: RbacService) -> None:
    """Reescribe `test_member_without_role_entry_raises_forbidden`.

    Coleccion en el conjunto pero SIN el permiso -> 403. Es la mitad que
    distingue "puede ver esta carpeta" de "puede ejercer esta capacidad": el
    modelo nuevo las separa, y este test es el que prueba que siguen separadas.
    """
    with pytest.raises(ForbiddenError):
        rbac.authorize(
            profile=_member(collection_ids=(_COL_A,), platform_permissions=()),
            collection_id=_COL_A,
            permission="gestionar_fuentes_propias",
        )


def test_read_only_access_needs_no_named_permission(rbac: RbacService) -> None:
    """``permission=None`` es una operacion de solo lectura de contenido.

    Consultar y listar no exigen ninguna capacidad nombrada: el conjunto
    resuelto YA es la decision completa. El argumento de `api-endpoints:205` que
    justificaba conservar `Action.READ` sobrevive intacto —"consultar no debe
    exigir un permiso de escritura"— y aca se expresa como la ausencia de
    permiso, no como el tier mas bajo de una escalera.
    """
    rbac.authorize(profile=_member(collection_ids=(_COL_A,)), collection_id=_COL_A)


def test_membership_is_checked_before_the_named_permission(rbac: RbacService) -> None:
    """El ORDEN normativo: la pertenencia al conjunto se verifica PRIMERO.

    El caso construido hace discrepar los dos chequeos: el sujeto tiene el
    permiso concedido y la coleccion NO esta en su conjunto. El requirement dice
    que eso MUST ser 403 *"sin importar que permisos nombrados tenga"*.

    POR QUE ESTE TEST NO ES REDUNDANTE con `test_non_member_raises_forbidden`:
    ese pasa con el orden invertido, porque el sujeto tampoco tiene el permiso y
    la segunda puerta lo rechazaria igual. Este solo pasa si la puerta de
    membresia corre primero.
    """
    with pytest.raises(ForbiddenError):
        rbac.authorize(
            profile=_member(
                collection_ids=(_COL_A,), platform_permissions=("gestionar_fuentes_propias",)
            ),
            collection_id=_COL_B,
            permission="gestionar_fuentes_propias",
        )


# --------------------------------------------------------------------------- #
# El sujeto Admin sobre una coleccion — el hueco declarado y reversible         #
# --------------------------------------------------------------------------- #


def test_admin_subject_is_authorized_on_a_collection_in_its_set(rbac: RbacService) -> None:
    """``authorize_admin_subject``: sujeto Admin + coleccion en su conjunto -> pasa.

    Es la guarda de los 3 endpoints que NINGUNO de los 11 permisos del
    requerimiento nombra (`DELETE /sources`, `/documents/generate`,
    `/validate/test-case`). Fail-closed y DECLARADO: ver el docstring de
    ``authorize_admin_subject``.
    """
    rbac.authorize_admin_subject(profile=_admin(collection_ids=(_COL_A,)), collection_id=_COL_A)


def test_admin_subject_guard_still_checks_the_resolved_set(rbac: RbacService) -> None:
    """Ser Admin NO saltea la pertenencia al conjunto.

    El modo de falla que cierra: "si es admin, dejalo pasar" es el atajo que el
    punto 1 del requirement prohibe explicitamente ("MUST NOT existir un default
    permisivo ni un atajo por condicion de administrador"). Un Admin sin grant
    sobre esa coleccion no la puede tocar.
    """
    with pytest.raises(ForbiddenError):
        rbac.authorize_admin_subject(profile=_admin(collection_ids=(_COL_A,)), collection_id=_COL_B)


def test_a_member_is_refused_by_the_admin_subject_guard(rbac: RbacService) -> None:
    """Un sujeto Area+Nivel es rechazado aunque la coleccion este en su conjunto.

    Reemplaza a `test_project_manager_admin_forbidden` en su intencion: un sujeto
    que no es Admin no alcanza estas tres operaciones. La tupla de permisos de
    plataforma va COMPLETA a proposito, para que el rechazo no lo pueda causar la
    ausencia de un permiso.
    """
    from mobeats_kb.domain.value_objects.access import PLATFORM_PERMISSION_KEYS

    with pytest.raises(ForbiddenError):
        rbac.authorize_admin_subject(
            profile=_member(
                collection_ids=(_COL_A,), platform_permissions=PLATFORM_PERMISSION_KEYS
            ),
            collection_id=_COL_A,
        )


# --------------------------------------------------------------------------- #
# authorize_org — alcance ORGANIZACION, sin coleccion en scope                  #
# --------------------------------------------------------------------------- #


def test_authorize_org_allows_an_admin_with_the_permission(rbac: RbacService) -> None:
    """El sujeto Admin con el permiso de administracion concedido pasa."""
    rbac.authorize_org(
        profile=_admin(admin_permissions=("crear_editar_desactivar_usuarios",)),
        permission="crear_editar_desactivar_usuarios",
    )


def test_authorize_org_refuses_an_admin_without_the_permission(rbac: RbacService) -> None:
    """Un Admin al que le falta ESE permiso es rechazado.

    Fail-closed disperso: los 6 se siembran, pero un Admin al que le destildaron
    uno no lo tiene. El minimo no destildable es el unico que no puede faltar, y
    tiene su propio test abajo.
    """
    with pytest.raises(ForbiddenError):
        rbac.authorize_org(
            profile=_admin(admin_permissions=(MINIMUM_ADMIN_PERMISSION_KEY,)),
            permission="crear_editar_desactivar_usuarios",
        )


def test_authorize_org_refuses_a_member_holding_the_key(rbac: RbacService) -> None:
    """Ejes disjuntos en el borde HTTP, no solo en el resolver.

    Un sujeto Area+Nivel con la clave de administracion en su tupla —estado que
    la base no produce, y por eso hay que probarlo— es rechazado. Sin esta
    mitad, sembrar la fila equivocada seria una escalada de privilegios.
    """
    profile = AccessProfile(
        is_admin=False,
        collection_ids=(_COL_A,),
        admin_permissions=("crear_editar_desactivar_usuarios",),
    )
    with pytest.raises(ForbiddenError):
        rbac.authorize_org(profile=profile, permission="crear_editar_desactivar_usuarios")


def test_authorize_org_never_looks_at_the_resolved_collection_set(rbac: RbacService) -> None:
    """``require_org`` autoriza sin coleccion en scope: el conjunto vacio no lo frena.

    Es la propiedad que `api-endpoints §require-org-para-endpoints-de-alcance-organizacion`
    exige: *"MUST NOT resolver ni exigir un identificador de coleccion"*. Un
    administrador recien creado, sin ninguna carpeta concedida, tiene que poder
    entrar a la pantalla de usuarios.
    """
    rbac.authorize_org(
        profile=_admin(collection_ids=(), admin_permissions=("crear_editar_desactivar_usuarios",)),
        permission="crear_editar_desactivar_usuarios",
    )


# --------------------------------------------------------------------------- #
# §forbidden-error-bien-definido — la no-fuga, reapuntada a los ejes nuevos     #
# --------------------------------------------------------------------------- #


def test_forbidden_error_does_not_leak_role_or_action(rbac: RbacService) -> None:
    """Reapuntado: `str(exc)` no debe filtrar area, nivel ni permiso.

    Conserva el nombre porque conserva la propiedad; cambian los literales cuya
    ausencia se asevera. Los tres caminos que lanzan comparten el MISMO mensaje
    generico, asi que el codigo de estado no es un oraculo de la causa: el
    llamante no puede distinguir "no ves esta carpeta" de "no tenes el permiso".
    """
    profiles_and_calls = [
        lambda: rbac.authorize(
            profile=_member(collection_ids=()), collection_id=_COL_A, permission="crear_proyectos"
        ),
        lambda: rbac.authorize(
            profile=_member(collection_ids=(_COL_A,)),
            collection_id=_COL_A,
            permission="crear_proyectos",
        ),
        lambda: rbac.authorize_org(
            profile=_admin(admin_permissions=()), permission="vincular_carpetas_drive"
        ),
        lambda: rbac.authorize_admin_subject(
            profile=_member(collection_ids=(_COL_A,)), collection_id=_COL_A
        ),
    ]
    messages = set()
    for call in profiles_and_calls:
        with pytest.raises(ForbiddenError) as excinfo:
            call()
        messages.add(str(excinfo.value))
    assert messages == {"Forbidden"}, (
        "los cuatro caminos de rechazo MUST compartir el mismo mensaje generico; "
        f"aparecieron: {messages}"
    )


# --------------------------------------------------------------------------- #
# §la-autorizacion-de-scope-es-explicita-y-fail-closed (general-query-scope)   #
#                                                                             #
# `authorize_scope` es la CUARTA decision de autorizacion, y la unica que      #
# DEVUELVE algo: el conjunto de colecciones que la consulta puede leer. Que    #
# la decision y el conjunto salgan de la misma llamada es lo que impide que el #
# handler construya un conjunto distinto del que se autorizo — el propio       #
# comentario de `query.py` lo advierte: derivarlo alla seria "autorizar por    #
# alcance en el handler", que es el eje que el design separa a proposito.      #
# --------------------------------------------------------------------------- #


def test_general_scope_resolves_to_the_whole_granted_set(rbac: RbacService) -> None:
    """General cruza areas y devuelve la union, con la sensibilidad de CADA una.

    Spec escenario: "General cruza areas respetando la sensibilidad de cada
    area". El conjunto por area lo arma `resolve_access` en un solo recorrido,
    asi que aca se prueba que General entrega la union de ese mapa y no algo
    reconstruido aparte.
    """
    profile = _member(
        collection_ids=(_TEC_P, _MKT_C),
        area_collection_ids={_TEC: (_TEC_P,), _MKT: (_MKT_C,)},
    )

    resolved = rbac.authorize_scope(profile=profile, scope=ConversationScope.general())

    assert resolved == (_TEC_P, _MKT_C)


def test_area_scope_resolves_to_only_that_areas_collections(rbac: RbacService) -> None:
    """Spec escenario: "una consulta a un area concreta se limita a las carpetas
    habilitadas de esa area".

    Con DOS areas concedidas, no una: con una sola, "devolver el area pedida" y
    "devolver todo" son indistinguibles.
    """
    profile = _member(
        collection_ids=(_TEC_P, _MKT_C),
        area_collection_ids={_TEC: (_TEC_P,), _MKT: (_MKT_C,)},
    )

    assert rbac.authorize_scope(profile=profile, scope=_whole_area_scope(_TEC)) == (_TEC_P,)
    assert rbac.authorize_scope(profile=profile, scope=_whole_area_scope(_MKT)) == (_MKT_C,)


def test_an_area_without_any_granted_sensitivity_is_forbidden_not_empty(
    rbac: RbacService,
) -> None:
    """Spec escenario: "pedir un area a la que no se tiene acceso es 403, no un
    resultado vacio".

    Devolver una tupla vacia seria indistinguible de "el area existe y hoy esta
    vacia", y esa confusion es la que convierte un rechazo en una respuesta
    exitosa sin contexto — el requirement declara los dos casos distintos y
    prohibe colapsarlos.
    """
    profile = _member(
        collection_ids=(_TEC_P,),
        area_collection_ids={_TEC: (_TEC_P,)},
    )

    with pytest.raises(ForbiddenError):
        rbac.authorize_scope(profile=profile, scope=_whole_area_scope(_MKT))


def test_general_with_no_grants_at_all_is_authorized_and_empty(rbac: RbacService) -> None:
    """UC-A5: General MUST estar SIEMPRE disponible; el conjunto vacio degrada a
    0 chunks, NO a 403.

    Spec: §general-con-conjunto-vacio-degrada-a-cero-chunks-sin-error. Es el
    criterio de exito n.o 5 de la propuesta, y la unica forma de que un Miembro
    sin ninguna carpeta habilitada pueda usar el producto en vez de chocar con
    un rechazo.
    """
    profile = _member(collection_ids=(), area_collection_ids={})

    assert rbac.authorize_scope(profile=profile, scope=ConversationScope.general()) == ()


def test_an_area_granted_but_with_no_classified_collection_is_empty_not_forbidden(
    rbac: RbacService,
) -> None:
    """LA MITAD QUE UN MAPA CON ENTRADAS VACIAS DISTINGUE Y UN `if not` NO.

    El sujeto SI tiene una concesion en esa area —aparece en `/me`— pero
    ninguna coleccion clasificada cae dentro. Eso es un scope vacio legitimo
    (200 con 0 chunks), no un area ajena (403). Si `authorize_scope` decidiera
    con un `if not` sobre el conjunto del area, los dos casos colapsarian en el
    rechazo y este test se pondria rojo.
    """
    profile = _member(collection_ids=(), area_collection_ids={_TEC: ()})

    assert rbac.authorize_scope(profile=profile, scope=_whole_area_scope(_TEC)) == ()


def test_scope_membership_is_checked_before_the_named_permission(rbac: RbacService) -> None:
    """El MISMO orden normativo que `authorize`: pertenencia primero.

    Caso donde los dos chequeos discrepan — el sujeto tiene el permiso nombrado
    y NO tiene el area. Con el permiso chequeado primero pasaria la primera
    puerta sobre un area que no puede ver, y lo unico que lo frenaria seria la
    segunda.
    """
    profile = _member(
        collection_ids=(_TEC_P,),
        area_collection_ids={_TEC: (_TEC_P,)},
        platform_permissions=("compartir_conversaciones",),
    )

    with pytest.raises(ForbiddenError):
        rbac.authorize_scope(
            profile=profile,
            scope=_whole_area_scope(_MKT),
            permission="compartir_conversaciones",
        )


def test_scope_authorization_still_demands_the_named_permission(rbac: RbacService) -> None:
    """Autorizar por scope NO reemplaza al permiso nombrado, lo compone.

    Sin esta mitad, mover un endpoint de `require()` a `require_scope()` le
    quitaria su permiso en silencio: el conjunto seguiria filtrando el
    contenido y la capacidad quedaria concedida a cualquiera con acceso al
    area.
    """
    profile = _member(
        collection_ids=(_TEC_P,),
        area_collection_ids={_TEC: (_TEC_P,)},
        platform_permissions=(),
    )

    with pytest.raises(ForbiddenError):
        rbac.authorize_scope(
            profile=profile,
            scope=_whole_area_scope(_TEC),
            permission="compartir_conversaciones",
        )


def test_admin_does_not_bypass_the_scope_gate(rbac: RbacService) -> None:
    """Ser Admin NO es un atajo, igual que en `authorize_admin_subject`.

    El punto 1 del requirement prohibe "un atajo por condicion de
    administrador", asi que un Admin sin grant sobre esa area tampoco la
    consulta. Un Admin con todos los permisos es exactamente el sujeto que un
    atajo dejaria pasar.
    """
    profile = _admin(collection_ids=(), area_collection_ids={})

    with pytest.raises(ForbiddenError):
        rbac.authorize_scope(profile=profile, scope=_whole_area_scope(_MKT))


def test_the_general_set_is_the_union_of_the_per_area_sets(rbac: RbacService) -> None:
    """LA GUARDA CONTRA LAS DOS ORTOGRAFIAS DEL MISMO SCOPE.

    Si General leyera `collection_ids` y el area leyera el mapa, y el perfil
    trajera los dos poblados por caminos distintos, una consulta General podria
    conceder lo que la consulta por area filtra. Aca se compara la salida de
    los DOS caminos de `authorize_scope` entre si, con 2 areas y 3 colecciones,
    en vez de cada uno contra un literal: con un area sola la igualdad se
    cumple aunque uno de los dos este mal.
    """
    profile = _member(
        collection_ids=(_TEC_P, _TEC_R, _MKT_C),
        area_collection_ids={_TEC: (_TEC_P, _TEC_R), _MKT: (_MKT_C,)},
    )

    general = rbac.authorize_scope(profile=profile, scope=ConversationScope.general())
    per_area = tuple(
        cid
        for area in (_TEC, _MKT)
        for cid in rbac.authorize_scope(profile=profile, scope=_whole_area_scope(area))
    )

    # Non-vacuity: dos tuplas vacias serian iguales sin probar nada.
    assert len(general) == 3
    assert set(general) == set(per_area)


# --------------------------------------------------------------------------- #
# consulta-multi-area-coleccion, units 1.3 and 1.4 (design D3)                #
#                                                                             #
# Profile used below — Tecnologia with P and R (R classifies no collection),  #
# Marketing with C. Ventas is absent: no grant at all.                        #
# --------------------------------------------------------------------------- #

_VEN = "area-ventas"
_P = Sensitivity.PUBLICO_INTERNO
_R = Sensitivity.RESTRINGIDO
_C = Sensitivity.CONFIDENCIAL


def _multi_area_member() -> AccessProfile:
    return _member(
        collection_ids=(_MKT_C, _TEC_P),
        area_collection_ids={_TEC: (_TEC_P,), _MKT: (_MKT_C,)},
        folder_collection_ids={(_TEC, _P): (_TEC_P,), (_TEC, _R): (), (_MKT, _C): (_MKT_C,)},
    )


def _whole(area_id: str) -> ScopeEntry:
    return ScopeEntry(area_id=area_id, sensitivities=None)


def _folders(area_id: str, *sensitivities: Sensitivity) -> ScopeEntry:
    return ScopeEntry(area_id=area_id, sensitivities=frozenset(sensitivities))


# ---- 1.3: the INITIAL selection is authorized whole, or refused whole ----- #


@pytest.mark.parametrize(
    "entries",
    [
        (_whole(_VEN), _whole(_TEC), _whole(_MKT)),  # foreign entry FIRST
        (_whole(_TEC), _whole(_MKT), _whole(_VEN)),  # foreign entry LAST
        (_whole(_TEC), _whole(_VEN), _whole(_MKT)),  # and in the middle
    ],
    ids=["first", "last", "middle"],
)
def test_authorize_scope_rejects_one_unauthorized_entry_in_any_position(
    rbac: RbacService, entries: tuple[ScopeEntry, ...]
) -> None:
    """Unit variant of ``test_one_unauthorized_entry_rejects_the_whole_initial_selection``.

    P3: ONE foreign entry rejects the whole query, never a silent intersection.
    First AND last position: an implementation iterating ``[1:]`` or ``[:-1]``
    passes whichever single position a test happened to use.
    """
    with pytest.raises(ForbiddenError) as excinfo:
        rbac.authorize_scope(
            profile=_multi_area_member(), scope=ConversationScope.selection(entries)
        )
    assert str(excinfo.value) == "Forbidden"
    assert not isinstance(excinfo.value, ScopeRevokedError), (
        "an initial-selection refusal is the GENERIC 403, never the revocation type"
    )


def test_authorize_scope_rejects_an_ungranted_folder_inside_a_granted_area(
    rbac: RbacService,
) -> None:
    """Unit variant of ``test_an_ungranted_folder_inside_a_granted_area_rejects_the_whole_selection``.

    ``[TEC:{P,C}]`` with ``(TEC, C)`` not granted is 403 — never an answer that
    uses only ``P``. ``TEC`` itself IS granted, so a check at area granularity
    would wrongly accept it.
    """
    with pytest.raises(ForbiddenError):
        rbac.authorize_scope(
            profile=_multi_area_member(),
            scope=ConversationScope.selection((_folders(_TEC, _P, _C),)),
        )


def test_authorize_scope_returns_the_ordered_union_of_a_fully_authorized_selection(
    rbac: RbacService,
) -> None:
    """Positive control: a mixed selection resolves to exactly its folders.

    ``[MKT:{C}, TEC:toda]`` resolves to ``MKT/C`` plus every enabled TEC folder,
    sorted and unique regardless of entry order.
    """
    resolved = rbac.authorize_scope(
        profile=_multi_area_member(),
        scope=ConversationScope.selection((_folders(_MKT, _C), _whole(_TEC))),
    )

    assert resolved == (_MKT_C, _TEC_P)


def test_authorize_scope_explicit_folders_resolve_to_only_those_folders(
    rbac: RbacService,
) -> None:
    """``[TEC:{R}]`` is a granted folder with no collection: authorized, EMPTY.

    Triangulates the whole-area ``()`` case below at folder granularity: absent
    and empty are not collapsed here either.
    """
    profile = _multi_area_member()

    only_r = ConversationScope.selection((_folders(_TEC, _R),))
    p_and_r = ConversationScope.selection((_folders(_TEC, _P, _R),))
    assert rbac.authorize_scope(profile=profile, scope=only_r) == ()
    assert rbac.authorize_scope(profile=profile, scope=p_and_r) == (_TEC_P,)


def test_authorize_scope_a_whole_area_with_an_empty_set_is_authorized_and_empty(
    rbac: RbacService,
) -> None:
    """``[A:toda]`` where ``A`` maps to ``()``: 200 with 0 chunks, never 403."""
    profile = _member(collection_ids=(), area_collection_ids={_TEC: ()})
    scope = ConversationScope.selection((_whole(_TEC),))

    assert rbac.authorize_scope(profile=profile, scope=scope) == ()


# ---- 1.4: the PERSISTED selection is re-authorized on each follow-up ------ #


def test_reauthorize_a_fully_available_selection_has_no_notice(rbac: RbacService) -> None:
    result = rbac.reauthorize_persisted_scope(
        profile=_multi_area_member(),
        scope=ConversationScope.selection((_whole(_TEC), _folders(_MKT, _C))),
    )

    assert result.collection_ids == (_MKT_C, _TEC_P)
    assert result.unavailable_folder_count == 0
    assert result.unavailable_area_count == 0
    assert result.is_degraded is False


def test_reauthorize_a_partial_selection_reduces_the_set_and_counts_what_is_missing(
    rbac: RbacService,
) -> None:
    """P4: answer with what is left, and COUNT the rest (folders and areas apart).

    ``[TEC:{P,C}, VEN:toda, MKT:{C}]``: ``(TEC, C)`` is gone (1 folder) and
    Ventas has no grant (1 area). What remains is ``TEC/P`` and ``MKT/C``.
    """
    result = rbac.reauthorize_persisted_scope(
        profile=_multi_area_member(),
        scope=ConversationScope.selection(
            (_folders(_TEC, _P, _C), _whole(_VEN), _folders(_MKT, _C))
        ),
    )

    assert result.collection_ids == (_MKT_C, _TEC_P)
    assert result.unavailable_folder_count == 1
    assert result.unavailable_area_count == 1
    assert result.is_degraded is True


def test_reauthorize_two_lost_folders_count_two_not_one(rbac: RbacService) -> None:
    """Triangulation of the count: a boolean dressed as a number would say 1."""
    result = rbac.reauthorize_persisted_scope(
        profile=_multi_area_member(),
        scope=ConversationScope.selection(
            (_folders(_TEC, _P, _C), _folders(_MKT, _P, _C), _whole(_VEN), _whole("area-x"))
        ),
    )

    assert result.unavailable_folder_count == 2
    assert result.unavailable_area_count == 2
    assert result.collection_ids == (_MKT_C, _TEC_P)


def test_reauthorize_counts_lost_folders_not_entries_that_lost_any(rbac: RbacService) -> None:
    """ONE entry losing TWO folders counts 2: the count is folders, not entries.

    ``test_reauthorize_two_lost_folders_count_two_not_one`` loses one folder in
    each of two entries, where "folders lost" and "entries that lost any" are
    both 2. Here ``MKT:{P,R,C}`` loses ``P`` and ``R`` (only ``C`` is granted)
    and ``TEC:{P}`` loses nothing: folders lost = 2, entries that lost any = 1.
    """
    result = rbac.reauthorize_persisted_scope(
        profile=_multi_area_member(),
        scope=ConversationScope.selection((_folders(_MKT, _P, _R, _C), _folders(_TEC, _P))),
    )

    assert result.unavailable_folder_count == 2
    assert result.unavailable_area_count == 0
    assert result.collection_ids == (_MKT_C, _TEC_P)
    assert result.is_degraded is True


def test_reauthorize_with_nothing_available_raises_scope_revoked(rbac: RbacService) -> None:
    """No part left: the TYPED refusal, not an empty 200 that looks valid."""
    with pytest.raises(ScopeRevokedError):
        rbac.reauthorize_persisted_scope(
            profile=_multi_area_member(),
            scope=ConversationScope.selection((_folders(_TEC, _C), _whole(_VEN))),
        )


def test_scope_revoked_error_is_a_forbidden_error() -> None:
    """Fail-closed if its dedicated handler were ever missing: still a 403."""
    assert issubclass(ScopeRevokedError, ForbiddenError)


def test_reauthorize_general_with_an_empty_set_is_ok_without_notice(rbac: RbacService) -> None:
    """General never degrades, never warns, and an empty set is still 200 (§5.3)."""
    empty = rbac.reauthorize_persisted_scope(
        profile=_member(collection_ids=(), area_collection_ids={}),
        scope=ConversationScope.general(),
    )
    assert empty.collection_ids == ()
    assert empty.is_degraded is False

    general = rbac.reauthorize_persisted_scope(
        profile=_multi_area_member(), scope=ConversationScope.general()
    )
    assert general.collection_ids == (_MKT_C, _TEC_P)
    assert general.is_degraded is False


def test_reauthorize_absent_area_is_unavailable_but_an_empty_area_is_available(
    rbac: RbacService,
) -> None:
    """Absent is not ``()``: a whole area mapped to ``()`` is AVAILABLE with 0 chunks.

    The pair is what an ``if not profile.area_collection_ids.get(area)`` breaks:
    it would count the empty area as revoked and raise instead of answering.
    """
    profile = _member(collection_ids=(), area_collection_ids={_TEC: ()})

    available = rbac.reauthorize_persisted_scope(
        profile=profile, scope=ConversationScope.selection((_whole(_TEC),))
    )
    assert available.collection_ids == ()
    assert available.is_degraded is False

    with pytest.raises(ScopeRevokedError):
        rbac.reauthorize_persisted_scope(
            profile=profile, scope=ConversationScope.selection((_whole(_MKT),))
        )


def test_a_granted_folder_without_a_collection_is_available_not_revoked(
    rbac: RbacService,
) -> None:
    """Spec (unit, service): ``[TEC:{R}]`` with ``(TEC, R)`` granted but empty.

    200 with 0 chunks and no notice — never the revocation refusal.
    """
    result = rbac.reauthorize_persisted_scope(
        profile=_multi_area_member(),
        scope=ConversationScope.selection((_folders(_TEC, _R),)),
    )

    assert result.collection_ids == ()
    assert result.unavailable_folder_count == 0
    assert result.is_degraded is False


def test_a_reduction_inside_a_whole_area_entry_is_not_a_degradation(rbac: RbacService) -> None:
    """P2: a whole area that lost SOME folders still resolves dynamically, no notice."""
    profile = _member(
        collection_ids=(_TEC_P,),
        area_collection_ids={_TEC: (_TEC_P,)},
        folder_collection_ids={(_TEC, _P): (_TEC_P,)},
    )

    result = rbac.reauthorize_persisted_scope(
        profile=profile, scope=ConversationScope.selection((_whole(_TEC),))
    )

    assert result.collection_ids == (_TEC_P,)
    assert result.is_degraded is False


def test_entry_availability_reports_each_entry_for_the_detail(rbac: RbacService) -> None:
    """The per-entry helper D10 reuses for ``scope.entries[].available``.

    Same rules as the re-authorization, entry by entry and in order: an explicit
    entry with at least one folder left is available; one with none is not; a
    whole area is available iff the area is in the map.
    """
    profile = _multi_area_member()
    entries = (_folders(_TEC, _P, _C), _folders(_MKT, _P), _whole(_VEN), _whole(_TEC))

    availability = [rbac.entry_availability(profile=profile, entry=e) for e in entries]

    assert [a.available for a in availability] == [True, False, False, True]
    assert [a.collection_ids for a in availability] == [(_TEC_P,), (), (), (_TEC_P,)]
    assert [a.unavailable_folder_count for a in availability] == [1, 1, 0, 0]
    assert [a.area_unavailable for a in availability] == [False, False, True, False]
