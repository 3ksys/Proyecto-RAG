"""Unit tests for application/services/text_sanitization.py — sanitize_text.

Spec: openspec/changes/ingest-nul-sanitization-and-worker-logging/specs/text-sanitization/spec.md
Design: D1/D2, invariant I-NUL-1.

Strict TDD: written FIRST (RED — module does not exist yet), then implementation (GREEN).

Scope reminder (explicit product decision, NOT a style choice): sanitize_text removes
ONLY U+0000 (NUL). It MUST NOT touch any other C0 control character, lone surrogate, or
`\\ufffe`/`\\uffff` — those are ugly but harmless, and stripping them would silently alter
client document text the RAG later quotes verbatim.
"""

from __future__ import annotations

from mobeats_kb.application.services.text_sanitization import sanitize_text
from mobeats_kb.application.services.upload_policy import build_raw_storage_key


def test_sanitize_removes_nul_before_persist_chunks() -> None:
    """A single U+0000 embedded in text is removed; surrounding text is preserved."""
    assert sanitize_text("a\x00b") == "ab"


def test_sanitize_preserves_non_nul_control_characters() -> None:
    """`\\x0B` (vertical tab), `\\x1F` (unit separator) and `\\t` pass byte-identical.

    Explicitly rejected alternative (spec text-sanitization): stripping the full C0
    control range. Only U+0000 is in scope.
    """
    text = "a\x0bb\x1fc\td"
    assert sanitize_text(text) == text


def test_sanitize_only_nul_text_becomes_empty_string() -> None:
    """A text composed entirely of U+0000 sanitizes down to the empty string."""
    assert sanitize_text("\x00\x00") == ""


def test_sanitize_text_without_nul_returns_equal_string() -> None:
    """Text with no U+0000 at all comes back unchanged."""
    text = "hello world, no nulls here."
    assert sanitize_text(text) == text


def test_sanitization_does_not_affect_raw_storage_key() -> None:
    """build_raw_storage_key never receives chunk text — sanitizing text cannot
    change the storage key, because the function's signature has no text parameter
    at all (regression guard against a future signature change).
    """
    org_id = "org-1"
    source_id = "src-1"
    filename = "doc.pdf"

    key_before = build_raw_storage_key(org_id, source_id, filename)
    # Simulate the presence of NUL-laden chunk text elsewhere in the pipeline —
    # it has no bearing on the key, since the function doesn't accept it.
    _ = sanitize_text("irrelevant\x00text")
    key_after = build_raw_storage_key(org_id, source_id, filename)

    assert key_before == key_after == f"{org_id}/{source_id}/{filename}"
