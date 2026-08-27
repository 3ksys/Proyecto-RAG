"""``session_token_*`` — a HALF-configured session signer must not boot.

`google-idp-and-backend-session` B1. The app signs its own session token
(design D1). Those settings are empty by default and that is a legitimate state:
B1 deliberately does NOT wire `RS256SessionTokenAdapter` into the composition
root, because design D6 requires exactly one token validator and the middleware
still resolves identity from the Google ID token's `email` claim. So "nothing
configured" has to construct fine.

What must NOT construct is a PARTIAL configuration — a private key with no public
key, keys with no issuer, a TTL of zero. Every one of those boots happily and then
fails on the first real login, which is the worst place to discover it: the
operator sees a broken login and no configuration error anywhere. Same
fail-closed-at-boot shape as `_require_google_workspace_hd_when_google_is_the_issuer`,
applied to a different gap.

The TTL upper bound is not a product opinion about session length. It guards the
realistic typo: seconds/milliseconds confusion. `28800000` looks plausible next to
`28800` and would issue tokens valid for 333 days.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

# Shape-valid enough for the validator, which checks presence and PEM shape rather
# than parsing key material (parsing would put a crypto dependency in `api/`, which
# the hexagonal boundary keeps in `infrastructure/`).
PRIVATE_PEM = "-----BEGIN PRIVATE KEY-----\nMIIfake\n-----END PRIVATE KEY-----\n"
PUBLIC_PEM = "-----BEGIN PUBLIC KEY-----\nMIIfake\n-----END PUBLIC KEY-----\n"
ISSUER = "https://api.kb.test"
AUDIENCE = "mobeats-kb-api"


def _clear_settings_cache() -> None:
    from mobeats_kb.api.settings import get_settings

    get_settings.cache_clear()


def _configure(monkeypatch: pytest.MonkeyPatch, **overrides: str) -> None:
    """Set a COMPLETE, valid session-token configuration, then apply overrides.

    Starting from valid and breaking one thing is what makes each rejection test
    name one cause. Starting from empty and adding one thing would let a test pass
    because something else was also missing.
    """
    env = {
        "SESSION_TOKEN_PRIVATE_KEY_PEM": PRIVATE_PEM,
        "SESSION_TOKEN_PUBLIC_KEY_PEM": PUBLIC_PEM,
        "SESSION_TOKEN_ISSUER": ISSUER,
        "SESSION_TOKEN_AUDIENCE": AUDIENCE,
        "SESSION_TOKEN_TTL_SECONDS": "28800",
        # Part of a COMPLETE configuration, not an extra: once the signer is on,
        # every login goes through the code exchange, so a signer without these is
        # a login that cannot start. Two of the tests below existed before that
        # invariant and started failing when it landed — correctly, because they
        # were describing a state that is no longer legal.
        "OIDC_TOKEN_ENDPOINT": TOKEN_ENDPOINT,
        "OIDC_CLIENT_SECRET": CLIENT_SECRET,
    }
    env.update(overrides)
    for key, value in env.items():
        monkeypatch.setenv(key, value)


def test_nothing_configured_boots(monkeypatch: pytest.MonkeyPatch) -> None:
    """The default state. B1 ships the adapter unwired, so empty MUST be legal.

    This is the positive control for the whole file: without it, a validator that
    simply demanded the keys unconditionally would pass every rejection test below
    while breaking every existing deployment.
    """
    for key in (
        "SESSION_TOKEN_PRIVATE_KEY_PEM",
        "SESSION_TOKEN_PUBLIC_KEY_PEM",
        "SESSION_TOKEN_ISSUER",
        "SESSION_TOKEN_AUDIENCE",
    ):
        monkeypatch.delenv(key, raising=False)

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        settings = Settings()
        assert settings.session_token_private_key_pem == ""
    finally:
        _clear_settings_cache()


def test_fully_configured_boots(monkeypatch: pytest.MonkeyPatch) -> None:
    _configure(monkeypatch)

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        settings = Settings()
        assert settings.session_token_issuer == ISSUER
        assert settings.session_token_ttl_seconds == 28800
    finally:
        _clear_settings_cache()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("SESSION_TOKEN_PRIVATE_KEY_PEM", ""),
        ("SESSION_TOKEN_PUBLIC_KEY_PEM", ""),
        ("SESSION_TOKEN_ISSUER", ""),
        ("SESSION_TOKEN_AUDIENCE", ""),
    ],
)
def test_partial_configuration_is_rejected(
    monkeypatch: pytest.MonkeyPatch, field: str, value: str
) -> None:
    """Any ONE piece missing while the others are set → refuse to boot."""
    _configure(monkeypatch, **{field: value})

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        with pytest.raises(ValidationError, match="SESSION_TOKEN"):
            Settings()
    finally:
        _clear_settings_cache()


@pytest.mark.parametrize(
    "pem_field", ["SESSION_TOKEN_PRIVATE_KEY_PEM", "SESSION_TOKEN_PUBLIC_KEY_PEM"]
)
def test_a_key_that_is_not_pem_shaped_is_rejected(
    monkeypatch: pytest.MonkeyPatch, pem_field: str
) -> None:
    """Catches the truncated / wrong-variable env var before the first login does."""
    _configure(monkeypatch, **{pem_field: "not-a-pem"})

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        with pytest.raises(ValidationError, match="SESSION_TOKEN"):
            Settings()
    finally:
        _clear_settings_cache()


@pytest.mark.parametrize("ttl", ["0", "-1"])
def test_non_positive_ttl_is_rejected(monkeypatch: pytest.MonkeyPatch, ttl: str) -> None:
    _configure(monkeypatch, SESSION_TOKEN_TTL_SECONDS=ttl)

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        with pytest.raises(ValidationError, match="SESSION_TOKEN_TTL_SECONDS"):
            Settings()
    finally:
        _clear_settings_cache()


def test_a_ttl_that_looks_like_milliseconds_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`28800000` next to `28800` is the realistic typo this bound exists for."""
    _configure(monkeypatch, SESSION_TOKEN_TTL_SECONDS="28800000")

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        with pytest.raises(ValidationError, match="SESSION_TOKEN_TTL_SECONDS"):
            Settings()
    finally:
        _clear_settings_cache()


def test_the_ttl_cap_itself_is_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    """Boundary, and the positive control for the bound: 24 h must still be legal.

    Without this, tightening the cap to something unusable (say 60 s) would leave
    every rejection test above green.
    """
    _configure(monkeypatch, SESSION_TOKEN_TTL_SECONDS=str(24 * 60 * 60))

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        assert Settings().session_token_ttl_seconds == 24 * 60 * 60
    finally:
        _clear_settings_cache()


# ---------------------------------------------------------------------------
# B2: the exchange credentials. A session signer with no way to START a login
# is the same class of defect as a half-configured signer — it boots and fails
# on the first attempt.
# ---------------------------------------------------------------------------

TOKEN_ENDPOINT = "https://oauth2.provider.test/token"
CLIENT_SECRET = "test-client-secret-never-real"


def test_session_tokens_configured_without_a_client_secret_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Signing sessions but unable to exchange a code is a login that cannot start.

    The session signer being configured is the signal that the new flow is ON. Without
    `OIDC_CLIENT_SECRET` the exchange endpoint gets a 400 from the provider on the very
    first login — measured, that is exactly `invalid_request / client_secret is missing`.
    Refusing at boot turns a broken login into a configuration error.
    """
    _configure(monkeypatch, OIDC_CLIENT_SECRET="")

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        with pytest.raises(ValidationError, match="OIDC_CLIENT_SECRET"):
            Settings()
    finally:
        _clear_settings_cache()


def test_session_tokens_configured_without_a_token_endpoint_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Design D10: the endpoint is configuration, so an empty one is a real state."""
    _configure(monkeypatch, OIDC_TOKEN_ENDPOINT="")

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        with pytest.raises(ValidationError, match="OIDC_TOKEN_ENDPOINT"):
            Settings()
    finally:
        _clear_settings_cache()


def test_exchange_credentials_without_session_tokens_are_accepted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The POSITIVE control, and the state B1 shipped in.

    A client secret can legitimately be present before the session signer is wired.
    Without this case a validator that simply demanded both together would pass the two
    rejections above while breaking the deployment that exists right now.
    """
    for key in (
        "SESSION_TOKEN_PRIVATE_KEY_PEM",
        "SESSION_TOKEN_PUBLIC_KEY_PEM",
        "SESSION_TOKEN_ISSUER",
        "SESSION_TOKEN_AUDIENCE",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("OIDC_CLIENT_SECRET", CLIENT_SECRET)
    monkeypatch.setenv("OIDC_TOKEN_ENDPOINT", TOKEN_ENDPOINT)

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        assert Settings().oidc_token_endpoint == TOKEN_ENDPOINT
    finally:
        _clear_settings_cache()


def test_the_client_secret_is_not_exposed_by_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    """A secret that prints itself ends up in a log or a traceback.

    `Settings` is repr'd by pydantic in validation errors and by anything that logs
    configuration at startup, so the secret has to be a type that redacts itself rather
    than a plain str that happens not to be printed today.
    """
    _configure(monkeypatch)

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        settings = Settings()
        assert CLIENT_SECRET not in repr(settings)
        assert CLIENT_SECRET not in str(settings.oidc_client_secret)
        # And it must still be RETRIEVABLE, or the adapter cannot use it.
        assert settings.oidc_client_secret.get_secret_value() == CLIENT_SECRET
    finally:
        _clear_settings_cache()
