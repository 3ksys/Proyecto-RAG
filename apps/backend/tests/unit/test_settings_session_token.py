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


def _generate_pair() -> tuple[str, str]:
    """A REAL RSA pair, generated ONCE for this module.

    These constants used to be FAKE PEM blocks — shape-valid, unparseable — because the
    validator only looked for "-----BEGIN". The 4R correction (RESIL-002) made it PARSE
    the keys and require them to CORRESPOND, which a fake block cannot satisfy. The tests
    breaking was the check working: a boot validator that accepts unparseable key material
    is not checking the thing that matters.

    Generated once at import rather than per test: RSA-2048 keygen is ~100 ms and every
    test here that configures the signer would otherwise pay it.
    """
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")
    public = (
        key.public_key()
        .public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode("ascii")
    )
    return private, public


PRIVATE_PEM, PUBLIC_PEM = _generate_pair()
# A SECOND, unrelated pair — used for the "previous key" scenarios (design D4/D7).
# Generated once, same reasoning as the pair above: keygen is ~100 ms and only the
# overlap-related tests below need it.
PREVIOUS_PRIVATE_PEM, PREVIOUS_PUBLIC_PEM = _generate_pair()
ISSUER = "https://api.kb.test"
AUDIENCE = "mobeats-kb-api"
# The CURRENT signing kid. Part of the "all or none" core group (design D4 #2):
# `_configure` below sets it by default so every test that does not care about
# rotation still exercises a FULLY configured signer, not a partial one.
KID = "kid-current"
KID_PREVIOUS = "kid-previous"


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
        # Part of the CORE coherent group now (design D4 #2, 4 fields -> 5). Set
        # here, in the shared base env, rather than per-test: every test in this
        # file that calls `_configure` gets a fully-configured signer by default,
        # which is what widening the core group to 5 fields requires to keep
        # exercising the checks each test actually names instead of failing on
        # "SESSION_TOKEN_KID is empty".
        "SESSION_TOKEN_KID": KID,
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
    """The default state: empty MUST be legal, because it is the PRE-FLIP IdP mode.

    NOT because "B1 ships the adapter unwired" — that premise was RETRACTED
    (`session_token_adapter.py:15-18`, and `settings.py`'s own note). The adapter IS
    wired; what keeps total absence legal is that the backend still validates the IdP's
    id_token in that state, which is local Keycloak and every pre-flip environment.
    Left uncorrected here by the 4R correction transaction and caught by its scoped
    validator — the sixth instance this cycle of prose describing the pre-fix state.

    This is the positive control for the whole file: without it, a validator that
    simply demanded the keys unconditionally would pass every rejection test below
    while breaking every existing deployment.
    """
    for key in (
        "SESSION_TOKEN_PRIVATE_KEY_PEM",
        "SESSION_TOKEN_PUBLIC_KEY_PEM",
        "SESSION_TOKEN_ISSUER",
        "SESSION_TOKEN_AUDIENCE",
        "SESSION_TOKEN_KID",
        "SESSION_TOKEN_KID_PREVIOUS",
        "SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS",
    ):
        monkeypatch.delenv(key, raising=False)

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        settings = Settings()
        # `.get_secret_value()` because the field is a SecretStr now (RISK-001). Comparing
        # the field itself would compare against `SecretStr('')`, which is not `""`.
        assert settings.session_token_private_key_pem.get_secret_value() == ""
        assert settings.session_auth_enabled is False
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
        assert settings.session_token_kid == KID
    finally:
        _clear_settings_cache()


def test_fully_configured_with_overlap_exposes_kid_and_previous_kid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The core five plus a coherent previous-key pair (design D4 #5/#6) boots
    and exposes every rotation-relevant value."""
    _configure(
        monkeypatch,
        SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS=PREVIOUS_PUBLIC_PEM,
        SESSION_TOKEN_KID_PREVIOUS=KID_PREVIOUS,
    )

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        settings = Settings()
        assert settings.session_token_kid == KID
        assert settings.session_token_kid_previous == KID_PREVIOUS
        assert settings.session_token_public_key_pem_previous == PREVIOUS_PUBLIC_PEM
    finally:
        _clear_settings_cache()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("SESSION_TOKEN_PRIVATE_KEY_PEM", ""),
        ("SESSION_TOKEN_PUBLIC_KEY_PEM", ""),
        ("SESSION_TOKEN_ISSUER", ""),
        ("SESSION_TOKEN_AUDIENCE", ""),
        ("SESSION_TOKEN_KID", ""),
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
    """Catches the truncated / wrong-variable env var before the first login does.

    Asserts the SHAPE message specifically, not just that some SESSION_TOKEN error was
    raised. Since the correspondence check (RESIL-002) parses the keys, it ALSO rejects a
    non-PEM value — so a generic assertion could not tell the two guards apart, and
    mutation testing duly reported the shape check as an equivalent mutant. The shape
    check earns its place by producing the clearer message ("does not look like a PEM
    block") before a parse error can confuse the operator, and pinning that message is
    what makes it a verified guard rather than a decorative one.
    """
    _configure(monkeypatch, **{pem_field: "not-a-pem"})

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        with pytest.raises(ValidationError, match="does not look like a PEM block"):
            Settings()
    finally:
        _clear_settings_cache()


# ---------------------------------------------------------------------------
# The PREVIOUS verification key (design D4 #5-#9, D7 rotation overlap). An
# optional-but-coherent pair, PEM-shape checked, NEVER correspondence-checked
# against the current private key — a legitimate previous public key does not,
# and should not, correspond to it.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "overrides",
    [
        {"SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS": PREVIOUS_PUBLIC_PEM},
        {"SESSION_TOKEN_KID_PREVIOUS": KID_PREVIOUS},
    ],
    ids=["public_previous_only", "kid_previous_only"],
)
def test_previous_key_and_previous_kid_must_be_configured_together(
    monkeypatch: pytest.MonkeyPatch, overrides: dict[str, str]
) -> None:
    """Either half alone must refuse to boot, same "all or none" shape as the core.

    A public key with no kid is unreachable — verification resolves by kid, never
    by trying every configured key. A kid with no key would reject every token
    signed with it. Both read as harmless and are not: this is the exact "inert
    config that looks like protection" class design D4 names.
    """
    _configure(monkeypatch, **overrides)

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        # match= ESPECIFICO del mensaje de ESTA guarda, no del prefijo SESSION_TOKEN.
        # Mutacion del 2026-09-01: con `match="SESSION_TOKEN"` un caso del parametrize
        # SOBREVIVIA a desactivar esta precondicion, porque casi toda guarda del token de
        # sesion nombra ese prefijo y cualquiera de ellas satisfacia el match. El test
        # pasaba sin que la guarda bajo prueba hubiera corrido.
        with pytest.raises(ValidationError, match="previous-key configuration is incomplete"):
            Settings()
    finally:
        _clear_settings_cache()


def test_a_previous_key_that_is_not_pem_shaped_is_rejected_when_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configure(
        monkeypatch,
        SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS="not-a-pem",
        SESSION_TOKEN_KID_PREVIOUS=KID_PREVIOUS,
    )

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        with pytest.raises(ValidationError, match="does not look like a PEM block"):
            Settings()
    finally:
        _clear_settings_cache()


def test_kid_and_kid_previous_must_differ(monkeypatch: pytest.MonkeyPatch) -> None:
    """A trusted set with two identical kid entries leaves one key unreachable
    without anyone noticing."""
    _configure(
        monkeypatch,
        SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS=PREVIOUS_PUBLIC_PEM,
        SESSION_TOKEN_KID_PREVIOUS=KID,
    )

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        with pytest.raises(ValidationError, match="SESSION_TOKEN_KID_PREVIOUS"):
            Settings()
    finally:
        _clear_settings_cache()


def test_a_noncorresponding_current_key_pair_still_refuses_to_boot_even_with_a_valid_previous_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """THE test that matters per design D4: a valid previous key must NEVER
    compensate for a broken current pair. A validator that only relaxes is a
    validator that stopped checking.

    RDBL-009: the `match=` used to be `"SESSION_TOKEN"`, which every message this
    class raises contains — in the one test the design names as the only one that
    sees the boot-validator rewrite's failure mode, and in a file that twice
    documents why a loose match lets a test pass without the guard running.
    Tightened to the correspondence message. Proven by mutation (2026-09-01):
    changing the raised text to another `SESSION_TOKEN...` message keeps the loose
    match GREEN and turns this one RED.
    """
    mismatched_private, _ = _generate_pair()

    _configure(
        monkeypatch,
        SESSION_TOKEN_PRIVATE_KEY_PEM=mismatched_private,
        # SESSION_TOKEN_PUBLIC_KEY_PEM stays PUBLIC_PEM from the base env, which
        # does NOT correspond to mismatched_private.
        SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS=PREVIOUS_PUBLIC_PEM,
        SESSION_TOKEN_KID_PREVIOUS=KID_PREVIOUS,
    )

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        with pytest.raises(ValidationError, match="are not a pair"):
            Settings()
    finally:
        _clear_settings_cache()


def test_a_previous_public_key_that_does_not_correspond_to_the_current_private_key_still_boots(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Risk #1 from the proposal: without this scenario, a rewritten validator
    could still apply the correspondence check to the previous key by accident,
    and refuse to boot the moment a second key is configured — the exact failure
    this change exists to close."""
    _configure(
        monkeypatch,
        SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS=PREVIOUS_PUBLIC_PEM,
        SESSION_TOKEN_KID_PREVIOUS=KID_PREVIOUS,
    )

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        settings = Settings()
        assert settings.session_token_kid_previous == KID_PREVIOUS
    finally:
        _clear_settings_cache()


# ---------------------------------------------------------------------------
# Design D4 #7/#9 — the previous key must PARSE and must be DIFFERENT from the
# current one (DER-normalized, never PEM text). Resolved 2026-09-01 in favour
# of the design; the backing requirement is
# `la-clave-anterior-se-parsea-y-tiene-que-ser-distinta-de-la-actual` in
# specs/backend-session-tokens/spec.md. Deliberately NOT a correspondence check
# against the current PRIVATE key — see the tests above for that boundary.
# ---------------------------------------------------------------------------


def test_settings_rejects_an_unparseable_previous_public_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PEM-shaped (has '-----BEGIN') but not valid key material. An unparseable
    previous key cannot verify anything, so the declared overlap does not
    exist — the symptom would be tokens signed with the old key starting to
    401 with nobody having rotated."""
    unparseable_but_pem_shaped = (
        "-----BEGIN PUBLIC KEY-----\ndGhpcyBpcyBub3QgYSByZWFsIGtleQ==\n-----END PUBLIC KEY-----\n"
    )
    _configure(
        monkeypatch,
        SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS=unparseable_but_pem_shaped,
        SESSION_TOKEN_KID_PREVIOUS=KID_PREVIOUS,
    )

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        with pytest.raises(ValidationError, match="SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS"):
            Settings()
    finally:
        _clear_settings_cache()


def test_settings_rejects_a_previous_public_key_equal_to_the_current_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The same key configured twice makes rotation a silent no-op: you believe
    you rotated, later retire the 'previous' key believing the window closed,
    and everything still verifies because there were never two keys. Nothing
    breaks, which is exactly the problem."""
    _configure(
        monkeypatch,
        SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS=PUBLIC_PEM,
        SESSION_TOKEN_KID_PREVIOUS=KID_PREVIOUS,
    )

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        with pytest.raises(ValidationError, match="SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS"):
            Settings()
    finally:
        _clear_settings_cache()


def test_settings_rejects_the_same_previous_key_under_a_different_pem_encoding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pins the DER-normalized comparison: the SAME key, re-encoded with
    different PEM line wrapping, must still be rejected. A textual comparison
    of the raw PEM bytes would let this exact case slip through — this
    scenario fails on purpose if the comparison is ever done that way."""
    header = "-----BEGIN PUBLIC KEY-----"
    footer = "-----END PUBLIC KEY-----"
    body = PUBLIC_PEM.split(header, 1)[1].split(footer, 1)[0]
    base64_payload = "".join(line.strip() for line in body.splitlines() if line.strip())
    same_key_different_encoding = f"{header}\n{base64_payload}\n{footer}\n"
    assert same_key_different_encoding != PUBLIC_PEM  # sanity: PEM bytes differ

    _configure(
        monkeypatch,
        SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS=same_key_different_encoding,
        SESSION_TOKEN_KID_PREVIOUS=KID_PREVIOUS,
    )

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        with pytest.raises(ValidationError, match="SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS"):
            Settings()
    finally:
        _clear_settings_cache()


def test_settings_accepts_a_legitimate_previous_public_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The positive control: a previous key that IS parseable and IS different
    from the current one (DER-normalized) must still boot. Without this, the
    refusal above could over-tighten and break boot exactly when rotation is
    configured correctly."""
    _configure(
        monkeypatch,
        SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS=PREVIOUS_PUBLIC_PEM,
        SESSION_TOKEN_KID_PREVIOUS=KID_PREVIOUS,
    )

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        settings = Settings()
        assert settings.session_token_kid_previous == KID_PREVIOUS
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


# ---------------------------------------------------------------------------
# 4R correction transaction. Two findings, both from the review, both measured.
# ---------------------------------------------------------------------------


def test_the_session_private_key_is_not_exposed_by_repr(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RISK-001, CRITICAL from the 4R. The signing key must redact itself.

    It was declared as a bare `str` while `oidc_client_secret` three lines below was a
    `SecretStr` — and the comment on THAT field states the rule this one broke: pydantic
    reprs Settings in validation errors, so a secret that relies on nobody printing it
    leaks on the first traceback.

    The private key is the MORE powerful of the two: whoever holds it can mint a valid
    session token for ANY `sub`, satisfying every check in the verifier and in
    `resolve_by_user_id`, without touching Google, PKCE or the Workspace domain check. It
    does not bypass the token-confusion mitigation — it forges the token that mitigation
    trusts.
    """
    _configure(monkeypatch)

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        settings = Settings()
        assert PRIVATE_PEM not in repr(settings)

        # And it must still be RETRIEVABLE, or nothing can sign.
        assert settings.session_token_private_key_pem.get_secret_value() == PRIVATE_PEM
    finally:
        _clear_settings_cache()


def test_the_public_key_is_NOT_a_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """The positive control for the finding above: only the PRIVATE key is redacted.

    Without this, "make everything a SecretStr" would pass the test above while making a
    value that is meant to be published harder to use for no benefit.
    """
    _configure(monkeypatch)

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        assert Settings().session_token_public_key_pem == PUBLIC_PEM
    finally:
        _clear_settings_cache()


def test_a_mismatched_key_pair_is_rejected_at_boot(monkeypatch: pytest.MonkeyPatch) -> None:
    """RESIL-002, CRITICAL from the 4R. MEASURED, not reasoned.

    A probe showed that with a mismatched pair the process BOOTS, `issue()` emits a token
    happily, and `verify_token()` then rejects that same token with "Signature
    verification failed". So every login succeeds and every subsequent request 401s — a
    total outage with no configuration error anywhere, which is precisely the failure
    class the other boot validators exist to eliminate.

    Plausible because rotation is manual (declared debt) and the two keys are separate
    Secrets Manager properties a human has to update together.

    The shape check cannot catch this: both values ARE valid PEM blocks.
    """
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    def _pair() -> tuple[str, str]:
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        private = key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ).decode("ascii")
        public = (
            key.public_key()
            .public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
            .decode("ascii")
        )
        return private, public

    private_a, _ = _pair()
    _, public_b = _pair()

    _configure(
        monkeypatch,
        SESSION_TOKEN_PRIVATE_KEY_PEM=private_a,
        SESSION_TOKEN_PUBLIC_KEY_PEM=public_b,
    )

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        with pytest.raises(ValidationError, match="SESSION_TOKEN"):
            Settings()
    finally:
        _clear_settings_cache()


def test_a_MATCHING_key_pair_boots(monkeypatch: pytest.MonkeyPatch) -> None:
    """Positive control for the correspondence check.

    Without it, a check that rejected every pair would pass the test above while making
    the application unbootable — the same trap as any guard verified only by its
    rejections.
    """
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")
    public = (
        key.public_key()
        .public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode("ascii")
    )

    _configure(
        monkeypatch,
        SESSION_TOKEN_PRIVATE_KEY_PEM=private,
        SESSION_TOKEN_PUBLIC_KEY_PEM=public,
    )

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        assert Settings().session_token_issuer == ISSUER
    finally:
        _clear_settings_cache()


def test_a_whitespace_only_previous_kid_never_reaches_the_trusted_key_map(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RISK-004: the boot validator and the composition root MUST read the same value.

    The refusal in `_require_coherent_previous_key_config` evaluates the pair
    STRIPPED and returns early when both are empty, so
    `SESSION_TOKEN_KID_PREVIOUS="   "` with an empty previous PEM is a legal
    "no rotation configured" state. `get_session_token_issuer` then tested
    `if settings.session_token_kid_previous:` UNSTRIPPED, where `"   "` is
    truthy — putting a `"   "` key with EMPTY material into the trusted
    `{kid: pem}` map.

    Why that is not cosmetic: the map is the verifier's whole authority. An
    entry whose material cannot verify anything means the declared overlap does
    not exist, which is precisely the failure the previous-key validator's own
    rationale says it is there to prevent ("the symptom would be old-key-signed
    tokens 401ing with nobody having rotated"). The mirror case is worse: a REAL
    kid paired with a whitespace-only PEM boots as "no rotation" and then
    installs that real kid pointing at empty material.

    Fixed by normalising the KID at the Settings boundary, so there is ONE value
    and no second reader that can disagree.
    """
    _configure(
        monkeypatch,
        SESSION_TOKEN_KID_PREVIOUS="   ",
        SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS="",
    )

    from mobeats_kb.api.dependencies import get_session_token_issuer
    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    get_session_token_issuer.cache_clear()
    try:
        settings = Settings()
        assert settings.session_token_kid_previous == ""

        adapter = get_session_token_issuer()
        assert set(adapter._verification_keys) == {KID}, (
            "the trusted key map must hold ONLY the current kid — a whitespace-only "
            f"previous kid leaked in: {set(adapter._verification_keys)!r}"
        )
    finally:
        get_session_token_issuer.cache_clear()
        _clear_settings_cache()


def test_a_whitespace_only_previous_pem_is_refused_rather_than_silently_trusted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The mirror of the case above — and it was ALREADY refused. Pinned, not fixed.

    Checked before assuming, because the two cases look symmetric and are not:
    with a REAL kid and a whitespace-only PEM, the validator's own `.strip()`
    makes the PEM empty while the kid stays set, so `provided_previous` is
    non-empty, the early return does not happen, and the "both or neither"
    refusal fires. Only the case in the test above slipped through, because
    there BOTH values strip to empty and the early return hands the decision to
    a second reader that did not strip.

    This test exists so normalising the kid at the boundary cannot silently turn
    a refusal into a legal "no rotation configured" state — the direction in
    which that fix could do damage.
    """
    _configure(
        monkeypatch,
        SESSION_TOKEN_KID_PREVIOUS=KID_PREVIOUS,
        SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS="   \n  ",
    )

    from mobeats_kb.api.settings import Settings

    _clear_settings_cache()
    try:
        with pytest.raises(ValidationError, match="previous-key configuration is incomplete"):
            Settings()
    finally:
        _clear_settings_cache()
