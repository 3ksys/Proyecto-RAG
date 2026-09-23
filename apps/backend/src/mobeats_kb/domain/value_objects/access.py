"""Catalogo unico del modelo de acceso MVP1: sensibilidades y ``permission_key``.

Spec: level-access-grants
  §cinco-permisos-de-plataforma-por-area-mas-nivel
  §seis-permisos-de-administracion-con-minimo-no-destildable
Reconciliacion spec/design: D9 y D10 (`openspec/changes/areas-niveles-proyectos-mvp1/tasks.md`).

Solo stdlib. Este modulo es la UNICA fuente de los literales; nadie los reescribe.

POR QUE UN MODULO Y NO TRES LITERALES REPETIDOS
------------------------------------------------
Los valores de ``Sensitivity`` aparecen en cuatro sitios con vidas distintas:
el CHECK de ``collections.sensitivity``, el CHECK de
``level_area_access.sensitivity``, el resolver de acceso y la semilla de la
matriz. Escritos cuatro veces, divergen; y la forma de la divergencia es la
peor posible — una fila que el CHECK acepta y el resolver ignora es acceso que
la UI dibuja y la consulta no aplica. Las migraciones NO pueden importar de
aca (una migracion es historia inmutable y debe seguir corriendo aunque el
codigo cambie), asi que su DDL repite los literales A PROPOSITO y este modulo
es lo que un test compara contra el catalogo del CHECK.

EL MINIMO DE ADMIN ES UNA CONSTANTE, NO UNA FILA (design D5)
--------------------------------------------------------------
``MINIMUM_ADMIN_PERMISSION_KEY`` pertenece a los 6, pero NUNCA se persiste
como grant destildable: el invariante del modelo es "ausencia de fila = sin
acceso", y una fila que puede existir puede faltar. Un Admin que se destilda
el acceso a la pantalla de configuracion deja el sistema sin camino de vuelta.
"""

from __future__ import annotations

import enum


class Sensitivity(enum.StrEnum):
    """Las 3 carpetas fijas de un area (D9).

    Los nombres de miembro son los literales del DDL, no las abreviaturas
    ``P``/``R``/``C`` del requerimiento: la abreviatura es el vocabulario de la
    matriz de origen y se traduce UNA vez, en la semilla.
    """

    PUBLICO_INTERNO = "publico_interno"
    RESTRINGIDO = "restringido"
    CONFIDENCIAL = "confidencial"


#: Traduccion de la abreviatura de la matriz al literal del DDL. Vive aca y no
#: en la semilla para que el sentido de ``P``/``R``/``C`` sea del dominio y no
#: de un script: el JSON de origen es un insumo, no la autoridad.
SENSITIVITY_BY_MATRIX_CODE: dict[str, Sensitivity] = {
    "P": Sensitivity.PUBLICO_INTERNO,
    "R": Sensitivity.RESTRINGIDO,
    "C": Sensitivity.CONFIDENCIAL,
}

#: Los 5 permisos configurables por Area+Nivel (§6.2, contradiccion 2 resuelta:
#: el Figma muestra 4 y falta ``gestionar_fuentes_propias``).
PLATFORM_PERMISSION_KEYS: tuple[str, ...] = (
    "crear_proyectos",
    "compartir_conversaciones",
    # Reservada sin efecto (admin-acceso-completo-y-shell D7): las fuentes son solo
    # del Admin y ninguna ruta la lee. Queda en el catalogo porque la semilla y la UI
    # la nombran.
    "gestionar_fuentes_propias",
    "marcar_no_relevante",
    "ver_consumo",
)

#: Los 6 permisos exclusivos del rol Admin (§6.4). El requerimiento los enumera
#: en prosa y cierra con "etc."; D10 exige fijarlos ANTES de sembrar, porque una
#: semilla escrita contra claves no fijadas es una semilla que hay que rehacer.
ADMIN_PERMISSION_KEYS: tuple[str, ...] = (
    "crear_editar_eliminar_areas",
    "vincular_carpetas_drive",
    "crear_editar_subareas",
    "configurar_roles_y_permisos",
    "crear_editar_desactivar_usuarios",
    "asignar_area_subarea_nivel",
)

#: El permiso minimo NO destildable: es el acceso a la pantalla de configuracion
#: de roles y permisos, o sea el unico camino de vuelta desde la UI. Pertenece a
#: los 6 (el escenario habla de "los otros 5"), pero el resolver lo concede
#: SIEMPRE a un Admin, exista o no su fila.
MINIMUM_ADMIN_PERMISSION_KEY = "configurar_roles_y_permisos"
