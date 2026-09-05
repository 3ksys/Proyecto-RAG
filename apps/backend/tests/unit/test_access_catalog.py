"""Unit tests: el catalogo unico de sensibilidades y permission_key (unidad 2a.2).

Spec: level-access-grants
  §cinco-permisos-de-plataforma-por-area-mas-nivel
  §seis-permisos-de-administracion-con-minimo-no-destildable
Reconciliacion spec/design: D9 (los 3 literales de sensibilidad se fijan una sola
vez) y D10 (los 11 permission_key se fijan ANTES de sembrar).

POR QUE ESTE MODULO EXISTE Y POR QUE SE TESTEA
-----------------------------------------------
Los tres literales de sensibilidad viajan a CUATRO lugares — el CHECK de
``collections.sensitivity``, el CHECK de ``level_area_access.sensitivity``, el
resolver y la semilla — y un literal escrito cuatro veces es un literal que
diverge. El test que importa no es "existen las constantes" sino los DOS
conteos exactos: 5 de plataforma, 6 de administracion, y CERO interseccion.
Sin el conteo, agregar un permiso de administracion a la lista de plataforma
seria una escalada de privilegios que ningun gate ve.
"""

from __future__ import annotations

from mobeats_kb.domain.value_objects.access import (
    ADMIN_PERMISSION_KEYS,
    MINIMUM_ADMIN_PERMISSION_KEY,
    PLATFORM_PERMISSION_KEYS,
    Sensitivity,
)


def test_sensitivity_has_exactly_the_three_design_literals() -> None:
    """D9: los 3 literales son los del DDL, no las abreviaturas P/R/C del requerimiento."""
    assert [s.value for s in Sensitivity] == [
        "publico_interno",
        "restringido",
        "confidencial",
    ]


def test_level_exposes_exactly_five_platform_permissions() -> None:
    """Spec: el conjunto de claves de un Nivel es exactamente los 5 de la tabla.

    ``AND no aparece ningun permiso de administracion`` es la mitad que de
    verdad protege algo: otorgar un permiso de administracion a un Nivel es la
    escalada de privilegios que §6.4 declara resuelta.
    """
    assert PLATFORM_PERMISSION_KEYS == (
        "crear_proyectos",
        "compartir_conversaciones",
        "gestionar_fuentes_propias",
        "marcar_no_relevante",
        "ver_consumo",
    )
    assert len(PLATFORM_PERMISSION_KEYS) == 5
    assert set(PLATFORM_PERMISSION_KEYS).isdisjoint(ADMIN_PERMISSION_KEYS)


def test_admin_exposes_exactly_six_permissions_including_the_minimum() -> None:
    """Spec: 6 permisos de administracion, y el minimo es UNO de los 6, no un septimo.

    El escenario ``aun con todo lo demas destildado`` habla de "los otros 5",
    asi que el minimo pertenece al conjunto. Un septimo permiso invisible haria
    que el conteo de la pantalla y el del resolver no coincidieran.
    """
    assert ADMIN_PERMISSION_KEYS == (
        "crear_editar_eliminar_areas",
        "vincular_carpetas_drive",
        "crear_editar_subareas",
        "configurar_roles_y_permisos",
        "crear_editar_desactivar_usuarios",
        "asignar_area_subarea_nivel",
    )
    assert len(ADMIN_PERMISSION_KEYS) == 6
    assert MINIMUM_ADMIN_PERMISSION_KEY in ADMIN_PERMISSION_KEYS


def test_the_eleven_permission_keys_are_unique() -> None:
    """D10 fija ONCE claves. Una repetida colisionaria en ``ppg_*_uq`` sin decirlo."""
    all_keys = PLATFORM_PERMISSION_KEYS + ADMIN_PERMISSION_KEYS
    assert len(all_keys) == 11
    assert len(set(all_keys)) == 11
