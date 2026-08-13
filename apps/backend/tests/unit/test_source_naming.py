"""Unit tests for `suggest_available_name` (source-duplicate-detection, design.md D5).

PURE unit tests: a fake `SourceRepositoryPort` (in-memory `set` of taken names,
no I/O) exercises the bounded suffix loop without a real database — the SAME
principle as `tests/unit/test_upload_policy.py` for `upload_policy.py`.

Strict TDD: written BEFORE `application/services/source_naming.py` exists —
the import below is the RED failure.
"""

from __future__ import annotations

from mobeats_kb.application.services.source_naming import suggest_available_name
from mobeats_kb.ports.source_repository_port import ActiveSourceRef, SourceRepositoryPort


class _FakeSourceRepository(SourceRepositoryPort):
    """In-memory SourceRepositoryPort — only `find_active_by_name` is exercised.

    `taken` holds already-normalized (trimmed + lowercased) names, mirroring
    the SQL `lower(btrim(name, <explicit whitespace set>))` comparison — this
    fake is a TEST DOUBLE for the DB-side comparison, not a second
    implementation of it (the real normalization is I-DUP-5's single SQL
    expression; this fake only needs to behave equivalently for the specific
    inputs these tests construct).

    RELI-003 / SEV-NORMALIZATION-DIVERGENCE: Python's `.strip().lower()` below
    is now genuinely EQUIVALENT to that SQL for whitespace, because the SQL
    passes its trim character set explicitly (`" \\t\\r\\n\\v\\f"`) instead of
    relying on bare `btrim(x)`, which strips ASCII spaces only. Before that fix
    this double silently over-trimmed relative to the code under test. If the
    production trim set changes, THIS FAKE MUST CHANGE WITH IT — otherwise these
    unit tests pass against a comparison the database does not perform. The
    integration test
    `test_duplicate_lookup_trims_tabs_and_newlines_not_only_ascii_spaces`
    (tests/integration/test_source_repository.py) is what pins the real SQL.
    """

    def __init__(self, taken: set[str]) -> None:
        self._taken = {name.strip().lower() for name in taken}
        self.calls: list[str] = []

    async def insert(self, source: object) -> None:  # pragma: no cover - unused here
        raise NotImplementedError

    async def soft_delete(
        self, source_id: str, project_id: str
    ) -> object | None:  # pragma: no cover
        raise NotImplementedError

    async def repoint_manual_payload(
        self,
        source_id: str,
        project_id: str,
        storage_key: str,
        config: dict[str, object],
    ) -> str | None:  # pragma: no cover - unused here, only find_active_by_name is exercised
        raise NotImplementedError

    async def find_active_by_name(self, project_id: str, name: str) -> ActiveSourceRef | None:
        self.calls.append(name)
        normalized = name.strip().lower()
        if normalized in self._taken:
            return ActiveSourceRef(id="fake-id", name=name, source_type="manual", status="queued")
        return None


async def test_suffix_picks_first_free_candidate() -> None:
    """ "Informe.pdf" taken, " (2)" free -> the first suggested candidate is " (2)"."""
    repo = _FakeSourceRepository(taken={"Informe.pdf"})
    result = await suggest_available_name(repo, "proj-1", "Informe.pdf")
    assert result == "Informe.pdf (2)"


async def test_suffix_recollision_advances_to_next_candidate() -> None:
    """ "Informe.pdf" AND " (2)" both taken -> advances to " (3)"."""
    repo = _FakeSourceRepository(taken={"Informe.pdf", "Informe.pdf (2)"})
    result = await suggest_available_name(repo, "proj-1", "Informe.pdf")
    assert result == "Informe.pdf (3)"
    # Proves the loop actually checked (2) before advancing to (3), not luck.
    assert "Informe.pdf (2)" in repo.calls
    assert "Informe.pdf (3)" in repo.calls


async def test_suggest_available_name_returns_none_when_all_candidates_taken() -> None:
    """All 99 candidates (2..100) taken -> None (design.md "Preguntas abiertas")."""
    taken = {"Informe.pdf"} | {f"Informe.pdf ({n})" for n in range(2, 101)}
    repo = _FakeSourceRepository(taken=taken)
    result = await suggest_available_name(repo, "proj-1", "Informe.pdf")
    assert result is None
    # Exactly 99 candidates checked (2..100 inclusive) — the loop is bounded,
    # not unbounded.
    assert len(repo.calls) == 99


async def test_suggest_available_name_trims_base_before_building_candidates() -> None:
    """A base with surrounding whitespace produces a trimmed candidate (mirrors btrim, D1)."""
    repo = _FakeSourceRepository(taken={"Informe.pdf"})
    result = await suggest_available_name(repo, "proj-1", "  Informe.pdf  ")
    assert result == "Informe.pdf (2)"


async def test_suggest_available_name_treats_tab_padded_base_as_the_same_name() -> None:
    """SEV-NORMALIZATION-DIVERGENCE: a TAB-padded base must behave exactly like
    a space-padded one — same suggestion, same collision verdict.

    THIS TEST WOULD FAIL UNDER THE REJECTED OPTION (leaving the SQL on bare
    `btrim(x)` and merely correcting the comments to admit the divergence). With
    ASCII-spaces-only trimming, `"\\tInforme.pdf\\t"` does NOT normalize to
    `"informe.pdf"` server-side, so the taken name would not be recognized and
    the suffix loop would hand back `" (2)"` for a base the server considers
    free — or, from the router's side, no conflict at all where the client's
    `trim()` already reported one.

    Uses the SAME fake as the tests above, whose `.strip().lower()` is only a
    legitimate double BECAUSE the production SQL now passes an explicit trim
    character set covering tab/CR/LF.
    """
    repo = _FakeSourceRepository(taken={"Informe.pdf"})

    tab_padded = await suggest_available_name(repo, "proj-1", "\tInforme.pdf\t")
    assert tab_padded == "Informe.pdf (2)", (
        "a tab-padded base must produce the same suggestion as a space-padded "
        "one — anything else means the client and the server disagree about "
        "whether the padded name is the same name"
    )

    newline_padded = await suggest_available_name(repo, "proj-1", "\nInforme.pdf\r\n")
    assert newline_padded == "Informe.pdf (2)"

    # And the collision itself is recognized: the loop had to SKIP the base and
    # land on (2), which only happens if the padded base normalized onto the
    # taken name.
    assert "Informe.pdf (2)" in repo.calls
