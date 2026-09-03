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

from mobeats_kb.application.services.access_resolution import (
    AreaSensitivityGrant,
    ClassifiedCollection,
    resolve_access,
    resolve_admin_permissions,
    resolve_platform_permissions,
)
from mobeats_kb.domain.value_objects.access import (
    ADMIN_PERMISSION_KEYS,
    MINIMUM_ADMIN_PERMISSION_KEY,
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
