"""Unit tests for ``GET /sources/{source_id}/download`` (B4, units 4.4 / 4.5).

Spec: ``source-download`` (rate limit, safe headers, denials that never touch storage, audit
and span, OpenAPI). Design D16, D19, D20, D21.

The route is driven on the PRODUCTION app. Its three outside dependencies are replaced by
recording doubles: storage, the rate limiter and the row read (``_read_source_row``, the one
place that opens a transaction, so the unit tests need no database; the real read, the real
RLS and the real MinIO are the integration tests of unit 4.6).

EVERY NEGATIVE HAS A POSITIVE CONTROL
-------------------------------------
A test that only asserts "404, storage not called" passes with a route that always answers
404. Each denial test is paired with the same request made allowed, asserting the body
really arrives.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime
from typing import Any

import fakeredis
import fakeredis.aioredis
import pytest
from fastapi.testclient import TestClient
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from mobeats_kb.api.dependencies import get_auth_port, get_rate_limiter, get_storage_port
from mobeats_kb.api.settings import get_settings
from mobeats_kb.infrastructure.adapters.cache.valkey_rate_limiter import ValkeyRateLimiter
from mobeats_kb.ports.rate_limit_port import (
    RateLimitDecision,
    RateLimiterUnavailableError,
    RateLimitPort,
    RateWindow,
)
from mobeats_kb.ports.source_content_reader_port import SourceContentRef
from mobeats_kb.ports.storage_port import (
    StorageKeyNotFoundError,
    StoragePermanentError,
    StoragePort,
    StorageUnavailableError,
    StoredObject,
)
from tests.conftest import make_auth_override, make_claims

_ORG = str(uuid.uuid4())
_COL_A = str(uuid.uuid4())
_COL_B = str(uuid.uuid4())
_BEARER = {"Authorization": "Bearer test-token"}
_PDF = "application/pdf"
_ALLOWED_SPAN_ATTRIBUTES = {
    "source.download.outcome",
    "source.download.bytes",
    "source.download.denied",
    "source.download.ratelimit_degraded",
}


# ---------------------------------------------------------------------------
# Doubles
# ---------------------------------------------------------------------------


class _SpyStorage(StoragePort):
    """Serves ``objects`` and RECORDS every ``open_object``: a denial is judged by this list."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.open_calls: list[tuple[str, str]] = []
        # Failure injection: raised when the object is OPENED (before any byte or header is
        # sent) or after the first block of the body (headers already on the wire).
        self.open_error: Exception | None = None
        self.midstream_error: Exception | None = None

    async def put_object(
        self, bucket: str, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> None:
        self.objects[key] = data

    async def get_object(self, bucket: str, key: str) -> bytes:
        raise AssertionError("the download must stream, never get_object")

    async def delete_object(self, bucket: str, key: str) -> None:
        raise AssertionError("a download never deletes")

    async def open_object(self, bucket: str, key: str) -> StoredObject:
        self.open_calls.append((bucket, key))
        if self.open_error is not None:
            raise self.open_error
        if key not in self.objects:
            raise StorageKeyNotFoundError(f"missing {key}")
        data = self.objects[key]

        async def chunks() -> AsyncIterator[bytes]:
            for start in range(0, len(data), 64 * 1024):
                yield data[start : start + 64 * 1024]
                if self.midstream_error is not None:
                    raise self.midstream_error

        return StoredObject(chunks=chunks(), content_length=len(data))


class _RecordingLimiter(RateLimitPort):
    def __init__(self, *, allowed: bool = True, retry_after_s: int = 0) -> None:
        self._decision = RateLimitDecision(allowed=allowed, retry_after_s=retry_after_s)
        self.hits: list[dict[str, Any]] = []

    async def hit(
        self, *, scope: str, org_id: str, subject_id: str, windows: Any
    ) -> RateLimitDecision:
        self.hits.append(
            {"scope": scope, "org_id": org_id, "subject_id": subject_id, "windows": tuple(windows)}
        )
        return self._decision


class _SharedServerLimiter(RateLimitPort):
    """The REAL ``ValkeyRateLimiter`` over a shared in-process fake server.

    A new client per hit, because ``TestClient`` runs every request on its own event loop and
    an async Redis connection cannot cross loops; the COUNTERS live in the shared server, so
    the limiter's behaviour across requests is the real one.
    """

    def __init__(self) -> None:
        self._server = fakeredis.FakeServer()

    async def hit(
        self, *, scope: str, org_id: str, subject_id: str, windows: Any
    ) -> RateLimitDecision:
        client = fakeredis.aioredis.FakeRedis(server=self._server)
        try:
            return await ValkeyRateLimiter(client).hit(
                scope=scope, org_id=org_id, subject_id=subject_id, windows=windows
            )
        finally:
            await client.aclose()


class _DownLimiter(RateLimitPort):
    async def hit(
        self, *, scope: str, org_id: str, subject_id: str, windows: Any
    ) -> RateLimitDecision:
        raise RateLimiterUnavailableError("valkey down")


class _Rows:
    """The ``sources`` table, as ``_read_source_row`` sees it: an id -> row map."""

    def __init__(self) -> None:
        self.rows: dict[str, SourceContentRef] = {}
        self.reads = 0

    def add(
        self,
        *,
        collection_id: str = _COL_A,
        key: str | None = None,
        content_type: str | None = _PDF,
        deleted: bool = False,
        legacy_filename: str | None = None,
    ) -> SourceContentRef:
        source_id = str(uuid.uuid4())
        ref = SourceContentRef(
            id=source_id,
            collection_id=collection_id,
            storage_key=key,
            legacy_filename=legacy_filename,
            content_type=content_type,
            deleted_at=datetime.now(UTC) if deleted else None,
        )
        self.rows[source_id] = ref
        return ref


@pytest.fixture
def span_exporter() -> Iterator[InMemorySpanExporter]:
    trace._TRACER_PROVIDER = None  # type: ignore[attr-defined]
    trace._TRACER_PROVIDER_SET_ONCE._done = False  # type: ignore[attr-defined]
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    yield exporter
    exporter.clear()
    trace._TRACER_PROVIDER = None  # type: ignore[attr-defined]
    trace._TRACER_PROVIDER_SET_ONCE._done = False  # type: ignore[attr-defined]


class _Harness:
    def __init__(self, app: Any, storage: _SpyStorage, rows: _Rows) -> None:
        self.app = app
        self.storage = storage
        self.rows = rows
        self.client = TestClient(app, raise_server_exceptions=False)
        self.limiter: RateLimitPort = _RecordingLimiter()
        self.as_user()

    def as_user(
        self, *, sub: str = "user-1", collections: tuple[str, ...] = (_COL_A,), org: str = _ORG
    ) -> None:
        claims = make_claims(org, collections, sub=sub, roles=dict.fromkeys(collections, "analyst"))
        self.app.dependency_overrides[get_auth_port] = lambda: make_auth_override(claims)

    def use_limiter(self, limiter: RateLimitPort) -> None:
        self.limiter = limiter
        self.app.dependency_overrides[get_rate_limiter] = lambda: limiter

    def get(self, source_id: str, *, headers: dict[str, str] | None = None) -> Any:
        return self.client.get(
            f"/sources/{source_id}/download", headers={**_BEARER, **(headers or {})}
        )


@pytest.fixture
def harness(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Harness]:
    from mobeats_kb.api.main import app
    from mobeats_kb.api.routers import source_download

    storage = _SpyStorage()
    rows = _Rows()

    async def _read_source_row(sm: Any, claims: Any, source_id: str) -> SourceContentRef | None:
        rows.reads += 1
        return rows.rows.get(source_id)

    monkeypatch.setattr(source_download, "_read_source_row", _read_source_row)
    app.dependency_overrides[get_storage_port] = lambda: storage
    h = _Harness(app, storage, rows)
    h.use_limiter(_RecordingLimiter())
    try:
        yield h
    finally:
        app.dependency_overrides.pop(get_storage_port, None)
        app.dependency_overrides.pop(get_rate_limiter, None)
        app.dependency_overrides.pop(get_auth_port, None)


def _seed(
    h: _Harness, *, name: str = "report.pdf", body: bytes = b"%PDF-1.7 original bytes"
) -> str:
    key = f"{_ORG}/{uuid.uuid4()}/{name}"
    h.storage.objects[key] = body
    return h.rows.add(key=key).id


class _RootCapture(logging.Handler):
    """The REAL root logger, not ``caplog``'s own handler (a ``.info`` -> ``.debug`` mutant
    must not survive on a capture that installs its own level)."""

    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


@pytest.fixture
def root_capture() -> Iterator[_RootCapture]:
    handler = _RootCapture()
    root = logging.getLogger()
    previous = root.level
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    try:
        yield handler
    finally:
        root.removeHandler(handler)
        root.setLevel(previous)


def _span(exporter: InMemorySpanExporter) -> Any:
    spans = [s for s in exporter.get_finished_spans() if s.name == "source.download"]
    assert len(spans) == 1, f"expected exactly one source.download span, got {len(spans)}"
    return spans[0]


# ---------------------------------------------------------------------------
# Rate limit (unit 4.4, route level)
# ---------------------------------------------------------------------------


def test_download_rate_limit_returns_429_with_retry_after(harness: _Harness) -> None:
    source_id = _seed(harness)
    harness.use_limiter(_RecordingLimiter(allowed=False, retry_after_s=17))

    resp = harness.get(source_id)

    assert resp.status_code == 429, resp.text
    assert resp.headers["retry-after"] == "17"
    assert "application/problem+json" in resp.headers["content-type"]
    assert resp.json()["status"] == 429
    # Refused BEFORE the database and BEFORE storage.
    assert harness.rows.reads == 0
    assert harness.storage.open_calls == []

    # Control: the very same request with the limiter allowing really downloads.
    harness.use_limiter(_RecordingLimiter(allowed=True))
    ok = harness.get(source_id)
    assert ok.status_code == 200
    assert ok.content == b"%PDF-1.7 original bytes"


def test_download_rate_limit_counts_the_configured_windows_per_org_and_user(
    harness: _Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SOURCE_DOWNLOAD_LIMIT_PER_MINUTE", "7")
    monkeypatch.setenv("SOURCE_DOWNLOAD_LIMIT_PER_HOUR", "70")
    get_settings.cache_clear()
    limiter = _RecordingLimiter()
    harness.use_limiter(limiter)
    harness.as_user(sub="user-9")

    harness.get(_seed(harness))

    (hit,) = limiter.hits
    assert (hit["scope"], hit["org_id"], hit["subject_id"]) == ("source_download", _ORG, "user-9")
    assert hit["windows"] == (
        RateWindow(name="minute", limit=7, seconds=60),
        RateWindow(name="hour", limit=70, seconds=3600),
    )


def test_download_rate_limit_counts_requests_that_end_in_404(harness: _Harness) -> None:
    """An enumeration attempt is exactly the traffic the limit exists for."""
    limiter = _RecordingLimiter()
    harness.use_limiter(limiter)

    harness.get(str(uuid.uuid4()))
    harness.get("not-a-uuid")

    assert len(limiter.hits) == 2


def test_download_rate_limit_is_keyed_by_org_and_user(
    harness: _Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Against a REAL limiter: user 1 hits the wall, user 2 of the same org does not."""
    monkeypatch.setenv("SOURCE_DOWNLOAD_LIMIT_PER_MINUTE", "3")
    get_settings.cache_clear()
    harness.use_limiter(_SharedServerLimiter())
    source_id = _seed(harness)

    harness.as_user(sub="user-1")
    statuses = [harness.get(source_id).status_code for _ in range(4)]
    assert statuses == [200, 200, 200, 429]

    harness.as_user(sub="user-2")
    assert harness.get(source_id).status_code == 200

    harness.as_user(sub="user-1", org=str(uuid.uuid4()))
    assert harness.get(source_id).status_code != 429


def test_download_rate_limit_fails_open_when_valkey_is_down(
    harness: _Harness,
    span_exporter: InMemorySpanExporter,
    root_capture: _RootCapture,
) -> None:
    source_id = _seed(harness)
    harness.use_limiter(_DownLimiter())

    resp = harness.get(source_id)

    assert resp.status_code == 200, resp.text
    assert resp.content == b"%PDF-1.7 original bytes"
    warnings = [r for r in root_capture.records if r.levelno == logging.WARNING]
    assert any("rate limiter unavailable" in r.getMessage() for r in warnings)
    assert _span(span_exporter).attributes["source.download.ratelimit_degraded"] is True


def test_download_ratelimit_degraded_is_false_when_the_limiter_answers(
    harness: _Harness, span_exporter: InMemorySpanExporter
) -> None:
    resp = harness.get(_seed(harness))

    assert resp.status_code == 200
    assert _span(span_exporter).attributes["source.download.ratelimit_degraded"] is False


# ---------------------------------------------------------------------------
# Headers (unit 4.5)
# ---------------------------------------------------------------------------


def test_download_content_disposition_is_encoded_and_sanitized(harness: _Harness) -> None:
    accent = harness.rows.add(key=f"{_ORG}/{uuid.uuid4()}/Límite de crédito.pdf").id
    harness.storage.objects[harness.rows.rows[accent].storage_key or ""] = b"a"
    hostile_name = 'a"b\r\nSet-Cookie: x=1.pdf'
    hostile = harness.rows.add(key=f"{_ORG}/{uuid.uuid4()}/{hostile_name}").id
    harness.storage.objects[harness.rows.rows[hostile].storage_key or ""] = b"h"

    ok = harness.get(accent)
    assert ok.status_code == 200
    assert ok.headers["content-disposition"] == (
        'attachment; filename="Limite de credito.pdf"; '
        "filename*=UTF-8''L%C3%ADmite%20de%20cr%C3%A9dito.pdf"
    )

    bad = harness.get(hostile)
    assert bad.status_code == 200
    assert "set-cookie" not in {k.lower() for k in bad.headers}
    for name, value in bad.headers.items():
        assert "\r" not in value and "\n" not in value, name
    disposition = bad.headers["content-disposition"]
    # The two structural quotes of the fallback, and no other.
    assert disposition.count('"') == 2
    assert "%0D" not in disposition.upper() and "%0A" not in disposition.upper()
    assert "%22" not in disposition


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ('a"b.pdf', "ab.pdf"),
        ("a\\b.pdf", "ab.pdf"),
        ("a\rb.pdf", "ab.pdf"),
        ("a\nb.pdf", "ab.pdf"),
        ("a\x00b.pdf", "ab.pdf"),
        ("a\tb.pdf", "ab.pdf"),
        ("a\x7fb.pdf", "ab.pdf"),
        ("a\x85b.pdf", "ab.pdf"),
        ("a b.pdf", "ab.pdf"),
        ("a\u2029b.pdf", "ab.pdf"),
        ("dir/sub/report.pdf", "report.pdf"),
        ("   spaced.pdf  ", "spaced.pdf"),
        ('"\\\r\n"', "download"),
        ("", "download"),
        ("..", "download"),
    ],
)
def test_sanitize_download_filename_strips_each_hostile_character(raw: str, expected: str) -> None:
    from mobeats_kb.api.routers.source_download import sanitize_download_filename

    assert sanitize_download_filename(raw) == expected


def test_sanitize_download_filename_bounds_the_length() -> None:
    from mobeats_kb.api.routers.source_download import sanitize_download_filename

    assert len(sanitize_download_filename("x" * 5000 + ".pdf")) <= 255


def test_download_content_type_outside_the_closed_set_is_octet_stream(harness: _Harness) -> None:
    html = harness.rows.add(key=f"{_ORG}/{uuid.uuid4()}/page.html", content_type="text/html")
    harness.storage.objects[html.storage_key or ""] = b"<script>alert(1)</script>"
    none = harness.rows.add(key=f"{_ORG}/{uuid.uuid4()}/x.bin", content_type=None)
    harness.storage.objects[none.storage_key or ""] = b"x"
    pdf = _seed(harness)

    for outside in (html.id, none.id):
        resp = harness.get(outside)
        assert resp.status_code == 200
        assert resp.headers["content-type"] == "application/octet-stream"
        assert resp.headers["x-content-type-options"] == "nosniff"
        assert resp.headers["cache-control"] == "private, no-store"
        assert resp.headers["content-disposition"].startswith("attachment;")

    # Control: a type of the closed set IS preserved (so the fallback is not unconditional).
    inside = harness.get(pdf)
    assert inside.headers["content-type"] == _PDF
    assert inside.headers["content-length"] == str(len(b"%PDF-1.7 original bytes"))


def test_download_keeps_a_text_type_without_a_charset_suffix(harness: _Harness) -> None:
    ref = harness.rows.add(key=f"{_ORG}/{uuid.uuid4()}/notes.txt", content_type="text/plain")
    harness.storage.objects[ref.storage_key or ""] = b"hola"

    assert harness.get(ref.id).headers["content-type"] == "text/plain"


# ---------------------------------------------------------------------------
# Denials (unit 4.5)
# ---------------------------------------------------------------------------


def test_download_denial_never_calls_storage(harness: _Harness) -> None:
    granted = _seed(harness)
    other_collection = harness.rows.add(collection_id=_COL_B, key=f"{_ORG}/{uuid.uuid4()}/b.pdf")
    harness.storage.objects[other_collection.storage_key or ""] = b"b"
    deleted = harness.rows.add(key=f"{_ORG}/{uuid.uuid4()}/d.pdf", deleted=True)
    harness.storage.objects[deleted.storage_key or ""] = b"d"

    for denied in (other_collection.id, deleted.id, str(uuid.uuid4()), "not-a-uuid"):
        resp = harness.get(denied)
        assert resp.status_code == 404, denied
    assert harness.storage.open_calls == [], "a denial must not even ask storage"

    # Control: the granted source passes through the very same route and DOES reach storage.
    ok = harness.get(granted)
    assert ok.status_code == 200
    assert len(harness.storage.open_calls) == 1


def test_every_unit_denial_is_byte_identical(harness: _Harness) -> None:
    """The unit-level twin of the integration scenario: five causes, one response."""
    live = harness.rows.add(collection_id=_COL_B, key=f"{_ORG}/{uuid.uuid4()}/b.pdf")
    deleted = harness.rows.add(key=f"{_ORG}/{uuid.uuid4()}/d.pdf", deleted=True)
    missing_object = harness.rows.add(key=f"{_ORG}/{uuid.uuid4()}/gone.pdf")  # not in storage
    no_key = harness.rows.add(key=None, legacy_filename=None)
    causes = {
        "not-a-uuid": "not-a-uuid",
        "unknown": str(uuid.uuid4()),
        "not-granted": live.id,
        "deleted": deleted.id,
        "missing-object": missing_object.id,
        "no-key": no_key.id,
    }

    seen: dict[str, tuple[int, bytes, dict[str, str]]] = {}
    for cause, source_id in causes.items():
        resp = harness.get(source_id)
        body = resp.content.replace(f"/sources/{source_id}/download".encode(), b"<instance>")
        headers = {k: v for k, v in resp.headers.items() if k.lower() not in {"content-length"}}
        seen[cause] = (resp.status_code, body, headers)

    assert {s for s, _b, _h in seen.values()} == {404}
    assert len({b for _s, b, _h in seen.values()}) == 1, "the 404 bodies differ between causes"
    assert len({tuple(sorted(h.items())) for _s, _b, h in seen.values()}) == 1


def test_download_denial_is_counted_not_audited(
    harness: _Harness,
    span_exporter: InMemorySpanExporter,
    root_capture: _RootCapture,
) -> None:
    ref = harness.rows.add(collection_id=_COL_B, key=f"{_ORG}/{uuid.uuid4()}/b.pdf")

    resp = harness.get(ref.id)

    assert resp.status_code == 404
    assert [r for r in root_capture.records if "source_downloaded" in r.getMessage()] == []
    attributes = dict(_span(span_exporter).attributes or {})
    assert attributes["source.download.denied"] is True
    assert set(attributes) <= _ALLOWED_SPAN_ATTRIBUTES

    # Control: an allowed download leaves denied=False on its span (so the flag is not constant).
    span_exporter.clear()
    harness.get(_seed(harness))
    assert dict(_span(span_exporter).attributes or {})["source.download.denied"] is False


def test_download_denial_is_not_logged_at_warning_by_the_error_handler(
    harness: _Harness, root_capture: _RootCapture
) -> None:
    """The generic HTTP handler logs a WARNING when ``detail`` is not its whitelisted text.
    A per-denial log would be the audit of denials that the design refuses to keep."""
    harness.get(str(uuid.uuid4()))

    assert [r for r in root_capture.records if r.levelno >= logging.WARNING] == []


def test_source_download_span_has_only_allowed_attributes(
    harness: _Harness, span_exporter: InMemorySpanExporter
) -> None:
    allowed_id = _seed(harness)
    denied_ref = harness.rows.add(collection_id=_COL_B, key=f"{_ORG}/{uuid.uuid4()}/b.pdf")
    values_that_must_not_leak = {"user-1", _COL_A, _COL_B, _ORG, "report.pdf"}

    for sid, limiter in (
        (allowed_id, _RecordingLimiter()),
        (denied_ref.id, _RecordingLimiter()),
        (allowed_id, _RecordingLimiter(allowed=False, retry_after_s=5)),
    ):
        span_exporter.clear()
        harness.use_limiter(limiter)
        harness.get(sid)
        attributes = dict(_span(span_exporter).attributes or {})
        assert set(attributes) <= _ALLOWED_SPAN_ATTRIBUTES, attributes
        assert not (set(map(str, attributes.values())) & values_that_must_not_leak), attributes

    # The allowed one reports its size.
    span_exporter.clear()
    harness.use_limiter(_RecordingLimiter())
    harness.get(allowed_id)
    attributes = dict(_span(span_exporter).attributes or {})
    assert attributes["source.download.outcome"] == "complete"
    assert attributes["source.download.bytes"] == len(b"%PDF-1.7 original bytes")


# ---------------------------------------------------------------------------
# Storage failures after the authorization (verify W1, design D18/D19)
# ---------------------------------------------------------------------------

_STORAGE_LEAKS = ("report.pdf", "s3://", "minio", "bucket", "Connection refused", _ORG)


def test_download_storage_unavailable_on_open_is_a_generic_503_problem(
    harness: _Harness, span_exporter: InMemorySpanExporter
) -> None:
    """Storage down AFTER the authorization, detected when opening the object: 503, not 500.

    Nothing has been sent yet, so the status can still be an honest one. The body is the
    generic problem+json (no key, bucket or cause) and the span outcome says what happened
    without ids.
    """
    source_id = _seed(harness)
    harness.storage.open_error = StorageUnavailableError(
        f"Connection refused s3://minio/bucket/{_ORG}/report.pdf"
    )

    resp = harness.get(source_id)

    assert resp.status_code == 503, resp.text
    assert "application/problem+json" in resp.headers["content-type"]
    body = resp.json()
    assert body["status"] == 503 and body["title"] == "Service Unavailable"
    for leak in _STORAGE_LEAKS:
        assert leak not in resp.text, leak
    assert "content-disposition" not in resp.headers
    assert len(harness.storage.open_calls) == 1

    attributes = dict(_span(span_exporter).attributes or {})
    assert attributes["source.download.outcome"] == "storage_unavailable"
    assert attributes["source.download.denied"] is False
    assert set(attributes) <= _ALLOWED_SPAN_ATTRIBUTES, attributes

    # Control: the same request with storage back really downloads.
    harness.storage.open_error = None
    ok = harness.get(source_id)
    assert ok.status_code == 200 and ok.content == b"%PDF-1.7 original bytes"


def test_download_storage_permanent_error_stays_a_500(harness: _Harness) -> None:
    source_id = _seed(harness)
    harness.storage.open_error = StoragePermanentError("AccessDenied")

    resp = harness.get(source_id)

    assert resp.status_code == 500, resp.text
    assert "AccessDenied" not in resp.text


def test_download_storage_failure_mid_stream_never_audits_a_success(
    harness: _Harness, root_capture: _RootCapture, span_exporter: InMemorySpanExporter
) -> None:
    """A failure after the headers cannot change the status: the audit line must not lie."""
    source_id = _seed(harness, body=b"x" * (200 * 1024))
    harness.storage.midstream_error = StorageUnavailableError("connection reset")

    try:
        resp = harness.get(source_id)
    except Exception:  # noqa: BLE001 - the transport may surface the broken body
        resp = None
    if resp is not None:
        assert resp.status_code == 200, "the status was fixed when the headers were sent"

    lines = [
        r.getMessage()
        for r in root_capture.records
        if r.getMessage().startswith("source_downloaded")
    ]
    assert len(lines) == 1, lines
    assert "outcome=aborted" in lines[0] and "outcome=complete" not in lines[0]
    attributes = dict(_span(span_exporter).attributes or {})
    assert attributes["source.download.outcome"] == "aborted"
    assert not any(leak in lines[0] for leak in ("connection reset", "report.pdf"))


# ---------------------------------------------------------------------------
# Key comes from the row (unit 4.3 + 4.5)
# ---------------------------------------------------------------------------


def test_download_serves_the_key_of_the_authorized_row_never_one_from_the_request(
    harness: _Harness,
) -> None:
    source_id = _seed(harness, name="real.pdf")
    harness.storage.objects["../../other-org/secret.pdf"] = b"SECRET"

    resp = harness.get(
        source_id,
        headers={"X-Storage-Key": "../../other-org/secret.pdf"},
    )

    assert resp.status_code == 200
    assert resp.content == b"%PDF-1.7 original bytes"
    ((_bucket, key),) = harness.storage.open_calls
    assert key.endswith("/real.pdf")


def test_download_derives_the_legacy_key_for_a_row_without_storage_key(harness: _Harness) -> None:
    legacy = harness.rows.add(key=None, legacy_filename="legacy name.pdf")
    expected_key = f"{_ORG}/{legacy.id}/legacy name.pdf"
    harness.storage.objects[expected_key] = b"legacy bytes"

    resp = harness.get(legacy.id)

    assert resp.status_code == 200
    assert resp.content == b"legacy bytes"
    assert harness.storage.open_calls[0][1] == expected_key


# ---------------------------------------------------------------------------
# OpenAPI (unit 4.5)
# ---------------------------------------------------------------------------


def test_openapi_documents_the_source_download_route() -> None:
    from mobeats_kb.api.main import app

    schema = app.openapi()
    operation = schema["paths"]["/sources/{source_id}/download"]["get"]

    assert {"200", "401", "404", "429", "503"} <= set(operation["responses"])
    ok = operation["responses"]["200"]["content"]
    assert ok["application/octet-stream"]["schema"] == {"type": "string", "format": "binary"}
    assert "application/json" not in ok, "a download is not a JSON response"
    assert "Content-Disposition" in operation["responses"]["200"]["headers"]
    assert "Retry-After" in operation["responses"]["429"]["headers"]
