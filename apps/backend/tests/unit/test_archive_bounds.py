"""Unit tests for the governed-read decompression bound (RISK-002-CAP).

Spec: openspec/changes/ingest-markdown-json-and-decompression-bound/specs/
      archive-decompression-bound/spec.md (capability `archive-decompression-bound`)
Design: design.md Decision 1 / Decision 4 / Interfaces.

Pins ``assert_decompression_within_bounds``'s security invariant: only bytes
ACTUALLY produced by decompression ever count against the cap, the cap is
cumulative across every member (never reset per member), and rejection
happens the instant either bound is crossed — never after the fact. Any
change to ``archive_bounds.py`` that breaks one of the tests below is a
regression, not a test to update.

Covers SC-5 (cumulative-over-cap rejection, bounded actual read), SC-6 (forged
``ZipInfo.file_size`` does not bypass the bound), SC-7 (N-member cumulative
over cap — proves the cap is cumulative, not per-member), plus the member-count
guard and the "within cap" happy path.
"""

from __future__ import annotations

import io
import struct
import zipfile

import pytest

from mobeats_kb.infrastructure.parsers.archive_bounds import assert_decompression_within_bounds
from mobeats_kb.infrastructure.parsers.base import ParseError

# ---------------------------------------------------------------------------
# Fixture builders — crafted in-memory zips, no binary fixture files needed.
# ---------------------------------------------------------------------------


def _build_zip(members: dict[str, bytes]) -> bytes:
    """Build a real, valid zip (DEFLATE) with the given {name: content} members."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in members.items():
            zf.writestr(name, content)
    return buf.getvalue()


def _build_bomb_zip(inflated_size: int, name: str = "bomb.bin") -> bytes:
    """A single member of all-zero bytes — compresses to a tiny fraction of
    its real size, so ``inflated_size`` can be large while the zip itself
    stays small (a legitimate DEFLATE property, not a corrupt file)."""
    return _build_zip({name: b"\x00" * inflated_size})


def _forge_uncompressed_size(raw: bytes, forged_size: int) -> bytes:
    """Patch BOTH the local file header's and the central directory's
    declared uncompressed-size field of the FIRST member to ``forged_size``,
    leaving the compressed bytes (and CRC) untouched — simulates an attacker
    lying about ``ZipInfo.file_size`` without altering the real payload.
    """
    patched = bytearray(raw)

    lfh_idx = patched.find(b"PK\x03\x04")
    assert lfh_idx != -1, "local file header signature not found"
    # Local file header: uncompressed size is a 4-byte LE field at offset 22.
    struct.pack_into("<I", patched, lfh_idx + 22, forged_size)

    cdh_idx = patched.find(b"PK\x01\x02")
    assert cdh_idx != -1, "central directory header signature not found"
    # Central directory header: uncompressed size is a 4-byte LE field at offset 24.
    struct.pack_into("<I", patched, cdh_idx + 24, forged_size)

    return bytes(patched)


# ---------------------------------------------------------------------------
# SC-5: cumulative-over-cap rejection, actual bytes read stay bounded.
# ---------------------------------------------------------------------------


def test_cumulative_over_cap_raises_parse_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """A single member whose TRUE inflated size crosses the cap is rejected,
    and the governed read aborts within one chunk of crossing the cap — it
    does not keep reading (and materialising) the rest of the bomb.
    """
    inflated_size = 500 * 1024  # 500 KiB — compresses to well under 1 KiB
    cap = 100 * 1024
    chunk_size = 65_536
    raw = _build_bomb_zip(inflated_size)

    bytes_actually_read = {"total": 0}
    original_read = zipfile.ZipExtFile.read

    def _spy_read(self: zipfile.ZipExtFile, n: int = -1) -> bytes:
        data = original_read(self, n)
        bytes_actually_read["total"] += len(data)
        return data

    monkeypatch.setattr(zipfile.ZipExtFile, "read", _spy_read)

    with pytest.raises(ParseError):
        assert_decompression_within_bounds(
            raw, max_total_bytes=cap, max_members=1024, chunk_size=chunk_size
        )

    assert bytes_actually_read["total"] <= cap + chunk_size, (
        f"governed read must abort within one chunk of the cap, but read "
        f"{bytes_actually_read['total']} bytes against a cap of {cap} "
        f"(+ one chunk of {chunk_size})"
    )


# ---------------------------------------------------------------------------
# SC-6: forged ZipInfo.file_size does not let a real bomb slip through.
# ---------------------------------------------------------------------------


def test_forged_small_file_size_with_real_inflation_still_rejected() -> None:
    """A member declaring a tiny ``file_size`` (attacker-controlled header)
    while actually inflating far past the cap must still be rejected — the
    bound never trusts the header, only bytes it reads itself.
    """
    real_inflated_size = 500 * 1024
    raw = _build_bomb_zip(real_inflated_size)
    forged = _forge_uncompressed_size(raw, forged_size=10)

    # Sanity: the forged archive really does report a tiny declared size.
    with zipfile.ZipFile(io.BytesIO(forged)) as zf:
        assert zf.infolist()[0].file_size == 10

    with pytest.raises(ParseError):
        assert_decompression_within_bounds(
            forged, max_total_bytes=1024, max_members=1024, chunk_size=65_536
        )


# ---------------------------------------------------------------------------
# SC-7: N members individually under the cap, cumulatively over it.
# ---------------------------------------------------------------------------


def test_cumulative_cap_is_enforced_across_members_not_per_member() -> None:
    """5 members, each 30 KiB inflated (under a 100 KiB cap individually),
    but 150 KiB cumulative — must be rejected. Proves the cap sums across
    every member rather than resetting per member.
    """
    per_member_size = 30 * 1024
    cap = 100 * 1024
    members = {f"part{i}.bin": b"\x00" * per_member_size for i in range(5)}
    raw = _build_zip(members)

    with pytest.raises(ParseError):
        assert_decompression_within_bounds(raw, max_total_bytes=cap, max_members=1024)


# ---------------------------------------------------------------------------
# Member-count guard.
# ---------------------------------------------------------------------------


def test_member_count_over_limit_raises_parse_error() -> None:
    """A zip with more members than ``max_members`` is rejected even though
    every member is tiny and the cumulative byte cap is nowhere near crossed.
    """
    members = {f"tiny{i}.bin": b"x" for i in range(5)}
    raw = _build_zip(members)

    with pytest.raises(ParseError):
        assert_decompression_within_bounds(raw, max_total_bytes=104_857_600, max_members=3)


def test_member_cap_message_names_a_setting_only_when_the_caller_passes_one() -> None:
    """ingesta-pptx: PPTX passes its own ``pptx_max_members`` and asks the
    diagnostic to name it. Every other caller passes no label, and its
    message must stay byte-for-byte what it was."""
    raw = _build_zip({f"tiny{i}.bin": b"x" for i in range(5)})

    with pytest.raises(ParseError) as unlabelled:
        assert_decompression_within_bounds(raw, max_total_bytes=104_857_600, max_members=3)
    assert str(unlabelled.value) == "Archive has 5 members, exceeding the configured limit of 3."

    with pytest.raises(ParseError) as labelled:
        assert_decompression_within_bounds(
            raw,
            max_total_bytes=104_857_600,
            max_members=3,
            max_members_setting="pptx_max_members",
        )
    assert str(labelled.value) == (
        "Archive has 5 members, exceeding the configured limit of 3 (pptx_max_members exceeded)."
    )


# ---------------------------------------------------------------------------
# Happy path — within cap, completes without raising.
# ---------------------------------------------------------------------------


def test_archive_within_cap_completes_without_raising() -> None:
    """A small, legitimate archive well under both caps must NOT raise —
    callers proceed to the real parse step."""
    raw = _build_zip({"doc.xml": b"<root>hello world</root>" * 10})

    assert_decompression_within_bounds(raw, max_total_bytes=104_857_600, max_members=1024) is None


# ---------------------------------------------------------------------------
# Corrupt / non-zip bytes wrap into ParseError (never propagate BadZipFile raw).
# ---------------------------------------------------------------------------


def test_corrupt_bytes_raise_parse_error_not_bad_zip_file() -> None:
    """Bytes that are not a valid zip at all must raise ParseError, not the
    stdlib ``zipfile.BadZipFile`` — callers only ever need to catch ParseError.
    """
    with pytest.raises(ParseError):
        assert_decompression_within_bounds(
            b"not a zip file at all", max_total_bytes=104_857_600, max_members=1024
        )
