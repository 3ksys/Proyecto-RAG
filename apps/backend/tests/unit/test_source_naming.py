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

    RELI-003 / SEV-NORMALIZATION-DIVERGENCE / FIXD-2: Python's `.strip().lower()`
    below is genuinely EQUIVALENT to that SQL for whitespace, because the SQL
    passes its trim character set explicitly instead of relying on bare
    `btrim(x)` (which strips ASCII spaces only). That equivalence is now
    ASSERTED, not assumed — see
    `test_fake_repository_whitespace_normalization_matches_the_production_set`
    below, which walks the production `_TRIM_CHARS` and fails if any character
    in it survives Python's `str.strip()`. Before these fixes this double
    silently over-trimmed relative to the code under test.

    The set covers ASCII whitespace AND the Unicode space separators (U+00A0
    NBSP, U+1680, U+2000..U+200A, U+2028/29, U+202F, U+205F, U+3000), which is
    exactly what `str.strip()` removes. U+FEFF is deliberately NOT in it: JS
    `trim()` strips it but Python `str.strip()` does NOT, so including it would
    break this very equivalence (see the production comment for the full
    rationale). The integration tests
    `test_duplicate_lookup_trims_tabs_and_newlines_not_only_ascii_spaces` and
    `test_duplicate_lookup_trims_unicode_whitespace_like_the_client_trim`
    (tests/integration/test_source_repository.py) are what pin the real SQL.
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

    async def find_retry_candidate(
        self, source_id: str, collection_id: str
    ) -> object | None:  # pragma: no cover - unused here
        raise NotImplementedError

    async def requeue_failed(
        self, source_id: str, collection_id: str
    ) -> object | None:  # pragma: no cover - unused here
        raise NotImplementedError

    async def restore_failed(
        self, source_id: str, previous_diagnostic: str | None
    ) -> bool:  # pragma: no cover - unused here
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


async def test_suggest_available_name_treats_nbsp_padded_base_as_the_same_name() -> None:
    """FIXD-2: a NBSP-padded base must behave exactly like a space-padded one.

    THIS TEST WOULD FAIL UNDER THE REJECTED OPTION (b) — leaving the SQL trim
    set ASCII-only and merely correcting the comments to admit the divergence.
    U+00A0 is stripped by BOTH `String.prototype.trim()` (the client pre-check)
    and Python's `str.strip()`, but an ASCII-only `btrim` set strips none of it,
    so the padded base would not normalize onto the taken name: the suffix loop
    would hand back the base itself as "free" while the browser had already
    reported a conflict. NBSP is a routine Word/Excel/web paste artifact, not an
    exotic code point.

    `str.strip()` here is `suggest_available_name`'s own PRESENTATION trim; the
    point of the assertion is that its result stays consistent with the
    collision verdict the SQL performs.
    """
    repo = _FakeSourceRepository(taken={"Informe.pdf"})

    nbsp_padded = await suggest_available_name(repo, "proj-1", "\u00a0Informe.pdf\u00a0")
    assert nbsp_padded == "Informe.pdf (2)", (
        "a NBSP-padded base must produce the same suggestion as a space-padded "
        "one — anything else means the client's trim() and the server's btrim "
        "disagree about whether the padded name is the same name (FIXD-2)"
    )
    assert "Informe.pdf (2)" in repo.calls

    ideographic_padded = await suggest_available_name(repo, "proj-1", "\u3000Informe.pdf\u3000")
    assert ideographic_padded == "Informe.pdf (2)"


def test_fake_repository_whitespace_normalization_matches_the_production_set() -> None:
    """RELI-003: the fake's `.strip()` double must not drift from the real SQL.

    Every character in the production `_TRIM_CHARS` MUST also be stripped by
    Python's `str.strip()`, or `_FakeSourceRepository` normalizes differently
    from the database and every unit test above passes against a comparison
    Postgres does not perform. This turns the fake's "keep them aligned" comment
    into an executable assertion instead of a hope, and it is what fails if
    someone adds e.g. U+FEFF to the production set (JS `trim()` strips U+FEFF,
    Python `str.strip()` does not).

    Reaching into the private `_TRIM_CHARS` is deliberate: the whole point is to
    pin the EXACT value the SQL binds, not a copy of it.
    """
    from mobeats_kb.infrastructure.persistence.postgres.source_repository import _TRIM_CHARS

    not_stripped = sorted(f"U+{ord(c):04X}" for c in set(_TRIM_CHARS) if f"X{c}".strip() != "X")
    assert not not_stripped, (
        f"these characters are in the production SQL trim set but survive "
        f"Python's str.strip(): {not_stripped}. `_FakeSourceRepository` and "
        f"`suggest_available_name`'s `base.strip()` therefore normalize "
        f"DIFFERENTLY from the database — either drop them from _TRIM_CHARS or "
        f"stop relying on str.strip() as the equivalent"
    )
    # Sanity: the set must actually contain the Unicode separators FIXD-2 added,
    # so a regression that reverts it to ASCII-only fails HERE too, not only in
    # the integration test that needs a live Postgres.
    for cp in (0x00A0, 0x2028, 0x3000):
        assert chr(cp) in _TRIM_CHARS, f"U+{cp:04X} must be in the SQL trim set (FIXD-2)"
