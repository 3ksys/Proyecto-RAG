"""Unit tests for OpenSearch adapter dual-mode auth (B8) — RED before implementation.

The adapter must support TWO modes without breaking local/test (plaintext):
  - auth_mode="none"  (default) → http_auth=None, use_ssl=False  (local, as today)
  - auth_mode="sigv4"           → AWSV4SignerAsyncAuth + use_ssl=True +
                                   connection_class=AsyncHttpConnection  (AWS / IAM-IRSA)

Pure unit — ``AsyncOpenSearch`` is patched so NO network/IAM is touched, and
``boto3.Session`` is patched so no AWS credentials are required in CI.

Traza: B8 pre-deploy checklist #10 (adapter OpenSearch SigV4), design §0/§8 (swap
local↔AWS por config, mismo patrón que el adapter de S3).
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from mobeats_kb.api.settings import Settings, get_settings


class TestOpenSearchAuthSettings:
    def test_defaults_are_local_plaintext(self) -> None:
        """Defaults mantienen el comportamiento local (plaintext, sin auth)."""
        s = Settings()
        assert s.opensearch_use_ssl is False
        assert s.opensearch_auth_mode == "none"
        assert s.opensearch_aws_region == "us-east-1"

    def test_env_overrides_for_aws(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Las env vars activan el modo AWS (sigv4 + TLS) — swap por config."""
        monkeypatch.setenv("OPENSEARCH_USE_SSL", "true")
        monkeypatch.setenv("OPENSEARCH_AUTH_MODE", "sigv4")
        monkeypatch.setenv("OPENSEARCH_AWS_REGION", "us-west-2")
        get_settings.cache_clear()
        try:
            s = Settings()
            assert s.opensearch_use_ssl is True
            assert s.opensearch_auth_mode == "sigv4"
            assert s.opensearch_aws_region == "us-west-2"
        finally:
            get_settings.cache_clear()


class TestOpenSearchAdapterAuth:
    def test_none_mode_builds_plaintext_no_auth_client(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """auth_mode='none' (default) → cliente sin auth, sin TLS (local, como hoy)."""
        import mobeats_kb.infrastructure.adapters.search.opensearch_adapter as mod

        captured: dict = {}
        monkeypatch.setattr(mod, "AsyncOpenSearch", lambda **kw: captured.update(kw) or MagicMock())

        mod.OpenSearchSearchAdapter(base_url="http://opensearch-master:9200")

        assert captured["use_ssl"] is False
        assert captured["http_auth"] is None
        # En modo none NO se usa connection_class custom (default AIOHttpConnection).
        assert "connection_class" not in captured
        # host+port parseados como dict (no la URL completa) — mismo formato en ambos modos.
        assert captured["hosts"] == [{"host": "opensearch-master", "port": 9200}]

    def test_sigv4_mode_builds_signed_tls_client(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """auth_mode='sigv4' → signer envuelto + use_ssl=True + AsyncHttpConnection."""
        from opensearchpy import AsyncHttpConnection, AWSV4SignerAsyncAuth

        import mobeats_kb.infrastructure.adapters.search.opensearch_adapter as mod

        # boto3 no devuelve credenciales reales en CI → mock de la sesión.
        fake_creds = MagicMock()
        monkeypatch.setattr(
            "boto3.Session",
            lambda *a, **k: MagicMock(get_credentials=lambda: fake_creds),
        )

        captured: dict = {}
        monkeypatch.setattr(mod, "AsyncOpenSearch", lambda **kw: captured.update(kw) or MagicMock())

        mod.OpenSearchSearchAdapter(
            base_url="https://search-mobeats-kb-dev.us-east-1.es.amazonaws.com",
            use_ssl=True,
            auth_mode="sigv4",
            aws_region="us-east-1",
        )

        assert captured["use_ssl"] is True
        assert captured["verify_certs"] is True
        # El signer va ENVUELTO para no firmar headers hop-by-hop: si se pasa el
        # AWSV4SignerAsyncAuth pelado, firma `connection: keep-alive` mientras aiohttp
        # manda `close` → 403 y el retriever degrada a semantic-only en silencio.
        assert isinstance(captured["http_auth"], mod._SigV4AuthWithoutHopByHopHeaders)
        assert isinstance(captured["http_auth"]._signer, AWSV4SignerAsyncAuth)
        assert captured["connection_class"] is AsyncHttpConnection
        # B8 fix: host+port como dict (no la URL) → el signer SigV4 firma el Host sin el
        # puerto default y evita el 403 "signature does not match".
        assert captured["hosts"] == [
            {"host": "search-mobeats-kb-dev.us-east-1.es.amazonaws.com", "port": 443}
        ]

    def test_sigv4_separates_host_from_default_port(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """base_url con ':443' explícito → hosts=[{host SIN puerto, port:443}] (B8 fix SigV4).

        Regresión del 403 "signature does not match": si se pasa la URL completa con ':443',
        el signer firma 'host:443' pero aiohttp manda 'Host: host' (sin el puerto default) y la
        firma no matchea. El adapter separa host y puerto para que el Host canónico no lleve :443.
        """
        import mobeats_kb.infrastructure.adapters.search.opensearch_adapter as mod

        monkeypatch.setattr(
            "boto3.Session", lambda *a, **k: MagicMock(get_credentials=lambda: MagicMock())
        )
        captured: dict = {}
        monkeypatch.setattr(mod, "AsyncOpenSearch", lambda **kw: captured.update(kw) or MagicMock())

        mod.OpenSearchSearchAdapter(
            base_url="https://vpc-mobeats-kb-dev.us-east-1.es.amazonaws.com:443",
            use_ssl=True,
            auth_mode="sigv4",
            aws_region="us-east-1",
        )

        assert captured["hosts"] == [
            {"host": "vpc-mobeats-kb-dev.us-east-1.es.amazonaws.com", "port": 443}
        ]

    def test_sigv4_uses_es_service_for_managed_domain(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """El signer usa service 'es' (managed domain), NO 'aoss' (Serverless)."""
        import mobeats_kb.infrastructure.adapters.search.opensearch_adapter as mod

        captured_signer: dict = {}

        def fake_signer(credentials, region, service):  # type: ignore[no-untyped-def]
            captured_signer["service"] = service
            captured_signer["region"] = region
            return MagicMock()

        monkeypatch.setattr(mod, "AWSV4SignerAsyncAuth", fake_signer)
        monkeypatch.setattr(
            "boto3.Session", lambda *a, **k: MagicMock(get_credentials=lambda: MagicMock())
        )
        monkeypatch.setattr(mod, "AsyncOpenSearch", lambda **kw: MagicMock())

        mod.OpenSearchSearchAdapter(
            base_url="https://x.us-east-1.es.amazonaws.com",
            use_ssl=True,
            auth_mode="sigv4",
            aws_region="eu-west-1",
        )

        assert captured_signer["service"] == "es"
        assert captured_signer["region"] == "eu-west-1"


# ---------------------------------------------------------------------------
# SigV4: el header hop-by-hop `connection` NO debe firmarse
# ---------------------------------------------------------------------------


class TestSigV4DoesNotSignHopByHopHeaders:
    """El 403 real de dev AWS: 'The request signature we calculated does not match'.

    Cadena de causa, verificada en el código de las libs instaladas:
      1. `opensearchpy/_async/http_aiohttp.py` hace
         `self.headers.setdefault("connection", "keep-alive")`.
      2. Esos headers se le pasan tal cual al signer.
      3. botocore NO excluye `connection` al firmar — su SIGNED_HEADERS_BLACKLIST es
         solo ['expect', 'transfer-encoding', 'user-agent', 'x-amzn-trace-id'].
      4. aiohttp manda `Connection: close` en el cable.
      => se firma `keep-alive`, se envía `close`, la firma no matchea → 403.

    `Connection` es hop-by-hop (RFC 9110 §7.6.1): no describe el mensaje de punta a
    punta y cualquier proxy puede reescribirlo, así que firmarlo es incorrecto además
    de frágil.
    """

    def _wrapper(self, recorder: list[dict[str, object]]):
        from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import (
            _SigV4AuthWithoutHopByHopHeaders,
        )

        def _fake_signer(**kwargs: object) -> dict[str, str]:
            recorder.append(kwargs)
            return {"Authorization": "AWS4-HMAC-SHA256 ..."}

        return _SigV4AuthWithoutHopByHopHeaders(_fake_signer)

    def test_connection_header_is_not_signed(self) -> None:
        """EL fix: `connection` no llega al signer, así que no entra en SignedHeaders."""
        seen: list[dict[str, object]] = []
        self._wrapper(seen)(
            method="POST",
            url="https://dominio/_search",
            body=b"{}",
            headers={"connection": "keep-alive", "content-type": "application/json"},
        )
        assert "connection" not in seen[0]["headers"]  # type: ignore[operator]

    def test_connection_header_is_stripped_case_insensitively(self) -> None:
        """opensearch-py lo escribe en minúscula, pero HTTP no distingue mayúsculas."""
        seen: list[dict[str, object]] = []
        self._wrapper(seen)(
            method="GET", url="https://d/_x", body=None, headers={"Connection": "close"}
        )
        assert seen[0]["headers"] == {}

    def test_other_headers_are_preserved(self) -> None:
        """Solo se saca lo hop-by-hop: content-type SÍ se firma (AWS lo espera)."""
        seen: list[dict[str, object]] = []
        self._wrapper(seen)(
            method="POST",
            url="https://d/_search",
            body=b"{}",
            headers={"connection": "keep-alive", "content-type": "application/json"},
        )
        assert seen[0]["headers"] == {"content-type": "application/json"}

    def test_method_url_and_body_pass_through_untouched(self) -> None:
        """El wrapper solo filtra headers; el resto de la firma no se toca."""
        seen: list[dict[str, object]] = []
        self._wrapper(seen)(
            method="POST", url="https://d/mobeats-kb-chunks/_search", body=b'{"q":1}', headers={}
        )
        assert seen[0]["method"] == "POST"
        assert seen[0]["url"] == "https://d/mobeats-kb-chunks/_search"
        assert seen[0]["body"] == b'{"q":1}'

    def test_returns_the_signers_headers(self) -> None:
        """Lo que devuelve el signer (Authorization, X-Amz-*) se propaga sin cambios."""
        result = self._wrapper([])(method="GET", url="https://d/_x", body=None, headers={})
        assert result == {"Authorization": "AWS4-HMAC-SHA256 ..."}

    def test_none_headers_do_not_explode(self) -> None:
        """El contrato del callable permite headers=None."""
        seen: list[dict[str, object]] = []
        self._wrapper(seen)(method="GET", url="https://d/_x", body=None, headers=None)
        assert seen[0]["headers"] == {}
