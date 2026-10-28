"""Unit tests for the format-agnostic XLSX shared-strings/projection budget.

Spec: openspec/changes/ingest-xlsx-source-type/specs/xlsx-ingestion-memory-bound/
      spec.md (capability `xlsx-ingestion-memory-bound`)
Design: design.md D1/D7/D8 (`xlsx_bounds.py` mirrors `json_bounds.py`: no
        `Settings` import, only raw bytes + numeric bounds in).

Pins four independent invariants:
    1. `assert_shared_strings_within_bounds` resolves the shared-strings part
       through `[Content_Types].xml` — NOT the literal `xl/sharedStrings.xml`
       path and NOT `xl/_rels/workbook.xml.rels` (design.md D7) — and raises
       `ParseError` naming `xlsx_max_shared_strings_bytes` when that member's
       governed-read byte total crosses the cap. A missing part charges 0
       and is NOT an error.
    2. `ProjectionBudget`'s three counters (rows/cells/output) are
       independent — each raises `ParseError` on ITS OWN cap, naming its own
       setting.
    3. (4R review BLOCKER 1+2) The resolver's PARITY with openpyxl's own
       resolution — same local-name-only Override matching (namespace
       IGNORED), same unconditional `PartName[1:]` slice — for a battery of
       adversarial manifests, asserted against a real openpyxl oracle, not
       merely "a non-conventional path is charged" (a symptom, not the
       invariant).
    4. (4R review BLOCKER 3) `[Content_Types].xml` itself is read and parsed
       under a governed, capped discipline — an oversized manifest is
       rejected via `xlsx_max_content_types_bytes` / `ooxml_max_members`
       before it can allocate one Element per Override entry.
"""

from __future__ import annotations

import io
import zipfile

import pytest
from openpyxl.packaging.manifest import Manifest
from openpyxl.reader.excel import SHARED_STRINGS
from openpyxl.xml.functions import fromstring as openpyxl_fromstring

from mobeats_kb.infrastructure.parsers.base import ParseError
from mobeats_kb.infrastructure.parsers.xlsx_bounds import (
    ProjectionBudget,
    assert_shared_strings_within_bounds,
)
from mobeats_kb.infrastructure.parsers.xml_shape_guard import NameShapeCaps
from tests.support import xlsx_attack_corpus

# Generous defaults for the two new [Content_Types].xml caps, used in every
# test below that is not itself exercising THOSE caps.
_GENEROUS_CONTENT_TYPES_BYTES = 1_048_576
_GENEROUS_CONTENT_TYPES_MEMBERS = 1024
# The shipped name-shape caps (xlsx-forma-nombres): every manifest here has an
# ordinary name shape, so none of them is what a test below exercises.
_NAME_SHAPE_CAPS = NameShapeCaps(
    format_name="XLSX", max_tag_bytes=65_536, max_xml_name_chars=256, max_part_distinct_names=4_096
)


def _openpyxl_resolve_shared_strings_part_name(raw: bytes) -> str | None:
    """Oracle: openpyxl's OWN resolution, replaying
    `ExcelReader.read_manifest` + `read_strings`'s exact steps
    (`fromstring` -> `Manifest.from_tree` -> `.find(SHARED_STRINGS)` ->
    `ct.PartName[1:]`) without needing a full, valid `load_workbook()` round
    trip. This is the parity test's ground truth (4R review BLOCKER 1+2,
    RISK-005) — asserting our resolver returns EXACTLY what this returns,
    for adversarial manifest shapes our own resolver's author could not be
    trusted to anticipate correctly."""
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        manifest_bytes = archive.read("[Content_Types].xml")
    root = openpyxl_fromstring(manifest_bytes)
    manifest = Manifest.from_tree(root)
    ct = manifest.find(SHARED_STRINGS)
    if ct is None:
        return None
    return ct.PartName[1:]


# ---------------------------------------------------------------------------
# D7 — shared-strings part resolution is load-bearing (BLOCKING per tasks.md 1.1/1.3)
# ---------------------------------------------------------------------------


def test_shared_strings_charge_targets_the_member_openpyxl_actually_reads() -> None:
    """The cap MUST fire against the part resolved via `[Content_Types].xml`,
    at a NON-conventional path — not the literal `xl/sharedStrings.xml`
    path, which does not even exist in this fixture. If the cap only ever
    checked the literal path, it would silently charge 0 here and this
    oversized, non-conventionally-placed table would sail through
    unbounded (tasks.md 1.1's finding: openpyxl's ExcelReader.read_strings
    resolves via self.package.find(SHARED_STRINGS) -> ct.PartName[1:])."""
    strings = xlsx_attack_corpus.unique_short_strings(1000, length=40)
    raw = xlsx_attack_corpus.shared_strings_at_nonconventional_path(
        part_name="xl/customData/oddStrings.xml", strings=strings
    )
    shape = xlsx_attack_corpus.verify_package_shape(
        raw, shared_strings_part_name="xl/customData/oddStrings.xml"
    )
    assert shape["si"] == 1000, "fixture must actually contain the declared shared-strings table"

    # The table (1000 * ~56 bytes/entry ~= 56 KB) exceeds a deliberately tiny cap.
    with pytest.raises(ParseError, match="xlsx_max_shared_strings_bytes"):
        assert_shared_strings_within_bounds(
            raw,
            max_shared_strings_bytes=1024,
            max_content_types_bytes=_GENEROUS_CONTENT_TYPES_BYTES,
            max_content_types_members=_GENEROUS_CONTENT_TYPES_MEMBERS,
            name_shape_caps=_NAME_SHAPE_CAPS,
        )


def test_shared_strings_at_nonconventional_path_under_cap_does_not_raise() -> None:
    """The same non-conventional-path resolution, but under the cap — proves
    the charge is real (not merely "always reject"), and that the mechanism
    genuinely reads the resolved part rather than always returning 0."""
    raw = xlsx_attack_corpus.shared_strings_at_nonconventional_path(
        part_name="xl/customData/oddStrings.xml", strings=["Producto", "Widget A"]
    )
    assert (
        assert_shared_strings_within_bounds(
            raw,
            max_shared_strings_bytes=1_000_000,
            max_content_types_bytes=_GENEROUS_CONTENT_TYPES_BYTES,
            max_content_types_members=_GENEROUS_CONTENT_TYPES_MEMBERS,
            name_shape_caps=_NAME_SHAPE_CAPS,
        )
        is None
    )


def test_missing_shared_strings_part_charges_zero_and_does_not_raise() -> None:
    """A workbook with no shared-strings part at all (openpyxl-written
    workbooks never have one — D10) charges 0 and is NOT an error, even at
    a cap of 0 bytes."""
    raw = xlsx_attack_corpus.all_empty_workbook()
    assert (
        assert_shared_strings_within_bounds(
            raw,
            max_shared_strings_bytes=0,
            max_content_types_bytes=_GENEROUS_CONTENT_TYPES_BYTES,
            max_content_types_members=_GENEROUS_CONTENT_TYPES_MEMBERS,
            name_shape_caps=_NAME_SHAPE_CAPS,
        )
        is None
    )


def test_shared_strings_conventional_path_over_cap_raises() -> None:
    """Sanity: the conventional `xl/sharedStrings.xml` path is ALSO resolved
    correctly (the conventional path is a fallback outcome of the same
    Content_Types-driven mechanism, never a special-cased branch)."""
    strings_xml, count = xlsx_attack_corpus.shared_strings_at_most(length=4, max_bytes=2000)
    raw = xlsx_attack_corpus.build_package(
        sheets=[
            xlsx_attack_corpus.sheet_xml(
                '<row r="1"><c r="A1" t="s"><v>0</v></c></row>', dimension="A1:A1"
            )
        ],
        shared_strings=strings_xml,
    )
    assert count > 0
    with pytest.raises(ParseError, match="xlsx_max_shared_strings_bytes"):
        assert_shared_strings_within_bounds(
            raw,
            max_shared_strings_bytes=len(strings_xml) - 1,
            max_content_types_bytes=_GENEROUS_CONTENT_TYPES_BYTES,
            max_content_types_members=_GENEROUS_CONTENT_TYPES_MEMBERS,
            name_shape_caps=_NAME_SHAPE_CAPS,
        )


# ---------------------------------------------------------------------------
# 4R review BLOCKER 1+2 — resolver PARITY with openpyxl's own resolution
# (RISK-005): a divergent resolver silently charges 0 while openpyxl still
# materialises the real shared-strings table. Asserting equivalence to a
# real openpyxl oracle tests the INVARIANT; asserting only "a non-
# conventional path is charged" tests a symptom.
# ---------------------------------------------------------------------------

_SHARED_STRINGS_CONTENT_TYPE = xlsx_attack_corpus.SHARED_STRINGS_CONTENT_TYPE


def _build_minimal_manifest_package(
    *, overrides_xml: str, extra_members: dict[str, bytes]
) -> bytes:
    """A zip containing ONLY `[Content_Types].xml` (with `overrides_xml` as
    its literal children) plus `extra_members` — the parity oracle
    (`Manifest.from_tree` + `.find()`) and our own resolver both only ever
    touch the manifest itself, so no workbook/sheet/styles scaffolding is
    needed for THIS test's invariant."""
    manifest = xlsx_attack_corpus.raw_content_types_xml(overrides_xml)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", manifest)
        for name, data in extra_members.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _resolve_via_ours(raw: bytes) -> str | None:
    from mobeats_kb.infrastructure.parsers import xlsx_bounds as xlsx_bounds_module

    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        return xlsx_bounds_module._resolve_shared_strings_part_name(
            archive,
            max_content_types_bytes=_GENEROUS_CONTENT_TYPES_BYTES,
            max_content_types_members=_GENEROUS_CONTENT_TYPES_MEMBERS,
            name_shape_caps=_NAME_SHAPE_CAPS,
        )


def test_resolver_parity_divergent_override_namespace() -> None:
    """An `Override` element declared in a DIFFERENT namespace from
    `[Content_Types].xml`'s own default — openpyxl's `Serialisable.from_tree`
    matches children by LOCAL NAME only (`localname()` strips ANY
    `{namespace}` prefix), never validating the element's own namespace."""
    overrides = (
        f'<Override xmlns="http://example.test/totally-different-ns" '
        f'PartName="/xl/sharedStrings.xml" ContentType="{_SHARED_STRINGS_CONTENT_TYPE}"/>'
    )
    raw = _build_minimal_manifest_package(
        overrides_xml=overrides,
        extra_members={"xl/sharedStrings.xml": b"<sst/>"},
    )
    expected = _openpyxl_resolve_shared_strings_part_name(raw)
    assert expected == "xl/sharedStrings.xml"  # sanity: the oracle itself must find it
    assert _resolve_via_ours(raw) == expected


def test_resolver_parity_absent_override_namespace() -> None:
    """An `Override` element with NO namespace at all (`xmlns=""` resets
    the inherited default) — same local-name-only matching applies."""
    overrides = (
        f'<Override xmlns="" PartName="/xl/sharedStrings.xml" '
        f'ContentType="{_SHARED_STRINGS_CONTENT_TYPE}"/>'
    )
    raw = _build_minimal_manifest_package(
        overrides_xml=overrides,
        extra_members={"xl/sharedStrings.xml": b"<sst/>"},
    )
    expected = _openpyxl_resolve_shared_strings_part_name(raw)
    assert expected == "xl/sharedStrings.xml"
    assert _resolve_via_ours(raw) == expected


def test_resolver_parity_part_name_without_leading_slash() -> None:
    """`PartName="Xxl/sharedStrings.xml"` (NO leading slash) — openpyxl's
    `ct.PartName[1:]` UNCONDITIONALLY strips the first character regardless
    of what it is, landing on the REAL `xl/sharedStrings.xml` (the leading
    `X` is stripped). A resolver that only slices when `.startswith("/")`
    would instead charge the never-opened decoy `Xxl/sharedStrings.xml` —
    this is the exact bypass named in the review."""
    overrides = (
        f'<Override PartName="Xxl/sharedStrings.xml" ContentType="{_SHARED_STRINGS_CONTENT_TYPE}"/>'
    )
    raw = _build_minimal_manifest_package(
        overrides_xml=overrides,
        extra_members={"xl/sharedStrings.xml": b"<sst/>"},
    )
    expected = _openpyxl_resolve_shared_strings_part_name(raw)
    assert expected == "xl/sharedStrings.xml", (
        "oracle sanity check: openpyxl's ct.PartName[1:] must land on the "
        "real part for this fixture to prove anything"
    )
    assert _resolve_via_ours(raw) == expected


def test_resolver_parity_part_name_with_doubled_leading_slash() -> None:
    """`PartName="//xl/sharedStrings.xml"` (DOUBLED leading slash) — the
    unconditional `[1:]` slice removes only ONE of the two, landing on
    `/xl/sharedStrings.xml` (with one slash still attached). Whatever
    openpyxl's exact slice produces, our resolver MUST produce the
    identical string — parity is about matching the resolution, not about
    the resulting string looking "correct"."""
    overrides = f'<Override PartName="//xl/sharedStrings.xml" ContentType="{_SHARED_STRINGS_CONTENT_TYPE}"/>'
    raw = _build_minimal_manifest_package(overrides_xml=overrides, extra_members={})
    expected = _openpyxl_resolve_shared_strings_part_name(raw)
    assert expected == "/xl/sharedStrings.xml"
    assert _resolve_via_ours(raw) == expected


# ---------------------------------------------------------------------------
# 4R review BLOCKER 3 — [Content_Types].xml itself is read/parsed under a
# governed, capped discipline (bytes AND element count), never a naive
# whole-read + unconditional DOM parse.
# ---------------------------------------------------------------------------


def test_oversized_manifest_rejected_by_content_types_byte_cap() -> None:
    """A manifest whose raw bytes cross `xlsx_max_content_types_bytes` is
    rejected via the BYTE cap specifically — few (under the 1024 element
    cap), but PADDED entries, so the byte cap is what fires, not the
    element cap (which a many-small-entries fixture would trip first)."""
    manifest = xlsx_attack_corpus.oversized_manifest_xml(entry_count=1000, padding_chars=1900)
    assert len(manifest) > 1_048_576, "fixture must actually exceed the byte cap used below"
    assert 1000 <= 1024, "entry count must stay under the element cap used below"
    raw = xlsx_attack_corpus.build_package_with_raw_content_types(
        content_types_xml=manifest, sheets=[xlsx_attack_corpus.sheet_xml("")]
    )
    with pytest.raises(ParseError, match="xlsx_max_content_types_bytes"):
        assert_shared_strings_within_bounds(
            raw,
            max_shared_strings_bytes=6_291_456,
            max_content_types_bytes=1_048_576,
            max_content_types_members=1024,
            name_shape_caps=_NAME_SHAPE_CAPS,
        )


def test_oversized_manifest_rejected_by_content_types_element_cap() -> None:
    """A manifest with more `Override` entries than `ooxml_max_members`,
    but whose raw bytes stay UNDER the byte cap (many short entries) —
    caught by the element cap independently of the byte cap, proving the
    element count is charged as its own, separate dimension."""
    manifest = xlsx_attack_corpus.oversized_manifest_xml(entry_count=2000)
    assert len(manifest) < 1_048_576, "fixture must stay under the byte cap used below"
    raw = xlsx_attack_corpus.build_package_with_raw_content_types(
        content_types_xml=manifest, sheets=[xlsx_attack_corpus.sheet_xml("")]
    )
    with pytest.raises(ParseError, match="ooxml_max_members"):
        assert_shared_strings_within_bounds(
            raw,
            max_shared_strings_bytes=6_291_456,
            max_content_types_bytes=1_048_576,
            max_content_types_members=1024,
            name_shape_caps=_NAME_SHAPE_CAPS,
        )


def test_deeply_nested_manifest_rejected_by_element_cap_regardless_of_depth() -> None:
    """Scoped-fix-validator SCOPED-002: a version of the element cap that
    counted only DIRECT children of the manifest root (`depth == 2`) left
    deeply-nested content bounded by the byte cap alone — stdlib
    `.clear()` empties an element while its still-open ANCESTOR retains it
    in the parent's children array, so elements nested several levels deep
    can accumulate well past what a "processed and discarded" model
    suggests. This fixture has ONE element at depth 2 and 1,999 more
    nested beneath it (2,000 total, small raw bytes) — must be rejected by
    the SAME element cap, not silently accepted because none of the
    nesting is a direct child."""
    manifest = xlsx_attack_corpus.deeply_nested_manifest_xml(depth=2000)
    assert len(manifest) < 1_048_576, "fixture must stay under the byte cap used below"
    raw = xlsx_attack_corpus.build_package_with_raw_content_types(
        content_types_xml=manifest, sheets=[xlsx_attack_corpus.sheet_xml("")]
    )
    with pytest.raises(ParseError, match="ooxml_max_members"):
        assert_shared_strings_within_bounds(
            raw,
            max_shared_strings_bytes=6_291_456,
            max_content_types_bytes=1_048_576,
            max_content_types_members=1024,
            name_shape_caps=_NAME_SHAPE_CAPS,
        )


def test_manifest_with_exactly_max_members_real_entries_is_accepted_not_off_by_one() -> None:
    """Regression pin: closing SCOPED-002 by counting every element
    (instead of only direct children) initially counted the `<Types>` ROOT
    element too, which would reject a LEGITIMATE manifest declaring
    EXACTLY `max_content_types_members` real Override entries (root + N
    children totalling N + 1). The root itself must NOT count against the
    cap — only its descendants."""
    overrides = "".join(
        f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for i in range(1, 1025)
    )
    manifest = xlsx_attack_corpus.raw_content_types_xml(overrides)
    raw = xlsx_attack_corpus.build_package_with_raw_content_types(
        content_types_xml=manifest, sheets=[xlsx_attack_corpus.sheet_xml("")]
    )
    assert (
        assert_shared_strings_within_bounds(
            raw,
            max_shared_strings_bytes=6_291_456,
            max_content_types_bytes=1_048_576,
            max_content_types_members=1024,
            name_shape_caps=_NAME_SHAPE_CAPS,
        )
        is None
    )


def test_manifest_at_or_under_both_caps_resolves_normally() -> None:
    """A manifest within BOTH caps proceeds to resolve normally — proves
    the two new caps are not "always reject", the same discipline every
    other cap test in this module follows."""
    raw = xlsx_attack_corpus.shared_strings_at_nonconventional_path(
        part_name="xl/customData/oddStrings.xml", strings=["Producto", "Widget A"]
    )
    assert (
        assert_shared_strings_within_bounds(
            raw,
            max_shared_strings_bytes=1_000_000,
            max_content_types_bytes=1_048_576,
            max_content_types_members=1024,
            name_shape_caps=_NAME_SHAPE_CAPS,
        )
        is None
    )


# ---------------------------------------------------------------------------
# 4R review CRITICAL 5 — an unbounded attacker string must never reach a
# diagnostic message, a log line, or a persisted JSONB field untruncated.
# ---------------------------------------------------------------------------


def test_missing_declared_part_error_message_truncates_long_part_name() -> None:
    """`[Content_Types].xml` declaring a PartName that does not exist in the
    archive echoes that name in the ParseError — its length is otherwise
    bounded only by the manifest size. Assert the echoed value is
    truncated."""
    long_decoy = "x" * 10_000
    overrides = f'<Override PartName="/{long_decoy}" ContentType="{_SHARED_STRINGS_CONTENT_TYPE}"/>'
    raw = _build_minimal_manifest_package(overrides_xml=overrides, extra_members={})

    with pytest.raises(ParseError) as exc_info:
        assert_shared_strings_within_bounds(
            raw,
            max_shared_strings_bytes=6_291_456,
            max_content_types_bytes=_GENEROUS_CONTENT_TYPES_BYTES,
            max_content_types_members=_GENEROUS_CONTENT_TYPES_MEMBERS,
            name_shape_caps=_NAME_SHAPE_CAPS,
        )
    message = str(exc_info.value)
    assert len(message) < 1_000, (
        f"error message is {len(message)} chars — the attacker-controlled "
        "part_name must be truncated before reaching a ParseError message"
    )
    assert "truncated" in message


def test_malformed_content_types_xml_raises_parse_error_not_a_raw_exception() -> None:
    """4R review exception contract (RELI-005/READ-001/RESIL-004): a valid
    zip whose [Content_Types].xml is malformed XML must raise `ParseError`
    — never a bare `xml.etree.ElementTree.ParseError` escaping this
    module's own contract (mirrors json_bounds.py / archive_bounds.py:
    only ParseError ever escapes)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", b"not-even-xml-garbage<<<")
    raw = buf.getvalue()

    with pytest.raises(ParseError):
        assert_shared_strings_within_bounds(
            raw,
            max_shared_strings_bytes=1000,
            max_content_types_bytes=_GENEROUS_CONTENT_TYPES_BYTES,
            max_content_types_members=_GENEROUS_CONTENT_TYPES_MEMBERS,
            name_shape_caps=_NAME_SHAPE_CAPS,
        )


# ---------------------------------------------------------------------------
# ProjectionBudget — three independent counters
# ---------------------------------------------------------------------------


def test_charge_row_under_cap_does_not_raise() -> None:
    budget = ProjectionBudget(max_rows=2, max_cells=100, max_output_bytes=100)
    budget.charge_row()
    budget.charge_row()


def test_charge_row_over_cap_raises_parse_error() -> None:
    budget = ProjectionBudget(max_rows=1, max_cells=100, max_output_bytes=100)
    budget.charge_row()
    with pytest.raises(ParseError, match="xlsx_max_rows"):
        budget.charge_row()


def test_charge_cells_under_cap_does_not_raise() -> None:
    budget = ProjectionBudget(max_rows=100, max_cells=10, max_output_bytes=100)
    budget.charge_cells(4)
    budget.charge_cells(4)  # cumulative 8, still under 10


def test_charge_cells_over_cap_raises_parse_error() -> None:
    budget = ProjectionBudget(max_rows=100, max_cells=10, max_output_bytes=100)
    with pytest.raises(ParseError, match="xlsx_max_cells"):
        budget.charge_cells(11)


def test_charge_output_under_cap_does_not_raise() -> None:
    budget = ProjectionBudget(max_rows=100, max_cells=100, max_output_bytes=20)
    budget.charge_output("hello")


def test_charge_output_over_cap_raises_parse_error() -> None:
    budget = ProjectionBudget(max_rows=100, max_cells=100, max_output_bytes=5)
    with pytest.raises(ParseError, match="xlsx_max_output_bytes"):
        budget.charge_output("this line is longer than 5 bytes")


def test_charge_output_is_cumulative_across_calls() -> None:
    """4R review SUGGESTION RELI-007: no prior test pinned that
    `charge_output` accumulates ACROSS calls rather than checking each
    line in isolation — two lines individually under the cap, together
    over it, must still raise on the SECOND call."""
    budget = ProjectionBudget(max_rows=100, max_cells=100, max_output_bytes=10)
    budget.charge_output("12345")  # 5 bytes, under cap alone
    assert budget.output_bytes == 5
    with pytest.raises(ParseError, match="xlsx_max_output_bytes"):
        budget.charge_output("678901")  # +6 bytes = 11 cumulative > 10


def test_counters_are_independent() -> None:
    """Crossing the row cap must not be affected by prior cell/output
    charges, and vice versa — each counter tracks only its own charges."""
    budget = ProjectionBudget(max_rows=1, max_cells=1_000, max_output_bytes=1_000)
    budget.charge_cells(500)
    budget.charge_output("some rendered line")
    budget.charge_row()
    with pytest.raises(ParseError, match="xlsx_max_rows"):
        budget.charge_row()


# ---------------------------------------------------------------------------
# XML backend guard (task 9.3) — design.md D5's STANDING CONDITION
# ---------------------------------------------------------------------------


def test_xml_backend_is_elementtree_not_lxml() -> None:
    """Every cap in Settings was derived assuming openpyxl's shared-strings/
    row reader (``openpyxl.xml.functions.iterparse``, used by both
    ``reader/strings.py:read_string_table`` and
    ``worksheet/_reader.py:WorkSheetParser``) runs on the CPython stdlib
    ``xml.etree.ElementTree`` backend, not ``lxml`` (design.md D5's standing
    condition).

    A guard on ``openpyxl.LXML`` would be USELESS here: this project already
    carries ``lxml`` transitively (``python-docx`` depends on it), so
    ``openpyxl.LXML`` is ``True`` in every process that imports openpyxl,
    regardless of any ``OPENPYXL_LXML`` override — and that flag never
    described the streaming path anyway. Reading the installed 3.1.5's
    ``openpyxl/xml/functions.py`` directly: ``iterparse`` is imported from
    stdlib ``xml.etree.ElementTree`` OUTSIDE the ``if LXML:`` branch, then
    unconditionally substituted with ``defusedxml.ElementTree.iterparse``
    (the SAME stdlib function under a DTD/entity-restricting wrapper) when
    ``DEFUSEDXML`` is enabled, which it is by default. ``lxml`` supplies
    only ``Element``/``QName``/``xmlfile``/``fromstring``/``tostring`` —
    NEVER ``iterparse``. So asserting ``openpyxl.LXML is False`` would
    assert something both TRUE-BY-ACCIDENT-OF-ENVIRONMENT-BEING-WRONG and
    MEANINGLESS: it is actually ``True`` today, and the streaming path is
    stdlib regardless. Re-measured live in this exact environment (`lxml`
    importable, `openpyxl.LXML == True`): every cap coefficient reproduced
    within noise (reference/measurements.md APPENDIX M7 — Term 1 peak
    6.745x -> 6.747x, +0.03%; retained 2.667x exact; disjointness
    `f = -0.0013`, identical to four decimals).

    NOTE on ``iterparse.__module__`` literally: reading the installed 3.1.5
    directly shows ``openpyxl.xml.functions.iterparse`` is a closure
    generated by ``defusedxml.common._generate_etree_functions`` — its
    ``__module__`` is ``"defusedxml.common"``, NEVER literally
    ``"xml.etree.ElementTree"``, regardless of the ``LXML`` flag. Asserting
    the literal module name would therefore be a task-description-vs-reality
    mismatch (a RED that could never go GREEN).

    **The actual observable, and the actual risk this guards.** The only
    property that matters is the NODE TYPE ``iterparse`` yields — parse a
    tiny fragment and confirm it is a stdlib ``xml.etree.ElementTree.Element``,
    never ``lxml.etree._Element``. This is a VERSION risk, not a
    dependency-presence risk: `lxml`'s mere presence in the dependency graph
    is already proven irrelevant to this path (above). What WOULD invalidate
    every cap is a FUTURE openpyxl release that starts routing ``iterparse``
    itself through `lxml` (unlike 3.1.5, which never does, for either
    backend). If this assertion ever fires, every one of the six cap
    coefficients in ``Settings`` (design.md D4/D5) was derived under stdlib
    ``iterparse`` and MUST be re-measured before being trusted again.
    """
    import io

    import openpyxl.xml.functions as xml_functions

    fragment = b"<root><a>1</a></root>"
    _event, node = next(iter(xml_functions.iterparse(io.BytesIO(fragment))))
    assert type(node).__module__ == "xml.etree.ElementTree", (
        f"iterparse yielded a {type(node).__module__}.{type(node).__name__} element — "
        "expected stdlib xml.etree.ElementTree.Element. This is the mechanism "
        "design.md D5's disjointness verdict (node.clear() releasing the parse "
        "tree) depends on; a different backend invalidates every cap above."
    )
