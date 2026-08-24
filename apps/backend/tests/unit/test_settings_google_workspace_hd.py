"""``google_workspace_hd`` — fail-closed-at-boot ONLY when the issuer is Google.

identity-authz-and-areas §5, orchestrator correction (2026-08-24): the first
revision of this file made `OIDCAuthAdapter._require_workspace_domain` reject
EVERY token whenever `google_workspace_hd` was unset — which is the default,
and Keycloak/Cognito (still live during the S1->S2 transition) never emit
`hd` at all, so that revision would have broken every login the moment this
branch reached `dev`.

The fix has two halves, and this file covers the SECOND: `Settings` now
refuses to boot when `oidc_issuer` names Google (`accounts.google.com`) and
`google_workspace_hd` is empty — the ONE combination where an empty domain is
actually dangerous (it would let `OIDCAuthAdapter` skip the `hd` check against
a real Google issuer, accepting personal accounts). Keycloak/Cognito issuers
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
