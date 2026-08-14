"""MG-1 — live headroom-measurement gate for the OOXML decompression bound.

ingest-markdown-json-and-decompression-bound, design.md Decision 1.

design.md's measurement table (compressed vs expanded bytes for several DOCX
profiles) is a POINT-IN-TIME measurement, not a fact that stays true forever
as the corpus of "legitimate DOCX" documents changes. This test is the
blocking gate design.md promised in its place: it GENERATES DOCX profiles
live via python-docx (not a copy of the table), measures them with the same
governed-read technique as ``archive_bounds.py`` (open each member, read in
chunks, sum bytes actually produced), and asserts the worst legitimate
expansion still leaves >= 4x headroom under the configured cap. If the
corpus ever regresses below that headroom, THIS test fails — not silently
drifting truth in a doc comment.
"""

from __future__ import annotations

import io
import os
import pathlib
import struct
import zipfile
import zlib

import pytest

from mobeats_kb.api.settings import get_settings

FIXTURES = pathlib.Path(__file__).parent.parent / "fixtures"

_MIN_HEADROOM = 4.0


# ---------------------------------------------------------------------------
# Measurement helper — same governed-read technique as archive_bounds.py:
# open each member, read in bounded chunks, sum bytes ACTUALLY produced.
# Never reads ZipInfo.file_size.
# ---------------------------------------------------------------------------


def _measure(raw: bytes, *, chunk_size: int = 65_536) -> tuple[int, int, int]:
    """Return (compressed_size, expanded_size, member_count) for a zip container."""
    total_expanded = 0
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        infolist = archive.infolist()
        for member in infolist:
            with archive.open(member) as entry:
                while True:
                    chunk = entry.read(chunk_size)
                    if not chunk:
                        break
                    total_expanded += len(chunk)
    return len(raw), total_expanded, len(infolist)


# ---------------------------------------------------------------------------
# Profile generators — built live with python-docx, not copied fixtures.
# ---------------------------------------------------------------------------


def _docx_bytes(build: object) -> bytes:
    """Run a python-docx ``build(document)`` callback and return the saved bytes."""
    import docx

    document = docx.Document()
    build(document)  # type: ignore[operator]
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def _build_long_text(document: object, paragraphs: int = 3000) -> None:
    for i in range(paragraphs):
        document.add_paragraph(  # type: ignore[attr-defined]
            f"Paragraph {i}: the quick brown fox jumps over the lazy dog. "
            "Mobeats Knowledge Platform ingests documents for retrieval."
        )


def _make_noise_png(width: int, height: int, *, seed: bytes = b"mg1-noise-seed") -> bytes:
    """A real, valid, small PNG filled with incompressible random pixel data —
    embedded media is already compressed, so it does not shrink much further
    inside the zip container (design.md: "embedded media are already
    compressed (~1.0x)").
    """

    def _chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)  # 8-bit RGB
    row_bytes = width * 3
    raw = bytearray()
    for _ in range(height):
        raw.append(0)  # filter type: None
        raw.extend(os.urandom(row_bytes))
    idat = zlib.compress(bytes(raw), level=6)
    return sig + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")


def _build_image_heavy(document: object) -> None:
    png_bytes = _make_noise_png(900, 900)
    document.add_paragraph("Image-heavy profile.")  # type: ignore[attr-defined]
    document.add_picture(io.BytesIO(png_bytes))  # type: ignore[attr-defined]


def _build_many_styles(document: object) -> None:
    heading_styles = [f"Heading {n}" for n in range(1, 10)]
    for i in range(300):
        style = heading_styles[i % len(heading_styles)]
        document.add_heading(f"Section {i}", level=(i % 9) + 1)  # type: ignore[attr-defined]
        paragraph = document.add_paragraph()  # type: ignore[attr-defined]
        run_bold = paragraph.add_run(f"Bold run {i} in style {style}. ")
        run_bold.bold = True
        run_italic = paragraph.add_run(f"Italic run {i}. ")
        run_italic.italic = True
        run_plain = paragraph.add_run("Plain run with default formatting.")
        run_plain.underline = i % 2 == 0


# ---------------------------------------------------------------------------
# The gate.
# ---------------------------------------------------------------------------


def test_worst_legitimate_expansion_leaves_at_least_4x_headroom() -> None:
    """Generate the DOCX corpus live, measure it, print the table, and assert
    the worst observed expansion leaves >= 4x headroom under the configured
    ``ooxml_max_decompressed_bytes`` cap.
    """
    cap = get_settings().ooxml_max_decompressed_bytes

    profiles: dict[str, bytes] = {
        "repo fixture: sample.docx": (FIXTURES / "sample.docx").read_bytes(),
        "repo fixture: sample_empty.docx": (FIXTURES / "sample_empty.docx").read_bytes(),
        "generated: long text (~3000 paragraphs)": _docx_bytes(_build_long_text),
        "generated: image-heavy (900x900 noise)": _docx_bytes(_build_image_heavy),
        "generated: many styles (300 headings/runs)": _docx_bytes(_build_many_styles),
    }

    rows: list[tuple[str, int, int, float, int]] = []
    for name, raw in profiles.items():
        compressed, expanded, members = _measure(raw)
        ratio = expanded / compressed if compressed else 0.0
        rows.append((name, compressed, expanded, ratio, members))

    print("\nMG-1 — live OOXML expansion headroom measurement")
    print(f"{'Profile':<45} {'Compressed':>12} {'Expanded':>12} {'Ratio':>8} {'Members':>8}")
    for name, compressed, expanded, ratio, members in rows:
        print(f"{name:<45} {compressed:>12} {expanded:>12} {ratio:>7.1f}x {members:>8}")

    worst_name, _, worst_expanded, worst_ratio, _ = max(rows, key=lambda r: r[2])
    headroom = cap / worst_expanded if worst_expanded else float("inf")
    print(
        f"\nWorst legitimate expansion: {worst_name!r} -> {worst_expanded} bytes "
        f"(ratio {worst_ratio:.1f}x). Cap: {cap} bytes. Headroom: {headroom:.1f}x."
    )

    assert headroom >= _MIN_HEADROOM, (
        f"MG-1 FAILED: worst legitimate DOCX profile {worst_name!r} expands to "
        f"{worst_expanded} bytes, leaving only {headroom:.1f}x headroom under the "
        f"configured cap of {cap} bytes (required >= {_MIN_HEADROOM}x). The cap "
        f"default in Settings.ooxml_max_decompressed_bytes must be revisited."
    )


@pytest.mark.parametrize("fixture_name", ["sample.docx", "sample_empty.docx"])
def test_repo_fixtures_are_measured_with_nonzero_compressed_size(fixture_name: str) -> None:
    """Sanity guard: the repo fixtures used above must actually exist and be
    non-trivial zip containers — a missing/empty fixture would silently drop
    a row from the MG-1 table without failing anything.
    """
    raw = (FIXTURES / fixture_name).read_bytes()
    compressed, expanded, members = _measure(raw)
    assert compressed > 0
    assert expanded > 0
    assert members > 0
