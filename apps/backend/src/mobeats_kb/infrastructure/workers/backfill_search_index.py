"""Entrypoint del backfill del índice BM25. Se corre como Job de K8s, NO con kubectl exec.

    python -m mobeats_kb.infrastructure.workers.backfill_search_index

Lee ``BACKFILL_ORG_IDS`` (uuids separados por coma) del entorno.

POR QUÉ UN JOB Y NO ``kubectl exec``
------------------------------------
``kubectl-dev.sh`` corre sobre un port-forward SSM contra un nodo del data-plane que
ROTA. Una corrida larga se corta a la mitad, kubelet mata el proceso y el índice queda
incompleto sin ningún rastro. Como Job, la corrida vive en el cluster: el túnel se usa
solo para lanzarlo y leer logs, y cortarlo no la mata.

Tampoco corre dentro del pod del API: ese contenedor tiene un límite de 1Gi compartido
con uvicorn, así que un backfill grande puede provocar un OOMKill del contenedor
PRODUCTIVO. El Job trae sus propios límites.

ANTES DE CORRERLO: apagar el worker (``scale-worker.sh 0``). Si entra una re-ingesta
mientras esto corre, el worker soft-deletea los chunks viejos e indexa una tanda nueva;
el backfill escribiría después su lectura vieja y resucitaría documentos cuyos chunks en
Postgres ya están borrados.

SALIDA: exit 0 solo si lo indexado coincide con lo esperado por org. Cualquier
discrepancia aborta con exit 1 — un backfill que "termina bien" sin haber escrito nada es
peor que uno que falla, porque nadie se entera hasta que BM25 sigue vacío.
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys

from mobeats_kb.api.logging_config import redact_dsn
from mobeats_kb.api.settings import get_settings
from mobeats_kb.application.use_cases.backfill_search_index import (
    BackfillSearchIndexUseCase,
)
from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import (
    OpenSearchSearchAdapter,
)
from mobeats_kb.infrastructure.persistence.postgres.chunk_index_reader import (
    SQLAChunkIndexReader,
)
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker

_ORG_IDS_ENV = "BACKFILL_ORG_IDS"

logging.basicConfig(level=logging.INFO, format="[backfill] %(message)s")
_logger = logging.getLogger(__name__)


def _read_org_ids() -> list[str]:
    """Las orgs vienen por entorno, nunca de la DB.

    La tabla ``orgs`` también tiene RLS, así que sin GUC no se pueden enumerar. Pedirlas
    explícitamente además hace visible el alcance de la corrida en el manifiesto.
    """
    raw = os.environ.get(_ORG_IDS_ENV, "").strip()
    if not raw:
        raise SystemExit(
            f"{_ORG_IDS_ENV} vacío. Es obligatorio: la tabla orgs tiene RLS y no se puede "
            "enumerar desde la DB, así que el alcance se declara explícitamente."
        )
    return [part.strip() for part in raw.split(",") if part.strip()]


async def _run() -> int:
    org_ids = _read_org_ids()
    settings = get_settings()

    _logger.info("orgs=%s", ", ".join(org_ids))
    # `redact_dsn` es defensivo acá, no correctivo: `opensearch_url` NO lleva
    # credenciales hoy (la auth va aparte, en `opensearch_auth_mode`). Se aplica
    # porque el helper es idempotente sobre un URL sin credenciales — lo devuelve
    # intacto — y porque el guard de `test_dsn_redaction.py` barre TODO logger que
    # toque un `settings.*url`: si alguien embute credenciales en este valor, el
    # log no las filtra y nadie tiene que acordarse de volver acá.
    _logger.info(
        "opensearch=%s auth=%s",
        redact_dsn(settings.opensearch_url),
        settings.opensearch_auth_mode,
    )

    search = OpenSearchSearchAdapter(
        base_url=settings.opensearch_url,
        use_ssl=settings.opensearch_use_ssl,
        auth_mode=settings.opensearch_auth_mode,
        aws_region=settings.opensearch_aws_region,
    )
    use_case = BackfillSearchIndexUseCase(
        reader=SQLAChunkIndexReader(get_sessionmaker()),
        search=search,
    )

    try:
        report = await use_case.run(org_ids=org_ids)
    except Exception as exc:  # noqa: BLE001 - la falla se reporta y se traduce a exit code
        _logger.error("ABORTADO: %s", exc)
        return 1
    finally:
        # Sin esto aiohttp escupe "Unclosed client session" al terminar. No afecta el
        # resultado (el proceso muere igual), pero ensucia el log de un Job cuyo log ES
        # la evidencia de la corrida.
        await search._client.close()  # noqa: SLF001 - el adapter no expone close()

    for org_id in org_ids:
        _logger.info(
            "org=%s sources=%s chunks_indexados=%s",
            org_id,
            report.sources_por_org.get(org_id, 0),
            report.indexados_por_org.get(org_id, 0),
        )
    _logger.info("OK — %s chunks indexados en total", report.total_indexado)
    return 0


def main() -> None:
    sys.exit(asyncio.run(_run()))


if __name__ == "__main__":
    main()
