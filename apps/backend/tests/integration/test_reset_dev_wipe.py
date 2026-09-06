"""Integration: el vaciado de `dev` contra Postgres, OpenSearch y S3 descartables.

QUE SE MIDE ACA, Y POR QUE NO ALCANZA UN TEST UNITARIO
------------------------------------------------------
La decision de fondo del vaciado —`TRUNCATE` y no `DELETE`— descansa en un
hecho del motor: **las policies de RLS no se aplican a `TRUNCATE`**, pero si a
`DELETE` y a `SELECT`. En `dev` el rol que corre el vaciado es el master de RDS,
que es `rds_superuser` y **NO** superusuario real, asi que `FORCE ROW LEVEL
SECURITY` lo filtra igual que a cualquiera (ya esta dicho en
`infra/secrets/50-seed-org-project.yaml`). Consecuencia: un `DELETE FROM
sources` sin el GUC borra **cero filas y sale con exito**.

Eso no se afirma leyendo la documentacion: se mide. El contenedor arranca con el
superusuario `postgres`, que **si** bypassea RLS, asi que reproducir el caso
exige un rol NOSUPERUSER/NOBYPASSRLS que ADEMAS sea DUENO de las tablas — dueno
porque `FORCE` es precisamente la clausula que hace que la policy aplique al
dueno, y porque `ANALYZE` en PG16 exige ownership. Eso es `rls_owner_url`.

La segunda premisa medida esta del lado de S3: el bucket raw se crea con
`versioning = { enabled = true }` (`infra/terraform/modules/data/s3.tf`), y en un
bucket versionado un `delete_object` sin `VersionId` NO borra — escribe un
delete marker, `list_objects_v2` deja de ver el objeto y los bytes quedan.
"""

from __future__ import annotations

import pathlib
import re
import uuid
from typing import TYPE_CHECKING, Any

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine

from mobeats_kb.infrastructure.adapters.storage.s3_bucket_purge import (
    S3Inventory,
    purge_s3_bucket,
    s3_inventory,
)
from mobeats_kb.infrastructure.ops.reset_dev import (
    PRESERVED_TABLES,
    collect_postgres_inventory,
    drop_opensearch_index,
    opensearch_index_inventory,
    truncate_all,
    wipeable_tables,
)
from tests.support.postgres_endpoint import PostgresEndpoint, postgres_endpoint, run_alembic_upgrade

if TYPE_CHECKING:
    from collections.abc import Iterator

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential

#: Rol que reproduce al master de RDS: dueno de las tablas, SIN superusuario y
#: SIN BYPASSRLS. Es el unico shape en el que `FORCE ROW LEVEL SECURITY` muerde.
_RLS_OWNER = "kb_reset_rls_owner"
_RLS_OWNER_PASSWORD = "kb_reset_rls_owner"  # noqa: S105 - throwaway test container credential


# --------------------------------------------------------------------------- #
# Andamiaje
# --------------------------------------------------------------------------- #


@pytest.fixture(scope="module")
def pg_container() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name="mobeats_kb",
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())
        yield endpoint


async def _exec(url: str, statements: list[tuple[str, dict[str, Any]]]) -> None:
    engine = create_async_engine(url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            for statement, params in statements:
                await conn.execute(sa.text(statement), params)
    finally:
        await engine.dispose()


async def _scalar(url: str, statement: str, params: dict[str, Any] | None = None) -> Any:
    engine = create_async_engine(url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            result = await conn.execute(sa.text(statement), params or {})
            return result.scalar()
    finally:
        await engine.dispose()


async def _inventory(url: str) -> dict[str, Any]:
    engine = create_async_engine(url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            return {row.table: row for row in await collect_postgres_inventory(conn)}
    finally:
        await engine.dispose()


async def _wipe(url: str) -> int:
    engine = create_async_engine(url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            tables = await wipeable_tables(conn)
            await truncate_all(conn, tables)
            return len(tables)
    finally:
        await engine.dispose()


@pytest.fixture(scope="module")
async def rls_owner_url(pg_container: PostgresEndpoint) -> str:
    """Crear el rol NOSUPERUSER y transferirle la propiedad de todo `public`.

    Sin la transferencia de propiedad el rol no es dueno: la RLS lo filtraria
    igual, pero `ANALYZE` y `TRUNCATE` fallarian por permisos y el test estaria
    midiendo otra cosa.
    """
    owner_url = pg_container.owner_url()
    engine = create_async_engine(
        owner_url, poolclass=sa.pool.NullPool, isolation_level="AUTOCOMMIT"
    )
    try:
        async with engine.connect() as conn:
            await conn.execute(
                sa.text(
                    "DO $$ BEGIN "
                    f"IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{_RLS_OWNER}') THEN "
                    f"CREATE ROLE {_RLS_OWNER} LOGIN NOSUPERUSER NOBYPASSRLS "
                    f"PASSWORD '{_RLS_OWNER_PASSWORD}'; END IF; END $$"
                )
            )
            await conn.execute(sa.text(f"GRANT ALL ON SCHEMA public TO {_RLS_OWNER}"))
            tables = (
                await conn.execute(
                    sa.text(
                        "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1"
                    )
                )
            ).scalars()
            for table in list(tables):
                await conn.execute(sa.text(f'ALTER TABLE public."{table}" OWNER TO {_RLS_OWNER}'))
    finally:
        await engine.dispose()

    return pg_container.async_url(_RLS_OWNER, _RLS_OWNER_PASSWORD)


async def _seed_one_org_with_content(url: str) -> str:
    """Insertar org + coleccion + fuente CON el GUC (lo exige el `WITH CHECK`)."""
    org_id = str(uuid.uuid4())
    await _exec(
        url,
        [
            ("SELECT set_config('app.current_org_id', :o, true)", {"o": org_id}),
            (
                "INSERT INTO orgs (id, name) VALUES (:id, 'Reset Probe')",
                {"id": org_id},
            ),
            (
                "INSERT INTO collections (id, org_id, name) VALUES (:c, :o, 'Probe')",
                {"c": str(uuid.uuid4()), "o": org_id},
            ),
        ],
    )
    return org_id


# --------------------------------------------------------------------------- #
# La premisa: `count(*)` miente y `DELETE` no borra
# --------------------------------------------------------------------------- #


async def test_count_star_reads_zero_for_a_non_bypassing_owner_while_rows_exist(
    pg_container: PostgresEndpoint, rls_owner_url: str
) -> None:
    """El `0` de la RLS, MEDIDO — es lo que invalida `count(*)` como inventario."""
    await _seed_one_org_with_content(rls_owner_url)

    filtered = await _scalar(rls_owner_url, "SELECT count(*) FROM orgs")
    assert filtered == 0, (
        "si esto NO es 0, el rol de prueba bypassea RLS y el test no esta midiendo "
        "el caso de dev — revisar NOSUPERUSER/NOBYPASSRLS y la propiedad de las tablas"
    )

    # El superusuario del contenedor SI bypassea RLS: prueba que la fila esta.
    assert await _scalar(pg_container.owner_url(), "SELECT count(*) FROM orgs") > 0


async def test_delete_without_the_guc_removes_nothing_and_still_succeeds(
    rls_owner_url: str,
) -> None:
    """El modo de falla que `TRUNCATE` evita: un borrado silencioso de cero filas.

    Es el procedimiento del runbook archivado
    (`openspec/changes/archive/identity-authz-and-areas/runbook-reset-dev.md`),
    que enumeraba `DELETE FROM ...` tabla por tabla.
    """
    await _seed_one_org_with_content(rls_owner_url)

    engine = create_async_engine(rls_owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            deleted = (await conn.execute(sa.text("DELETE FROM orgs"))).rowcount
    finally:
        await engine.dispose()

    assert deleted == 0, "la RLS filtro el DELETE — sin lanzar ningun error"
    assert (await _inventory(rls_owner_url))["orgs"].estimated_rows > 0, (
        "las filas siguen ahi: el DELETE fue un no-op silencioso"
    )


# --------------------------------------------------------------------------- #
# El inventario
# --------------------------------------------------------------------------- #


async def test_inventory_reports_estimated_rows_even_when_count_star_is_filtered(
    rls_owner_url: str,
) -> None:
    await _seed_one_org_with_content(rls_owner_url)
    inventory = await _inventory(rls_owner_url)

    assert inventory["orgs"].estimated_rows > 0, (
        "reltuples (tras ANALYZE) es la lectura inmune a RLS — es la que cuenta"
    )
    assert inventory["orgs"].visible_rows == 0, (
        "count(*) es la lectura filtrada; se reporta al lado para que el desacuerdo se vea"
    )


async def test_inventory_never_reports_minus_one_for_a_never_analyzed_table(
    rls_owner_url: str,
) -> None:
    """`pg_class.reltuples` vale -1 mientras nadie haya analizado la tabla.

    Sin el `ANALYZE` dirigido que hace `collect_postgres_inventory`, el
    inventario reportaria -1 en vez de 0 y el operador leeria basura.
    """
    inventory = await _inventory(rls_owner_url)
    assert inventory, "el inventario no puede venir vacio"
    assert all(row.estimated_rows >= 0 for row in inventory.values())


async def test_inventory_never_includes_alembic_version(rls_owner_url: str) -> None:
    tables = set(await _inventory(rls_owner_url))
    assert tables & PRESERVED_TABLES == set()
    assert "orgs" in tables, "el resto de las tablas si tiene que estar"


async def test_wipeable_tables_is_derived_from_the_catalog_not_a_hand_written_list(
    rls_owner_url: str,
) -> None:
    """Una tabla que ninguna version de este modulo conoce igual entra al vaciado.

    Es la respuesta a la objecion del runbook archivado contra `CASCADE`: si la
    lista se ENUMERA desde el catalogo, no queda nada que `CASCADE` pueda
    alcanzar por sorpresa, y una migracion futura no puede dejar una tabla
    afuera por olvido.
    """
    engine = create_async_engine(
        rls_owner_url, poolclass=sa.pool.NullPool, isolation_level="AUTOCOMMIT"
    )
    try:
        async with engine.connect() as conn:
            await conn.execute(sa.text("CREATE TABLE tabla_del_futuro (id int primary key)"))
            try:
                tables = await wipeable_tables(conn)
            finally:
                await conn.execute(sa.text("DROP TABLE tabla_del_futuro"))
    finally:
        await engine.dispose()

    assert "tabla_del_futuro" in tables


# --------------------------------------------------------------------------- #
# El vaciado de Postgres
# --------------------------------------------------------------------------- #


async def test_truncate_all_removes_rows_that_count_star_cannot_see(rls_owner_url: str) -> None:
    await _seed_one_org_with_content(rls_owner_url)
    assert (await _inventory(rls_owner_url))["orgs"].estimated_rows > 0

    await _wipe(rls_owner_url)

    after = await _inventory(rls_owner_url)
    assert after["orgs"].estimated_rows == 0
    assert after["collections"].estimated_rows == 0


async def test_truncate_all_preserves_alembic_version_and_the_application_roles(
    rls_owner_url: str,
) -> None:
    """Lo que el vaciado NO puede llevarse por delante.

    `alembic_version` porque la migracion siguiente reaplicaria toda la historia;
    los roles porque la password de `mobeats_identity` solo existe en el Secret y
    recrearla mal deja la API sin arrancar. Es la razon por la que este vaciado
    NO es `downgrade base` ni `DROP SCHEMA public CASCADE`.
    """
    revision_before = await _scalar(rls_owner_url, "SELECT version_num FROM alembic_version")
    assert revision_before is not None

    await _wipe(rls_owner_url)

    assert (
        await _scalar(rls_owner_url, "SELECT version_num FROM alembic_version") == revision_before
    )
    roles = await _scalar(
        rls_owner_url,
        "SELECT count(*) FROM pg_roles WHERE rolname IN ('mobeats_app', 'mobeats_identity')",
    )
    assert roles == 2, "los roles son cluster-wide y el vaciado no los toca"


async def test_truncate_all_is_transactional_so_a_failure_leaves_the_base_untouched(
    rls_owner_url: str,
) -> None:
    """Un `TRUNCATE` revertido no borra nada — por eso el vaciado va en una sola tx."""
    await _seed_one_org_with_content(rls_owner_url)

    engine = create_async_engine(rls_owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            transaction = await conn.begin()
            await truncate_all(conn, await wipeable_tables(conn))
            await transaction.rollback()
    finally:
        await engine.dispose()

    assert (await _inventory(rls_owner_url))["orgs"].estimated_rows > 0


async def test_truncate_all_is_idempotent(rls_owner_url: str) -> None:
    await _wipe(rls_owner_url)
    await _wipe(rls_owner_url)
    assert all(row.estimated_rows == 0 for row in (await _inventory(rls_owner_url)).values())


# --------------------------------------------------------------------------- #
# OpenSearch
# --------------------------------------------------------------------------- #


async def _opensearch_client(url: str) -> Any:
    from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import (
        OpenSearchSearchAdapter,
    )

    return OpenSearchSearchAdapter(base_url=url, use_ssl=False, auth_mode="none")._client  # noqa: SLF001


async def test_dropping_the_index_removes_it_and_is_idempotent(
    opensearch_container: dict[str, Any],
) -> None:
    """Se DROPEA, no se vacia: `indices.create(ignore=400)` nunca actualiza un mapping.

    Ver `docs/setup/opensearch-index-mapping-drift-runbook.md` — vaciar los
    documentos conserva el mapping viejo, que es el CRITICAL que ese runbook
    documenta.
    """
    index = f"reset-probe-{uuid.uuid4().hex[:8]}"
    client = await _opensearch_client(opensearch_container["url"])
    try:
        assert await opensearch_index_inventory(client, index) is None, "todavia no existe"
        assert await drop_opensearch_index(client, index) is False, (
            "dropear lo inexistente es no-op"
        )

        await client.indices.create(index=index, body={"mappings": {"properties": {}}})
        await client.index(index=index, body={"texto": "hola"}, refresh=True)
        assert await opensearch_index_inventory(client, index) == 1

        assert await drop_opensearch_index(client, index) is True
        assert await opensearch_index_inventory(client, index) is None
    finally:
        await client.indices.delete(index=index, ignore=[404])
        await client.close()


# --------------------------------------------------------------------------- #
# S3 — el bucket raw tiene VERSIONING
# --------------------------------------------------------------------------- #


@pytest.fixture
def versioned_bucket(minio_container: dict[str, Any]) -> Iterator[tuple[Any, str]]:
    """Un bucket propio CON versioning, para no tocar el compartido de la suite."""
    import boto3

    client = boto3.client(
        "s3",
        endpoint_url=minio_container["endpoint_url"],
        aws_access_key_id=minio_container["access_key"],
        aws_secret_access_key=minio_container["secret_key"],
        region_name="us-east-1",
    )
    bucket = f"reset-probe-{uuid.uuid4().hex[:8]}"
    client.create_bucket(Bucket=bucket)
    client.put_bucket_versioning(Bucket=bucket, VersioningConfiguration={"Status": "Enabled"})
    try:
        yield client, bucket
    finally:
        try:
            purge_s3_bucket(client, bucket)
            client.delete_bucket(Bucket=bucket)
        except Exception:  # noqa: BLE001 - la limpieza no puede tapar el resultado del test
            pass


def test_a_plain_delete_on_a_versioned_bucket_hides_the_object_without_removing_the_bytes(
    versioned_bucket: tuple[Any, str],
) -> None:
    """La trampa medida: `list_objects_v2` dice 0 y el objeto sigue existiendo.

    Es la razon por la que `purge_s3_bucket` enumera con `list_object_versions`
    y borra por `VersionId`. Un purgado que use `list_objects_v2` reporta exito
    sobre un bucket que conserva todos los bytes.
    """
    client, bucket = versioned_bucket
    client.put_object(Bucket=bucket, Key="org/src/doc.md", Body=b"contenido")

    client.delete_object(Bucket=bucket, Key="org/src/doc.md")

    assert client.list_objects_v2(Bucket=bucket).get("KeyCount", 0) == 0, (
        "la vista sin versiones dice que el bucket esta limpio..."
    )
    state = s3_inventory(client, bucket)
    assert state.versions == 1, "...y la version original sigue ahi, con sus bytes"
    assert state.delete_markers == 1, "el delete_object solo agrego un delete marker"


def test_purge_s3_bucket_removes_every_version_and_delete_marker(
    versioned_bucket: tuple[Any, str],
) -> None:
    client, bucket = versioned_bucket
    client.put_object(Bucket=bucket, Key="org/src/doc.md", Body=b"v1")
    client.put_object(Bucket=bucket, Key="org/src/doc.md", Body=b"v2 mas largo")
    client.put_object(Bucket=bucket, Key="org/otra/x.md", Body=b"x")
    client.delete_object(Bucket=bucket, Key="org/otra/x.md")

    before = s3_inventory(client, bucket)
    assert before.versions == 3
    assert before.delete_markers == 1
    assert before.bytes_stored > 0

    removed = purge_s3_bucket(client, bucket)

    assert removed == 4
    assert s3_inventory(client, bucket) == S3Inventory(versions=0, delete_markers=0, bytes_stored=0)


def test_purge_s3_bucket_is_idempotent(versioned_bucket: tuple[Any, str]) -> None:
    client, bucket = versioned_bucket
    client.put_object(Bucket=bucket, Key="org/src/doc.md", Body=b"v1")

    assert purge_s3_bucket(client, bucket) == 1
    assert purge_s3_bucket(client, bucket) == 0


# --------------------------------------------------------------------------- #
# La superficie IAM: cada llamada, su verbo, y la accion que IAM evalua
# --------------------------------------------------------------------------- #
#
# POR QUE ESTE TEST EXISTE
# ------------------------
# El vaciado murio TRES veces seguidas contra el cluster real, una por permiso
# faltante, y cada muerte costo un pipeline completo contra infra de verdad. La
# causa comun no fue la politica: fue que **el verbo HTTP que emite la libreria
# no se deduce del nombre del metodo**. `client.count()` parece una lectura y
# opensearch-py la manda por POST, asi que exige `es:ESHttpPost` — un permiso
# que ademas habilita `_bulk` y `_update_by_query`.
#
# Un test que AFIRME la lista de llamadas repetiria la suposicion que fallo. Por
# eso este test **observa**: corre `run()` entero contra los tres contenedores,
# graba lo que efectivamente sale por el transporte de opensearch-py y por el de
# botocore, y contrasta ESA grabacion contra la politica de
# `infra/terraform/modules/iam/main.tf`. Si alguien agrega una llamada nueva, el
# test falla aca y no en el cluster.
#
# LO QUE ESTE TEST NO PRUEBA, dicho en voz alta: los contenedores NO evaluan
# IAM. Que la corrida pase contra MinIO y contra un OpenSearch sin plugin de
# seguridad no dice nada sobre si la politica alcanza. Lo unico que este test
# establece es la mitad izquierda del mapeo —que llamadas y que verbos salen—;
# la derecha (verbo -> accion) es la tabla de abajo, y el contraste contra la
# politica es lo que convierte las dos mitades en un guard.

#: `apps/backend/tests/integration/` -> raiz del repositorio.
_REPO_ROOT = pathlib.Path(__file__).resolve().parents[4]
_IAM_MODULE = _REPO_ROOT / "infra" / "terraform" / "modules" / "iam" / "main.tf"

#: Verbo HTTP -> accion `es:...`. OpenSearch gestionado autoriza POR VERBO, no
#: por endpoint: es la razon por la que contar por GET y contar por POST son dos
#: permisos distintos aunque devuelvan el mismo numero.
_ES_VERB_TO_IAM = {
    "HEAD": "es:ESHttpHead",
    "GET": "es:ESHttpGet",
    "POST": "es:ESHttpPost",
    "PUT": "es:ESHttpPut",
    "DELETE": "es:ESHttpDelete",
}

#: Operacion de S3 -> accion `s3:...`. Aca NO sirve el verbo: S3 autoriza por
#: OPERACION. Las dos filas son las unicas que este job emite, y las dos son
#: contraintuitivas:
#:   * `ListObjectVersions` exige `s3:ListBucketVersions`; `s3:ListBucket` NO
#:     alcanza (ListBucket cubre `ListObjectsV2`, que este job no usa);
#:   * `DeleteObjects` con `VersionId` en cada entrada exige
#:     `s3:DeleteObjectVersion`; `s3:DeleteObject` solo cubriria el borrado sin
#:     version, que en un bucket versionado deja los bytes.
_S3_OPERATION_TO_IAM = {
    "ListObjectVersions": "s3:ListBucketVersions",
    "DeleteObjects": "s3:DeleteObjectVersion",
}


def _reset_policy_actions() -> set[str]:
    """Extraer las acciones del `aws_iam_policy_document` "reset" del modulo de IAM.

    Se lee el terraform y no una copia en el test a proposito: una copia
    envejece en silencio, y envejecer en silencio es exactamente el modo de
    falla que este test existe para cerrar.
    """
    source = _IAM_MODULE.read_text(encoding="utf-8")
    anchor = 'data "aws_iam_policy_document" "reset" {'
    start = source.find(anchor)
    assert start != -1, f"no se encontro {anchor!r} en {_IAM_MODULE}"

    depth = 0
    end = -1
    for offset in range(start, len(source)):
        if source[offset] == "{":
            depth += 1
        elif source[offset] == "}":
            depth -= 1
            if depth == 0:
                end = offset
                break
    assert end != -1, "el bloque del policy document no cierra"

    # Los comentarios de terraform nombran acciones en prosa: se cortan para no
    # confundir una MENCION con una CONCESION.
    body = "\n".join(line.split("#")[0] for line in source[start:end].splitlines())
    actions = set(re.findall(r'"((?:s3|es):[A-Za-z0-9*]+)"', body))
    assert actions, "el parser no extrajo ninguna accion: revisar el formato del .tf"
    return actions


def _record_opensearch_verbs(client: Any, sink: list[str]) -> None:
    """Envolver el transporte para grabar `<VERBO> <ruta>` de cada request."""
    original = client.transport.perform_request

    async def recording(method: str, url: str, *args: Any, **kwargs: Any) -> Any:
        sink.append(f"{method} {url}")
        return await original(method, url, *args, **kwargs)

    client.transport.perform_request = recording


def _record_s3_operations(client: Any, sink: list[str]) -> None:
    """Grabar el NOMBRE DE OPERACION de cada llamada de botocore."""

    def before_call(model: Any, params: Any, **kwargs: Any) -> None:
        sink.append(model.name)

    client.meta.events.register("before-call.s3.*", before_call)


async def test_a_full_run_only_issues_calls_the_reset_iam_policy_allows(
    monkeypatch: pytest.MonkeyPatch,
    rls_owner_url: str,
    opensearch_container: dict[str, Any],
    versioned_bucket: tuple[Any, str],
) -> None:
    """Correr `run()` en los DOS modos y contrastar lo emitido contra la politica.

    Va al final del archivo a proposito: el modo confirmado TRUNCA todo el
    Postgres del contenedor, que es de modulo.
    """
    from urllib.parse import urlparse

    from mobeats_kb.infrastructure.ops import reset_dev

    seed_client, bucket = versioned_bucket
    minio_endpoint = seed_client.meta.endpoint_url
    index = f"reset-e2e-{uuid.uuid4().hex[:8]}"
    os_url = opensearch_container["url"]

    # --- semilla: algo que borrar en los tres sistemas -----------------------
    await _seed_one_org_with_content(rls_owner_url)
    seed_client.put_object(Bucket=bucket, Key="org/src/doc.md", Body=b"v1")
    seed_client.put_object(Bucket=bucket, Key="org/src/doc.md", Body=b"v2")
    seed_client.delete_object(Bucket=bucket, Key="org/src/doc.md")

    seeder = await _opensearch_client(os_url)
    try:
        await seeder.indices.create(index=index, body={"mappings": {"properties": {}}})
        await seeder.index(index=index, body={"texto": "hola"}, refresh=True)
    finally:
        await seeder.close()

    # --- credenciales de MinIO por la cadena default de boto -----------------
    # `build_s3_client` NO acepta claves: las toma de la cadena default (IRSA en
    # el cluster). Se le da el mismo camino aca en vez de construir otro cliente,
    # para que el test ejercite la funcion que corre en produccion.
    credentials = seed_client._request_signer._credentials  # noqa: SLF001
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", credentials.access_key)
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", credentials.secret_key)
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    monkeypatch.delenv("AWS_SESSION_TOKEN", raising=False)

    es_calls: list[str] = []
    s3_operations: list[str] = []

    build_opensearch = reset_dev._build_opensearch_client  # noqa: SLF001
    build_s3 = reset_dev.build_s3_client

    def spied_opensearch(args: Any) -> Any:
        client = build_opensearch(args)
        _record_opensearch_verbs(client, es_calls)
        return client

    def spied_s3(**kwargs: Any) -> Any:
        client = build_s3(**kwargs)
        _record_s3_operations(client, s3_operations)
        return client

    monkeypatch.setattr(reset_dev, "_build_opensearch_client", spied_opensearch)
    monkeypatch.setattr(reset_dev, "build_s3_client", spied_s3)

    dialed = reset_dev.split_postgres_dsn(rls_owner_url)
    base_argv = [
        "--environment",
        "dev",
        "--database-url",
        rls_owner_url,
        "--expect-postgres-host",
        dialed.host,
        "--expect-database",
        dialed.database,
        "--opensearch-url",
        os_url,
        "--expect-opensearch-host",
        urlparse(os_url).hostname or "",
        "--opensearch-auth-mode",
        "none",
        "--index",
        index,
        "--bucket",
        bucket,
        "--expect-bucket",
        bucket,
        "--s3-endpoint-url",
        minio_endpoint,
    ]
    parser = reset_dev.build_parser()

    # --- MODO 1: inventario (sin --confirm) ----------------------------------
    assert await reset_dev.run(parser.parse_args(base_argv)) == reset_dev.EXIT_UNCONFIRMED

    probe = await _opensearch_client(os_url)
    try:
        assert await opensearch_index_inventory(probe, index) == 1, (
            "el modo inventario NO puede haber tocado el indice"
        )
    finally:
        await probe.close()
    assert s3_inventory(seed_client, bucket).total_entries == 3, (
        "el modo inventario NO puede haber tocado el bucket"
    )
    assert (await _inventory(rls_owner_url))["orgs"].estimated_rows > 0

    inventory_only_es = list(es_calls)
    inventory_only_s3 = list(s3_operations)

    # --- MODO 2: confirmado --------------------------------------------------
    token = reset_dev.confirmation_token(database=dialed.database, host=dialed.host)
    confirmed = await reset_dev.run(parser.parse_args([*base_argv, "--confirm", token]))
    assert confirmed == reset_dev.EXIT_OK

    probe = await _opensearch_client(os_url)
    try:
        assert await opensearch_index_inventory(probe, index) is None, "el indice quedo vivo"
    finally:
        await probe.close()
    assert s3_inventory(seed_client, bucket) == S3Inventory(
        versions=0, delete_markers=0, bytes_stored=0
    )
    assert all(row.estimated_rows == 0 for row in (await _inventory(rls_owner_url)).values())

    # --- el mapeo, contrastado contra la politica ----------------------------
    granted = _reset_policy_actions()

    verbs = {call.split(" ", 1)[0] for call in es_calls}
    unknown_verbs = verbs - _ES_VERB_TO_IAM.keys()
    assert not unknown_verbs, f"verbo HTTP sin mapear a una accion IAM: {unknown_verbs}"
    required_es = {_ES_VERB_TO_IAM[verb] for verb in verbs}

    unknown_operations = set(s3_operations) - _S3_OPERATION_TO_IAM.keys()
    assert not unknown_operations, (
        "operacion de S3 sin mapear a una accion IAM: "
        f"{sorted(unknown_operations)}. Agregarla a _S3_OPERATION_TO_IAM Y a la "
        "politica de infra/terraform/modules/iam/main.tf ANTES de correr el Job."
    )
    required_s3 = {_S3_OPERATION_TO_IAM[operation] for operation in s3_operations}

    # Anclas de NO-VACUIDAD primero: un espia que no grabo nada pasaria el subset
    # de abajo trivialmente, que es el defecto de "test que no puede fallar" que
    # este repo ya cazo tres veces.
    assert inventory_only_es and inventory_only_s3, "el modo inventario no grabo ninguna llamada"
    assert required_es and required_s3, "no se grabo ninguna llamada en el modo confirmado"

    # EL ASSERT QUE IMPORTA: lo que sale, contra lo que la politica concede.
    missing = (required_es | required_s3) - granted
    assert not missing, (
        f"la politica de {_IAM_MODULE} NO concede {sorted(missing)}, y el Job las "
        f"necesita. Llamadas grabadas: {sorted(set(es_calls))} / {sorted(set(s3_operations))}"
    )

    # Y el mapeo exacto, para que un cambio de superficie tenga que actualizar la
    # tabla del docstring de `reset_dev` en vez de pasar inadvertido.
    assert required_es == {"es:ESHttpHead", "es:ESHttpGet", "es:ESHttpDelete"}, (
        f"cambio la superficie de OpenSearch; lo grabado fue {sorted(set(es_calls))}"
    )
    assert required_s3 == {"s3:ListBucketVersions", "s3:DeleteObjectVersion"}


def test_the_reset_policy_grants_no_opensearch_verb_the_job_never_issues() -> None:
    """`es:ESHttpPost` NO debe estar en la politica — y esto dice por que.

    El fallo de la tercera corrida fue un 403 pidiendo `es:ESHttpPost`, y la
    salida barata era concederlo. No se concedio: sobre `${domain_arn}/*`, POST
    autoriza tambien `_bulk`, `_update_by_query`, `_delete_by_query` y
    `{index}/_doc`, o sea ESCRIBIR en el indice. El conteo se movio a
    `_cat/count` (GET), que la politica ya permitia.

    Este test es el que impide que alguien reabra el atajo: agregar
    `es:ESHttpPost` a la politica falla aca, con el argumento a la vista.
    """
    granted = _reset_policy_actions()
    es_actions = {action for action in granted if action.startswith("es:")}
    assert es_actions == {"es:ESHttpGet", "es:ESHttpHead", "es:ESHttpDelete"}, (
        "la superficie de OpenSearch del rol de vaciado cambio. Si es a proposito, "
        "actualizar la tabla del docstring de "
        "`mobeats_kb.infrastructure.ops.reset_dev` y este test JUNTOS."
    )
