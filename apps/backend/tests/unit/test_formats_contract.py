"""Contract test for the formats-endpoint metadata table (web-source-upload-and-delete).

WHY THIS FILE EXISTS (pattern copied from tests/unit/test_fake_llm_contract.py)
--------------------------------------------------------------------------
``_FORMAT_META`` in ``api/schemas/formats.py`` is a hand-maintained dict keyed
by the parser registry's content types. Nothing enforces that every REGISTERED
format has a non-empty label and non-empty extensions — a newly added parser
(frozen decision 10: new formats must stay cheap to add) could ship with NO
metadata entry, and the runtime "degrade" path (label=content_type,
extensions=[]) would silently mask the gap in production (a GET never 500s).

This test is the drift gate: it runs over the REAL, live ``_REGISTRY`` (not a
fake), so CI fails the moment a registered format lacks proper metadata,
instead of shipping a 65-char raw MIME type as a label with no file-picker
``accept`` filter.

4R review CRITICAL 7 extends this same drift gate to ``_FORMAT_MAX_BYTES``:
each entry there names a ``Settings`` ATTRIBUTE (a string), not a value —
nothing previously verified that name actually resolves. A typo makes
``resolve_max_bytes`` raise ``AttributeError`` and 500 the ``/formats``
endpoint, with every OTHER test in the suite still green (this exact class
of bug is what made XLSX's `_FORMAT_MAX_BYTES` entry ship with zero tests
in the first place).
"""

from __future__ import annotations

import pytest


def test_every_registry_key_has_non_empty_format_metadata() -> None:
    """Every key in the REAL parser registry has a non-empty label AND a
    non-empty extensions tuple in _FORMAT_META.
    """
    from mobeats_kb.api.schemas.formats import _FORMAT_META
    from mobeats_kb.infrastructure.parsers.parser_factory import _REGISTRY

    derived_set = set(_REGISTRY)
    # Non-vacuity guard (test_fake_llm_contract.py pattern): a broken/empty
    # registry must not vacuously pass this test.
    assert derived_set, "the parser registry must not be empty"

    missing = derived_set - set(_FORMAT_META)
    assert not missing, f"_FORMAT_META missing entries for registered types: {sorted(missing)}"

    for content_type in derived_set:
        label, extensions = _FORMAT_META[content_type]
        assert label, f"{content_type!r} has an empty label in _FORMAT_META"
        assert extensions, f"{content_type!r} has empty extensions in _FORMAT_META"
        for ext in extensions:
            assert ext.startswith("."), f"{content_type!r} extension {ext!r} must start with '.'"


def test_format_meta_has_no_stale_entries_beyond_the_registry() -> None:
    """_FORMAT_META must not carry metadata for a type the registry no longer
    supports — that would silently advertise a format the API cannot ingest.
    """
    from mobeats_kb.api.schemas.formats import _FORMAT_META
    from mobeats_kb.infrastructure.parsers.parser_factory import _REGISTRY

    stale = set(_FORMAT_META) - set(_REGISTRY)
    assert not stale, f"_FORMAT_META has stale entries not in the registry: {sorted(stale)}"


def test_format_max_bytes_entries_reference_real_registered_types_and_real_settings_fields() -> (
    None
):
    """4R review CRITICAL 7: every ``_FORMAT_MAX_BYTES`` entry must (a) key
    a content_type that is actually registered, and (b) name a ``Settings``
    attribute that actually exists — a wrong attribute name here makes
    ``resolve_max_bytes`` raise ``AttributeError`` and 500 the ``/formats``
    endpoint while every other test in the suite (which never calls
    ``resolve_max_bytes`` with THIS specific content_type) stays green.
    """
    from mobeats_kb.api.schemas.formats import _FORMAT_MAX_BYTES
    from mobeats_kb.api.settings import get_settings
    from mobeats_kb.infrastructure.parsers.parser_factory import _REGISTRY

    assert _FORMAT_MAX_BYTES, "must not be vacuously empty (RELI-003 non-vacuity guard)"

    unregistered = set(_FORMAT_MAX_BYTES) - set(_REGISTRY)
    assert not unregistered, (
        f"_FORMAT_MAX_BYTES has entries for unregistered types: {sorted(unregistered)}"
    )

    settings = get_settings()
    for content_type, attr_name in _FORMAT_MAX_BYTES.items():
        assert hasattr(settings, attr_name), (
            f"_FORMAT_MAX_BYTES[{content_type!r}] names Settings attribute "
            f"{attr_name!r}, which does not exist — resolve_max_bytes would "
            "raise AttributeError and 500 the /formats endpoint"
        )
        own_cap = getattr(settings, attr_name)
        assert isinstance(own_cap, int) and own_cap > 0, (
            f"Settings.{attr_name} must be a positive int byte cap, got {own_cap!r}"
        )


def test_pptx_format_metadata_lists_only_the_pptx_extension_and_the_global_cap() -> None:
    """ingesta-pptx: `.pptx` is the ONLY extension advertised for the PPTX
    MIME (no `.pptm`/`.ppsx`/`.potx`), and PPTX has no format-specific cap —
    its effective upload cap is the global `upload_max_bytes`."""
    from mobeats_kb.api.schemas.formats import _FORMAT_META, resolve_max_bytes
    from mobeats_kb.api.settings import get_settings

    pptx = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    label, extensions = _FORMAT_META[pptx]

    assert extensions == (".pptx",)
    assert "PowerPoint" in label
    settings = get_settings()
    assert resolve_max_bytes(pptx, settings) == settings.upload_max_bytes


def test_xls_format_metadata_lists_xls_and_xlt_with_the_xls_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ingesta-xls: `.xlt` shares the MIME and the binary format of `.xls`,
    and the effective cap is `xls_max_upload_bytes`. The cap is moved off its
    default so it cannot pass by coinciding with the XLSX cap."""
    from mobeats_kb.api.schemas.formats import _FORMAT_META, resolve_max_bytes
    from mobeats_kb.api.settings import Settings

    label, extensions = _FORMAT_META["application/vnd.ms-excel"]

    assert label == "Excel 97-2003 (XLS)"
    assert extensions == (".xls", ".xlt")
    monkeypatch.setenv("XLS_MAX_UPLOAD_BYTES", str(7 * 1024 * 1024 + 3))
    settings = Settings()
    assert settings.xls_max_upload_bytes != settings.xlsx_max_upload_bytes
    assert resolve_max_bytes("application/vnd.ms-excel", settings) == 7 * 1024 * 1024 + 3
