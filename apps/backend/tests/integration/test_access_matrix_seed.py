"""Integration: la semilla de la matriz de accesos (unidad 2a.5).

Spec: level-access-grants
  §grants-de-contenido-dispersos-por-sujeto-area-sensibilidad
  §el-admin-es-un-sujeto-de-la-misma-tabla-de-grants
Fuente: ``docs/requirements/matriz-roles-permisos-por-area-tekiio-v1.0.0.json``.

EL CONTEO ES NECESARIO Y NO ALCANZA
------------------------------------
La matriz tiene **85 accesos sobre 729 celdas**. Si la semilla escribiera 729
filas estaria materializando el modelo DENSO que el diseño rechaza — y el
sintoma no seria un error, seria ~88% de filas ``false`` inertes que hacen que
"ausencia de fila" deje de significar "sin acceso". Por eso el conteo se
asevera con un numero, no se mira a ojo.

Pero ``count(*) == 85`` no distingue "85 correctas" de "85 cualesquiera", y esa
distincion NO es teorica: dos defectos reales son biyecciones que dejan el
conteo intacto y no colisionan con ningun indice unico —invertir la traduccion
de ``"Nivel N"`` a numero, e intercambiar las abreviaturas ``R`` y ``C``— y los
dos sobrevivian a la suite entera. Por eso hay tambien una asercion de CONTENIDO
fila por fila (``test_seed_writes_the_exact_triples_the_matrix_declares`` y su
version con literales), y su oraculo NO importa la traduccion que vigila.

La otra mitad es la independencia: 25 celdas de la matriz otorgan ``R`` y/o
``C`` SIN ``P``. Un resolver o una semilla que rellene hacia abajo produce
exactamente 85 + esas 25 filas de mas, y regala acceso que el cliente no pidio.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from mobeats_kb.application.services.access_matrix import (
    MATRIX_JSON_RELATIVE_PATH,
    load_matrix_grants,
)
from mobeats_kb.domain.value_objects.access import Sensitivity
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"

#: `apps/backend/tests/integration/` -> raiz del repositorio.
_REPO_ROOT = Path(__file__).resolve().parents[4]

#: Los numeros que el spec fija. Escritos como literales a proposito: derivarlos
#: del propio JSON haria que el test pasara con cualquier JSON, incluido uno
#: truncado.
_EXPECTED_GRANTED_CELLS = 85
_EXPECTED_TOTAL_CELLS = 729
_EXPECTED_AREAS = 9
_EXPECTED_LEVELS_PER_AREA = 3
_EXPECTED_PLATFORM_PERMISSIONS = 5
_EXPECTED_ADMIN_PERMISSIONS = 6


@pytest.fixture(scope="module")
def pg_container() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())
        yield endpoint


@pytest.fixture
async def owner_conn(pg_container: PostgresEndpoint) -> AsyncIterator[AsyncConnection]:
    engine = create_async_engine(pg_container.owner_url(), poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


@pytest.fixture
def matrix_payload() -> dict[str, object]:
    path = _REPO_ROOT / MATRIX_JSON_RELATIVE_PATH
    assert path.is_file(), f"la matriz de origen no esta en {path}"
    payload: dict[str, object] = json.loads(path.read_text(encoding="utf-8"))
    return payload


async def _seed(conn: AsyncConnection, payload: dict[str, object]) -> str:
    """Sembrar una org nueva desde la matriz. Devuelve el ``org_id``."""
    from mobeats_kb.application.services.access_matrix import seed_statements

    org_id = str(uuid.uuid4())
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id})
    await conn.execute(
        sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n)"), {"id": org_id, "n": "Tekiio"}
    )
    for statement, params in seed_statements(payload=payload, org_id=org_id):
        await conn.execute(sa.text(statement), params)
    await conn.commit()
    return org_id


# --------------------------------------------------------------------------- #
# El loader puro: la traduccion de la matriz, sin base de datos               #
# --------------------------------------------------------------------------- #


def test_the_matrix_file_still_has_the_shape_the_seed_assumes(
    matrix_payload: dict[str, object],
) -> None:
    """El JSON de origen sigue teniendo 85 de 729 y declara que NO es jerarquico.

    Un control sobre el INSUMO, no sobre el codigo. Si alguien reemplaza la
    matriz por una version nueva, este test falla ANTES que el de la semilla y
    dice por que: el numero cambio en el documento, no se rompio la carga.
    """
    totals = matrix_payload["totals"]
    assert isinstance(totals, dict)
    assert totals["granted"] == _EXPECTED_GRANTED_CELLS
    assert totals["cells"] == _EXPECTED_TOTAL_CELLS

    semantics = matrix_payload["semantics"]
    assert isinstance(semantics, dict)
    assert semantics["hierarchical"] is False


def test_load_matrix_grants_skips_every_false_cell(matrix_payload: dict[str, object]) -> None:
    """El loader devuelve exactamente 85 concesiones, ninguna de una celda ``false``.

    Se recuenta contra el JSON crudo en vez de confiar en ``totals``: un loader
    que se saltara un area entera y un ``totals`` desactualizado se taparian
    mutuamente.
    """
    grants = load_matrix_grants(matrix_payload)
    assert len(grants) == _EXPECTED_GRANTED_CELLS

    raw_true = {
        (entry["area"], entry["level"], target, code)
        for entry in matrix_payload["grants"]  # type: ignore[union-attr]
        for target, cell in entry["access"].items()
        for code in ("P", "R", "C")
        if cell[code]
    }
    assert len(raw_true) == _EXPECTED_GRANTED_CELLS
    assert {
        (g.subject_area_name, g.subject_level_name, g.target_area_name, g.matrix_code)
        for g in grants
    } == raw_true


def test_the_matrix_grants_R_or_C_without_P_and_the_loader_preserves_it(
    matrix_payload: dict[str, object],
) -> None:
    """25 celdas otorgan ``R``/``C`` sin ``P``, y la carga no las "completa".

    Es la prueba directa de que ``P``/``R``/``C`` son booleanos independientes.
    Un loader que rellenara hacia abajo produciria 85 + 25 = 110 filas, y ese
    numero seria la unica evidencia visible del bug: la aplicacion andaria,
    simplemente devolviendo material que el cliente no autorizo.
    """
    grants = load_matrix_grants(matrix_payload)
    by_pair: dict[tuple[str, str, str], set[str]] = {}
    for grant in grants:
        key = (grant.subject_area_name, grant.subject_level_name, grant.target_area_name)
        by_pair.setdefault(key, set()).add(grant.matrix_code)

    without_p = [codes for codes in by_pair.values() if codes and "P" not in codes]
    assert len(without_p) == 25, f"se esperaban 25 pares con R/C y sin P, hay {len(without_p)}"


# --------------------------------------------------------------------------- #
# La semilla contra Postgres                                                   #
# --------------------------------------------------------------------------- #


async def test_seed_loads_only_granted_cells_from_matrix_json(
    owner_conn: AsyncConnection, matrix_payload: dict[str, object]
) -> None:
    """Spec: se insertan exactamente 85 filas de grant de contenido de Nivel.

    ``subject_kind = 'level'`` en el filtro NO es un detalle: el Admin es un
    sujeto de la MISMA tabla y aporta sus propias filas. Contar la tabla entera
    mezclaria dos requirements distintos y haria que agregar el default de
    Admin "rompiera" el conteo de la matriz.
    """
    org_id = await _seed(owner_conn, matrix_payload)
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
    )

    level_grants = (
        await owner_conn.execute(
            sa.text(
                "SELECT count(*) FROM level_area_access "
                "WHERE org_id = :o AND subject_kind = 'level'"
            ),
            {"o": org_id},
        )
    ).scalar_one()
    assert level_grants == _EXPECTED_GRANTED_CELLS

    # Estructura: 9 areas, cada una con 3 Niveles y sus 3 carpetas.
    areas = (
        await owner_conn.execute(
            sa.text("SELECT count(*) FROM areas WHERE org_id = :o"), {"o": org_id}
        )
    ).scalar_one()
    assert areas == _EXPECTED_AREAS

    levels = (
        await owner_conn.execute(
            sa.text("SELECT count(*) FROM area_levels WHERE org_id = :o"), {"o": org_id}
        )
    ).scalar_one()
    assert levels == _EXPECTED_AREAS * _EXPECTED_LEVELS_PER_AREA

    folders = (
        await owner_conn.execute(
            sa.text(
                "SELECT count(*) FROM collections WHERE org_id = :o AND sensitivity IS NOT NULL"
            ),
            {"o": org_id},
        )
    ).scalar_one()
    assert folders == _EXPECTED_AREAS * len(Sensitivity)


#: La traduccion abreviatura -> literal del DDL, escrita A MANO en el test.
#:
#: NO se importa ``SENSITIVITY_BY_MATRIX_CODE``: si el test leyera el mismo mapa
#: que la semilla, intercambiar ``"R"`` y ``"C"`` ahi cambiaria las DOS puntas a
#: la vez y el test seguiria verde. Un oraculo que comparte la funcion bajo
#: prueba no es un oraculo.
_SENSITIVITY_BY_CODE_IN_THE_DOCUMENT = {
    "P": "publico_interno",
    "R": "restringido",
    "C": "confidencial",
}

#: ``"Nivel 2"`` -> ``2``, tambien a mano y por la misma razon: ``_level_number``
#: es una de las dos funciones que este test existe para vigilar.
_LEVEL_NUMBER_IN_THE_DOCUMENT = {"Nivel 1": 1, "Nivel 2": 2, "Nivel 3": 3}


def _expected_triples(payload: dict[str, object]) -> set[tuple[str, int, str, str]]:
    """Las 85 celdas concedidas como ``(area sujeto, nivel, area destino, sensibilidad)``.

    Recorre el JSON CRUDO y traduce con los mapas locales de arriba. Es el lado
    "verdad" de la comparacion; el otro lado sale de la base.
    """
    triples: set[tuple[str, int, str, str]] = set()
    for entry in payload["grants"]:  # type: ignore[union-attr]
        subject_area = str(entry["area"])
        level_number = _LEVEL_NUMBER_IN_THE_DOCUMENT[str(entry["level"])]
        for target_area, cell in entry["access"].items():
            for code, sensitivity in _SENSITIVITY_BY_CODE_IN_THE_DOCUMENT.items():
                if cell[code]:
                    triples.add((subject_area, level_number, str(target_area), sensitivity))
    return triples


async def _actual_triples(conn: AsyncConnection, org_id: str) -> set[tuple[str, int, str, str]]:
    """Las filas de Nivel REALMENTE sembradas, resueltas a nombres y numeros.

    Los joins son lo que convierte esta asercion en una sobre CONTENIDO: sin
    ellos habria UUID opacos, y comparar UUID contra UUID no dice si el grant
    aterrizo en el Nivel correcto.
    """
    rows = (
        await conn.execute(
            sa.text(
                "SELECT sa.name AS subject_area, al.level_number AS level_number, "
                "       ta.name AS target_area, laa.sensitivity AS sensitivity "
                "FROM level_area_access laa "
                "JOIN area_levels al ON al.id = laa.subject_level_id "
                "JOIN areas sa ON sa.id = al.area_id "
                "JOIN areas ta ON ta.id = laa.area_id "
                "WHERE laa.org_id = :o AND laa.subject_kind = 'level'"
            ),
            {"o": org_id},
        )
    ).fetchall()
    return {
        (str(r.subject_area), int(r.level_number), str(r.target_area), str(r.sensitivity))
        for r in rows
    }


async def test_seed_writes_the_exact_triples_the_matrix_declares(
    owner_conn: AsyncConnection, matrix_payload: dict[str, object]
) -> None:
    """Spec: cada fila sembrada es la celda del documento, no una celda cualquiera.

    EL CONTEO NO ALCANZA, Y ESTO ES LO QUE FALTABA
    -----------------------------------------------
    ``count(*) == 85`` no distingue "85 correctas" de "85 cualesquiera". Dos
    bugs REALES son biyecciones que no mueven el conteo ni colisionan con
    ningun indice unico:

    * invertir ``_level_number`` (``return 4 - number``), con lo que los de
      Nivel 1 reciben el acceso de Nivel 3;
    * intercambiar ``"R"`` y ``"C"`` en ``SENSITIVITY_BY_MATRIX_CODE``, con lo
      que el material Confidencial viaja a quien solo tenia Restringido.

    Los dos sobrevivian a la suite entera. La igualdad de CONJUNTOS los mata a
    los dos, y ademas nombra en el diff exactamente que tripla se movio.
    """
    org_id = await _seed(owner_conn, matrix_payload)
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
    )

    expected = _expected_triples(matrix_payload)
    assert len(expected) == _EXPECTED_GRANTED_CELLS

    assert await _actual_triples(owner_conn, org_id) == expected


async def test_seed_places_concrete_matrix_triples_on_the_right_level_and_sensitivity(
    owner_conn: AsyncConnection, matrix_payload: dict[str, object]
) -> None:
    """Las mismas dos mutaciones, ancladas en literales del documento.

    El test de arriba deriva su expectativa del JSON; este la escribe A MANO.
    Los dos son necesarios: el derivado atrapa cualquier celda movida pero
    depende de que mi lectura del documento sea correcta, y el literal fija esa
    lectura contra el documento tal como se firmo.

    Cada anclaje viene con su ESPEJO AUSENTE, que es la mitad que discrimina:
    afirmar solo la presencia deja pasar una semilla que escriba de mas.
    """
    org_id = await _seed(owner_conn, matrix_payload)
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
    )
    actual = await _actual_triples(owner_conn, org_id)

    # ARCOR Nivel 1 alcanza ARCOR en Confidencial; ARCOR Nivel 3 NO. Un
    # `_level_number` invertido (4 - n) manda esta fila al Nivel 3.
    assert ("ARCOR", 1, "ARCOR", "confidencial") in actual
    assert ("ARCOR", 3, "ARCOR", "confidencial") not in actual

    # Y en la direccion contraria, para que la inversion no pueda "compensarse":
    # Service Delivery Management Nivel 3 alcanza Tecnologia en Confidencial,
    # su Nivel 1 no.
    assert ("Service Delivery Management", 3, "Tecnología", "confidencial") in actual
    assert ("Service Delivery Management", 1, "Tecnología", "confidencial") not in actual

    # Tecnologia Nivel 1 alcanza Service Delivery Management en RESTRINGIDO y no
    # en Confidencial. Intercambiar "R" y "C" invierte exactamente este par.
    assert ("Tecnología", 1, "Service Delivery Management", "restringido") in actual
    assert ("Tecnología", 1, "Service Delivery Management", "confidencial") not in actual


async def test_seed_gives_the_admin_every_area_in_the_three_sensitivities(
    owner_conn: AsyncConnection, matrix_payload: dict[str, object]
) -> None:
    """Spec §6.5.6: por default el Admin llega a todas las areas en P/R/C.

    Y como filas de la MISMA tabla, no como un atajo en codigo: sin filas, los
    checkboxes de la pantalla de Admin no tendrian consumidor real y serian
    decorativos (riesgo R2).
    """
    org_id = await _seed(owner_conn, matrix_payload)
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
    )

    admin_grants = (
        await owner_conn.execute(
            sa.text(
                "SELECT count(*) FROM level_area_access "
                "WHERE org_id = :o AND subject_kind = 'admin' AND subject_level_id IS NULL"
            ),
            {"o": org_id},
        )
    ).scalar_one()
    assert admin_grants == _EXPECTED_AREAS * len(Sensitivity)


async def test_seeding_twice_does_not_duplicate_anything(
    owner_conn: AsyncConnection, matrix_payload: dict[str, object]
) -> None:
    """La semilla es IDEMPOTENTE: correrla dos veces deja los mismos conteos.

    Un script de configuracion inicial se corre mas de una vez por definicion
    —un despliegue reintenta, un operador duda— y la mitad de las veces el
    sintoma de la no-idempotencia no es un error sino filas duplicadas que
    ningun indice unico atrapa.
    """
    org_id = await _seed(owner_conn, matrix_payload)

    from mobeats_kb.application.services.access_matrix import seed_statements

    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
    )
    for statement, params in seed_statements(payload=matrix_payload, org_id=org_id):
        await owner_conn.execute(sa.text(statement), params)
    await owner_conn.commit()

    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
    )
    counts = {
        table: (
            await owner_conn.execute(
                sa.text(f"SELECT count(*) FROM {table} WHERE org_id = :o"),  # noqa: S608
                {"o": org_id},
            )
        ).scalar_one()
        for table in ("areas", "area_levels", "level_area_access", "platform_permission_grants")
    }
    assert counts["areas"] == _EXPECTED_AREAS
    assert counts["area_levels"] == _EXPECTED_AREAS * _EXPECTED_LEVELS_PER_AREA
    assert counts["level_area_access"] == _EXPECTED_GRANTED_CELLS + _EXPECTED_AREAS * len(
        Sensitivity
    )
    # Los 5 de plataforma por Nivel mas los 6 de administracion del sujeto Admin.
    #
    # Como el id es DERIVADO, la segunda corrida reinserta la MISMA clave
    # primaria, asi que sin `ON CONFLICT (id) DO NOTHING` no duplica: revienta.
    # Medido por mutacion —quitando esa clausula, este test muere con
    # `duplicate key value violates unique constraint
    # "platform_permission_grants_pkey"`— y se anota aca porque el modo de falla
    # que uno espera de la no-idempotencia (filas de mas, en silencio) NO es el
    # que ocurre: ese seria el de ids aleatorios, que es justamente lo que
    # `_deterministic_id` existe para no hacer.
    assert counts["platform_permission_grants"] == (
        _EXPECTED_AREAS * _EXPECTED_LEVELS_PER_AREA * _EXPECTED_PLATFORM_PERMISSIONS
        + _EXPECTED_ADMIN_PERMISSIONS
    )


# --------------------------------------------------------------------------- #
# Los 5 permisos de plataforma: el default es CONCEDIDOS a todo Nivel          #
# --------------------------------------------------------------------------- #

#: Los 5 de la tabla del requirement, escritos A MANO.
#:
#: NO se importa ``PLATFORM_PERMISSION_KEYS``: si el oraculo leyera la misma
#: tupla que la semilla recorre, renombrar o perder una clave cambiaria las DOS
#: puntas a la vez y el test seguiria verde. Es el mismo argumento que sostiene
#: ``_SENSITIVITY_BY_CODE_IN_THE_DOCUMENT`` mas arriba.
_PLATFORM_PERMISSIONS_IN_THE_DOCUMENT = frozenset(
    {
        "crear_proyectos",
        "compartir_conversaciones",
        "gestionar_fuentes_propias",
        "marcar_no_relevante",
        "ver_consumo",
    }
)

#: Uno cualquiera de los 6 de administracion. Aparece SOLO en la mitad negativa:
#: otorgarlo a un Nivel seria la escalada de privilegios que §6.4 prohibe.
_AN_ADMIN_PERMISSION_IN_THE_DOCUMENT = "configurar_roles_y_permisos"

#: El Nivel concreto sobre el que se prueba la revocacion. Literal y no derivado
#: del payload: un test que elige "el primer Nivel que haya" no dice cual fallo.
_REVOCATION_SUBJECT_AREA = "ARCOR"
_REVOCATION_SUBJECT_LEVEL = 1
_REVOKED_PERMISSION = "crear_proyectos"


async def _seeded_level_permissions(
    conn: AsyncConnection, org_id: str
) -> set[tuple[str, int, str]]:
    """Las filas de permiso de plataforma de sujeto Nivel, resueltas a nombres.

    Los joins son lo que vuelve esto una asercion de CONTENIDO. Contar filas no
    distinguiria "135 correctas" de "135 cualesquiera", y este repo ya pago ese
    defecto una vez en esta misma semilla.
    """
    rows = (
        await conn.execute(
            sa.text(
                "SELECT a.name AS area_name, al.level_number AS level_number, "
                "       ppg.permission_key AS permission_key "
                "FROM platform_permission_grants ppg "
                "JOIN area_levels al ON al.id = ppg.subject_level_id "
                "JOIN areas a ON a.id = al.area_id "
                "WHERE ppg.org_id = :o AND ppg.subject_kind = 'level'"
            ),
            {"o": org_id},
        )
    ).fetchall()
    return {(str(r.area_name), int(r.level_number), str(r.permission_key)) for r in rows}


async def test_a_freshly_seeded_level_is_granted_all_five_platform_permissions(
    owner_conn: AsyncConnection, matrix_payload: dict[str, object]
) -> None:
    """Spec: el default es los 5 concedidos a TODO Nivel, y el Admin los quita.

    POR QUE ES EL DEFAULT, Y NO CERO
    ---------------------------------
    Ninguno de los 5 expande lo que alguien puede LEER —la lectura la gobierna
    sola la matriz de sensibilidad—, asi que concederlos amplio no reabre
    ningun fail-open. Sembrar en cero, en cambio, deja a todo Miembro en solo
    lectura: sin crear proyectos, sin compartir, sin gestionar sus fuentes, sin
    marcar no relevante y sin ver consumo.

    LA ASERCION ES QUE CLAVES Y PARA QUE NIVEL, NO CUANTAS FILAS
    -------------------------------------------------------------
    ``count(*) == 135`` no distingue "135 correctas" de "135 cualesquiera": una
    semilla que le diera los 5 a un solo Nivel 27 veces, o que otorgara una
    clave de administracion, daria el mismo numero. La igualdad de conjuntos
    nombra en el diff exactamente que fila sobra o falta.
    """
    org_id = await _seed(owner_conn, matrix_payload)
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
    )

    area_names = [str(name) for name in matrix_payload["areas"]]  # type: ignore[union-attr]
    assert len(area_names) == _EXPECTED_AREAS

    expected = {
        (area, number, key)
        for area in area_names
        for number in (1, 2, 3)
        for key in _PLATFORM_PERMISSIONS_IN_THE_DOCUMENT
    }
    actual = await _seeded_level_permissions(owner_conn, org_id)
    assert actual == expected

    # Mitad negativa: ningun permiso de ADMINISTRACION aterriza en un Nivel.
    # La igualdad de arriba ya lo implica; explicito nombra el riesgo cuando
    # falla, que es escalada de privilegios y no "sobra una fila".
    assert not any(key == _AN_ADMIN_PERMISSION_IN_THE_DOCUMENT for _, _, key in actual)


async def test_revoking_one_platform_permission_leaves_the_other_four(
    owner_conn: AsyncConnection, matrix_payload: dict[str, object]
) -> None:
    """Control positivo del test de arriba, y no es redundante.

    Una semilla que concediera TODO a TODOS satisface al anterior igual que una
    correcta, y tampoco lo distinguiria un resolvedor que ignora las
    concesiones y contesta los 5 siempre. Sin este, el primero no puede fallar.

    Por eso la lectura pasa por ``resolve_platform_permissions``, que es la
    funcion que produce lo que viaja en ``/me``: si el resolver dejara de mirar
    sus argumentos, aca quedarian 5 donde el requirement pide 4.
    """
    from mobeats_kb.application.services.access_resolution import resolve_platform_permissions

    org_id = await _seed(owner_conn, matrix_payload)
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
    )

    level_id = (
        await owner_conn.execute(
            sa.text(
                "SELECT al.id FROM area_levels al JOIN areas a ON a.id = al.area_id "
                "WHERE al.org_id = :o AND a.name = :area AND al.level_number = :n"
            ),
            {"o": org_id, "area": _REVOCATION_SUBJECT_AREA, "n": _REVOCATION_SUBJECT_LEVEL},
        )
    ).scalar_one()

    # El Admin destilda UNO: revocar borra la fila, no la deja en ``false``
    # (la ausencia de fila es lo que significa "sin acceso" en este modelo).
    removed = (
        await owner_conn.execute(
            sa.text(
                "DELETE FROM platform_permission_grants "
                "WHERE org_id = :o AND subject_level_id = :lvl AND permission_key = :key"
            ),
            {"o": org_id, "lvl": level_id, "key": _REVOKED_PERMISSION},
        )
    ).rowcount
    assert removed == 1, "la semilla no habia concedido el permiso que se iba a revocar"
    await owner_conn.commit()

    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
    )
    granted_keys = [
        str(row.permission_key)
        for row in (
            await owner_conn.execute(
                sa.text(
                    "SELECT permission_key FROM platform_permission_grants "
                    "WHERE org_id = :o AND subject_kind = 'level' AND subject_level_id = :lvl"
                ),
                {"o": org_id, "lvl": level_id},
            )
        ).fetchall()
    ]
    resolved = resolve_platform_permissions(granted_keys=granted_keys)

    assert _REVOKED_PERMISSION not in resolved
    assert set(resolved) == _PLATFORM_PERMISSIONS_IN_THE_DOCUMENT - {_REVOKED_PERMISSION}

    # Y el Nivel 2 de la misma area sigue con los 5: destildar es por SUJETO, no
    # por organizacion. Sin esta mitad, un DELETE sin `subject_level_id` pasaria.
    sibling = await _seeded_level_permissions(owner_conn, org_id)
    assert {
        key for area, number, key in sibling if area == _REVOCATION_SUBJECT_AREA and number == 2
    } == _PLATFORM_PERMISSIONS_IN_THE_DOCUMENT
