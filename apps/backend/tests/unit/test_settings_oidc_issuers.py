"""``Settings.oidc_issuers`` — both Google spellings, and ONLY for Google (RISK-003).

``oidc_adapter.py`` has documented since S2 that it accepts both
``accounts.google.com`` and ``https://accounts.google.com``, and typed its
``issuer`` parameter ``str | tuple[str, ...]`` to allow it — but the composition
root passed the raw ``str``, so one of the two spellings got a 401 with nothing
in the log explaining why. These tests pin the derivation that closes that gap
AND the limit on it: no other issuer gains a second accepted value.
"""

from __future__ import annotations

import pytest

from mobeats_kb.api.settings import Settings

_KEYCLOAK = "http://mobeats-kb-keycloak:8080/realms/mobeats"
_GOOGLE_BARE = "accounts.google.com"
_GOOGLE_HTTPS = "https://accounts.google.com"


def _settings(monkeypatch: pytest.MonkeyPatch, issuer: str) -> Settings:
    monkeypatch.setenv("OIDC_ISSUER", issuer)
    # Google issuers refuse to boot without a Workspace domain
    # (`_require_google_workspace_hd_when_google_is_the_issuer`).
    monkeypatch.setenv("GOOGLE_WORKSPACE_HD", "mobeats.io")
    return Settings()


def test_google_https_issuer_accepts_both_spellings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Configured with the discovery-document form, the bare form is accepted too."""
    assert set(_settings(monkeypatch, _GOOGLE_HTTPS).oidc_issuers) == {
        _GOOGLE_BARE,
        _GOOGLE_HTTPS,
    }


def test_google_bare_issuer_accepts_both_spellings(monkeypatch: pytest.MonkeyPatch) -> None:
    """And symmetrically: configuring the bare form must not reject the https one."""
    assert set(_settings(monkeypatch, _GOOGLE_BARE).oidc_issuers) == {
        _GOOGLE_BARE,
        _GOOGLE_HTTPS,
    }


def test_a_non_google_issuer_gets_exactly_itself(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keycloak gets ONE accepted issuer.

    This is the half that makes the fix safe rather than merely permissive: a
    generic "also accept the other spelling" rule would widen the trust boundary
    for every deployment to buy nothing. If this test ever passes with two
    entries, the expansion stopped being Google-specific.
    """
    assert _settings(monkeypatch, _KEYCLOAK).oidc_issuers == (_KEYCLOAK,)


def test_surrounding_whitespace_does_not_defeat_the_google_match(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A stray space in a ConfigMap must not silently downgrade to single-spelling.

    Without the ``.strip()`` this returns a one-element tuple whose single entry
    is itself unmatchable (no ``iss`` has a trailing space), i.e. it would reject
    EVERY token — and the symptom would be "auth is broken", not "issuer has a
    space in it".
    """
    assert set(_settings(monkeypatch, f"  {_GOOGLE_HTTPS}  ").oidc_issuers) == {
        _GOOGLE_BARE,
        _GOOGLE_HTTPS,
    }
