"""SES invitation adapter (usuarios-invitacion-y-borrado, D7).

Spec: ``user-invitations`` §el-adapter-de-ses-tiene-techo-de-tiempo-y-errores-cerrados.

The stub replaces ``aioboto3.Session`` in the adapter module, so the REAL client path
runs: service name, region and botocore ``Config`` reach the stub's ``client(...)``,
and ``send_email`` receives the exact kwargs. No network, no 8 s sleep: the ceiling
test injects a short ceiling and wraps the call in an outer ``wait_for`` so a missing
ceiling FAILS instead of hanging the suite.

Log assertions read a handler on the REAL root logger, never ``caplog``. The SES error
messages below embed the recipient on purpose: that is what real SES does, and the
adapter must not forward it.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Iterator
from typing import Any

import pytest
from botocore.exceptions import (
    ClientError,
    ConnectTimeoutError,
    EndpointConnectionError,
    ReadTimeoutError,
)

from mobeats_kb.infrastructure.adapters.email import ses_invitation_mailer
from mobeats_kb.infrastructure.adapters.email.ses_invitation_mailer import (
    SES_TOTAL_TIMEOUT_SECONDS,
    SesInvitationMailer,
)
from mobeats_kb.ports.invitation_mailer_port import (
    InvitationErrorCode,
    InvitationMessage,
    SendOutcome,
)

_RECIPIENT = "ana.perez@tekiio.com"
_MESSAGE = InvitationMessage(
    to=_RECIPIENT,
    subject="Acceso habilitado a la Base de Conocimiento de Tekiio",
    text="Hola Ana:\n\nTe damos la bienvenida.",
    html="<p>Hola Ana:</p><p>Te damos la bienvenida.</p>",
)

Behaviour = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


async def _accepts(_: dict[str, Any]) -> dict[str, Any]:
    return {"MessageId": "0100-ses-message-id"}


class _StubSesClient:
    def __init__(self, behaviour: Behaviour) -> None:
        self.calls: list[dict[str, Any]] = []
        self._behaviour = behaviour

    async def send_email(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        return await self._behaviour(kwargs)


class _ClientContext:
    def __init__(self, client: _StubSesClient) -> None:
        self._client = client

    async def __aenter__(self) -> _StubSesClient:
        return self._client

    async def __aexit__(self, *exc: object) -> None:
        return None


class _StubSession:
    def __init__(self, client: _StubSesClient) -> None:
        self.client_calls: list[tuple[str, dict[str, Any]]] = []
        self._client = client

    def client(self, service_name: str, **kwargs: Any) -> _ClientContext:
        self.client_calls.append((service_name, kwargs))
        return _ClientContext(self._client)


def _install(
    monkeypatch: pytest.MonkeyPatch, behaviour: Behaviour = _accepts
) -> tuple[_StubSession, _StubSesClient]:
    client = _StubSesClient(behaviour)
    session = _StubSession(client)
    monkeypatch.setattr(ses_invitation_mailer.aioboto3, "Session", lambda: session)
    return session, client


def _mailer(*, configuration_set: str = "kb-invitations", **overrides: Any) -> SesInvitationMailer:
    return SesInvitationMailer(
        region="us-east-1",
        sender="no-reply@kb.example.com",
        sender_name="Tekiio Base de Conocimiento",
        configuration_set=configuration_set,
        **overrides,
    )


class _RootRecords(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


@pytest.fixture
def root_records() -> Iterator[_RootRecords]:
    handler = _RootRecords()
    root = logging.getLogger()
    previous_level = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    try:
        yield handler
    finally:
        root.removeHandler(handler)
        root.setLevel(previous_level)


def _client_error(code: str) -> ClientError:
    return ClientError(
        {"Error": {"Code": code, "Message": f"Email address is not verified: {_RECIPIENT}"}},
        "SendEmail",
    )


async def test_ses_mailer_sends_the_exact_send_email_kwargs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, client = _install(monkeypatch)
    mailer = _mailer()

    outcome = await mailer.send(_MESSAGE)

    assert mailer.enabled is True
    assert outcome == SendOutcome.sent("0100-ses-message-id")
    assert client.calls == [
        {
            "FromEmailAddress": "Tekiio Base de Conocimiento <no-reply@kb.example.com>",
            "Destination": {"ToAddresses": [_RECIPIENT]},
            "Content": {
                "Simple": {
                    "Subject": {"Data": _MESSAGE.subject, "Charset": "UTF-8"},
                    "Body": {
                        "Text": {"Data": _MESSAGE.text, "Charset": "UTF-8"},
                        "Html": {"Data": _MESSAGE.html, "Charset": "UTF-8"},
                    },
                }
            },
            "ConfigurationSetName": "kb-invitations",
        }
    ]
    [(service_name, client_kwargs)] = session.client_calls
    assert service_name == "sesv2"
    assert client_kwargs["region_name"] == "us-east-1"
    config = client_kwargs["config"]
    assert (config.connect_timeout, config.read_timeout) == (2, 4)
    assert config.retries == {"max_attempts": 2, "mode": "standard"}
    assert SES_TOTAL_TIMEOUT_SECONDS == 8


async def test_ses_mailer_encodes_a_non_ascii_sender_name(monkeypatch: pytest.MonkeyPatch) -> None:
    """Triangulation of the From header: a display name with an accent is RFC 2047-encoded."""
    _, client = _install(monkeypatch)

    await SesInvitationMailer(
        region="us-east-1",
        sender="no-reply@kb.example.com",
        sender_name="Base de Conocimiento Tekiío",
        configuration_set="",
    ).send(_MESSAGE)

    assert len(client.calls) == 1
    from_header = client.calls[0]["FromEmailAddress"]
    assert from_header.startswith("=?utf-8?")
    assert from_header.endswith(" <no-reply@kb.example.com>")


async def test_ses_mailer_omits_configuration_set_name_when_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, client = _install(monkeypatch)

    outcome = await _mailer(configuration_set="").send(_MESSAGE)

    assert outcome.status == "sent"
    assert len(client.calls) == 1
    assert "ConfigurationSetName" not in client.calls[0]


_AWS_ERRORS: list[tuple[str, BaseException, InvitationErrorCode]] = [
    (
        "connect-timeout",
        ConnectTimeoutError(endpoint_url="https://email"),
        InvitationErrorCode.TIMEOUT,
    ),
    ("read-timeout", ReadTimeoutError(endpoint_url="https://email"), InvitationErrorCode.TIMEOUT),
    ("asyncio-timeout", TimeoutError(), InvitationErrorCode.TIMEOUT),
    (
        "endpoint-unreachable",
        EndpointConnectionError(endpoint_url="https://email"),
        InvitationErrorCode.UNAVAILABLE,
    ),
    *[
        (code, _client_error(code), InvitationErrorCode.REJECTED)
        for code in (
            "MessageRejected",
            "MailFromDomainNotVerifiedException",
            "AccountSuspendedException",
            "SendingPausedException",
            "NotFoundException",
        )
    ],
    *[
        (code, _client_error(code), InvitationErrorCode.THROTTLED)
        for code in ("TooManyRequestsException", "LimitExceededException")
    ],
    ("other-client-error", _client_error("AccessDeniedException"), InvitationErrorCode.UNEXPECTED),
]


@pytest.mark.parametrize(
    ("error", "expected"),
    [pytest.param(error, expected, id=case) for case, error, expected in _AWS_ERRORS],
)
async def test_ses_mailer_maps_each_aws_error_to_its_closed_code(
    monkeypatch: pytest.MonkeyPatch,
    root_records: _RootRecords,
    error: BaseException,
    expected: InvitationErrorCode,
) -> None:
    async def _raises(_: dict[str, Any]) -> dict[str, Any]:
        raise error

    _install(monkeypatch, _raises)

    outcome = await _mailer().send(_MESSAGE)

    assert outcome == SendOutcome.failed(expected)
    warnings = [r for r in root_records.records if r.name == "mobeats_kb.invitations"]
    assert [r.levelno for r in warnings] == [logging.WARNING]
    record = warnings[0]
    assert f"error={expected.value}" in record.getMessage()
    assert record.exc_info is None
    assert "ana" not in record.getMessage().casefold()


async def test_ses_mailer_maps_an_unexpected_exception_to_failed_unexpected(
    monkeypatch: pytest.MonkeyPatch,
    root_records: _RootRecords,
) -> None:
    async def _raises(_: dict[str, Any]) -> dict[str, Any]:
        raise RuntimeError(f"socket closed while talking about {_RECIPIENT}")

    _install(monkeypatch, _raises)

    outcome = await _mailer().send(_MESSAGE)

    assert outcome == SendOutcome.failed(InvitationErrorCode.UNEXPECTED)
    rendered = [r.getMessage() for r in root_records.records]
    assert rendered, "the failure must be logged"
    assert not any("ana" in line.casefold() for line in rendered)
    assert all(r.exc_info is None for r in root_records.records)


async def test_ses_mailer_total_ceiling_returns_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _never_answers(_: dict[str, Any]) -> dict[str, Any]:
        await asyncio.Event().wait()
        raise AssertionError("unreachable")

    _install(monkeypatch, _never_answers)
    mailer = _mailer(total_timeout_seconds=0.05)

    # The outer bound only exists so a missing ceiling FAILS instead of hanging.
    outcome = await asyncio.wait_for(mailer.send(_MESSAGE), timeout=5)

    assert outcome == SendOutcome.failed(InvitationErrorCode.TIMEOUT)
