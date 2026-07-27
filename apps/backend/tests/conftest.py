"""Shared pytest fixtures for the Mobeats KB test suite.

Scaffolding — NOT production code, NOT a RED→GREEN cycle.

Fixtures provided:

--- B2 auth/RBAC fixtures ---
- ``rsa_keypair``      (session-scoped) — a freshly generated RSA-2048 keypair.
- ``make_jwt_token``   — factory that signs arbitrary JWTs (valid *and* malicious:
  ``alg=none``, ``HS256``, expired ``exp``, future ``nbf``, wrong ``aud``/``iss``,
  signed with another key).
- ``fake_jwks``        — serves the public key as a JWKS document at a given
  ``jwks_uri`` via ``pytest-httpx`` (no real network).

--- B3.5 storage fixtures (Fase 0.3 scaffolding) ---
- ``minio_container``  (session-scoped) — starts a real MinIO container via
  testcontainers, waits for the health endpoint /minio/health/live, creates the
  bucket mobeats-kb-raw, and exposes the endpoint URL + credentials for tests.
  Requires a running Docker daemon; skips cleanly if unavailable.
  TESTCONTAINERS_RYUK_DISABLED=true (gotcha Windows).
"""

from __future__ import annotations

import base64
import json
import os
import time
from collections.abc import Callable, Iterator
from typing import Any, NamedTuple

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import jwt

from tests.support.integration_gate import (
    format_skip_summary,
    integration_gate_failure,
    is_gate_exempt,
    is_integration_node,
    strict_integration_enabled,
)

DEFAULT_KID = "test-key"
DEFAULT_JWKS_URI = "https://idp.test/realms/mobeats/protocol/openid-connect/certs"


class RSAKeyPair(NamedTuple):
    """A test RSA keypair with PEM-encoded private/public material."""

    private_pem: str
    public_pem: str
    private_key: rsa.RSAPrivateKey
    public_key: rsa.RSAPublicKey


def _b64url_uint(value: int) -> str:
    """Encode an integer as a base64url string (JWK ``n``/``e`` format)."""
    length = (value.bit_length() + 7) // 8
    raw = value.to_bytes(length, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _public_jwk(public_key: rsa.RSAPublicKey, kid: str) -> dict[str, str]:
    """Build a single RSA JWK entry from a public key."""
    numbers = public_key.public_numbers()
    return {
        "kty": "RSA",
        "use": "sig",
        "alg": "RS256",
        "kid": kid,
        "n": _b64url_uint(numbers.n),
        "e": _b64url_uint(numbers.e),
    }


@pytest.fixture(scope="session")
def rsa_keypair() -> RSAKeyPair:
    """Generate a session-scoped RSA-2048 keypair for signing test JWTs."""
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")
    public_pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")
    return RSAKeyPair(
        private_pem=private_pem,
        public_pem=public_pem,
        private_key=private_key,
        public_key=public_key,
    )


@pytest.fixture
def make_jwt_token(rsa_keypair: RSAKeyPair) -> Callable[..., str]:
    """Return a factory that signs JWTs with arbitrary claims and headers.

    The factory forges both valid and malicious tokens:
        - ``alg="none"``  → unsigned token (algorithm-confusion attack vector).
        - ``alg="HS256"`` → symmetric, signed with ``key`` as the HMAC secret.
        - ``key=<other>`` → signed with a different key (invalid signature).
        - any ``exp``/``nbf``/``aud``/``iss`` in ``claims``.

    Args (of the returned factory):
        claims: the JWT payload (any keys — ``org_id``, ``project_ids``, ``roles``,
            ``jti``, ``exp``, ``iss``, ``aud``, ``nbf``, ...).
        alg: signing algorithm header (default ``"RS256"``).
        key: signing key. Defaults to the test RSA private key (PEM). For ``HS256``
            pass an HMAC secret; for an invalid signature pass another RSA private PEM.
        kid: ``kid`` header (default ``"test-key"``).
    """

    def _make(
        claims: dict[str, Any],
        alg: str = "RS256",
        key: str | None = None,
        kid: str | None = DEFAULT_KID,
    ) -> str:
        headers: dict[str, Any] = {}
        if kid is not None:
            headers["kid"] = kid

        if alg == "none":
            # python-jose does not sign "none"; encode the unsecured JWS manually.
            header = {"alg": "none", "typ": "JWT", **headers}
            segments = [
                base64.urlsafe_b64encode(json.dumps(header).encode()).rstrip(b"="),
                base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"="),
                b"",  # empty signature
            ]
            return b".".join(segments).decode("ascii")

        signing_key = key if key is not None else rsa_keypair.private_pem
        return jwt.encode(claims, signing_key, algorithm=alg, headers=headers)

    return _make


@pytest.fixture
def fake_jwks(
    rsa_keypair: RSAKeyPair,
    httpx_mock: Any,
) -> dict[str, Any]:
    """Serve the test public key as a JWKS document at ``DEFAULT_JWKS_URI``.

    Intercepts the adapter's JWKS download via ``pytest-httpx`` (no real network).
    Returns the JWKS dict so tests can inspect or extend it.
    """
    jwks = {"keys": [_public_jwk(rsa_keypair.public_key, DEFAULT_KID)]}
    httpx_mock.add_response(url=DEFAULT_JWKS_URI, json=jwks)
    return jwks


# =============================================================================
# B3.5 MinIO testcontainer fixture (Fase 0.3 — ANDAMIAJE, NOT RED→GREEN)
# =============================================================================

_MINIO_IMAGE = "minio/minio"
_MINIO_ROOT_USER = "minioadmin"
_MINIO_ROOT_PASSWORD = "minioadmin"  # noqa: S105 - throwaway test container credential
_MINIO_BUCKET_RAW = "mobeats-kb-raw"
_MINIO_PORT = 9000


@pytest.fixture(scope="session")
def minio_container() -> Iterator[dict[str, Any]]:
    """Start a real MinIO container, wait for health, create the raw bucket.

    Yields a dict with keys:
        endpoint_url: str  — e.g. "http://127.0.0.1:<mapped_port>"
        access_key:   str  — MINIO_ROOT_USER
        secret_key:   str  — MINIO_ROOT_PASSWORD
        bucket_raw:   str  — "mobeats-kb-raw"

    Requires a running Docker daemon; skips cleanly if Docker is unavailable.

    GOTCHA Windows (testcontainers): TESTCONTAINERS_RYUK_DISABLED=true because
    Ryuk (the reaper container) does not work reliably with Docker Desktop on Windows.
    Cleanup is done MANUALLY in the finally block (container.stop()).

    Health check: polls GET /minio/health/live until it returns 200.
    This is the MinIO-specific endpoint — NOT the "ready to accept connections"
    Postgres pattern. The health endpoint is available before the S3 API is ready,
    so we add a brief polling loop with urllib.
    """
    os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")

    try:
        from testcontainers.core.container import DockerContainer
    except ImportError as exc:  # pragma: no cover - environment guard
        pytest.skip(f"testcontainers not available: {exc}")

    try:
        import urllib.request

        from testcontainers.core.waiting_utils import wait_for_logs

        container = (
            DockerContainer(_MINIO_IMAGE)
            .with_exposed_ports(_MINIO_PORT)
            .with_env("MINIO_ROOT_USER", _MINIO_ROOT_USER)
            .with_env("MINIO_ROOT_PASSWORD", _MINIO_ROOT_PASSWORD)
            .with_command("server /data --console-address ':9001'")
        )
        container.start()
    except Exception as exc:  # pragma: no cover - environment guard
        pytest.skip(f"Docker/MinIO unavailable: {exc}")

    try:
        # Wait for MinIO to log that it is ready — this also ensures the port
        # mapping is populated before we call get_exposed_port (Docker Desktop
        # Windows gotcha: port mapping is only available after the container
        # has fully started).
        wait_for_logs(container, r"API:", timeout=60)

        # Extra poll to let Docker Desktop map the port on Windows
        time.sleep(1.0)

        host = container.get_container_host_ip()
        port = int(container.get_exposed_port(_MINIO_PORT))
        endpoint_url = f"http://{host}:{port}"

        # Poll /minio/health/live until it returns 200 (max ~30s)
        health_url = f"{endpoint_url}/minio/health/live"
        deadline = time.monotonic() + 30.0
        ready = False
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(health_url, timeout=2) as resp:  # noqa: S310
                    if resp.status == 200:
                        ready = True
                        break
            except Exception:  # noqa: BLE001 - polling until ready
                time.sleep(0.5)
        if not ready:
            pytest.fail(f"MinIO health check timed out after 30s at {health_url}")

        # Create the mobeats-kb-raw bucket via boto3 (sync, setup only)
        import boto3
        from botocore.config import Config

        s3 = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=_MINIO_ROOT_USER,
            aws_secret_access_key=_MINIO_ROOT_PASSWORD,
            region_name="us-east-1",
            config=Config(signature_version="s3v4"),
        )
        # Create the bucket (idempotent — skip if already exists)
        existing = [b["Name"] for b in s3.list_buckets().get("Buckets", [])]
        if _MINIO_BUCKET_RAW not in existing:
            s3.create_bucket(Bucket=_MINIO_BUCKET_RAW)

        yield {
            "endpoint_url": endpoint_url,
            "access_key": _MINIO_ROOT_USER,
            "secret_key": _MINIO_ROOT_PASSWORD,
            "bucket_raw": _MINIO_BUCKET_RAW,
        }
    finally:
        container.stop()


# =============================================================================
# B4.5 OpenSearch testcontainer fixture (Fase 0.4 — ANDAMIAJE, NOT RED→GREEN)
# =============================================================================

_OPENSEARCH_IMAGE = "opensearchproject/opensearch:2.13.0"
_OPENSEARCH_PORT = 9200


@pytest.fixture(scope="session")
def opensearch_container() -> Iterator[dict[str, Any]]:
    """Start a real OpenSearch single-node container (security disabled) for BM25 tests.

    Yields {"url": "http://host:port"}.

    GOTCHA Windows (testcontainers): TESTCONTAINERS_RYUK_DISABLED=true + manual cleanup.
    Security plugin disabled (DISABLE_SECURITY_PLUGIN=true) to match the local chart
    (plugins.security.disabled) — no auth in tests. Heap capped at 512m. The JVM is
    slow to start, so we poll GET /_cluster/health until status is yellow|green
    (NOT wait_for_logs — the log pattern is brittle; the health endpoint is the truth).
    """
    os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")
    try:
        from testcontainers.core.container import DockerContainer
    except ImportError as exc:  # pragma: no cover - environment guard
        pytest.skip(f"testcontainers not available: {exc}")

    try:
        import urllib.request

        container = (
            DockerContainer(_OPENSEARCH_IMAGE)
            .with_exposed_ports(_OPENSEARCH_PORT)
            .with_env("discovery.type", "single-node")
            .with_env("DISABLE_SECURITY_PLUGIN", "true")
            .with_env("DISABLE_INSTALL_DEMO_CONFIG", "true")
            .with_env("OPENSEARCH_JAVA_OPTS", "-Xms512m -Xmx512m")
        )
        container.start()
    except Exception as exc:  # pragma: no cover - environment guard
        pytest.skip(f"Docker/OpenSearch unavailable: {exc}")

    try:
        time.sleep(2.0)  # let Docker Desktop map the port (Windows gotcha)
        host = container.get_container_host_ip()
        port = int(container.get_exposed_port(_OPENSEARCH_PORT))
        url = f"http://{host}:{port}"

        health_url = f"{url}/_cluster/health"
        deadline = time.monotonic() + 90.0  # OpenSearch JVM cold start is slow
        ready = False
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(health_url, timeout=3) as resp:  # noqa: S310
                    if resp.status == 200:
                        status = json.loads(resp.read().decode()).get("status")
                        if status in ("yellow", "green"):
                            ready = True
                            break
            except Exception:  # noqa: BLE001 - polling until ready
                time.sleep(1.0)
        if not ready:
            pytest.fail(f"OpenSearch health check timed out after 90s at {health_url}")

        yield {"url": url}
    finally:
        container.stop()


# =============================================================================
# B4.2/B4.6 Ollama fake helper (Fase 0.4 — ANDAMIAJE)
# =============================================================================


@pytest.fixture
def ollama_embed_response() -> Callable[..., dict[str, Any]]:
    """Factory for a canonical Ollama POST /api/embed response (D3 contract).

    Returns ``_make(n_inputs=1, dim=1024) -> {"embeddings": [[float]*dim]*n_inputs}``.
    Use with pytest-httpx (``httpx_mock.add_response(json=...)``) to fake Ollama in
    the adapter unit tests, or as the body of a minimal HTTP stub for the E2E.

    The ``embeddings`` key is PLURAL (array-of-arrays) per D3 — NOT ``embedding``
    singular (that is the legacy /api/embeddings shape and MUST NOT be used).
    """

    def _make(n_inputs: int = 1, dim: int = 1024) -> dict[str, Any]:
        return {"embeddings": [[0.1] * dim for _ in range(n_inputs)]}

    return _make


# =============================================================================
# B5.1 — Ensure ANTHROPIC_API_KEY is always set in the test environment.
# This prevents ValidationError from the required Settings.anthropic_api_key
# field in tests that instantiate Settings() without the env var (e.g. B4 settings
# tests). The test_settings_llm tests that verify "raises on missing" use
# monkeypatch.delenv("ANTHROPIC_API_KEY") to temporarily unset it.
# =============================================================================


def pytest_configure(config: pytest.Config) -> None:
    """Set ANTHROPIC_API_KEY in os.environ BEFORE any fixture runs (the earliest hook).

    Settings.anthropic_api_key (B5.1) is REQUIRED (no default). Integration fixtures
    (e.g. pg_container, scope="module") run `alembic upgrade head` in a SUBPROCESS that
    inherits os.environ — and alembic's env.py builds Settings() at import time. A
    function-scoped autouse fixture runs AFTER the module-scoped container fixture, so
    its monkeypatch is NOT yet in os.environ when the subprocess starts → ValidationError
    breaks ALL integration suites (B2-B5). Setting it here guarantees the subprocess
    inherits the key. (Regression caught by the B5 F1/F2 adversarial review.)
    """
    os.environ.setdefault("ANTHROPIC_API_KEY", "sk-test-dummy")


@pytest.fixture(autouse=True)
def _set_anthropic_api_key_for_tests(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set a dummy ANTHROPIC_API_KEY env var for all tests.

    This is a test-environment concern only — production provides the real key
    via the K8s Secret mobeats-kb-anthropic-secret. The dummy value here prevents
    ValidationError in tests that construct Settings() without the field.
    """
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-dummy")
    # Also clear the lru_cache so subsequent Settings() calls see the new env var.
    from mobeats_kb.api.settings import get_settings

    get_settings.cache_clear()
    yield  # type: ignore[misc]
    # Cleanup: clear cache again so the next test gets a fresh Settings().
    get_settings.cache_clear()


# =============================================================================
# B5.0 Fake LLM — ANDAMIAJE (duck-types LLMPort: generate/stream/generate_tool)
# =============================================================================


class _FakeLLM:
    """Configurable LLMPort test double — duck-typed, no anthropic SDK, no network.

    Implements the LLMPort surface that B5 nodes use: generate(), generate_with_usage(),
    stream() and generate_tool() (the latter is added to the LLMPort ABC in B5.1).
    Records each call in .calls so graph/node tests can assert call order and arguments.
    The ClaudeAdapter UNIT tests mock the anthropic SDK directly; this fake is for the
    rag/ graph layer (nodes depend on the port surface, not on the concrete adapter).

    DUCK-TYPED, so it inherits NOTHING from LLMPort — including the concrete default
    `generate_with_usage`. Every method the port declares must be restated here; the
    regression guard for that lives in tests/unit/test_fake_llm_contract.py.
    """

    def __init__(
        self,
        *,
        generate_return: str = "respuesta de prueba",
        tool_return: dict[str, Any] | None = None,
    ) -> None:
        self._generate_return = generate_return
        self._tool_return = tool_return if tool_return is not None else {}
        self.calls: list[tuple[str, Any, Any]] = []

    async def generate(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> str:
        self.calls.append(("generate", system, messages))
        return self._generate_return

    async def generate_with_usage(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> Any:
        """Usage-aware variant — what the generator node (B8-usage) actually calls.

        Mirrors LLMPort's DEFAULT implementation: same text as generate(), wrapped in
        an LLMResult with NO usage metadata. A fake must not invent token counts, and
        leaving them None keeps the generator on its deterministic no-usage branch
        (it only emits "usage" when input_tokens is not None).

        Does NOT delegate to self.generate(): that would append a phantom "generate"
        entry to .calls and silently break call-order assertions.

        Local import (same style as the other duck-typed fakes) to keep this module's
        import graph free of mobeats_kb at collection time.
        """
        from mobeats_kb.ports.llm_port import LLMResult

        self.calls.append(("generate_with_usage", system, messages))
        return LLMResult(text=self._generate_return)

    async def stream(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
    ):
        self.calls.append(("stream", system, messages))
        for token in self._generate_return.split():
            yield token

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any = None,
    ) -> dict[str, Any]:
        self.calls.append(("generate_tool", system, messages))
        return self._tool_return


@pytest.fixture
def fake_llm() -> Callable[..., _FakeLLM]:
    """Factory of a configurable LLMPort fake for B5 node/graph/endpoint tests.

    Usage: ``llm = fake_llm(generate_return="...", tool_return={"intent": "query"})``.
    Duck-types the LLMPort surface (generate/stream/generate_tool) — no SDK, no network.
    """

    def _make(
        *,
        generate_return: str = "respuesta de prueba",
        tool_return: dict[str, Any] | None = None,
    ) -> _FakeLLM:
        return _FakeLLM(generate_return=generate_return, tool_return=tool_return)

    return _make


# =============================================================================
# Integration-coverage gate — see tests/support/integration_gate.py for the WHY.
#
# Short version: the integration fixtures skip cleanly when Docker is missing, so
# `pytest -v` exits 0 with the whole integration suite skipped. These hooks make
# that ALWAYS VISIBLE, and a HARD FAILURE when KB_REQUIRE_INTEGRATION is truthy.
# Default (env unset) = OFF → no behaviour change for local runs or today's CI.
# =============================================================================

_skipped_integration_nodes: list[str] = []


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    """Record integration tests reported as skipped.

    The fixtures call ``pytest.skip()`` during SETUP (not the call phase), which is
    why every report is inspected rather than only ``report.when == "call"``.
    """
    if (
        report.skipped
        and is_integration_node(report.nodeid, report.keywords)
        and not is_gate_exempt(report.keywords)
    ):
        _skipped_integration_nodes.append(report.nodeid)


def pytest_terminal_summary(
    terminalreporter: Any,
    exitstatus: int,
    config: pytest.Config,
) -> None:
    """Print the integration-coverage verdict so a skipped suite cannot pass unnoticed."""
    summary = format_skip_summary(_skipped_integration_nodes)
    if summary is None:
        return

    failure = integration_gate_failure(
        strict=strict_integration_enabled(os.environ),
        skipped=_skipped_integration_nodes,
    )
    terminalreporter.section("integration coverage", sep="=", red=failure is not None)
    terminalreporter.write_line(failure if failure is not None else summary)


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Fail the session when the gate is enabled and integration tests were skipped."""
    if integration_gate_failure(
        strict=strict_integration_enabled(os.environ),
        skipped=_skipped_integration_nodes,
    ):
        session.exitstatus = pytest.ExitCode.TESTS_FAILED
