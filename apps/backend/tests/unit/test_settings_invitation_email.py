"""Invitation e-mail settings and their boot validator (usuarios-invitacion-y-borrado, D7).

Spec: ``user-invitations`` §el-envio-de-invitaciones-se-embarca-inerte-detras-de-un-flag.

The feature ships INERT: the flag is off and the four text settings are empty. Once
the flag is on, the process refuses to boot unless the sender is an address, the SES
region is set and ``frontend_origin`` is ``https://`` — without that last guard the
invitation would carry a link to ``localhost``.

Every ``match=`` below is SPECIFIC to the clause under test, never just the flag name:
the three clauses share ``INVITATION_EMAIL_ENABLED`` in their messages, so a lax match
would be satisfied by whichever clause fired first (lesson measured in
``test_settings_self_service.py``). Each test also passes the OTHER two settings
coherently, so exactly one clause can fire.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from mobeats_kb.api.settings import Settings

_COHERENT: dict[str, object] = {
    "invitation_email_enabled": True,
    "invitation_sender": "no-reply@kb.example.com",
    "invitation_sender_name": "Tekiio Base de Conocimiento",
    "ses_region": "us-east-1",
    "frontend_origin": "https://kb.example.com",
}

_INVITATION_ENV_VARS = (
    "INVITATION_EMAIL_ENABLED",
    "INVITATION_SENDER",
    "INVITATION_SENDER_NAME",
    "SES_REGION",
    "SES_CONFIGURATION_SET",
    "FRONTEND_ORIGIN",
)


@pytest.fixture(autouse=True)
def _no_invitation_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """A developer shell with any of these exported must not decide the result."""
    for name in _INVITATION_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def test_invitation_settings_default_to_disabled_and_empty() -> None:
    settings = Settings()

    observed = {
        name: getattr(settings, name, "<missing>")
        for name in (
            "invitation_email_enabled",
            "invitation_sender",
            "invitation_sender_name",
            "ses_region",
            "ses_configuration_set",
        )
    }

    assert observed == {
        "invitation_email_enabled": False,
        "invitation_sender": "",
        "invitation_sender_name": "",
        "ses_region": "",
        "ses_configuration_set": "",
    }


def test_invitation_email_enabled_accepts_a_coherent_configuration() -> None:
    """Positive control: without it, a validator that ALWAYS raises passes the three below."""
    settings = Settings(**_COHERENT)  # type: ignore[arg-type]

    assert getattr(settings, "invitation_email_enabled", None) is True


def test_invitation_email_enabled_requires_a_sender_with_at_sign() -> None:
    with pytest.raises(ValidationError, match=r"INVITATION_SENDER must be an e-mail address"):
        Settings(**{**_COHERENT, "invitation_sender": "no-reply"})  # type: ignore[arg-type]


def test_invitation_email_enabled_requires_a_ses_region() -> None:
    with pytest.raises(ValidationError, match=r"SES_REGION must be set"):
        Settings(**{**_COHERENT, "ses_region": "  "})  # type: ignore[arg-type]


def test_invitation_email_enabled_requires_an_https_frontend_origin() -> None:
    with pytest.raises(ValidationError, match=r"FRONTEND_ORIGIN must start with https://"):
        Settings(**{**_COHERENT, "frontend_origin": "http://localhost:3000"})  # type: ignore[arg-type]
