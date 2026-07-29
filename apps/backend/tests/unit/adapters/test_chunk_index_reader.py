"""Unit tests del lector de chunks del backfill.

Lo que se verifica acá NO es el resultado de la query (eso necesita Postgres real), sino
las dos invariantes de AISLAMIENTO, que son las que fallan en silencio:

1. **El GUC se re-setea dentro de CADA transacción.** `set_config(..., true)` es SET LOCAL
   y muere en el COMMIT: una llamada que abra transacción sin re-setearlo lee 0 filas y no
   levanta ningún error.
2. **El SQL filtra por `org_id` explícitamente**, además del GUC. En los tests el owner es
   un superuser real que BYPASSEA la RLS, así que un SQL que dependiera solo del GUC
   pasaría en local devolviendo TODAS las organizaciones — verde acá, fuga en AWS.

Y que `embedding` no se seleccione nunca: no va al documento y son 1024 floats por fila.
"""

from __future__ import annotations

from typing import Any

import pytest

from mobeats_kb.infrastructure.persistence.postgres.chunk_index_reader import (
    SQLAChunkIndexReader,
)

_ORG = "11111111-1111-1111-1111-111111111111"


class _FakeResult:
    def __init__(self, rows: list[Any], scalar: Any = 0) -> None:
        self._rows = rows
        self._scalar = scalar

    def fetchall(self) -> list[Any]:
        return self._rows

    def scalar_one(self) -> Any:
        return self._scalar


class _FakeConn:
    """Registra (sql, params) de cada execute, en orden."""

    def __init__(self, rows: list[Any], scalar: Any = 0) -> None:
        self.ejecutados: list[tuple[str, dict[str, Any]]] = []
        self._rows = rows
        self._scalar = scalar

    async def execute(self, statement: Any, params: dict[str, Any] | None = None) -> _FakeResult:
        self.ejecutados.append((str(statement), params or {}))
        # El primer execute es el set_config; los siguientes, la query real.
        if "set_config" in str(statement):
            return _FakeResult([])
        return _FakeResult(self._rows, self._scalar)


class _FakeSession:
    def __init__(self, conn: _FakeConn) -> None:
        self._conn = conn

    async def __aenter__(self) -> _FakeSession:
        return self

    async def __aexit__(self, *exc: Any) -> None:
        return None

    def begin(self) -> _FakeSession:
        return self

    async def connection(self) -> _FakeConn:
        return self._conn


def _reader(conn: _FakeConn) -> SQLAChunkIndexReader:
    return SQLAChunkIndexReader(lambda: _FakeSession(conn))  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "metodo,args",
    [
        ("list_source_ids", (_ORG,)),
        ("list_active_chunks", (_ORG, "src-1")),
        ("count_active_chunks", (_ORG,)),
    ],
)
async def test_cada_metodo_setea_el_guc_antes_de_consultar(metodo: str, args: tuple) -> None:
    """SET LOCAL muere en el COMMIT: cada transacción tiene que re-setearlo, sin excepción."""
    conn = _FakeConn(rows=[])
    await getattr(_reader(conn), metodo)(*args)

    primera_sql, primeros_params = conn.ejecutados[0]
    assert "set_config" in primera_sql
    assert "app.current_org_id" in primera_sql
    assert primeros_params["org_id"] == _ORG


@pytest.mark.parametrize(
    "metodo,args",
    [
        ("list_source_ids", (_ORG,)),
        ("list_active_chunks", (_ORG, "src-1")),
        ("count_active_chunks", (_ORG,)),
    ],
)
async def test_el_sql_filtra_por_org_id_ademas_del_guc(metodo: str, args: tuple) -> None:
    """Defensa en profundidad: sin esto, el test local pasa con un superuser y no aísla nada."""
    conn = _FakeConn(rows=[])
    await getattr(_reader(conn), metodo)(*args)

    sql_real, params = conn.ejecutados[1]
    assert "org_id = :org_id" in sql_real
    assert params["org_id"] == _ORG


@pytest.mark.parametrize(
    "metodo,args",
    [
        ("list_source_ids", (_ORG,)),
        ("list_active_chunks", (_ORG, "src-1")),
        ("count_active_chunks", (_ORG,)),
    ],
)
async def test_solo_considera_chunks_activos(metodo: str, args: tuple) -> None:
    """Las versiones viejas quedan soft-deleteadas; indexarlas devolvería texto reemplazado."""
    conn = _FakeConn(rows=[])
    await getattr(_reader(conn), metodo)(*args)

    assert "deleted_at IS NULL" in conn.ejecutados[1][0]


async def test_nunca_selecciona_embedding() -> None:
    """1024 floats por fila que no van al documento: es memoria tirada, y mucha."""
    conn = _FakeConn(rows=[])
    await _reader(conn).list_active_chunks(_ORG, "src-1")

    assert "embedding" not in conn.ejecutados[1][0].lower()
