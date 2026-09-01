"""``Settings.self_service_org_id`` — the self-service auto-provisioning boot gate (D1).

self-service-tekiio-provisioning, Phase 3. Empty is the feature-off default and
reproduces today's ``CODE_UNKNOWN_USER`` rejection exactly (see
``PostgresIdentityAdapter.resolve``) — provisioning does not exist until an
operator opts in. Non-empty is refused at boot unless ALL FOUR of design D1's
preconditions hold, and each one guards a DIFFERENT failure mode that would
otherwise surface as a broken (or, worse, silently unsafe) login with no
configuration error anywhere — the same fail-closed-at-boot shape this file's
siblings already use (``_require_google_workspace_hd_when_google_is_the_issuer``,
``test_settings_session_token.py``).

Not spec-cited (tasks.md 3.2) — named to match this repo's convention for
Settings boot-gate tests.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

_VALID_ORG_ID = "33333333-3333-3333-3333-333333333333"
_HD = "tekiio.com.ar"
_GOOGLE_ISSUER = "https://accounts.google.com"


def _clear_settings_cache() -> None:
    from mobeats_kb.api.settings import get_settings

    get_settings.cache_clear()


def test_self_service_org_id_must_be_a_valid_uuid(monkeypatch: pytest.MonkeyPatch) -> None:
    """A malformed org id must fail at boot, not at the first self-service login.

    ``users.org_id`` is a FK to ``orgs(id)`` (design D1) — a value that does not
    even parse as a UUID would fail the INSERT on the first person who logs in,
    which is exactly the class of error this file's boot validators exist to
    move earlier.
    """
    monkeypatch.setenv("SELF_SERVICE_ORG_ID", "not-a-uuid")

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        # match= ESPECIFICO, no solo el nombre de la variable. Mutacion del
        # 2026-09-01: con `match="SELF_SERVICE_ORG_ID"` este test SOBREVIVIA a
        # desactivar la guarda del UUID, porque con un org id invalido se dispara OTRA
        # precondicion del mismo gate y su mensaje tambien nombra la variable. El
        # match laxo se satisfacia sin que la guarda bajo prueba hubiera corrido.
        # Un match= no protege por existir: protege por ser especifico.
        with pytest.raises(ValidationError, match="is not a valid UUID"):
            Settings()
    finally:
        _clear_settings_cache()


def test_self_service_requires_a_configured_workspace_hd(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without ``hd``, the crypto layer's own domain check is a no-op (design D1).

    ``OIDCAuthAdapter._require_workspace_domain`` SKIPS its ``hd`` check
    entirely when ``google_workspace_hd`` is empty — self-service with that
    check skipped would provision ANY Google account, Workspace or personal.
    """
    monkeypatch.setenv("SELF_SERVICE_ORG_ID", _VALID_ORG_ID)
    monkeypatch.delenv("GOOGLE_WORKSPACE_HD", raising=False)

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        with pytest.raises(ValidationError, match="GOOGLE_WORKSPACE_HD"):
            Settings()
    finally:
        _clear_settings_cache()


def test_self_service_requires_a_google_issuer(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keycloak/Cognito never emit ``hd`` at all — self-service can never be safe there.

    ``GOOGLE_WORKSPACE_HD`` is set here so this test isolates the issuer
    precondition specifically, not a repeat of the ``hd`` test above.
    """
    monkeypatch.setenv("SELF_SERVICE_ORG_ID", _VALID_ORG_ID)
    monkeypatch.setenv("GOOGLE_WORKSPACE_HD", _HD)
    # oidc_issuer stays at its default (local Keycloak) — deliberately NOT Google.

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        with pytest.raises(ValidationError, match="OIDC_ISSUER"):
            Settings()
    finally:
        _clear_settings_cache()


def test_self_service_requires_session_auth_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    """In IdP mode ``middleware/auth.py`` calls ``resolve()`` on EVERY request (D1).

    Without the session-token signer configured, self-service would make
    provisioning a WRITE on the per-request path — exactly what
    ``resolve_by_user_id``'s read-only contract exists to prevent. The session
    signer is left at its legal "pre-flip" empty default here, which is what
    makes ``session_auth_enabled`` false without tripping any OTHER boot
    validator.
    """
    monkeypatch.setenv("SELF_SERVICE_ORG_ID", _VALID_ORG_ID)
    monkeypatch.setenv("GOOGLE_WORKSPACE_HD", _HD)
    monkeypatch.setenv("OIDC_ISSUER", _GOOGLE_ISSUER)

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        with pytest.raises(ValidationError, match="SELF_SERVICE_ORG_ID requires"):
            Settings()
    finally:
        _clear_settings_cache()
