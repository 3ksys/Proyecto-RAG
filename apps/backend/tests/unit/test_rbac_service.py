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

from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.domain.exceptions import ForbiddenError
from mobeats_kb.domain.value_objects.access import (
    ADMIN_PERMISSION_KEYS,
    MINIMUM_ADMIN_PERMISSION_KEY,
)
from mobeats_kb.ports.identity_port import AccessProfile

_COL_A = "col-A"
_COL_B = "col-B"


@pytest.fixture
def rbac() -> RbacService:
    return RbacService()


def _member(
    *,
    collection_ids: tuple[str, ...] = (_COL_A,),
    platform_permissions: tuple[str, ...] = (),
) -> AccessProfile:
    """Un sujeto Area+Nivel: ``is_admin=False``, con su conjunto y sus permisos."""
    return AccessProfile(
        is_admin=False,
        collection_ids=collection_ids,
        platform_permissions=platform_permissions,
    )


def _admin(
    *,
    collection_ids: tuple[str, ...] = (_COL_A,),
    admin_permissions: tuple[str, ...] = ADMIN_PERMISSION_KEYS,
) -> AccessProfile:
    """El sujeto Admin. Sus permisos de administracion van sembrados por default."""
    return AccessProfile(
        is_admin=True,
        collection_ids=collection_ids,
        admin_permissions=admin_permissions,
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
