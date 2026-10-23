"""Unit tests: the Workspace-domain check of an email (design D6).

Spec: api-endpoints §post-users-crea-usuario-pending-con-area-y-nivel-o-admin,
Scenario: la comparación ignora mayúsculas y es exacta.

The rule mirrors the login, which requires the ID token's ``hd`` to be EXACTLY
one member of ``google_workspace_hds``: a subdomain or a suffix of an allowed
domain is a different domain, and a person under it could never log in.
"""

from __future__ import annotations

import pytest

from mobeats_kb.application.services.email_domain import allowed_email_domain, sorted_domains

_TEKIIO = ("tekiio.com",)


@pytest.mark.parametrize(
    ("email", "allowed", "expected"),
    [
        # Case is ignored on BOTH sides: the email's and the configured one's.
        ("Persona@TEKIIO.com", _TEKIIO, True),
        ("Ana@TEKIIO.com", _TEKIIO, True),
        ("persona@tekiio.com", ("TeKiiO.CoM",), True),
        ("persona@tekiio.com", ("tekiio.com.ar", "tekiio.com"), True),
        # The domain is what follows the LAST "@".
        ("x@gmail.com@tekiio.com", _TEKIIO, True),
        ("x@tekiio.com@gmail.com", _TEKIIO, False),
        # Exact match: no subdomain, no prefix, no suffix.
        ("x@sub.tekiio.com", _TEKIIO, False),
        ("ana@ventas.tekiio.com", _TEKIIO, False),
        ("x@nottekiio.com", _TEKIIO, False),
        ("x@tekiio.com.evil", _TEKIIO, False),
        ("ana@tekiio.com.evil.io", _TEKIIO, False),
        ("x@tekiio.co", _TEKIIO, False),
        # Without an "@" there is no domain to accept.
        ("tekiio.com", _TEKIIO, False),
        ("", _TEKIIO, False),
        ("x@", _TEKIIO, False),
    ],
)
def test_allowed_email_domain_ignores_case_and_rejects_subdomains_and_suffixes(
    email: str, allowed: tuple[str, ...], expected: bool
) -> None:
    assert allowed_email_domain(email, allowed) is expected


def test_allowed_email_domain_with_no_configured_domain_restricts_nothing() -> None:
    """An empty tuple (Keycloak local) restricts nothing, exactly like the login."""
    assert allowed_email_domain("persona@cualquiera.org", ()) is True
    assert allowed_email_domain("sin-arroba", ()) is True


def test_sorted_domains_orders_alphabetically() -> None:
    """The message is DERIVED from this tuple, so its order is fixed here."""
    assert sorted_domains(("tekiio.com.ar", "tekiio.com")) == ("tekiio.com", "tekiio.com.ar")
    assert sorted_domains(("b.io", "a.io", "c.io")) == ("a.io", "b.io", "c.io")
