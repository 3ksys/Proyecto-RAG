"""Tripwire test — rag.tabular_formats.TABULAR_CONTENT_TYPES vs the REAL parser registry.

Design D2: `rag/` MUST NOT import `infrastructure` (where `parser_factory._REGISTRY`
lives), so `TABULAR_CONTENT_TYPES` is a hand-maintained pure frozenset that MUST stay
in sync with the registry by construction, not by discipline. This test imports the
REAL registry (mirrors `test_text_parsers.py`'s
`test_application_json_is_not_registered`-style registry-drift-gate pattern) and
fails if a new registry entry (e.g. a future CSV format) lands in NEITHER
TABULAR_CONTENT_TYPES NOR an explicit exclusion set defined here — i.e. it fails
CLOSED against silent guard blindness, not open.

This test file itself imports infrastructure (it is a test, not `rag/` production
code) — the module-under-test (`rag.tabular_formats`) does not.
"""

from __future__ import annotations

from mobeats_kb.infrastructure.parsers.parser_factory import _REGISTRY
from mobeats_kb.rag.tabular_formats import TABULAR_CONTENT_TYPES

# Every CURRENT non-tabular registry entry must be listed here EXPLICITLY. A new
# registry entry that is neither in TABULAR_CONTENT_TYPES nor in this set makes the
# test below fail — the guard's format list is not silently blind to it.
_NON_TABULAR_CONTENT_TYPES: frozenset[str] = frozenset(
    {
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",  # DOCX
        "text/plain",
        "text/markdown",
        # ingesta-pptx: a deck projects slide text, table rows and notes —
        # prose-like content, not a row-per-record dataset, so aggregate
        # questions over it are NOT declined by the guard.
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",  # PPTX
    }
)


def test_every_registered_content_type_is_tabular_or_explicitly_excluded() -> None:
    """The real registry's keys partition exactly into TABULAR + explicit non-tabular.

    If this fails, a new format was registered in parser_factory._REGISTRY without a
    corresponding decision recorded here — the aggregate guard would silently treat
    it as non-tabular (never refuse an aggregate over it) with no test signal at all.
    """
    registry_keys = set(_REGISTRY)
    accounted_for = TABULAR_CONTENT_TYPES | _NON_TABULAR_CONTENT_TYPES

    unaccounted = registry_keys - accounted_for
    assert not unaccounted, (
        f"New parser registry entr{'y is' if len(unaccounted) == 1 else 'ies are'} "
        f"neither in TABULAR_CONTENT_TYPES nor in _NON_TABULAR_CONTENT_TYPES: "
        f"{sorted(unaccounted)}. Decide tabularity and add it to one of the two sets "
        f"(rag/tabular_formats.py or this test's exclusion set)."
    )


def test_tabular_content_types_is_a_subset_of_the_real_registry() -> None:
    """Every MIME listed as tabular MUST actually be a registered parser format.

    Guards the inverse drift: a stale/typo'd MIME in TABULAR_CONTENT_TYPES that no
    longer matches any real registry key would make the guard permanently blind to
    that format (every lookup would resolve "unknown" -> proceed).
    """
    assert TABULAR_CONTENT_TYPES <= set(_REGISTRY), (
        f"TABULAR_CONTENT_TYPES contains MIME(s) not in the real registry: "
        f"{TABULAR_CONTENT_TYPES - set(_REGISTRY)}"
    )


def test_tabular_and_non_tabular_sets_do_not_overlap() -> None:
    """A content type cannot be both tabular and explicitly excluded — that would be
    an unresolved, contradictory classification hiding in the two sets."""
    overlap = TABULAR_CONTENT_TYPES & _NON_TABULAR_CONTENT_TYPES
    assert not overlap, f"Content types classified as BOTH tabular and non-tabular: {overlap}"


def test_xls_is_classified_tabular() -> None:
    """ingesta-xls: `.xls` projects one row per line in the same C1 shape as
    XLSX, so the aggregation guard declines aggregate questions over it — and
    the MIME is a real registry key, not a stale entry."""
    assert "application/vnd.ms-excel" in TABULAR_CONTENT_TYPES
    assert "application/vnd.ms-excel" in _REGISTRY


def test_xlsx_and_json_are_classified_tabular() -> None:
    """Pin the two currently-known tabular formats explicitly (documentation value)."""
    assert "application/json" in TABULAR_CONTENT_TYPES
    assert (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" in TABULAR_CONTENT_TYPES
    )
