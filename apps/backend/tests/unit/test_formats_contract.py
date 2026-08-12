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
"""

from __future__ import annotations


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
