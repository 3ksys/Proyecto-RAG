"""Unit: ``QueuePort.depth()`` — la profundidad de cola que D16 necesita.

POR QUE SE LEE DE ARQ Y NO DE POSTGRES
--------------------------------------
Porque el techo de D16 acota la ESPERA, y la espera la produce todo lo que hay
en la cola, no solo lo que puso el sync. Contar filas `pending` en
`drive_file_state` ignoraria las subidas manuales, que compiten por el mismo
worker (`max_jobs = 1`). Ademas leer de arq no ensancha ninguna policy
cross-tenant: la cola no sabe de tenants.

QUE CUENTA EXACTAMENTE, DECLARADO
----------------------------------
arq guarda la cola en un SORTED SET y le saca el id al ARRANCAR el job, asi que
`zcard` cuenta lo que todavia NO empezo. Es justo la cantidad que determina la
espera de la fila que se encole ahora; los jobs en curso son a lo sumo
`max_jobs`, o sea 1 en este worker.
"""

from __future__ import annotations

import uuid

import pytest

from mobeats_kb.ports.queue_port import QueuePort

pytestmark = [pytest.mark.asyncio]


def _make_pool() -> object:
    """ArqRedis real sobre FakeRedis — mismo patron que ``test_arq_adapter.py``.

    Se usa el pool de verdad, no un mock de ``zcard``: un mock afirmaria que el
    adapter llama a la funcion que el test cree correcta, que es exactamente la
    afirmacion que no sirve cuando lo que hay que fijar es en que estructura vive
    la cola.
    """
    from arq.connections import ArqRedis
    from fakeredis.aioredis import FakeRedis, FakeServer

    server = FakeServer()
    fake = FakeRedis(server=server)
    return ArqRedis(connection_pool=fake.connection_pool)


async def test_queue_port_exposes_queue_depth() -> None:
    """El port DECLARA ``depth`` como abstracto (tarea 2.12).

    Abstracto y no un default concreto: un default que devolviera 0 haria que un
    adapter que se olvida de implementarlo reporte "cola vacia" para siempre, y
    el techo de D16 quedaria desactivado sin que nada fallara.
    """
    assert "depth" in QueuePort.__abstractmethods__


async def test_arq_adapter_depth_counts_the_jobs_waiting_in_the_default_queue() -> None:
    from mobeats_kb.infrastructure.adapters.queue.arq_adapter import ArqQueueAdapter

    adapter = ArqQueueAdapter(pool=_make_pool())  # type: ignore[arg-type]

    assert await adapter.depth() == 0

    for _ in range(3):
        await adapter.enqueue(
            task_name="ingest_source",
            payload={"org_id": str(uuid.uuid4()), "source_id": str(uuid.uuid4())},
        )

    assert await adapter.depth() == 3


async def test_arq_adapter_depth_is_scoped_to_the_named_queue() -> None:
    """Triangulacion: la profundidad es POR COLA, no un total global."""
    from mobeats_kb.infrastructure.adapters.queue.arq_adapter import ArqQueueAdapter

    adapter = ArqQueueAdapter(pool=_make_pool())  # type: ignore[arg-type]

    await adapter.enqueue(
        task_name="ingest_source",
        payload={"org_id": str(uuid.uuid4()), "source_id": str(uuid.uuid4())},
        queue="arq:queue:otra",
    )

    assert await adapter.depth(queue="arq:queue:otra") == 1
    assert await adapter.depth() == 0
