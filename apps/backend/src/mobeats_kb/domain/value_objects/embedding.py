"""Embedding value object for the domain layer.

Only stdlib imports. No external SDKs.
"""

from __future__ import annotations

from array import array
from collections.abc import Sequence
from dataclasses import dataclass
from typing import cast

# 'f' = C float, 4 bytes per element, single precision.
#
# WHY NOT A tuple[float, ...] — THIS IS A MEASURED DECISION, NOT A STYLE ONE.
# A CPython float is a 24-byte heap object and a tuple stores 8-byte pointers to
# them, so a 1024-dim vector costs 1024 * (24 + 8) = 32 KiB. An `array('f')`
# stores the values inline: 1024 * 4 = 4 KiB. EIGHT TIMES less.
#
# That ratio decided a real incident. Ingesting one 5.6 MiB JSON produces 8,485
# chunks, and `ingest_document` holds every embedding from `embed_batch` until the
# use case returns — through persist AND the OpenSearch index. Measured:
#
#     8,485 embeddings as tuple[float]   ->  266.2 MiB
#     8,485 embeddings as array('f')     ->   33.2 MiB
#
# 266 MiB was HALF the memory of the whole job, against a pod limit of 1 GiB with
# only 94 MiB of margin (charts/mobeats-kb/values.yaml).
#
# AND NO PRECISION IS LOST THAT SURVIVES THE ROUND TRIP. pgvector's `vector` type
# is float4 — single precision — so the database truncates to exactly this width
# anyway. Holding float64 in Python was paying triple for bits the storage layer
# discards on write.
_STORAGE_TYPECODE = "f"


@dataclass(frozen=True)
class Embedding:
    """A vector embedding produced by an EmbeddingPort implementation.

    The domain does not know *how* embeddings are produced — that lives
    behind the EmbeddingPort interface in ports/embedding_port.py.

    ``values`` is declared ``Sequence[float]`` and NORMALISED to an
    ``array('f')`` in ``__post_init__``. Callers may keep passing a list or a
    tuple — every construction site gets the compact representation without
    changing a single one of them, which is why this change touches one file
    instead of every adapter and test that builds an Embedding.
    """

    values: Sequence[float]
    model: str = ""

    def __post_init__(self) -> None:
        if not self.values:
            raise ValueError("Embedding.values cannot be empty")
        # Normalise in place. `object.__setattr__` is the standard escape hatch for
        # a frozen dataclass; without it the compact form would depend on every
        # caller remembering to build one, which is exactly the kind of convention
        # that holds until the next adapter is written.
        #
        # A READ-ONLY MEMORYVIEW OVER bytes, NOT A BARE array('f'). Both are 4 KiB,
        # but `array` is MUTABLE: `emb.values[0] = 9.0` succeeds and silently
        # corrupts a value object the whole point of which is being frozen. Two
        # holders of the "same" embedding could then diverge. Verified — the first
        # version of this change shipped the mutable form and the check caught it.
        if not isinstance(self.values, memoryview):
            packed = array(_STORAGE_TYPECODE, self.values).tobytes()
            # `# type: ignore` on the cast: typeshed's memoryview.cast overloads
            # only cover integer typecodes, so it cannot express a float view.
            # The runtime behaviour is correct and pinned by the tests.
            view = memoryview(packed).cast(_STORAGE_TYPECODE)  # type: ignore[call-overload]
            object.__setattr__(self, "values", view.toreadonly())

    def __hash__(self) -> int:
        """Hash over the packed bytes.

        Defined EXPLICITLY because `hash()` on a cast memoryview raises
        ValueError ("hashing is restricted to formats 'B', 'b' or 'c'"), and the
        `frozen=True` dataclass advertises hashability. Nothing hashes an
        Embedding today, so leaving it broken would surface as a baffling
        ValueError the first time somebody put one in a set. `bytes(...)` copies
        4 KiB, which is why this is a method and not part of equality — it is
        paid only by a caller that actually hashes.
        """
        return hash((bytes(cast("memoryview", self.values)), self.model))

    @classmethod
    def from_list(cls, values: list[float], model: str = "") -> Embedding:
        """Construct an Embedding from a plain list of floats."""
        return cls(values=values, model=model)

    @property
    def dimension(self) -> int:
        """Return the dimensionality of the embedding vector."""
        return len(self.values)
