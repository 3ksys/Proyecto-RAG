"""Clasificar una coleccion que ya existe: la remediacion del corpus invisible.

Spec: level-access-grants §grants-de-contenido-dispersos-por-sujeto-area-sensibilidad
Spec: areas-folders-levels §area-con-tres-carpetas-y-tres-niveles-creados-automaticamente

EL AGUJERO QUE ESTE MODULO TAPA
---------------------------------
``collections.sensitivity`` nace ``NULL`` y sin backfill (la Migracion 2 lo
declara a proposito: un ``DEFAULT`` clasificaria en silencio, que es el
fail-open que el cambio cierra en el otro extremo). El resolver descarta toda
coleccion sin clasificar. Y **ningun endpoint escribe esa columna**: el unico
escritor de ``sensitivity`` en todo ``src/`` y ``scripts/`` es el ``INSERT`` de
la semilla, que crea colecciones NUEVAS y nunca actualiza las existentes.

Resultado: aplicar el eje de sensibilidad sobre un entorno que ya tenia
colecciones y fuentes deja ese corpus inalcanzable **para siempre**, y sin
ningun camino de vuelta por producto.

POR QUE UN SCRIPT Y NO UN ENDPOINT (ni un paso suelto de runbook)
------------------------------------------------------------------
1. **Un endpoint falsifica un MUST vivo.** ``areas-folders-levels
   §area-con-tres-carpetas-y-tres-niveles-creados-automaticamente`` exige que
   "cambiar su sensibilidad via API" sea *rechazado con un error explicito*.
   Agregar la escritura a la superficie HTTP contradice el requirement, y el
   requirement tiene razon: las 3 carpetas de un area son fijas, no un campo
   editable.
2. **Un paso de runbook con SQL crudo es la peor version de la misma
   operacion.** ``sensitivity`` decide quien ve que; un ``UPDATE`` a mano sin
   la guarda de abajo puede DEGRADAR una carpeta ``Confidencial`` a ``Publico
   interno`` y publicarle el corpus a la organizacion entera, y no deja rastro
   ni test. Ademas la version ingenua choca con
   ``collections_area_sensitivity_uq``, y el arreglo "obvio" de un operador
   apurado —dropear el indice— destruye la biyeccion ``(area, sensibilidad)``
   sobre la que se apoya todo el modelo.
3. **Un script es el nivel de privilegio correcto y ya tiene precedente.**
   ``seed_access_matrix.py`` y ``bootstrap_admin.py`` escriben exactamente esta
   clase de estado (quien puede ver que) y son scripts por la misma razon:
   exigen una cadena de conexion de operador, se auditan, se testean y no
   quedan expuestos a un token de sesion.

LO QUE LA SENTENCIA NO PUEDE HACER, Y NO ES UNA OMISION
---------------------------------------------------------
- **No puede reclasificar.** El ``WHERE`` lleva ``sensitivity IS NULL``. Sin
  eso, "no hay endpoint que cambie la sensibilidad" seria una propiedad de la
  superficie HTTP y no del sistema.
- **No puede cruzar organizaciones.** ``org_id`` viaja en el ``WHERE``, no solo
  en el GUC: el script corre como owner, y el owner sortea RLS en toda tabla sin
  ``FORCE``.
- **No puede adoptar una carpeta que ya existe.**
  ``collections_area_sensitivity_uq`` es ``UNIQUE (org_id, area_id,
  sensitivity) WHERE sensitivity IS NOT NULL``, y la semilla crea las 3 carpetas
  de cada area. En un area ya sembrada el par esta tomado y la base rechaza la
  operacion. **Ahi la remediacion deja de ser clasificar y pasa a ser mover
  contenido entre carpetas con permisos distintos**, que es una decision humana
  y no un flag — el script se niega y lo dice, en vez de adivinar.

Puro, sin I/O: el script arma la conexion y ejecuta. La division es la misma que
``access_matrix.py``/``seed_access_matrix.py``, y la sostiene
``test_collection_classification_is_pure_without_io``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from mobeats_kb.domain.value_objects.access import (
    SENSITIVITY_BY_MATRIX_CODE,
    Sensitivity,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

#: Todo lo que un operador puede tipear. Los dos vocabularios conviven porque
#: el operador tiene los dos delante: la matriz de origen habla ``P``/``R``/``C``
#: y la base habla los literales del DDL.
_ACCEPTED = ", ".join([*SENSITIVITY_BY_MATRIX_CODE, *(member.value for member in Sensitivity)])


def parse_sensitivity(raw: str) -> Sensitivity:
    """Traducir lo que el operador escribio a la sensibilidad del dominio.

    Falla en Python, ANTES de tocar la base, y el mensaje enumera lo aceptado.
    No es cosmetica: ``sensitivity`` decide quien ve que, y un valor que llega
    hasta el ``CHECK`` de la columna rebota con "violates check constraint",
    que le dice al operador que rompio algo pero no QUE tenia que escribir —
    y el intento siguiente es a ciegas sobre una operacion de privilegio.
    """
    candidate = raw.strip()
    code = candidate.upper()
    if code in SENSITIVITY_BY_MATRIX_CODE:
        return SENSITIVITY_BY_MATRIX_CODE[code]
    try:
        return Sensitivity(candidate.lower())
    except ValueError as exc:
        raise ValueError(
            f"sensibilidad desconocida: {raw!r}. Valores aceptados: {_ACCEPTED}."
        ) from exc


def report_statement(*, org_id: str) -> tuple[str, Mapping[str, object]]:
    """Las colecciones que el resolver DESCARTA, con el tamano de su contenido.

    El predicado es el complemento EXACTO del de
    ``identity_adapter._CLASSIFIED_COLLECTIONS_SQL`` (``sensitivity IS NOT NULL
    AND area_id IS NOT NULL``). Si divergieran, una coleccion clasificada pero
    sin area quedaria invisible en las dos puntas: inalcanzable para el resolver
    y ausente de la lista de lo que hay que arreglar.

    Ordenado por cantidad de fuentes descendente porque ese es el orden en que
    conviene decidir: la coleccion con mas contenido es la que mas dano hace
    mientras siga invisible.
    """
    return (
        "SELECT c.id, c.name, c.area_id, c.sensitivity, ("
        "  SELECT count(*) FROM sources s"
        "   WHERE s.org_id = c.org_id AND s.collection_id = c.id AND s.deleted_at IS NULL"
        ") AS source_count "
        "FROM collections c "
        "WHERE c.org_id = :org AND (c.sensitivity IS NULL OR c.area_id IS NULL) "
        "ORDER BY source_count DESC, c.name",
        {"org": org_id},
    )


def classification_statement(
    *,
    org_id: str,
    collection_id: str,
    area_id: str,
    sensitivity: Sensitivity,
) -> tuple[str, Mapping[str, object]]:
    """El ``UPDATE`` guardado. Cero filas = rechazado, y nunca a medias.

    Las tres guardas del ``WHERE`` son las tres cosas que esta operacion no
    puede hacer, y estan en la sentencia y no en el script a proposito: una
    validacion previa en Python es una carrera, y esta es una escritura de
    privilegio.

    ``RETURNING`` es lo que convierte "no paso nada" en un resultado
    observable; sin el, un ``UPDATE`` que no matcheo se ve identico a uno que
    funciono.
    """
    return (
        "UPDATE collections SET area_id = :area, sensitivity = :sensitivity "
        "WHERE id = :collection AND org_id = :org AND sensitivity IS NULL "
        "RETURNING id, name",
        {
            "org": org_id,
            "collection": collection_id,
            "area": area_id,
            "sensitivity": sensitivity.value,
        },
    )


def diagnosis_statement(*, org_id: str, collection_id: str) -> tuple[str, Mapping[str, object]]:
    """El estado actual de la fila, para explicar un rechazo.

    Cero filas actualizadas tiene tres causas —no existe, es de otra
    organizacion, ya esta clasificada— y las tres producen el MISMO resultado
    vacio. Sin esta lectura el operador ve ``0 rows`` y no sabe si tipeo mal el
    identificador o si acaba de intentar una reclasificacion.
    """
    return (
        "SELECT id, name, area_id, sensitivity FROM collections "
        "WHERE id = :collection AND org_id = :org",
        {"org": org_id, "collection": collection_id},
    )
