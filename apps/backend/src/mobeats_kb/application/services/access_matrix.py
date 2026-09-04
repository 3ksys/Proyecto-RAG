"""Carga de la matriz de roles/permisos y su traduccion a filas sembrables.

Spec: level-access-grants
  §grants-de-contenido-dispersos-por-sujeto-area-sensibilidad
  §el-admin-es-un-sujeto-de-la-misma-tabla-de-grants
Fuente: ``docs/requirements/matriz-roles-permisos-por-area-tekiio-v1.0.0.json``.

DISPERSA, NO DENSA — Y EL CONTEO ES LA PRUEBA
-----------------------------------------------
La matriz tiene 729 celdas y **85** en ``true``. Este modulo emite UNA fila por
celda concedida y CERO por celda negada. Escribir las 729 seria materializar el
modelo denso que el diseño rechaza, y el costo no es espacio: con filas
``false`` presentes, "ausencia de fila" deja de significar "sin acceso" y el
resolver necesitaria distinguir "no hay fila" de "hay fila y dice que no". Dos
representaciones del mismo hecho es como se produce una que se olvida de
actualizar.

SIN RELLENO HACIA ABAJO
------------------------
``P``/``R``/``C`` son booleanos independientes: el propio JSON lo declara
(``semantics.hierarchical: false``, "Do not fill down") y 25 de sus 85 accesos
otorgan ``R`` y/o ``C`` SIN ``P``. Este modulo NO deriva nada; copia.

PURO: NI ARCHIVOS NI BASE DE DATOS
------------------------------------
``load_matrix_grants`` recibe el payload YA parseado y ``seed_statements``
devuelve ``(sql, params)`` sin ejecutarlos. Quien lee el archivo y quien abre la
transaccion es el script (``scripts/seed_access_matrix.py``), que vive en la
capa que puede hacer I/O. Asi la traduccion —que es donde estan los 85— se
testea sin contenedor y se vuelve a testear con el.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from mobeats_kb.domain.value_objects.access import (
    ADMIN_PERMISSION_KEYS,
    PLATFORM_PERMISSION_KEYS,
    SENSITIVITY_BY_MATRIX_CODE,
    Sensitivity,
)

#: Ruta del JSON de origen, relativa a la raiz del repositorio. Vive aca y no en
#: el script para que el test pueda nombrarla sin duplicar el literal — dos
#: copias de una ruta divergen en cuanto alguien mueve el archivo.
MATRIX_JSON_RELATIVE_PATH = "docs/requirements/matriz-roles-permisos-por-area-tekiio-v1.0.0.json"

#: Los 3 Niveles fijos de toda area (§3). El nombre del nivel en el JSON es
#: ``"Nivel N"``; el numero es la identidad estable y el nombre se deriva de el.
_LEVEL_NUMBERS = (1, 2, 3)


@dataclass(frozen=True, slots=True)
class MatrixGrant:
    """Una celda CONCEDIDA de la matriz, todavia en el vocabulario del documento.

    Se conservan los NOMBRES (no ids) a proposito: la traduccion a ids depende
    de que area y nivel se acaben de crear, y mezclar las dos cosas haria que
    esta parte —la que tiene los 85— no se pudiera testear sin base de datos.
    """

    subject_area_name: str
    subject_level_name: str
    target_area_name: str
    matrix_code: str

    @property
    def sensitivity(self) -> Sensitivity:
        return SENSITIVITY_BY_MATRIX_CODE[self.matrix_code]


def load_matrix_grants(payload: Mapping[str, Any]) -> tuple[MatrixGrant, ...]:
    """Traducir el JSON de la matriz a las celdas CONCEDIDAS, sin derivar ninguna.

    Args:
        payload: el documento ya parseado.

    Returns:
        Una tupla con exactamente una entrada por celda en ``true``. Para la
        matriz vigente son 85; el numero no se afirma aca —lo afirma el test,
        que es quien puede compararlo contra el documento— pero la propiedad
        que lo produce si: no hay ninguna rama que agregue una celda que el
        documento no tenga en ``true``.
    """
    grants: list[MatrixGrant] = []
    for entry in payload["grants"]:
        subject_area = str(entry["area"])
        subject_level = str(entry["level"])
        for target_area, cell in entry["access"].items():
            for code in SENSITIVITY_BY_MATRIX_CODE:
                if cell.get(code):
                    grants.append(
                        MatrixGrant(
                            subject_area_name=subject_area,
                            subject_level_name=subject_level,
                            target_area_name=str(target_area),
                            matrix_code=code,
                        )
                    )
    return tuple(grants)


def _deterministic_id(org_id: str, *parts: str) -> str:
    """Un UUID v5 derivado de la org y del nombre — la clave de la idempotencia.

    Con ids aleatorios, correr la semilla dos veces crearia un segundo juego de
    areas con los mismos nombres (el UNIQUE es por nombre, asi que el INSERT
    fallaria) o duplicaria grants (cuyo unico indice mira ids). Derivarlos
    vuelve la re-ejecucion un ``ON CONFLICT DO NOTHING`` sobre las MISMAS filas,
    que es lo que "idempotente" tiene que significar para que un operador pueda
    reintentar sin pensar.
    """
    return str(uuid.uuid5(uuid.UUID(org_id), "|".join(parts)))


def seed_statements(
    *, payload: Mapping[str, Any], org_id: str
) -> Iterator[tuple[str, dict[str, Any]]]:
    """Emitir ``(sql, params)`` para sembrar la configuracion inicial de una org.

    El orden es el de dependencia de FK: areas, luego niveles y carpetas, luego
    los grants. Todo con ``ON CONFLICT DO NOTHING`` sobre ids derivados, asi que
    una segunda corrida no escribe nada.

    LOS 5 DE PLATAFORMA VIENEN CONCEDIDOS, Y EL DEFAULT NO SALE DE LA MATRIZ
    --------------------------------------------------------------------------
    La matriz —la unica fuente que el cliente entrego— no trae este eje: son 27
    filas x 27 columnas de Area x Nivel x Sensibilidad y ninguna celda habla de
    los 5. Aca decia que por eso quedaban en cero, "fail-closed y reversible".
    El spec resolvio la decision al reves y este parrafo se reescribio con ella:
    **el default es los 5 concedidos a TODO Nivel**, y el Admin los quita.

    El fundamento es que ninguno de los 5 expande lo que alguien puede LEER —la
    lectura la gobierna sola la matriz de sensibilidad—, asi que concederlos
    amplio NO reabre el fail-open del auto-aprovisionamiento que este mismo
    cambio cerro. Incluido ``compartir_conversaciones``, el que parece riesgoso:
    UC-R3 lo acota a coincidencia EXACTA de Area+Nivel, o sea que el receptor ya
    alcanzaba ese contenido por sus propios grants.

    Sembrar en cero, en cambio, no es "el default seguro": deja a todo Miembro
    en solo lectura —sin crear proyectos, sin compartir, sin gestionar sus
    fuentes, sin marcar no relevante y sin ver consumo—, y un default que apaga
    todo no es una configuracion, es una capability apagada.

    Los 6 permisos de ADMINISTRACION se siembran aparte y solo para el sujeto
    Admin, porque §6.4 los declara "por default todos activados" y otorgarle uno
    a un Nivel seria una escalada de privilegios.
    """
    grants = load_matrix_grants(payload)
    area_names: Sequence[str] = [str(name) for name in payload["areas"]]

    area_ids = {name: _deterministic_id(org_id, "area", name) for name in area_names}

    for name in area_names:
        yield (
            "INSERT INTO areas (id, org_id, name) VALUES (:id, :org, :name) "
            "ON CONFLICT (org_id, name) DO NOTHING",
            {"id": area_ids[name], "org": org_id, "name": name},
        )

    level_ids: dict[tuple[str, int], str] = {}
    for name in area_names:
        for number in _LEVEL_NUMBERS:
            level_id = _deterministic_id(org_id, "level", name, str(number))
            level_ids[(name, number)] = level_id
            yield (
                "INSERT INTO area_levels (id, org_id, area_id, level_number) "
                "VALUES (:id, :org, :area, :number) "
                "ON CONFLICT (org_id, area_id, level_number) DO NOTHING",
                {
                    "id": level_id,
                    "org": org_id,
                    "area": area_ids[name],
                    "number": number,
                },
            )
        # Las 3 carpetas fijas nacen SIN VINCULAR a Drive, que
        # `areas-folders-levels` declara estado valido y no de error.
        for sensitivity in Sensitivity:
            yield (
                "INSERT INTO collections (id, org_id, name, area_id, sensitivity) "
                "VALUES (:id, :org, :name, :area, :sensitivity) "
                "ON CONFLICT (id) DO NOTHING",
                {
                    "id": _deterministic_id(org_id, "collection", name, sensitivity.value),
                    "org": org_id,
                    "name": f"{name} — {sensitivity.value}",
                    "area": area_ids[name],
                    "sensitivity": sensitivity.value,
                },
            )

    for grant in grants:
        number = _level_number(grant.subject_level_name)
        yield (
            "INSERT INTO level_area_access "
            "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
            "VALUES (:id, :org, 'level', :level, :area, :sensitivity) "
            "ON CONFLICT (id) DO NOTHING",
            {
                "id": _deterministic_id(
                    org_id,
                    "grant",
                    grant.subject_area_name,
                    grant.subject_level_name,
                    grant.target_area_name,
                    grant.matrix_code,
                ),
                "org": org_id,
                "level": level_ids[(grant.subject_area_name, number)],
                "area": area_ids[grant.target_area_name],
                "sensitivity": grant.sensitivity.value,
            },
        )

    # Los 5 de plataforma, a TODO Nivel de TODA area (ver el docstring). El
    # recorrido es el producto completo y NO la lista de grants de contenido: un
    # Nivel sin ninguna celda concedida en la matriz igual tiene que poder crear
    # proyectos y ver su consumo, porque estos 5 no gobiernan la lectura.
    for name in area_names:
        for number in _LEVEL_NUMBERS:
            for permission_key in PLATFORM_PERMISSION_KEYS:
                yield (
                    "INSERT INTO platform_permission_grants "
                    "(id, org_id, subject_kind, subject_level_id, permission_key) "
                    "VALUES (:id, :org, 'level', :level, :key) "
                    "ON CONFLICT (id) DO NOTHING",
                    {
                        "id": _deterministic_id(
                            org_id, "level-permission", name, str(number), permission_key
                        ),
                        "org": org_id,
                        "level": level_ids[(name, number)],
                        "key": permission_key,
                    },
                )

    # El Admin es un sujeto de la MISMA tabla, no un `if es_admin: ver_todo`
    # (§7.2). Sin estas filas los checkboxes de la pantalla de Admin no
    # tendrian consumidor real y serian decorativos — el riesgo R2.
    for name in area_names:
        for sensitivity in Sensitivity:
            yield (
                "INSERT INTO level_area_access "
                "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
                "VALUES (:id, :org, 'admin', NULL, :area, :sensitivity) "
                "ON CONFLICT (id) DO NOTHING",
                {
                    "id": _deterministic_id(org_id, "admin-grant", name, sensitivity.value),
                    "org": org_id,
                    "area": area_ids[name],
                    "sensitivity": sensitivity.value,
                },
            )

    for permission_key in ADMIN_PERMISSION_KEYS:
        yield (
            "INSERT INTO platform_permission_grants "
            "(id, org_id, subject_kind, subject_level_id, permission_key) "
            "VALUES (:id, :org, 'admin', NULL, :key) "
            "ON CONFLICT (id) DO NOTHING",
            {
                "id": _deterministic_id(org_id, "admin-permission", permission_key),
                "org": org_id,
                "key": permission_key,
            },
        )


def _level_number(level_name: str) -> int:
    """``"Nivel 2"`` -> ``2``. Un nombre fuera del catalogo es un ERROR, no un skip.

    Saltear la fila dejaria una semilla con MENOS de 85 grants y ningun mensaje:
    el conteo del test fallaria sin decir cual celda se perdio. Fallar aca
    nombra el valor exacto.
    """
    for number in _LEVEL_NUMBERS:
        if level_name.strip().casefold() == f"nivel {number}":
            return number
    raise ValueError(f"nivel desconocido en la matriz: {level_name!r}")
