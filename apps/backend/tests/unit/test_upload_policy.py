"""Unit tests for the PURE upload policy (web-source-upload-and-delete, design.md D7/D10).

`application/services/upload_policy.py` is intentionally I/O-free — no Starlette,
no FastAPI, no infrastructure. Strict TDD: written BEFORE the implementation.

Covers:
  - sanitize_filename: NFD-normalize + strip diacritics, unsafe-char replacement,
    basename-only (path-traversal neutralization), truncation keeping the
    extension, empty/dotfile fallback (design.md I-2, spec
    uploaded-filename-sanitization).
  - build_raw_storage_key: f"{org_id}/{source_id}/{filename}" (design.md D1/I-2).
  - assert_within_limit: raises UploadTooLargeError past the cap (design.md D7/I-1).

Threat matrix rows covered: path traversal into another org's prefix, MIME
spoofing input shape (indirectly, via filename shape only — content_type
validation itself lives in the router against the parser registry).
"""

from __future__ import annotations

import pytest

from mobeats_kb.application.services.upload_policy import (
    UploadTooLargeError,
    assert_within_limit,
    build_raw_storage_key,
    sanitize_filename,
)

# ---------------------------------------------------------------------------
# sanitize_filename — diacritics
# ---------------------------------------------------------------------------


def test_sanitize_filename_strips_diacritics() -> None:
    """NFD-normalize + strip combining marks: 'Técnico' -> no accented chars."""
    result = sanitize_filename("Técnico.pdf")
    assert "é" not in result
    assert result.endswith(".pdf")
    # Every character outside the extension dot must be from the safe charset.
    assert all(c.isascii() for c in result)


def test_sanitize_filename_real_world_diacritic_space_parenthesis_name() -> None:
    """The exact real-world filename from the PRD (spec uploaded-filename-sanitization)."""
    raw = "3ksys - Moova - Documento BRD Técnico - Integraciones Moova System y MercadoPago (BRD-DEV-006).pdf"
    result = sanitize_filename(raw)
    assert result.endswith(".pdf")
    # No diacritics, no spaces, no parentheses — only the safe charset.
    import re

    assert re.fullmatch(r"[A-Za-z0-9._-]+", result), f"unsafe chars survived: {result!r}"
    assert "é" not in result
    assert "(" not in result
    assert ")" not in result
    assert " " not in result


# ---------------------------------------------------------------------------
# sanitize_filename — path traversal (threat matrix)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw",
    [
        "../../evil.pdf",
        "a/b.pdf",
        "..\\x.pdf",
        "/etc/passwd.pdf",
        "..\\..\\..\\windows\\system32\\evil.pdf",
    ],
)
def test_sanitize_filename_neutralizes_path_traversal(raw: str) -> None:
    """Only the basename survives — no '/', '\\', or '..' segment escapes."""
    result = sanitize_filename(raw)
    assert "/" not in result
    assert "\\" not in result
    assert ".." not in result


# ---------------------------------------------------------------------------
# sanitize_filename — dotfile / empty
# ---------------------------------------------------------------------------


def test_sanitize_filename_empty_string_falls_back_to_upload() -> None:
    """An empty raw filename must not produce an empty/invalid key segment."""
    result = sanitize_filename("")
    assert result
    assert result == "upload"


def test_sanitize_filename_only_unsafe_chars_falls_back_to_upload() -> None:
    """A name made ENTIRELY of unsafe/traversal chars must not degrade to empty."""
    result = sanitize_filename("../../..")
    assert result
    assert result != ""


def test_sanitize_filename_dotfile_is_not_treated_as_empty() -> None:
    """A leading-dot filename (e.g. '.env') is a legitimate (if unusual) name —
    it must survive sanitization as a non-empty string, not collapse to ''.
    """
    result = sanitize_filename(".env")
    assert result
    assert result != ""


# ---------------------------------------------------------------------------
# sanitize_filename — truncation keeps extension
# ---------------------------------------------------------------------------


def test_sanitize_filename_truncates_long_names_but_keeps_extension() -> None:
    """A pathologically long filename must be truncated, but the extension
    (needed by the parser-registry / content-type story downstream) survives.
    """
    long_stem = "a" * 500
    result = sanitize_filename(f"{long_stem}.pdf")
    assert len(result) < 500 + 4
    assert result.endswith(".pdf")


# ---------------------------------------------------------------------------
# build_raw_storage_key
# ---------------------------------------------------------------------------


def test_build_raw_storage_key_shape() -> None:
    """Key shape is EXACTLY f'{org_id}/{source_id}/{filename}' (design.md D1/I-2) —
    byte-identical to ingest_document.py's canonical_key and workers/ingest.py's
    legacy derivation, since both are built from the same 3 components.
    """
    key = build_raw_storage_key("org-123", "source-456", "safe_name.pdf")
    assert key == "org-123/source-456/safe_name.pdf"


# ---------------------------------------------------------------------------
# assert_within_limit — cap at limit∓1
# ---------------------------------------------------------------------------


def test_assert_within_limit_passes_at_limit_minus_one() -> None:
    assert_within_limit(99, 100)  # must not raise


def test_assert_within_limit_passes_at_exactly_the_limit() -> None:
    assert_within_limit(100, 100)  # must not raise — the boundary itself is allowed


def test_assert_within_limit_raises_at_limit_plus_one() -> None:
    with pytest.raises(UploadTooLargeError):
        assert_within_limit(101, 100)
