"""Unit: el resolver unico de accesos (unidad 2a.3). Funcion pura, sin I/O.

Spec: level-access-grants §grants-de-contenido-dispersos-por-sujeto-area-sensibilidad
Spec: identity-provisioning §resolucion-de-permisos-a-tres-niveles-mas-especifico-gana
      (MODIFIED por este cambio: las concesiones se UNEN, nunca compiten)
Design: `design.md` D4 ("sin escalera de especificidad") y el diagrama
      "una funcion, dos consumidores".

LA PROPIEDAD QUE MAS IMPORTA Y POR QUE
---------------------------------------
``P``/``R``/``C`` son booleanos INDEPENDIENTES, no una jerarquia. El JSON de la
matriz lo declara (``semantics.hierarchical: false``, "Do not fill down") y la
propia matriz lo prueba: 25 de sus 85 accesos otorgan ``R`` y/o ``C`` SIN ``P``.
Un resolver que rellene hacia abajo regala acceso que el cliente no pidio, y el
sintoma no es un error: es un chunk de mas en una respuesta.

El resolver reemplaza a ``permission_resolution.resolve_effective_grants``, cuya
regla era most-specific-wins. Esa regla no se simplifica: se RETIRA, porque no
existe un orden entre sensibilidades que permita decir cual gana.
"""

from __future__ import annotations

import ast
import pathlib

import pytest

from mobeats_kb.application.services.access_resolution import (
    AreaSensitivityGrant,
    ClassifiedCollection,
    is_permission_granted,
    resolve_access,
    resolve_admin_permissions,
    resolve_platform_permissions,
)
from mobeats_kb.domain.value_objects.access import (
    ADMIN_PERMISSION_KEYS,
    MINIMUM_ADMIN_PERMISSION_KEY,
    PLATFORM_PERMISSION_KEYS,
    Sensitivity,
)

_TEC = "area-tecnologia"
_MKT = "area-marketing"

P = Sensitivity.PUBLICO_INTERNO
R = Sensitivity.RESTRINGIDO
C = Sensitivity.CONFIDENCIAL


def _collections() -> tuple[ClassifiedCollection, ...]:
    """Las 3 carpetas fijas de dos areas. ``(area, sensibilidad)`` es biyectivo."""
    return tuple(
        ClassifiedCollection(collection_id=f"{area}:{sens.value}", area_id=area, sensitivity=sens)
        for area in (_TEC, _MKT)
        for sens in Sensitivity
    )


def test_sensitivity_grants_are_independent_not_hierarchical() -> None:
    """Spec: otorgar ``C`` sin ``P`` NO otorga ``P``.

    Es el caso real ARCOR/Nivel 1 de la matriz (``P=true, R=false, C=true``),
    que ademas prueba que la relacion no es monotona en ninguna direccion: no
    alcanza con "no rellenar hacia abajo", tampoco se puede rellenar hacia
    arriba.
    """
    resolved = resolve_access(
        grants=(AreaSensitivityGrant(area_id=_TEC, sensitivity=C),),
        collections=_collections(),
    )

    assert resolved.area_sensitivities == {_TEC: frozenset({C})}
    assert resolved.collection_ids == (f"{_TEC}:{C.value}",)
    assert f"{_TEC}:{P.value}" not in resolved.collection_ids
    assert f"{_TEC}:{R.value}" not in resolved.collection_ids


def test_overlapping_grants_are_unioned_not_ranked() -> None:
    """Spec (MODIFIED): dos concesiones sobre la misma area se UNEN, no compiten.

    Reemplaza a ``test_collection_scope_wins_over_org_scope_even_if_less_permissive``,
    cuyo sujeto —una escalera de especificidad— dejo de existir. Es el UNICO
    test que fija que pasa ante solapamiento; sin el, la implementacion puede
    elegir cualquier semantica y ninguna suite lo notaria.
    """
    resolved = resolve_access(
        grants=(
            AreaSensitivityGrant(area_id=_TEC, sensitivity=P),
            AreaSensitivityGrant(area_id=_TEC, sensitivity=C),
        ),
        collections=_collections(),
    )

    assert resolved.area_sensitivities == {_TEC: frozenset({P, C})}
    assert set(resolved.collection_ids) == {f"{_TEC}:{P.value}", f"{_TEC}:{C.value}"}


def test_user_without_grants_resolves_to_an_empty_set() -> None:
    """Spec (MODIFIED): sin ninguna concesion, el conjunto resuelto es VACIO.

    Reemplaza e invierte a ``test_org_grant_covers_all_org_collections_...``.
    Es la contraparte directa del fail-open que 2a.6 cierra: mientras el default
    fuera un grant de alcance ``org``, ESTE conjunto era "todas las colecciones
    del org, incluidas las que aun no existen".
    """
    resolved = resolve_access(grants=(), collections=_collections())

    assert resolved.collection_ids == ()
    assert resolved.area_sensitivities == {}


def test_missing_grant_row_means_no_access() -> None:
    """Spec: la ausencia de fila es "sin acceso", no "sin restriccion"."""
    resolved = resolve_access(
        grants=(AreaSensitivityGrant(area_id=_TEC, sensitivity=R),),
        collections=_collections(),
    )

    assert _MKT not in resolved.area_sensitivities
    assert not [cid for cid in resolved.collection_ids if cid.startswith(_MKT)]


def test_area_grant_expands_to_its_collections() -> None:
    """Spec: la expansion de un area a sus colecciones SOBREVIVE al cambio de modelo.

    Lo que cambia es el payload —de un rol a una sensibilidad—, no el
    mecanismo. Es el unico pedazo del resolver viejo que el nuevo conserva.
    """
    resolved = resolve_access(
        grants=(
            AreaSensitivityGrant(area_id=_TEC, sensitivity=P),
            AreaSensitivityGrant(area_id=_TEC, sensitivity=R),
            AreaSensitivityGrant(area_id=_TEC, sensitivity=C),
        ),
        collections=_collections(),
    )

    assert set(resolved.collection_ids) == {
        f"{_TEC}:{P.value}",
        f"{_TEC}:{R.value}",
        f"{_TEC}:{C.value}",
    }


def test_a_grant_without_a_matching_collection_expands_to_nothing() -> None:
    """Una carpeta sin crear no es un error: el area simplemente no aporta ids.

    ``areas-folders-levels`` declara que una carpeta sin vincular es estado
    VALIDO y que otorgar acceso sobre ella MUST ser posible sin advertencia.
    El acceso sigue apareciendo en ``area_sensitivities`` —la UI tiene que
    dibujar el checkbox tildado— pero no aporta ninguna coleccion al filtro.
    """
    resolved = resolve_access(
        grants=(AreaSensitivityGrant(area_id="area-sin-carpetas", sensitivity=P),),
        collections=_collections(),
    )

    assert resolved.area_sensitivities == {"area-sin-carpetas": frozenset({P})}
    assert resolved.collection_ids == ()
    # PRESENTE con ``()``, jamas AUSENTE. Es el lado PRODUCTOR de la distincion
    # que ``test_an_area_without_any_granted_sensitivity_is_absent_from_the_map``
    # verifica del lado consumidor, y hasta esta linea ningun test del modulo lo
    # cubria: cambiar ``{area: [] for area in granted}`` por un ``setdefault``
    # sobre ``collection.area_id`` en ``resolve_access`` dejaba el archivo entero
    # en verde y borraba el area del mapa. Con eso, "no tenes acceso a esta area"
    # y "tenes acceso y todavia no hay carpetas" pasan a ser indistinguibles
    # — justo la diferencia que el docstring de ``ResolvedAccess`` declara
    # normativa, y sobre la que el consumidor autoriza con ``in``.
    assert resolved.area_collection_ids == {"area-sin-carpetas": ()}


def test_scoping_to_one_area_does_not_widen_the_other_areas() -> None:
    """El scope de area filtra el conjunto; nunca lo amplia.

    Es la mitad de ``require_scope`` que este PR puede verificar sin el
    endpoint: filtrar por ``area_id`` MUST devolver un SUBCONJUNTO del
    resultado sin filtrar.
    """
    grants = (
        AreaSensitivityGrant(area_id=_TEC, sensitivity=P),
        AreaSensitivityGrant(area_id=_MKT, sensitivity=C),
    )
    everything = resolve_access(grants=grants, collections=_collections())
    only_tec = resolve_access(grants=grants, collections=_collections(), area_id=_TEC)

    assert set(only_tec.collection_ids) < set(everything.collection_ids)
    assert set(only_tec.collection_ids) == {f"{_TEC}:{P.value}"}
    assert only_tec.area_sensitivities == {_TEC: frozenset({P})}


def test_minimum_admin_permission_is_granted_even_with_no_rows() -> None:
    """Design D5: el minimo es una CONSTANTE del resolver, no una fila.

    El invariante del modelo es "ausencia de fila = sin acceso", asi que una
    fila que puede existir puede faltar — y si falta justo esa, el Admin se
    queda sin camino de vuelta a la pantalla de configuracion.
    """
    assert resolve_admin_permissions(granted_keys=(), is_admin=True) == (
        MINIMUM_ADMIN_PERMISSION_KEY,
    )

    everything = resolve_admin_permissions(granted_keys=ADMIN_PERMISSION_KEYS, is_admin=True)
    assert set(everything) == set(ADMIN_PERMISSION_KEYS)


def test_a_non_admin_gets_no_admin_permission_not_even_the_minimum() -> None:
    """El minimo es del ROL Admin. Un Miembro con la fila sembrada no lo hereda.

    Sin esta mitad, ``resolve_admin_permissions`` seria un "siempre devuelve el
    minimo" y la constante se convertiria en una escalada de privilegios.
    """
    assert resolve_admin_permissions(granted_keys=ADMIN_PERMISSION_KEYS, is_admin=False) == ()
    assert resolve_admin_permissions(granted_keys=(), is_admin=False) == ()


def test_admin_without_grants_retrieves_nothing() -> None:
    """spec level-access-grants Scenario: no existe un atajo que ignore los
    grants del Admin.

    "GIVEN un Admin al que se le borraron todas las filas de grant de
    contenido; WHEN consulta sobre cualquier area; THEN obtiene 0 chunks; AND
    NO obtiene acceso total por su condicion de administrador."

    ``resolve_access`` -- the single function that decides what content ANY
    subject retrieves -- takes NO ``is_admin`` parameter at all. That absence
    is asserted below by signature inspection, which is a STRONGER guarantee
    than calling it once with empty grants and checking the result: a future
    "if is_admin: return every collection" branch would have to ADD a
    parameter this test would catch changing, not merely produce a result
    this one instance happens to still pass.

    The behavioural half still matters on its own: an Admin whose content
    grant rows were all deleted resolves like ANY OTHER subject with an empty
    grant set -- zero collections -- over collections that DO exist and DO
    carry content an Admin with grants could otherwise reach.
    """
    import inspect

    signature = inspect.signature(resolve_access)
    assert "is_admin" not in signature.parameters, (
        "resolve_access must not accept is_admin -- adding one would be exactly "
        "the shortcut this scenario forbids ('no obtiene acceso total por su "
        "condicion de administrador')"
    )

    resolved = resolve_access(grants=(), collections=_collections())

    assert resolved.collection_ids == (), (
        f"an Admin subject with no grant rows MUST retrieve zero chunks, got "
        f"{resolved.collection_ids!r} over a fixture that has {len(_collections())} "
        f"classified collections"
    )
    assert resolved.area_sensitivities == {}
    assert resolved.area_collection_ids == {}


def test_permission_resolution_is_pure_without_io() -> None:
    """El resolver no importa NADA de infraestructura — verificado sobre el AST.

    ``lint-imports`` ya tiene el contrato "Domain/application/ports/rag are
    pure", pero corre en otro gate y con otro alcance. Este test mira el modulo
    concreto y falla en la suite dirigida, que es donde alguien esta editando
    cuando introduce el import. Los dos son baratos y ninguno reemplaza al
    otro.
    """
    module_path = (
        pathlib.Path(__file__).resolve().parents[3]
        / "src"
        / "mobeats_kb"
        / "application"
        / "services"
        / "access_resolution.py"
    )
    tree = ast.parse(module_path.read_text(encoding="utf-8"))

    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])

    forbidden = {
        "sqlalchemy",
        "asyncpg",
        "httpx",
        "redis",
        "opensearchpy",
        "boto3",
        "botocore",
        "os",
        "socket",
        "pathlib",
        "requests",
    }
    assert not (imported & forbidden), (
        f"el resolver importa infraestructura: {imported & forbidden}"
    )
    assert not any(name.startswith("mobeats_kb.infrastructure") for name in imported)


def test_platform_permissions_ignore_a_key_outside_the_catalog() -> None:
    """Una clave desconocida NO viaja al frontend.

    El caso real es un permiso retirado cuya fila sobrevive, o una clave
    tipeada a mano por un script de configuracion. Dejarla pasar la convertiria
    en un permiso que el backend no gatea y el frontend no sabe dibujar: un
    control sin consumidor, que es como se produce un checkbox decorativo.
    """
    resolved = resolve_platform_permissions(
        granted_keys=("crear_proyectos", "ver_consumo", "permiso_que_no_existe")
    )

    assert resolved == ("crear_proyectos", "ver_consumo")


def test_an_admin_permission_granted_to_a_level_is_not_a_platform_permission() -> None:
    """Los dos ejes no se mezclan: §6.4 lo declara escalada de privilegios.

    Sembrar ``configurar_roles_y_permisos`` en las filas de un Nivel MUST ser
    inerte del lado del resolver, no solo rechazado por la API. Dos defensas,
    porque la API se puede saltear con una escritura directa a la base.
    """
    assert resolve_platform_permissions(granted_keys=ADMIN_PERMISSION_KEYS) == ()


# --------------------------------------------------------------------------- #
# rbac-authorization §autorizacion-por-sujeto-y-permiso-nombrado (PR2b, 2b.1)  #
#                                                                              #
# La decision de autorizacion es `(sujeto, permiso nombrado) -> bool`. Cuatro   #
# propiedades normativas, y las cuatro tienen su test: dispersa y fail-closed,  #
# sin jerarquia, sujetos DISJUNTOS, y logica pura.                              #
# --------------------------------------------------------------------------- #


def test_subject_without_grant_row_is_forbidden() -> None:
    """Ausencia de fila = denegado. Reescribe `test_role_none_all_actions_forbidden`.

    Es el UNICO de los 6 tests de la matriz retirada cuya propiedad sobrevive
    intacta, y el delta de `rbac-authorization` dice que MUST NOT perderse: el
    fail-closed ante ausencia. Antes lo expresaba `Role.NONE` con su set de
    permisos vacio; ahora lo expresa la ausencia de la clave en la tupla.
    """
    assert not is_permission_granted(
        permission="compartir_conversaciones",
        platform_permissions=(),
        admin_permissions=(),
        is_admin=False,
    )


def test_named_permissions_do_not_imply_each_other() -> None:
    """Ningun permiso implica otro: no hay orden entre ellos que permita derivar.

    La matriz vieja era monotona (`org_admin` contenia a `viewer`), asi que
    otorgar el tier alto concedia los bajos. Aca los 5 son booleanos
    independientes: con UNO concedido, los otros 4 MUST dar `false`.
    """
    granted = ("compartir_conversaciones",)
    assert is_permission_granted(
        permission="compartir_conversaciones",
        platform_permissions=granted,
        admin_permissions=(),
        is_admin=False,
    )
    others = [key for key in PLATFORM_PERMISSION_KEYS if key != "compartir_conversaciones"]
    assert len(others) == 4, "el catalogo de plataforma son 5; si cambio, este test miente"
    for key in others:
        assert not is_permission_granted(
            permission=key,
            platform_permissions=granted,
            admin_permissions=(),
            is_admin=False,
        ), f"{key} no tiene fila y se concedio de todas formas"


@pytest.mark.parametrize("permission", PLATFORM_PERMISSION_KEYS)
def test_every_platform_permission_has_a_negative_case(permission: str) -> None:
    """Cada clave de ``PLATFORM_PERMISSION_KEYS`` tiene su propio caso negativo.

    Parametrizado sobre la TUPLA del catalogo, no sobre 5 claves escritas a
    mano: si manana aparece una sexta, este test la exige automaticamente en
    vez de quedarse callado por no conocerla. Cierra el item pendiente de
    ``areas-niveles-proyectos-mvp1`` — la variante de
    ``test_named_permissions_do_not_imply_each_other`` que faltaba
    generalizar.

    Para CADA clave: concedida SOLA da ``True`` para ella misma, y las otras
    N-1 (concedidas TAMBIEN, para que la ausencia de jerarquia se pruebe con
    las demas presentes, no ausentes) dan ``False`` para la clave bajo prueba.
    """
    others = tuple(k for k in PLATFORM_PERMISSION_KEYS if k != permission)
    assert is_permission_granted(
        permission=permission,
        platform_permissions=(permission,),
        admin_permissions=(),
        is_admin=False,
    ), f"{permission} concedido en solitario MUST dar True"
    assert not is_permission_granted(
        permission=permission,
        platform_permissions=others,
        admin_permissions=(),
        is_admin=False,
    ), f"{permission} SIN su propia fila (con las otras {len(others)} concedidas) MUST dar False"


def test_admin_subject_does_not_hold_member_platform_permissions() -> None:
    """Ejes DISJUNTOS: el sujeto Admin no obtiene un permiso de plataforma por serlo.

    §6.5.6 resolucion 2. El caso se construye con la tupla de plataforma POBLADA
    —el estado que la base no produce hoy, porque un Admin tiene `level_id NULL`
    y por lo tanto ninguna fila en `platform_permission_grants`— justamente para
    que la guarda se pruebe y no la satisfaga un accidente de los datos. Si
    manana un Admin gana un Nivel, o si alguien siembra la fila a mano, esta
    propiedad tiene que seguir en pie.

    Las dos claves nombradas son las dos que tienen una EXCEPCION local para el
    Admin (``rbac-authorization §autorizacion-por-sujeto-y-permiso-nombrado``):
    ``crear_proyectos`` en ``POST /personal-projects`` y ``ver_consumo`` en el
    campo ``usage``. Que el Admin pase esos dos puntos de decision MUST salir de
    sus predicados locales, nunca de esta funcion; si alguien mueve la excepcion
    aca, este test es el que se pone rojo.
    """
    for permission in ("crear_proyectos", "ver_consumo"):
        assert not is_permission_granted(
            permission=permission,
            platform_permissions=PLATFORM_PERMISSION_KEYS,
            admin_permissions=ADMIN_PERMISSION_KEYS,
            is_admin=True,
        ), f"el Admin MUST NOT obtener {permission} por serlo"


def test_admin_permission_cannot_be_granted_to_a_level() -> None:
    """La otra mitad de la disyuncion: un sujeto Area+Nivel no recibe uno de administracion.

    Citado por el delta de `level-access-grants` como el reemplazo de
    `test_project_manager_admin_forbidden`. La tupla de administracion viaja
    poblada a proposito, por la misma razon que el test de arriba: sin
    `is_admin`, la clave no alcanza.
    """
    assert not is_permission_granted(
        permission="configurar_roles_y_permisos",
        platform_permissions=(),
        admin_permissions=ADMIN_PERMISSION_KEYS,
        is_admin=False,
    )


def test_admin_subject_holds_every_admin_permission_by_default() -> None:
    """Hereda la intencion de `test_org_admin_all_actions_allowed`.

    Con los 6 sembrados, los 6 dan `true` para el sujeto Admin. Es el caso
    positivo que hace falsificable a los dos tests de disyuncion de arriba: sin
    el, "todo da false" los satisfaria a los tres.
    """
    for key in ADMIN_PERMISSION_KEYS:
        assert is_permission_granted(
            permission=key,
            platform_permissions=(),
            admin_permissions=ADMIN_PERMISSION_KEYS,
            is_admin=True,
        ), f"{key} esta sembrado para el Admin y se denego"


def test_an_unknown_permission_key_is_denied_not_ignored() -> None:
    """Una clave fuera de los dos catalogos MUST denegar, no caer en un default.

    El modo de falla que cierra: si el `if` de plataforma y el de administracion
    no cubren la clave, la funcion tiene que terminar en `False`. Una clave
    tipeada mal en un decorador de endpoint deja ese endpoint CERRADO, que es la
    direccion segura; abierto seria un endpoint sin autorizacion que ningun test
    de ruta detecta porque la ruta responde 200.
    """
    assert not is_permission_granted(
        permission="borrar_toda_la_organizacion",
        platform_permissions=("borrar_toda_la_organizacion",),
        admin_permissions=("borrar_toda_la_organizacion",),
        is_admin=True,
    )


@pytest.mark.parametrize("is_admin", [True, False])
@pytest.mark.parametrize("granted", [True, False])
@pytest.mark.parametrize(
    "permission",
    [*PLATFORM_PERMISSION_KEYS, *ADMIN_PERMISSION_KEYS],
)
def test_permission_matrix_is_fully_parametrized(
    permission: str, granted: bool, is_admin: bool
) -> None:
    """Reemplaza `test_parametrized_covers_all_matrix_combinations`.

    La matriz completa del delta: `(tipo de sujeto x permiso x presencia de
    concesion)` = 2 x 11 x 2 = 44 casos. El resultado esperado se DERIVA de las
    dos reglas (eje correcto + concesion presente), no de una tabla escrita a
    mano: una tabla literal de 44 filas se copia mal una vez y nadie lo nota.

    Ojo con lo que este test NO prueba: al derivar el esperado de la misma regla
    que el codigo implementa, no detecta un malentendido de la REGLA. Eso lo
    cubren los cuatro tests literales de arriba, que fijan casos concretos con
    su valor escrito a mano. Los dos hacen falta.
    """
    is_admin_key = permission in ADMIN_PERMISSION_KEYS
    keys = (permission,) if granted else ()
    result = is_permission_granted(
        permission=permission,
        platform_permissions=() if is_admin_key else keys,
        admin_permissions=keys if is_admin_key else (),
        is_admin=is_admin,
    )
    expected = granted and (is_admin_key == is_admin)
    assert result is expected, (
        f"permission={permission} granted={granted} is_admin={is_admin}: "
        f"esperaba {expected}, dio {result}"
    )


# ---------------------------------------------------------------------------
# PR3c, unidad 3.4/3.5 — el mapa POR AREA que el scope de consulta necesita
#
# `collection_ids` plano alcanza para el modo General (es su union exacta), y
# NO alcanza para una consulta a UN area: el consumidor tendria que decidir
# que colecciones pertenecen a esa area, y para eso volveria a leer
# `collections` — una SEGUNDA fuente de la misma verdad, que es exactamente la
# divergencia que este modulo existe para impedir (docstring "una funcion, dos
# consumidores"). Por eso el mapa sale del MISMO recorrido.
# ---------------------------------------------------------------------------


def test_area_collection_ids_maps_each_area_to_only_its_own_collections() -> None:
    """El scope de UN area MUST NOT incluir carpetas de otra area.

    Spec: general-query-scope §general-consulta-el-conjunto-derivado-de-los-grants
    (escenario "una consulta a un area concreta se limita a las carpetas
    habilitadas de esa area").
    """
    resolved = resolve_access(
        grants=(
            AreaSensitivityGrant(area_id=_TEC, sensitivity=P),
            AreaSensitivityGrant(area_id=_MKT, sensitivity=C),
        ),
        collections=_collections(),
    )

    assert resolved.area_collection_ids[_TEC] == (f"{_TEC}:{P.value}",)
    assert resolved.area_collection_ids[_MKT] == (f"{_MKT}:{C.value}",)


def test_area_collection_ids_union_equals_the_flat_collection_ids() -> None:
    """LA GUARDA ANTI-DIVERGENCIA, y la razon por la que el mapa no se calcula aparte.

    Las dos formas alimentan consumidores distintos —el mapa, la consulta a un
    area; la tupla plana, General— asi que si se calcularan por separado una
    podria conceder lo que la otra filtra, y el sintoma seria un chunk de mas
    en una respuesta, no un error. Con >1 area y >1 sensibilidad por area: con
    un area sola la igualdad se cumple incluso si el mapa se armara mal.
    """
    resolved = resolve_access(
        grants=(
            AreaSensitivityGrant(area_id=_TEC, sensitivity=P),
            AreaSensitivityGrant(area_id=_TEC, sensitivity=R),
            AreaSensitivityGrant(area_id=_MKT, sensitivity=C),
        ),
        collections=_collections(),
    )

    # Non-vacuity: una igualdad entre dos conjuntos vacios pasaria sin probar nada.
    assert len(resolved.collection_ids) == 3

    flat = set(resolved.collection_ids)
    mapped = {cid for ids in resolved.area_collection_ids.values() for cid in ids}
    assert mapped == flat


def test_an_area_without_any_granted_sensitivity_is_absent_from_the_map() -> None:
    """Ausencia, NO una entrada vacia (fail-closed, y disperso como el resto del modelo).

    Es la diferencia entre "esta area no te da nada" y "esta area existe en tu
    scope y hoy esta vacia": el consumidor autoriza con `in`, asi que una
    entrada vacia convertiria un 403 en un 200 con 0 chunks.
    """
    resolved = resolve_access(
        grants=(AreaSensitivityGrant(area_id=_TEC, sensitivity=P),),
        collections=_collections(),
    )

    assert _MKT not in resolved.area_collection_ids
    assert _TEC in resolved.area_collection_ids


def test_area_collection_ids_is_ordered_for_reproducibility() -> None:
    """Mismo compromiso que `collection_ids`: dos llamadas iguales, salida igual.

    Un conjunto sin orden convierte una asercion de igualdad en una loteria y
    un plan de consulta en algo no reproducible.
    """
    grants = (
        AreaSensitivityGrant(area_id=_TEC, sensitivity=C),
        AreaSensitivityGrant(area_id=_TEC, sensitivity=P),
        AreaSensitivityGrant(area_id=_TEC, sensitivity=R),
    )
    resolved = resolve_access(grants=grants, collections=_collections())

    assert resolved.area_collection_ids[_TEC] == tuple(sorted(resolved.area_collection_ids[_TEC]))
    assert len(resolved.area_collection_ids[_TEC]) == 3


# ---------------------------------------------------------------------------
# consulta-multi-area-coleccion, unit 1.2 (design D4): the PER-FOLDER map.
#
# An explicit folder entry ``[A:{C}]`` needs to know which collection is the
# folder ``(A, C)``. Deriving it in the consumer would re-read ``collections``:
# a second source of the same truth. So ``folder_collection_ids`` comes out of
# the SAME pass, and the two coarser maps are DERIVED from it.
# ---------------------------------------------------------------------------


def test_folder_collection_ids_has_a_key_only_for_granted_folders() -> None:
    """A key per GRANTED ``(area, sensitivity)``; an ungranted folder is ABSENT.

    Absent and empty mean different things (same contract as the area map):
    absent = "no grant on that folder" (the consumer refuses or degrades);
    present with ``()`` = granted but no classified collection (0 chunks).
    """
    collections = (
        ClassifiedCollection(collection_id="tec-p", area_id=_TEC, sensitivity=P),
        ClassifiedCollection(collection_id="tec-r", area_id=_TEC, sensitivity=R),
        ClassifiedCollection(collection_id="mkt-c", area_id=_MKT, sensitivity=C),
    )
    resolved = resolve_access(
        grants=(
            AreaSensitivityGrant(area_id=_TEC, sensitivity=P),
            # Granted, but no collection is classified as (TEC, C).
            AreaSensitivityGrant(area_id=_TEC, sensitivity=C),
            AreaSensitivityGrant(area_id=_MKT, sensitivity=C),
        ),
        collections=collections,
    )

    assert resolved.folder_collection_ids == {
        (_TEC, P): ("tec-p",),
        (_TEC, C): (),
        (_MKT, C): ("mkt-c",),
    }
    # (TEC, R) has a collection but NO grant: it must not appear at all.
    assert (_TEC, R) not in resolved.folder_collection_ids


def test_area_and_flat_collection_ids_are_derived_from_the_folder_map() -> None:
    """The three forms cannot disagree: the coarser two are unions of the finer one.

    Compared against the folder map itself, with >1 folder per area and >1
    area, so an implementation that computed one of them in parallel (and
    differently) is caught rather than coinciding by accident.
    """
    resolved = resolve_access(
        grants=(
            AreaSensitivityGrant(area_id=_TEC, sensitivity=P),
            AreaSensitivityGrant(area_id=_TEC, sensitivity=R),
            AreaSensitivityGrant(area_id=_MKT, sensitivity=C),
        ),
        collections=_collections(),
    )

    folders = resolved.folder_collection_ids
    assert len(folders) == 3  # non-vacuity
    for area in (_TEC, _MKT):
        from_folders = sorted(
            cid for (folder_area, _), ids in folders.items() if folder_area == area for cid in ids
        )
        assert list(resolved.area_collection_ids[area]) == from_folders
    assert set(resolved.area_collection_ids) == {area for area, _ in folders}
    assert list(resolved.collection_ids) == sorted(cid for ids in folders.values() for cid in ids)


def test_an_area_without_any_granted_sensitivity_has_no_folder_key_either() -> None:
    """Companion of ``test_an_area_without_any_granted_sensitivity_is_absent_from_the_map``.

    The area map and the folder map are the same fact at two granularities:
    an area absent from one MUST have no folder in the other.
    """
    resolved = resolve_access(
        grants=(AreaSensitivityGrant(area_id=_TEC, sensitivity=P),),
        collections=_collections(),
    )

    assert not [key for key in resolved.folder_collection_ids if key[0] == _MKT]
    assert (_TEC, P) in resolved.folder_collection_ids
