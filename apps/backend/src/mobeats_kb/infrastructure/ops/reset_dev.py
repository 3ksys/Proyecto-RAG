"""Vaciado TOTAL de `dev` — Postgres + indice de OpenSearch + objetos de S3.

    python -m mobeats_kb.infrastructure.ops.reset_dev --help

QUE HACE, Y QUE NO
------------------
Deja `dev` sin ningun dato de producto NI de identidad: la organizacion, los
usuarios, las Areas, los Niveles, los accesos, las colecciones, las fuentes, los
chunks y las conversaciones. Lo que NO toca, a proposito:

* el ESQUEMA (queda en `head`),
* `alembic_version`,
* los roles del cluster (`mobeats_app`, `mobeats_identity`, `mobeats_reconciler`),
* las extensiones, los GRANT y las policies de RLS.

La siembra es un paso SEPARADO (`seed_tenant.py` + `seed_access_matrix.py`).
Estan separados porque el vaciado es irreversible y la siembra no: juntos, un
error de siembra obliga a repetir el vaciado.

POR QUE `TRUNCATE` Y NO OTRA COSA — LOS TRES CANDIDATOS, MEDIDOS
----------------------------------------------------------------
1. **`DELETE FROM ...` (lo que hacia el runbook archivado).** NO FUNCIONA, y
   falla en silencio. El rol que corre esto es el master de RDS, que es
   `rds_superuser` y **NO** superusuario real (ya lo dice
   `infra/secrets/50-seed-org-project.yaml`), asi que `FORCE ROW LEVEL
   SECURITY` lo filtra. Medido contra `pgvector/pgvector:pg16` con un rol
   NOSUPERUSER/NOBYPASSRLS dueno de las tablas: con una fila presente,
   `SELECT count(*) FROM sources` devuelve **0** y `DELETE FROM sources`
   reporta **DELETE 0**. Ningun error. La misma fila sigue ahi vista por el
   superusuario. (`tests/integration/test_reset_dev_wipe.py` lo fija.)

2. **`alembic downgrade base` + `upgrade head`.** Rechazado por tres razones
   independientes. (a) Hoy esta BLOQUEADO: el downgrade de `a4b5c6d7e8f9` se
   niega si existe alguna conversacion sin coleccion, que es *toda*
   conversacion — habria que borrarlas antes, o sea hacer parte del vaciado
   para poder vaciar. (b) Haria depender una operacion destructiva del camino
   de downgrade COMPLETO, que es la superficie menos ejercitada del repo, y
   varios downgrades declaran perdida de datos. (c) Bajar por debajo de
   `20260824_0002` toca el rol `mobeats_identity`, cuya password existe SOLO
   en el Secret de la app: recrearlo distinto deja la API sin arrancar.

3. **`DROP SCHEMA public CASCADE` + recrear + `upgrade head`.** Rechazado
   porque destruye justo lo caro de reponer: la extension `vector`, la ACL del
   schema `public` (PG15 cambio su dueno y su GRANT por default) y todo GRANT
   que no venga de una migracion. Lo que se pierda ahi no falla en el vaciado
   sino mucho despues, en runtime. Ademas reaplica la historia entera de
   migraciones, o sea que el vaciado tarda lo que tarda la historia. Su unica
   ventaja sobre `TRUNCATE` —limpiar drift de esquema— no es para lo que
   existe "vaciar dev".

`TRUNCATE`, en cambio: **las policies de RLS no se aplican a `TRUNCATE`**
(aplican a SELECT/INSERT/UPDATE/DELETE y a nada mas), es transaccional —un
fallo a mitad deja la base como estaba, verificado con un ROLLBACK— y no toca
roles, extensiones, GRANT ni `alembic_version`.

LA LISTA DE TABLAS SE DERIVA DEL CATALOGO, NO SE ESCRIBE A MANO
---------------------------------------------------------------
El runbook archivado rechazaba `CASCADE` con un argumento correcto: "borraria
filas de tablas que este runbook no enumero". La respuesta no es enumerar menos
sino enumerar TODO desde `pg_class`: si estan todas, `CASCADE` no tiene nada
que alcanzar por sorpresa, y una migracion futura no puede dejar una tabla
afuera por olvido. Una lista escrita a mano envejece; el catalogo no.

COMO SE CUENTA, Y COMO SE ESQUIVA EL `0` DE LA RLS
---------------------------------------------------
`SELECT count(*)` esta filtrado (medido arriba), asi que NO sirve como
inventario. Se usa `pg_class.reltuples` **despues de un `ANALYZE` dirigido**,
que es inmune a RLS. Dos detalles que costaron una medicion cada uno:

* `reltuples` vale **-1** en una tabla nunca analizada, asi que el `ANALYZE`
  no es opcional: sin el, el inventario reporta -1 y no 0.
* el `ANALYZE` va **con lista explicita de tablas**. Un `ANALYZE` pelado como
  dueno-no-superusuario emite ~68 `WARNING: permission denied to analyze
  "pg_..."` y ahoga el log del Job.

Se imprimen **las dos lecturas** —la estimada y la de `count(*)`— una al lado de
la otra. Cuando discrepan, ESA discrepancia es la senal de que la RLS esta
filtrando, y se dice en voz alta en vez de reportar "vacia".

S3: EL BUCKET TIENE VERSIONING
------------------------------
`infra/terraform/modules/data/s3.tf` crea el bucket raw con `versioning =
{ enabled = true }`. En un bucket versionado, `delete_object` NO borra: escribe
un **delete marker**. `list_objects_v2` pasa a devolver 0 objetos —parece
limpio— y los bytes siguen ahi, facturandose y recuperables. Por eso el purgado
enumera con `list_object_versions` y borra **por `VersionId`**, delete markers
incluidos, y despues RE-INVENTARIA: si queda algo, falla ruidosamente en vez de
declarar exito.

OPENSEARCH: SE DROPEA EL INDICE, NO SE VACIA
--------------------------------------------
`ensure_index` usa `indices.create(..., ignore=400)`, que sobre un indice
existente es un **no-op silencioso**: un mapping nuevo nunca se aplica. Vaciar
los documentos conserva el mapping viejo y arrastra el CRITICAL que documenta
`docs/setup/opensearch-index-mapping-drift-runbook.md`. Dropear el indice lo
elimina de raiz y la proxima ingesta lo recrea con el mapping vigente.

LA SUPERFICIE IAM: CADA LLAMADA, SU VERBO Y SU ACCION
------------------------------------------------------
Este modulo corre con `aws_iam_role.reset` (`infra/terraform/modules/iam`), un
rol de minimo privilegio. Tres corridas seguidas contra el cluster real murieron
de a un permiso por vez, cada una costando un pipeline completo, porque el verbo
que emite la libreria NO se deduce del nombre del metodo. Por eso la superficie
esta enumerada aca y FIJADA por un test que la observa ejecutando, no leyendola:
`tests/integration/test_reset_dev_wipe.py::test_a_full_run_only_issues_calls_the_reset_iam_policy_allows`.

==========================  ==================================  =========================
llamada                     verbo y ruta observados             accion IAM que se evalua
==========================  ==================================  =========================
`indices.exists`            ``HEAD /{index}``                   `es:ESHttpHead`
`cat.count`                 ``GET /_cat/count/{index}``         `es:ESHttpGet`
`indices.delete`            ``DELETE /{index}``                 `es:ESHttpDelete`
`list_object_versions`      ``GET /{bucket}?versions``          `s3:ListBucketVersions`
`delete_objects`            ``POST /{bucket}?delete``           `s3:DeleteObjectVersion`
==========================  ==================================  =========================

Las cinco filas salen de una corrida instrumentada contra contenedores
descartables (OpenSearch 2.13.0 y MinIO), no de la documentacion. Los dos
`s3:...` se evaluan asi porque cada entrada del `delete_objects` lleva
`VersionId` y porque `list_object_versions` NO es `ListBucket`.

Postgres no aparece: se autentica con usuario y password del Secret, no con IAM.

ORDEN DE EJECUCION: LOS DERIVADOS PRIMERO, LA FUENTE DE VERDAD AL FINAL
-----------------------------------------------------------------------
OpenSearch -> S3 -> Postgres. No hay transaccion que cruce los tres, asi que
importa en que estado queda una corrida cortada a la mitad. Con este orden, un
corte deja filas en Postgres apuntando a objetos que ya no estan: un estado
DETECTABLE y que se repara re-corriendo. El orden inverso deja Postgres vacio y
el indice lleno, que es exactamente la degradacion muda del runbook de arriba.
Las tres operaciones son idempotentes, asi que re-correr es la reparacion.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

import sqlalchemy as sa
from sqlalchemy.engine import make_url

from mobeats_kb.infrastructure.adapters.storage.s3_bucket_purge import (
    build_s3_client,
    purge_s3_bucket,
    s3_inventory,
)

if TYPE_CHECKING:  # pragma: no cover - solo para tipos
    from sqlalchemy.ext.asyncio import AsyncConnection

#: El unico entorno contra el que este modulo acepta correr. Se compara LITERAL
#: contra `global.env` del chart: `dev`. No se normaliza (ver `environment_refusal`).
ALLOWED_ENVIRONMENT = "dev"

#: Tablas que el vaciado NO toca. `alembic_version` es la unica: truncarla haria
#: que la migracion siguiente reaplicara la historia entera sobre un esquema que
#: ya esta en head.
PRESERVED_TABLES = frozenset({"alembic_version"})

#: Indice BM25 (mismo literal que `use_cases/backfill_search_index.DEFAULT_INDEX`).
DEFAULT_INDEX = "mobeats-kb-chunks"

# Codigos de salida, para que el Job de K8s los distinga en el log.
EXIT_OK = 0
EXIT_ERROR = 1
EXIT_REFUSED = 2
EXIT_UNCONFIRMED = 3


# --------------------------------------------------------------------------- #
# Tipos
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class PostgresTarget:
    """Host y base a los que apunta un DSN — el par que identifica el destino."""

    host: str
    database: str


@dataclass(frozen=True)
class TableInventory:
    """Las DOS lecturas de una tabla, deliberadamente sin promediar.

    ``estimated_rows`` sale de ``pg_class.reltuples`` tras un ``ANALYZE`` y es
    inmune a RLS; ``visible_rows`` sale de ``count(*)`` y esta filtrado. Se
    guardan por separado porque su DESACUERDO es informacion.
    """

    table: str
    estimated_rows: int
    visible_rows: int


# --------------------------------------------------------------------------- #
# Guardas puras
# --------------------------------------------------------------------------- #


def split_postgres_dsn(database_url: str) -> PostgresTarget:
    """Extraer host y base de un DSN, sin tocar la password.

    EL PARSER DE LA GUARDA MUST SER EL MISMO QUE EL DE LA CONEXION
    ---------------------------------------------------------------
    Esta funcion no existe para "parsear una URL bien": existe para decir a QUE
    destino se va a conectar `main()`, y `main()` disca con
    ``create_async_engine(args.database_url)``. Si la guarda usa un parser y el
    driver usa otro, la guarda valida un destino DISTINTO del que se toca —
    y esta es la capa 2 de la proteccion de un job que borra una base entera.
    Por eso se usa ``sqlalchemy.engine.make_url``, que es literalmente el
    parser del driver, y no ``urlparse``, que NO lo es.

    La version anterior usaba ``urlparse`` con este razonamiento: "no un split
    a mano, porque la password del master de RDS viene URL-encodeada (``%40`` y
    companhia)". Ese razonamiento era correcto CONTRA un split casero y seguia
    siendo insuficiente, porque el DSN de este Job **no viene encodeado**:
    `charts/mobeats-kb/templates/reset-wipe-job.yaml` interpola
    ``${PG_PASSWORD}`` crudo. Medido con `urlparse` sobre
    ``postgresql+asyncpg://owner:<pw>@<host>:5432/mobeats_kb``:

    ==========  =====================  ==================================
    password    ``hostname``           ``path``
    ==========  =====================  ==================================
    ``abc123``  host real              ``/mobeats_kb``
    ``ab#c``    ``owner``              ``''``  (el ``#`` abre un fragmento)
    ``ab?c``    ``owner``              ``''``  (el ``?`` abre un query)
    ``ab/c``    ``owner``              ``/c@host:5432/mobeats_kb``
    ==========  =====================  ==================================

    Las cuatro las parsea bien ``make_url``. Y el caso grave NO es el crash de
    las dos del medio: es ``ab/c``, que no lanza nada y devuelve ``owner`` como
    host, o sea que la guarda de entorno habria comparado —y podido aprobar—
    un host que no es aquel al que se conecta.

    Lo que esta funcion sigue SIN poder arreglar: un ``@`` sin encodear parte
    la authority en el lugar equivocado, y eso le pasa igual a ``make_url``.
    Ahi la guarda ve el mismo host roto que vera el driver y `postgres_refusal`
    se niega, que es el comportamiento correcto: falla cerrado.
    """
    url = make_url(database_url)
    database = url.database or ""
    if not database:
        raise ValueError(f"el DSN no nombra ninguna database: {url.drivername}://.../{database!r}")
    if not url.host:
        raise ValueError("el DSN no nombra ningun host")
    return PostgresTarget(host=url.host, database=database)


def environment_refusal(environment: str) -> str | None:
    """Capa 2 del guard de entorno: negarse a todo lo que no sea `dev` EXACTO.

    Sin normalizar ni recortar. Aceptar ``DEV`` o `` dev `` convertiria la
    guarda en una adivinanza sobre lo que el operador quiso decir; el valor que
    se compara es el literal de `global.env` en values-dev.yaml, y ese es `dev`.
    La capa 1 es la regla del CI: el job no existe fuera de la rama `dev`.
    """
    if environment == ALLOWED_ENVIRONMENT:
        return None
    return (
        f"ENTORNO NO PERMITIDO: {environment!r}. Este vaciado solo corre contra "
        f"{ALLOWED_ENVIRONMENT!r}, y la comparacion es literal (no se normaliza "
        "mayusculas ni espacios a proposito)."
    )


def postgres_refusal(
    *, dialed: PostgresTarget, expected: PostgresTarget, server_database: str
) -> str | None:
    """Verificar contra QUE base estamos parados, con dos hechos independientes.

    1. el host y la base del DSN que efectivamente se disco, contra los que el
       chart rendereo desde `externalPostgres` de values-dev.yaml;
    2. ``current_database()`` **reportado por el servidor**, que es el unico de
       los dos que no es circular.

    Lo que esto prueba: que nadie apunto el job a otro host o a otra base
    editando una variable. Lo que NO prueba: que ese host no sea un alias DNS
    hacia otro servidor. Para eso no hay chequeo barato, y decirlo es mas util
    que dar la impresion de que lo cubre.
    """
    if dialed.host != expected.host:
        return (
            f"HOST INESPERADO: el DSN apunta a {dialed.host!r} y el entorno esperado "
            f"es {expected.host!r}."
        )
    if dialed.database != expected.database:
        return f"BASE INESPERADA EN EL DSN: {dialed.database!r}, esperada {expected.database!r}."
    if server_database != expected.database:
        return (
            f"BASE INESPERADA SEGUN EL SERVIDOR: current_database() responde "
            f"{server_database!r} y se esperaba {expected.database!r}."
        )
    return None


def opensearch_refusal(*, url: str, expected_host: str) -> str | None:
    """Mismo criterio que `postgres_refusal`, sobre el dominio de OpenSearch."""
    host = urlparse(url).hostname or ""
    if host != expected_host:
        return f"DOMINIO DE OPENSEARCH INESPERADO: {host!r}, esperado {expected_host!r}."
    return None


def bucket_refusal(*, bucket: str, expected_bucket: str) -> str | None:
    """Mismo criterio, sobre el bucket raw."""
    if bucket != expected_bucket:
        return f"BUCKET INESPERADO: {bucket!r}, esperado {expected_bucket!r}."
    return None


def confirmation_token(*, database: str, host: str) -> str:
    """El texto que alguien tiene que TIPEAR para que el vaciado ocurra.

    Lleva el destino adentro a proposito: un token tipeado para un entorno no
    puede autorizar otro, ni siquiera copiado y pegado.
    """
    return f"WIPE {database}@{host}"


def confirmation_refusal(*, provided: str | None, expected: str) -> str | None:
    """Sin confirmacion exacta no se borra nada — y correr SIN ella es el dry-run.

    Se recortan espacios y saltos de linea porque las variables de un job manual
    de GitLab se pegan a mano y los arrastran; un espacio invisible no es una
    decision distinta. Las mayusculas SI importan.

    SIN ACENTOS NI GUIONES LARGOS EN LO QUE SE IMPRIME, y no es descuido: es la
    misma regla que ya tiene `bootstrap_admin.py`. Una consola cp1252 (Windows)
    no puede decodificar los bytes UTF-8 del guion largo, y el operador lee
    mojibake justo en el mensaje que le dice como autorizar un borrado.
    """
    if provided is not None and provided.strip() == expected:
        return None
    return (
        "SIN CONFIRMACION - no se toco nada. Para ejecutar el vaciado hay que "
        f"pasar exactamente:\n\n    {expected}\n\n"
        "(en el job manual de GitLab: variable RESET_CONFIRM con ese valor)."
    )


def rls_disagreement_note(inventory: Sequence[TableInventory]) -> str | None:
    """Nombrar las tablas donde `count(*)` dice 0 y la estimacion dice que no.

    Es la forma de no presentar el `0` filtrado por RLS como "la tabla esta
    vacia". Si esto aparece, el inventario que vale es la columna estimada.
    """
    filtered = [row.table for row in inventory if row.visible_rows == 0 and row.estimated_rows > 0]
    if not filtered:
        return None
    return (
        "NOTA DE RLS: en estas tablas `count(*)` devolvio 0 pero la estimacion "
        "dice que tienen filas, o sea que la conexion esta FILTRADA por "
        "`FORCE ROW LEVEL SECURITY` (el master de RDS es rds_superuser, no "
        "superusuario). La columna que vale es la estimada: " + ", ".join(sorted(filtered))
    )


# --------------------------------------------------------------------------- #
# Postgres
# --------------------------------------------------------------------------- #


def _quote_identifier(name: str) -> str:
    """Citar un identificador de tabla, rechazando cualquiera que pueda escapar.

    Los nombres salen de `pg_class` de la MISMA base, no de entrada de usuario,
    asi que la inyeccion no es el riesgo real. Pero un identificador no se puede
    pasar como parametro ligado —Postgres solo liga VALORES—, asi que la unica
    defensa disponible es esta: si el nombre trae comillas dobles o un NUL, se
    aborta en vez de interpolarlo. Es lo que convierte los `noqa: S608` de abajo
    en una excepcion argumentada y no en un silencio.
    """
    if '"' in name or "\x00" in name:
        raise ValueError(f"nombre de tabla no citable: {name!r}")
    return f'public."{name}"'


async def wipeable_tables(conn: AsyncConnection) -> list[str]:
    """Enumerar desde el catalogo TODAS las tablas de `public`, menos las preservadas."""
    result = await conn.execute(
        sa.text(
            "SELECT relname FROM pg_class "
            "WHERE relnamespace = 'public'::regnamespace AND relkind = 'r' "
            "ORDER BY relname"
        )
    )
    return [name for name in result.scalars() if name not in PRESERVED_TABLES]


async def collect_postgres_inventory(conn: AsyncConnection) -> list[TableInventory]:
    """`ANALYZE` dirigido + las dos lecturas por tabla.

    El `ANALYZE` va con lista explicita: pelado, un dueno-no-superusuario emite
    decenas de `permission denied to analyze "pg_..."` y ahoga el log.
    """
    tables = await wipeable_tables(conn)
    if not tables:
        return []

    quoted = ", ".join(_quote_identifier(table) for table in tables)
    await conn.execute(sa.text(f"ANALYZE {quoted}"))  # noqa: S608 - ver _quote_identifier

    estimates = {
        row.relname: int(row.reltuples)
        for row in (
            await conn.execute(
                sa.text(
                    "SELECT relname, GREATEST(reltuples, 0) AS reltuples FROM pg_class "
                    "WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'"
                )
            )
        ).all()
    }

    inventory: list[TableInventory] = []
    for table in tables:
        visible = await conn.execute(
            sa.text(f"SELECT count(*) FROM {_quote_identifier(table)}")  # noqa: S608
        )
        inventory.append(
            TableInventory(
                table=table,
                estimated_rows=estimates.get(table, 0),
                visible_rows=int(visible.scalar() or 0),
            )
        )
    return inventory


async def truncate_all(conn: AsyncConnection, tables: Sequence[str]) -> None:
    """Un solo `TRUNCATE` con TODAS las tablas — el orden de las FK deja de importar.

    `RESTART IDENTITY` para que las secuencias no arranquen de donde quedaron, y
    `CASCADE` como cinturon: con la lista completa no queda nada que alcanzar,
    pero si una tabla nueva apareciera entre el `SELECT` del catalogo y esta
    linea, `CASCADE` la cubre en vez de abortar por FK.
    """
    if not tables:
        return
    quoted = ", ".join(_quote_identifier(table) for table in tables)
    await conn.execute(
        sa.text(f"TRUNCATE TABLE {quoted} RESTART IDENTITY CASCADE")  # noqa: S608
    )


# --------------------------------------------------------------------------- #
# OpenSearch
# --------------------------------------------------------------------------- #


async def opensearch_index_inventory(client: Any, index: str) -> int | None:
    """Documentos del indice, o ``None`` si el indice no existe.

    SE CUENTA CON `_cat/count` (GET) Y NO CON `client.count()` (POST)
    -----------------------------------------------------------------
    No es una preferencia de estilo: es la accion IAM que el rol necesita.
    `es:ESHttp*` NO se concede por endpoint sino por VERBO HTTP, asi que el
    verbo que emite la libreria ES el permiso que hay que pedir. `client.count`
    parece una lectura inocente y opensearch-py la manda por
    ``POST /{index}/_count`` (verificado contra opensearchproject/opensearch
    2.13.0, no leido de la documentacion), asi que exige `es:ESHttpPost`. Eso
    ya rompio una corrida real contra el dominio de dev con un 403
    ``no identity-based policy allows the es:ESHttpPost action``.

    Se descarto agregar `es:ESHttpPost` a la politica por dos razones:

    1. El rol NO gana solamente "contar". Sobre `${domain_arn}/*`, POST
       autoriza tambien `_bulk`, `_update_by_query`, `_delete_by_query`,
       `_reindex` y `{index}/_doc`, o sea ESCRIBIR. El argumento de que "quien
       ya tiene ESHttpDelete puede destruir igual" no cierra: borrar el indice
       es ruidoso y se repara reingestando, mientras que un write espurio deja
       el indice VIVO con contenido equivocado, que es la degradacion muda que
       este mismo modulo existe para evitar.
    2. La politica ya concede `es:ESHttpGet`, y antes de este cambio NINGUNA
       llamada lo usaba. Contar por GET deja la superficie del script
       (HEAD + GET + DELETE) exactamente igual a las tres acciones ya
       concedidas: ni una de mas, ni una de menos.

    Es el mismo criterio con el que este trabajo decidio NO darle
    `s3:DeleteObjectVersion` al rol del backend: la capacidad destructiva no se
    ensancha para acomodar una llamada de lectura.

    Lo que cuesta la eleccion, dicho: `_cat` es la familia pensada para consumo
    HUMANO, devuelve el conteo como CADENA (``[{"count": "3", ...}]``) y su
    forma no esta versionada como la de un endpoint de datos. Por eso el test
    de integracion la fija contra un OpenSearch real en vez de confiar en ella.
    """
    if not await client.indices.exists(index=index):
        return None
    rows = await client.cat.count(index=index, format="json")
    return int(rows[0]["count"]) if rows else 0


async def drop_opensearch_index(client: Any, index: str) -> bool:
    """Dropear el indice. Devuelve si existia. Idempotente."""
    if not await client.indices.exists(index=index):
        return False
    await client.indices.delete(index=index)
    return True


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #


def _format_inventory(inventory: Sequence[TableInventory]) -> str:
    width = max((len(row.table) for row in inventory), default=10)
    lines = [f"  {'tabla'.ljust(width)}  {'estimado':>9}  {'count(*)':>9}"]
    lines += [
        f"  {row.table.ljust(width)}  {row.estimated_rows:>9}  {row.visible_rows:>9}"
        for row in inventory
    ]
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="reset_dev",
        description=(
            "Vaciado total de dev (Postgres + OpenSearch + S3). Sin --confirm es un dry-run."
        ),
    )
    parser.add_argument("--environment", required=True, help="Debe ser exactamente 'dev'")
    parser.add_argument("--database-url", required=True, help="DSN del OWNER (armado por el Job)")
    parser.add_argument("--expect-postgres-host", required=True)
    parser.add_argument("--expect-database", required=True)
    parser.add_argument("--opensearch-url", required=True)
    parser.add_argument("--expect-opensearch-host", required=True)
    parser.add_argument("--opensearch-auth-mode", default="sigv4")
    parser.add_argument("--opensearch-region", default="us-east-1")
    parser.add_argument("--index", default=DEFAULT_INDEX)
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--expect-bucket", required=True)
    parser.add_argument("--s3-region", default="us-east-1")
    parser.add_argument("--s3-endpoint-url", default="", help="Vacio = endpoint default de AWS")
    parser.add_argument(
        "--confirm",
        default=None,
        help="Token exacto de confirmacion. Sin el, se imprime el inventario y no se toca nada.",
    )
    return parser


def _build_opensearch_client(args: argparse.Namespace) -> Any:
    """Reusar el adaptador de la app en vez de rearmar el cliente.

    El SigV4 de este repo tiene un arreglo no obvio (no firmar el header
    hop-by-hop `connection`, si no el dominio contesta 403). Reconstruir el
    cliente aca duplicaria ese arreglo y lo dejaria libre de desincronizarse.
    Es el mismo camino operativo que ya documenta
    `docs/setup/opensearch-index-mapping-drift-runbook.md`.
    """
    from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import (
        OpenSearchSearchAdapter,
    )

    adapter = OpenSearchSearchAdapter(
        base_url=args.opensearch_url,
        use_ssl=args.opensearch_url.startswith("https://"),
        auth_mode=args.opensearch_auth_mode,
        aws_region=args.opensearch_region,
    )
    return adapter._client  # noqa: SLF001 - camino operativo ya documentado en el runbook


async def run(args: argparse.Namespace) -> int:
    from sqlalchemy.ext.asyncio import create_async_engine

    refusal = environment_refusal(args.environment)
    if refusal:
        print(refusal, file=sys.stderr)
        return EXIT_REFUSED

    dialed = split_postgres_dsn(args.database_url)
    expected = PostgresTarget(host=args.expect_postgres_host, database=args.expect_database)

    for guard in (
        opensearch_refusal(url=args.opensearch_url, expected_host=args.expect_opensearch_host),
        bucket_refusal(bucket=args.bucket, expected_bucket=args.expect_bucket),
    ):
        if guard:
            print(guard, file=sys.stderr)
            return EXIT_REFUSED

    engine = create_async_engine(args.database_url, poolclass=sa.pool.NullPool)
    opensearch = _build_opensearch_client(args)
    s3 = build_s3_client(region=args.s3_region, endpoint_url=args.s3_endpoint_url)

    try:
        async with engine.begin() as conn:
            server_database = (await conn.execute(sa.text("SELECT current_database()"))).scalar()
            guard = postgres_refusal(
                dialed=dialed, expected=expected, server_database=str(server_database)
            )
            if guard:
                print(guard, file=sys.stderr)
                return EXIT_REFUSED

            inventory = await collect_postgres_inventory(conn)

        index_documents = await opensearch_index_inventory(opensearch, args.index)
        bucket_state = s3_inventory(s3, args.bucket)

        print(f"\nDESTINO  postgres  {dialed.host}/{dialed.database}")
        print(f"         opensearch {args.opensearch_url}  indice {args.index}")
        print(f"         s3         {args.bucket}\n")
        print("ESTO ES LO QUE SE VA A BORRAR:\n")
        print(_format_inventory(inventory))
        note = rls_disagreement_note(inventory)
        if note:
            print(f"\n{note}")
        print(
            "\n  opensearch  "
            + (
                f"indice {args.index}: {index_documents} documentos -> SE DROPEA"
                if index_documents is not None
                else f"indice {args.index}: no existe -> nada que dropear"
            )
        )
        print(
            f"  s3          {bucket_state.versions} versiones + "
            f"{bucket_state.delete_markers} delete markers, "
            f"{bucket_state.bytes_stored} bytes -> SE BORRAN TODAS"
        )
        print(
            "\n  NO se tocan: el esquema, alembic_version, los roles del cluster, "
            "las extensiones ni los GRANT.\n"
        )

        guard = confirmation_refusal(
            provided=args.confirm,
            expected=confirmation_token(database=expected.database, host=expected.host),
        )
        if guard:
            print(guard)
            return EXIT_UNCONFIRMED

        # Derivados primero, fuente de verdad al final (ver el docstring).
        print("== 1/3 == opensearch: dropear el indice")
        existed = await drop_opensearch_index(opensearch, args.index)
        print(f"   {'dropeado' if existed else 'no existia (no-op)'}")

        print("== 2/3 == s3: borrar toda version y todo delete marker")
        removed = purge_s3_bucket(s3, args.bucket)
        print(f"   {removed} entradas borradas; el bucket quedo vacio (re-inventariado)")

        print("== 3/3 == postgres: TRUNCATE de todas las tablas menos alembic_version")
        async with engine.begin() as conn:
            tables = await wipeable_tables(conn)
            await truncate_all(conn, tables)
        async with engine.begin() as conn:
            after = await collect_postgres_inventory(conn)
        print(f"   {len(tables)} tablas truncadas")
        print(_format_inventory(after))
        remaining = [row.table for row in after if row.estimated_rows > 0]
        if remaining:
            print(
                f"ERROR: estas tablas siguen con filas estimadas: {', '.join(remaining)}",
                file=sys.stderr,
            )
            return EXIT_ERROR

        print("\nVACIADO OK. El paso siguiente es el deploy, y despues reset:dev-seed.")
        return EXIT_OK
    finally:
        await engine.dispose()
        await opensearch.close()


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return asyncio.run(run(args))


if __name__ == "__main__":  # pragma: no cover - entrypoint
    raise SystemExit(main())
