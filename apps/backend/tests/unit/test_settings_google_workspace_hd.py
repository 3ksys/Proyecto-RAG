"""``google_workspace_hd`` — fail-closed-at-boot ONLY when the issuer is Google.

identity-authz-and-areas §5, orchestrator correction (2026-08-24): the first
revision of this file made `OIDCAuthAdapter._require_workspace_domain` reject
EVERY token whenever `google_workspace_hd` was unset — which is the default,
and Keycloak/Cognito (still live during the S1->S2 transition) never emit
`hd` at all, so that revision would have broken every login the moment this
branch reached `dev`.

The fix has two halves, and this file covers the SECOND: `Settings` now
refuses to boot when `oidc_issuer` names Google (`accounts.google.com`) and
the FILTERED domain set (`google_workspace_hds`) is empty — the ONE combination
where an empty domain is actually dangerous (it would let `OIDCAuthAdapter`
skip the `hd` check against a real Google issuer, accepting personal
accounts). Note "filtered": a commas-only value is a NON-empty string and an
EMPTY set, which is exactly why the guard reads the tuple. Keycloak/Cognito issuers
with an empty domain construct fine — see
`test_non_google_issuer_with_empty_workspace_hd_is_accepted` below, the
positive control that proves this validator is scoped to Google, not a
blanket "domain must be set" rule.

The FIRST half (the adapter itself skipping the `hd` check when the setting
is empty) is covered in `tests/unit/test_oidc_adapter.py`.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError


def _clear_settings_cache() -> None:
    from mobeats_kb.api.settings import get_settings

    get_settings.cache_clear()


def test_google_issuer_with_empty_workspace_hd_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A Google issuer with no Workspace domain configured MUST fail to boot."""
    monkeypatch.setenv("OIDC_ISSUER", "https://accounts.google.com")
    monkeypatch.setenv("GOOGLE_WORKSPACE_HD", "")

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        with pytest.raises(ValidationError, match="GOOGLE_WORKSPACE_HD"):
            Settings()
    finally:
        _clear_settings_cache()


def test_google_issuer_bare_form_with_empty_workspace_hd_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The bare issuer form (`accounts.google.com`, no scheme) triggers the same gate."""
    monkeypatch.setenv("OIDC_ISSUER", "accounts.google.com")
    monkeypatch.setenv("GOOGLE_WORKSPACE_HD", "")

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        with pytest.raises(ValidationError, match="GOOGLE_WORKSPACE_HD"):
            Settings()
    finally:
        _clear_settings_cache()


def test_google_issuer_with_workspace_hd_configured_is_accepted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The positive control: same Google issuer, domain SET — constructs fine.

    Without this, the two rejection tests above could be passing for the
    wrong reason (any ValidationError at all, e.g. an unrelated field).
    """
    monkeypatch.setenv("OIDC_ISSUER", "https://accounts.google.com")
    monkeypatch.setenv("GOOGLE_WORKSPACE_HD", "mobeats.io")

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        settings = Settings()
        assert settings.google_workspace_hd == "mobeats.io"
    finally:
        _clear_settings_cache()


def test_non_google_issuer_with_empty_workspace_hd_is_accepted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The other positive control: a Keycloak issuer with NO domain configured
    boots fine — this validator is scoped to Google, not a blanket
    "domain must always be set" rule. Keycloak never emits `hd` at all, so an
    empty domain is the TRUTHFUL state for it, not a misconfiguration.
    """
    monkeypatch.setenv("OIDC_ISSUER", "http://mobeats-kb-keycloak:8080/realms/mobeats")
    monkeypatch.setenv("GOOGLE_WORKSPACE_HD", "")

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        settings = Settings()
        assert settings.google_workspace_hd == ""
    finally:
        _clear_settings_cache()


def test_google_workspace_hd_default_is_empty() -> None:
    """The class default itself is empty — no Workspace domain baked into source."""
    from mobeats_kb.api.settings import Settings

    field = Settings.model_fields["google_workspace_hd"]
    assert field.default == ""


def test_google_issuer_with_blank_only_workspace_hd_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A value holding only commas/whitespace MUST be treated as empty.

    (multi-domain-workspace-access, Q2): ``"".split(",")`` returns ``['']``,
    which is truthy, so a boot guard that tests the RAW string (or the
    unfiltered split) for truthiness would NOT fire here. The guard MUST test
    the FILTERED (stripped, blanks-dropped) collection instead — a
    comma/whitespace-only value has zero real domains configured, which is
    exactly the dangerous case this validator exists to catch.
    """
    monkeypatch.setenv("OIDC_ISSUER", "https://accounts.google.com")
    monkeypatch.setenv("GOOGLE_WORKSPACE_HD", " , , ")

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        with pytest.raises(ValidationError, match="GOOGLE_WORKSPACE_HD"):
            Settings()
    finally:
        _clear_settings_cache()


def test_google_issuer_with_multiple_workspace_hd_domains_is_accepted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two comma-separated domains construct fine AND parse into the exact tuple.

    (multi-domain-workspace-access): asserting only "no exception" would prove
    nothing about parsing — a plain multi-domain string is truthy, so the
    pre-change single-domain guard would not have rejected it either. The
    tuple assertion is what actually pins the behaviour. While this test was
    RED it failed with ``AttributeError`` because ``google_workspace_hds`` did
    not exist yet; it exists now, so the tuple comparison is the whole of what
    this test rests on.
    """
    monkeypatch.setenv("OIDC_ISSUER", "https://accounts.google.com")
    monkeypatch.setenv("GOOGLE_WORKSPACE_HD", "tekiio.com.ar,tekiio.com")

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        settings = Settings()
        assert settings.google_workspace_hds == ("tekiio.com.ar", "tekiio.com")
    finally:
        _clear_settings_cache()


def test_workspace_hd_entries_are_stripped_of_surrounding_whitespace(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Whitespace around each entry is stripped from the VALUE, not just tested.

    (RELY-002, review of multi-domain-workspace-access): the property strips
    each part TWICE — once in the comprehension's ``if part.strip()``
    predicate, and once in the value the comprehension yields. Only the
    PREDICATE was pinned by a test. Measured 2026-09-02: deleting the
    value-level ``.strip()`` left the mutant ALIVE across all 55 tests in the
    three domain-touching test files.

    The live consequence is exact, not hypothetical:
    ``googleWorkspaceHd: "tekiio.com.ar, tekiio.com"`` — with a space after
    the comma, which is how a human writes a list in YAML — parses to
    ``" tekiio.com"`` under that mutant. ``hd`` membership is EXACT equality
    (never suffix, by design), so every ``tekiio.com`` login is rejected
    while the boot guard stays quiet (the filtered set is non-empty, so it
    has nothing to complain about) and the suite stays green. That is
    precisely the production failure this change exists to fix.

    Tabs and a trailing blank entry are in the value on purpose: they pin
    that ``.strip()`` (all whitespace) is what runs, not a ``" "``-only
    replace, and that the blank tail is dropped rather than yielded as ``""``.
    """
    monkeypatch.setenv("OIDC_ISSUER", "https://accounts.google.com")
    monkeypatch.setenv("GOOGLE_WORKSPACE_HD", " tekiio.com.ar ,\ttekiio.com , ")

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        settings = Settings()
        assert settings.google_workspace_hds == ("tekiio.com.ar", "tekiio.com")
    finally:
        _clear_settings_cache()
