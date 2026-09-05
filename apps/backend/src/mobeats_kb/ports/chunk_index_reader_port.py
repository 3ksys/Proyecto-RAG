"""ChunkIndexReaderPort — lectura de chunks activos para reindexarlos en el buscador.

Puerto NUEVO en vez de métodos nuevos en ``ChunkRepositoryPort``: agregarle abstractos a
un puerto ya implementado rompe a todos sus dobles de test al instanciarlos. Es la misma
trampa que costó 7 tests de integración cuando ``LLMPort`` ganó ``generate_with_usage``.

AISLAMIENTO — por qué todos los métodos reciben ``org_id`` explícito:
La RLS de ``chunks`` es ``FORCE`` y filtra por el GUC ``app.current_org_id``, que se setea
con ``SET LOCAL`` y por lo tanto **muere en cada COMMIT**. Si una implementación se apoya
solo en el GUC y abre una transacción nueva sin re-setearlo, la policy evalúa
``org_id = NULL`` y devuelve **0 filas SIN error**. Pasar el ``org_id`` obliga a filtrar
también en el WHERE: defensa en profundidad, y el scope deja de ser invisible en el código.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass


@dataclass(frozen=True)
class IndexableChunk:
    """Un chunk activo con EXACTAMENTE los campos que la ingesta manda al buscador.

    Deliberadamente NO incluye ``embedding``: no va al documento, y arrastrar 1024 floats
    por fila revienta la memoria del proceso en un corpus grande.
    """

    id: str
    org_id: str
    collection_id: str
    source_id: str
    text: str
    source_url: str
    chunk_index: int
    language: str


class ChunkIndexReaderPort(abc.ABC):
    """Lee chunks activos, agrupados por source, para reindexarlos."""

    @abc.abstractmethod
    async def list_source_ids(self, org_id: str) -> list[str]:
        """Ids de sources de la org que tienen al menos un chunk activo."""
        ...

    @abc.abstractmethod
    async def list_active_chunks(self, org_id: str, source_id: str) -> list[IndexableChunk]:
        """Chunks ACTIVOS (``deleted_at IS NULL``) de una source.

        Las versiones viejas quedan como filas soft-deleteadas y NO deben indexarse: si
        entraran, BM25 devolvería texto que el usuario ya reemplazó.
        """
        ...

    @abc.abstractmethod
    async def count_active_chunks(self, org_id: str) -> int:
        """Cuántos chunks activos tiene la org. Es el ESPERADO contra el que se valida."""
        ...
