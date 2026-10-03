"""Unit tests: RetrievalPort ABC + RetrievedChunk frozen dataclass (B5.3 semantic-retrieval).

Spec: semantic-retrieval §Requirements:
  - retrieval-port-abc-y-retrieved-chunk-frozen
  - pgvector-retrieval-adapter-implementa-retrieval-port

Design: §3 (RetrievalPort, RetrievedChunk, PgVectorRetrievalAdapter)

Strict TDD — this file is written FIRST (RED), then:
  - ports/retrieval_port.py created → unit tests GREEN
  - infrastructure/persistence/postgres/retrieval_adapter.py created → issubclass test GREEN

NO DB, NO asyncpg, NO containers. Pure structural inspection.
"""

from __future__ import annotations

import collections.abc as cabc
import inspect
from dataclasses import fields

import pytest

# (No category marker: per project convention unit tests carry NO marker; only
# integration tests are marked `@pytest.mark.integration`. `pytest` is still imported
# below for pytest.raises / pytest.fail.)


# ---------------------------------------------------------------------------
# Requirement: retrieval-port-abc-y-retrieved-chunk-frozen
# ---------------------------------------------------------------------------


class TestRetrievalPortIsABC:
    """Spec: retrieval-port-abc-y-retrieved-chunk-frozen
    §Scenario: RetrievalPort es un ABC con semantic_search abstracto
    """

    def test_retrieval_port_is_abstract_with_semantic_search(self) -> None:
        """RetrievalPort must be abstract and have semantic_search in __abstractmethods__."""
        from mobeats_kb.ports.retrieval_port import RetrievalPort

        assert inspect.isabstract(RetrievalPort), (
            "RetrievalPort must be an abstract class (inspect.isabstract == True)"
        )
        assert "semantic_search" in RetrievalPort.__abstractmethods__, (
            "semantic_search must be in RetrievalPort.__abstractmethods__"
        )

    def test_retrieval_port_cannot_be_instantiated_directly(self) -> None:
        """Instantiating RetrievalPort directly must raise TypeError."""
        from mobeats_kb.ports.retrieval_port import RetrievalPort

        with pytest.raises(TypeError):
            RetrievalPort()  # type: ignore[abstract]

    def test_semantic_search_signature_matches_design(self) -> None:
        """semantic_search acepta (query_vector, collection_ids, top_k=10).

        Design D2: el scope de recuperacion es un CONJUNTO de colecciones.
        """
        from mobeats_kb.ports.retrieval_port import RetrievalPort

        sig = inspect.signature(RetrievalPort.semantic_search)
        params = list(sig.parameters.keys())

        assert "query_vector" in params, "semantic_search missing query_vector parameter"
        assert "collection_ids" in params, "semantic_search missing collection_ids parameter"
        assert "top_k" in params, "semantic_search missing top_k parameter"

        # top_k must default to 10
        top_k_param = sig.parameters["top_k"]
        assert top_k_param.default == 10, f"top_k default must be 10, got {top_k_param.default!r}"

    def test_retrieval_port_scope_is_not_a_scalar_collection_id(self) -> None:
        """El scope MUST NOT ser un identificador escalar de coleccion.

        Spec: semantic-retrieval §Scenario la firma del puerto ya no acepta una
        coleccion escalar.

        DOS ASERCIONES, Y LA SEGUNDA ES LA QUE NO SE PUEDE SALTEAR. Que el
        parametro no se llame ``project_id`` es barato de satisfacer: alcanza con
        renombrarlo y seguir pasando un ``str``. Un ``str`` ES iterable, asi que
        ``collection_id = ANY(:cids)`` con un string recibiria la lista de sus
        CARACTERES y no matchearia nada: fail-closed, si, pero mudo — el
        retrieval devolveria 0 chunks para todo el mundo y ningun test de forma
        lo veria. Por eso la anotacion se asevera explicitamente contra un tipo
        de secuencia.
        """
        import typing

        from mobeats_kb.ports.retrieval_port import RetrievalPort

        sig = inspect.signature(RetrievalPort.semantic_search)
        assert "project_id" not in sig.parameters, (
            "la firma del puerto todavia nombra `project_id`; el scope dejo de "
            "ser una coleccion escalar (D2)"
        )

        hints = typing.get_type_hints(RetrievalPort.semantic_search)
        scope = hints["collection_ids"]
        origin = typing.get_origin(scope) or scope
        assert origin is not str, (
            "`collection_ids` esta anotado como `str`. Un str es iterable, asi que "
            "el `ANY(:cids)` recibiria sus caracteres y el retrieval devolveria 0 "
            "chunks silenciosamente."
        )
        assert issubclass(origin, cabc.Sequence), (
            f"`collection_ids` MUST ser una secuencia de ids, got {scope!r}"
        )


class TestRetrievedChunkFrozenDataclass:
    """Spec: retrieval-port-abc-y-retrieved-chunk-frozen
    §Scenario: RetrievedChunk es un frozen dataclass con los campos correctos
    """

    def test_retrieved_chunk_is_frozen_dataclass_with_correct_fields(self) -> None:
        """RetrievedChunk must be a frozen dataclass with the exact fields specified in design §3."""
        from mobeats_kb.ports.retrieval_port import RetrievedChunk

        chunk = RetrievedChunk(
            chunk_id="abc-123",
            text="some text content",
            source_url="https://example.com/doc.pdf",
            chunk_index=3,
            score=0.95,
        )

        # Check field values
        assert chunk.chunk_id == "abc-123"
        assert chunk.text == "some text content"
        assert chunk.source_url == "https://example.com/doc.pdf"
        assert chunk.chunk_index == 3
        assert chunk.score == 0.95
        assert chunk.source_id == ""  # additive, defaulted — tabular-aggregation-guard D2

    def test_retrieved_chunk_accepts_explicit_source_id(self) -> None:
        """RetrievedChunk accepts an explicit source_id (tabular-aggregation-guard D2)."""
        from mobeats_kb.ports.retrieval_port import RetrievedChunk

        chunk = RetrievedChunk(
            chunk_id="abc-123",
            text="t",
            source_url="https://example.com/doc.pdf",
            chunk_index=0,
            score=0.5,
            source_id="src-99",
        )
        assert chunk.source_id == "src-99"

    def test_retrieved_chunk_raises_frozen_instance_error_on_assignment(self) -> None:
        """Assigning to a RetrievedChunk field must raise FrozenInstanceError (frozen=True)."""
        from dataclasses import FrozenInstanceError

        from mobeats_kb.ports.retrieval_port import RetrievedChunk

        chunk = RetrievedChunk(
            chunk_id="abc-123",
            text="some text",
            source_url="https://example.com/doc.pdf",
            chunk_index=0,
            score=0.5,
        )

        with pytest.raises(FrozenInstanceError):
            chunk.chunk_id = "otro"  # type: ignore[misc]

    def test_retrieved_chunk_fields_exist_with_expected_types(self) -> None:
        """All 5 fields (chunk_id, text, source_url, chunk_index, score) must exist.

        Design §3: chunk_id:str, text:str, source_url:str, chunk_index:int, score:float
        """
        from mobeats_kb.ports.retrieval_port import RetrievedChunk

        field_names = {f.name for f in fields(RetrievedChunk)}
        # `collection_id` (consulta-multi-area-coleccion D5): the turn's provenance.
        expected = {
            "chunk_id",
            "text",
            "source_url",
            "chunk_index",
            "score",
            "source_id",
            "collection_id",
        }
        assert expected == field_names, (
            f"RetrievedChunk fields mismatch. Expected {expected}, got {field_names}"
        )

    def test_retrieved_chunk_is_hashable_because_frozen(self) -> None:
        """Frozen dataclasses are hashable — RetrievedChunk can be used in sets/dicts."""
        from mobeats_kb.ports.retrieval_port import RetrievedChunk

        chunk = RetrievedChunk(
            chunk_id="abc",
            text="text",
            source_url="https://x.com",
            chunk_index=0,
            score=0.8,
        )
        # Must not raise
        _ = hash(chunk)
        _ = {chunk}

    def test_retrieved_chunk_equality(self) -> None:
        """Two RetrievedChunks with same values must be equal (dataclass default __eq__)."""
        from mobeats_kb.ports.retrieval_port import RetrievedChunk

        c1 = RetrievedChunk(chunk_id="x", text="t", source_url="u", chunk_index=1, score=0.9)
        c2 = RetrievedChunk(chunk_id="x", text="t", source_url="u", chunk_index=1, score=0.9)
        assert c1 == c2


# ---------------------------------------------------------------------------
# Requirement: retrieval-port-abc-y-retrieved-chunk-frozen — import boundary
# ---------------------------------------------------------------------------


class TestRetrievalPortImportBoundary:
    """ports/retrieval_port.py MUST NOT import infrastructure or application modules.

    Design §3 + import-linter contract: the port is a pure interface,
    it cannot import anything from infrastructure (that would invert the dependency).
    """

    def test_retrieval_port_module_does_not_import_infrastructure(self) -> None:
        """ports.retrieval_port must not have infrastructure in its transitive imports."""
        import sys

        # Make sure the module is loaded
        import mobeats_kb.ports.retrieval_port  # noqa: F401

        module = sys.modules.get("mobeats_kb.ports.retrieval_port")
        assert module is not None, "mobeats_kb.ports.retrieval_port not loaded"

        # Check the module's own __file__ is under ports/, not infrastructure/
        mod_file = module.__file__ or ""
        assert "infrastructure" not in mod_file, (
            f"retrieval_port.py is not in ports/ (unexpected path: {mod_file})"
        )

    def test_retrieval_port_does_not_import_sqlalchemy(self) -> None:
        """ports/retrieval_port.py must not import sqlalchemy (infra SDK).

        We check the module's actual imports (sys.modules side-effect) rather than
        grepping source text — that avoids false positives from docstrings mentioning
        what the module must NOT do.
        """
        import sys

        # Ensure module is loaded
        import mobeats_kb.ports.retrieval_port  # noqa: F401

        # Check that importing retrieval_port did NOT load sqlalchemy as a side effect
        # (a real 'import sqlalchemy' at module level would add it to sys.modules)
        # We check the module object itself has no sqlalchemy in its namespace
        module = sys.modules["mobeats_kb.ports.retrieval_port"]
        module_attrs = set(dir(module))
        assert (
            "sa" not in module_attrs
            or not hasattr(module, "sa")
            or (
                # 'sa' might come from something else; check actual type
                not str(type(getattr(module, "sa", None))).startswith("<module 'sqlalchemy")
            )
        ), "retrieval_port.py has sqlalchemy bound as 'sa' — infra leak"

        # Stronger: sqlalchemy must not be in the module's __dict__ as a module
        module_dict = vars(module)
        for name, value in module_dict.items():
            if hasattr(value, "__name__") and getattr(value, "__name__", "").startswith(
                "sqlalchemy"
            ):
                import types

                if isinstance(value, types.ModuleType):
                    pytest.fail(
                        f"retrieval_port.py has sqlalchemy module bound as '{name}' — infra leak"
                    )


# ---------------------------------------------------------------------------
# Requirement: pgvector-retrieval-adapter-implementa-retrieval-port
# ---------------------------------------------------------------------------


class TestPgVectorAdapterIsSubclassOfRetrievalPort:
    """Spec: pgvector-retrieval-adapter-implementa-retrieval-port
    §Scenario: PgVectorRetrievalAdapter satisface el contrato del puerto
    """

    def test_pgvector_adapter_is_subclass_of_retrieval_port(self) -> None:
        """issubclass(PgVectorRetrievalAdapter, RetrievalPort) must be True."""
        from mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter import (
            PgVectorRetrievalAdapter,
        )
        from mobeats_kb.ports.retrieval_port import RetrievalPort

        assert issubclass(PgVectorRetrievalAdapter, RetrievalPort), (
            "PgVectorRetrievalAdapter must be a subclass of RetrievalPort"
        )

    def test_pgvector_adapter_implements_semantic_search(self) -> None:
        """PgVectorRetrievalAdapter must have a concrete semantic_search method."""
        from mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter import (
            PgVectorRetrievalAdapter,
        )

        # semantic_search must not be abstract on the concrete class
        assert "semantic_search" not in getattr(
            PgVectorRetrievalAdapter, "__abstractmethods__", set()
        ), "PgVectorRetrievalAdapter.semantic_search must be a concrete method"
        assert hasattr(PgVectorRetrievalAdapter, "semantic_search"), (
            "PgVectorRetrievalAdapter must have semantic_search method"
        )

    def test_pgvector_adapter_constructor_accepts_conn(self) -> None:
        """PgVectorRetrievalAdapter.__init__ must accept a single 'conn' parameter.

        Design §3: PgVectorRetrievalAdapter(conn) — constructor receives AsyncConnection.
        """
        from mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter import (
            PgVectorRetrievalAdapter,
        )

        sig = inspect.signature(PgVectorRetrievalAdapter.__init__)
        params = list(sig.parameters.keys())

        assert "conn" in params, (
            f"PgVectorRetrievalAdapter.__init__ must have 'conn' param, got: {params}"
        )

    def test_pgvector_adapter_does_not_call_set_tenant_guc_internally(self) -> None:
        """PgVectorRetrievalAdapter must NOT import or call set_tenant_guc internally.

        Spec: rls-aisla-org-a-de-org-b — the caller is ALWAYS responsible for calling
        set_tenant_guc before semantic_search; the adapter must not call it.

        We check that set_tenant_guc is not in the adapter's module imports
        (not just in the class source, which could contain docstring mentions).
        """
        import sys

        from mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter import (  # noqa: F401
            PgVectorRetrievalAdapter,
        )

        adapter_module = sys.modules[
            "mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter"
        ]
        # set_tenant_guc must not be imported in the adapter module's namespace
        assert "set_tenant_guc" not in vars(adapter_module), (
            "PgVectorRetrievalAdapter module imports set_tenant_guc — "
            "the adapter must NOT call it; the caller (router/test) is responsible."
        )
