"""Invitation logs never carry an email (usuarios-invitacion-y-borrado, D7/D11).

Spec: ``user-invitations`` §los-registros-de-invitacion-nunca-contienen-emails.

The whole path runs: the app's REAL logging configuration, a handler on the REAL
root logger (never ``caplog``, which installs its own handler and lets a level
change through), the REAL ``SesInvitationMailer`` whose stubbed SES client fails
with an error message that embeds the recipient — exactly what SES does — and the
real routes over a fake database. Signup, then a resend: both sends fail.

Positive controls make an empty result meaningful: the capture must see the
adapter's WARNING and one ``invitation_sent`` line per send, or the test proves
nothing about what was NOT logged.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Iterator
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient
from sqlalchemy.exc import DBAPIError

from mobeats_kb.api.dependencies import (
    get_auth_port,
    get_identity_resolver,
    get_invitation_mailer,
)
from mobeats_kb.api.main import app
from mobeats_kb.infrastructure.adapters.email import ses_invitation_mailer
from mobeats_kb.infrastructure.adapters.email.ses_invitation_mailer import SesInvitationMailer
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.identity_port import AccessProfile, ResolvedIdentity

_BEARER = {"Authorization": "Bearer some.valid.token"}
_ORG_ID = str(uuid.uuid4())
_ADMIN_ID = str(uuid.uuid4())
_LOCAL_PART = "zorzal.piiprobe"
_EMAIL = f"{_LOCAL_PART}@tekiio.com"


# ---------------------------------------------------------------------------
# The fake database: every statement answers from a script keyed by its SQL
# ---------------------------------------------------------------------------


class _Row:
    def __init__(self, **fields: Any) -> None:
        self.__dict__.update(fields)


class _Result:
    def __init__(self, rows: list[_Row]) -> None:
        self._rows = rows

    def first(self) -> _Row | None:
        return self._rows[0] if self._rows else None

    def all(self) -> list[_Row]:
        return list(self._rows)


class _ScriptedConnection:
    """Answers by SQL shape, so the order of statements is not this test's business."""

    def __init__(self, target_id: str) -> None:
        self._target_id = target_id

    async def execute(self, statement: Any, parameters: Any = None) -> _Result:
        sql = str(statement)
        if "FOR UPDATE" in sql and "invitation_recent_sends" in sql:
            return _Result(
                [
                    _Row(
                        id=self._target_id,
                        email=_EMAIL,
                        display_name="Zorzal Pérez",
                        status="pending",
                        invitation_last_sent_at=None,
                        invitation_recent_sends=[],
                    )
                ]
            )
        if sql.lstrip().startswith("UPDATE users u SET"):
            return _Result([_Row(email=_EMAIL, display_name="Zorzal Pérez")])
        if "SELECT display_name FROM users" in sql:
            return _Result([_Row(display_name="Martín Admin")])
        return _Result([])


class _UnrecordableConnection(_ScriptedConnection):
    """The short transaction that records the failure dies, and the driver's message
    carries the row, email included — what a Postgres constraint error does."""

    async def execute(self, statement: Any, parameters: Any = None) -> _Result:
        if str(statement).startswith("UPDATE users SET invitation_last_error"):
            raise DBAPIError(
                str(statement),
                parameters,
                Exception(f"new row violates check constraint; Failing row contains ({_EMAIL})"),
            )
        return await super().execute(statement, parameters)


def _sessionmaker(conn: _ScriptedConnection) -> MagicMock:
    session = AsyncMock()
    session.connection = AsyncMock(return_value=conn)
    begin = AsyncMock()
    begin.__aenter__ = AsyncMock(return_value=None)
    begin.__aexit__ = AsyncMock(return_value=False)
    session.begin = MagicMock(return_value=begin)
    ctx = AsyncMock()
    ctx.__aenter__ = AsyncMock(return_value=session)
    ctx.__aexit__ = AsyncMock(return_value=False)
    return MagicMock(return_value=ctx)


class _Resolver:
    async def resolve_by_user_id(self, *, user_id: str, iat: int | None) -> ResolvedIdentity:
        del user_id, iat
        return self._identity()

    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
    ) -> ResolvedIdentity:
        del email, sub, iat, raw
        return self._identity()

    def _identity(self) -> ResolvedIdentity:
        return ResolvedIdentity(
            user_id=_ADMIN_ID,
            org_id=_ORG_ID,
            status="active",
            email="admin@tekiio.com",
            display_name="Martín Admin",
            access=AccessProfile(
                is_admin=True, admin_permissions=("crear_editar_desactivar_usuarios",)
            ),
        )


# ---------------------------------------------------------------------------
# SES that fails with the recipient in its message
# ---------------------------------------------------------------------------


class _RejectingSesClient:
    async def send_email(self, **kwargs: Any) -> dict[str, Any]:
        recipient = kwargs["Destination"]["ToAddresses"][0]
        raise ClientError(
            {
                "Error": {
                    "Code": "MessageRejected",
                    "Message": f"Email address is not verified: {recipient}",
                }
            },
            "SendEmail",
        )


class _ClientContext:
    async def __aenter__(self) -> _RejectingSesClient:
        return _RejectingSesClient()

    async def __aexit__(self, *exc: object) -> None:
        return None


class _Session:
    def client(self, service_name: str, **kwargs: Any) -> _ClientContext:
        del service_name, kwargs
        return _ClientContext()


# ---------------------------------------------------------------------------
# The REAL root logger
# ---------------------------------------------------------------------------


class _RootText(logging.Handler):
    """Every record as the app would print it, traceback included."""

    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.setFormatter(logging.Formatter("%(levelname)s %(name)s %(message)s"))
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(self.format(record))


@pytest.fixture
def restore_root_logger() -> Iterator[None]:
    root = logging.getLogger()
    saved_handlers, saved_level = root.handlers[:], root.level
    try:
        yield
    finally:
        root.handlers[:] = saved_handlers
        root.setLevel(saved_level)


def _start_real_logging() -> _RootText:
    """Configured INSIDE the test body: ``configure_logging`` binds the ``sys.stdout``
    of the moment, and pytest swaps the capture stream between setup and call."""
    from mobeats_kb.api.logging_config import _reset_log_configured_for_tests, configure_logging

    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(logging.WARNING)
    _reset_log_configured_for_tests()
    configure_logging("INFO")
    handler = _RootText()
    root.addHandler(handler)
    return handler


def _signup_then_resend(
    monkeypatch: pytest.MonkeyPatch, connection: type[_ScriptedConnection]
) -> tuple[Any, Any]:
    """``POST /users`` then a resend, both through the REAL SES adapter that fails."""
    target_id = str(uuid.uuid4())
    monkeypatch.setattr(ses_invitation_mailer.aioboto3, "Session", lambda: _Session())
    mailer = SesInvitationMailer(
        region="us-east-1",
        sender="no-reply@kb.example.com",
        sender_name="Tekiio",
        configuration_set="",
    )
    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = Claims(
        sub=_ADMIN_ID, org_id=_ORG_ID, project_ids=(), roles={}, jti="j", exp=9_999_999_999
    )
    app.dependency_overrides[get_auth_port] = lambda: mock_auth
    app.dependency_overrides[get_identity_resolver] = lambda: _Resolver()
    app.dependency_overrides[get_sessionmaker] = lambda: _sessionmaker(connection(target_id))
    app.dependency_overrides[get_invitation_mailer] = lambda: mailer
    try:
        client = TestClient(app, raise_server_exceptions=False)
        signup = client.post(
            "/users",
            json={"first_name": "Zorzal", "last_name": "Pérez", "email": _EMAIL, "is_admin": False},
            headers=_BEARER,
        )
        resend = client.post(f"/users/{target_id}/invitation", headers=_BEARER)
    finally:
        app.dependency_overrides.clear()
    return signup, resend


@pytest.mark.usefixtures("restore_root_logger")
def test_invitation_logs_never_contain_the_email_on_the_real_root_logger(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """spec user-invitations §Scenario: alta, reenvío y fallo de SES no filtran el email."""
    root_text = _start_real_logging()
    signup, resend = _signup_then_resend(monkeypatch, _ScriptedConnection)

    assert signup.status_code == 201, signup.text
    assert signup.json()["invitation"] == {"status": "failed"}
    assert resend.status_code == 200, resend.text
    assert resend.json() == {"status": "failed", "error": "rejected"}

    printed = capsys.readouterr().out.splitlines()
    lines = root_text.lines + printed
    # Positive controls: the capture saw the SES failure and both audit lines.
    assert sum("WARNING mobeats_kb.invitations" in line for line in root_text.lines) == 2, (
        root_text.lines
    )
    assert sum("invitation_sent:" in line for line in root_text.lines) == 2, root_text.lines
    assert sum("invitation_sent:" in line for line in printed) == 2, "configure_logging's handler"

    leaked = [line for line in lines if _EMAIL in line or _LOCAL_PART in line]
    assert leaked == [], f"invitation logs MUST NOT carry the email or its local part: {leaked}"


@pytest.mark.usefixtures("restore_root_logger")
def test_unrecorded_invitation_failure_logs_never_contain_the_email(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """spec user-invitations §los-registros-de-invitacion-nunca-contienen-emails.

    The second WARNING of the path: SES failed AND recording that failure failed.
    The database error's message carries the row, so the line names its class only.
    """
    root_text = _start_real_logging()
    signup, resend = _signup_then_resend(monkeypatch, _UnrecordableConnection)

    # Best-effort by contract: an unrecorded failure changes nothing in the response.
    assert signup.status_code == 201, signup.text
    assert signup.json()["invitation"] == {"status": "failed"}
    assert resend.status_code == 200, resend.text
    assert resend.json() == {"status": "failed", "error": "rejected"}

    printed = capsys.readouterr().out.splitlines()
    lines = root_text.lines + printed
    # Positive control: both records failed and were logged.
    not_recorded = [line for line in root_text.lines if "invitation_failure_not_recorded" in line]
    assert len(not_recorded) == 2, root_text.lines

    leaked = [line for line in lines if _EMAIL in line or _LOCAL_PART in line]
    assert leaked == [], f"invitation logs MUST NOT carry the email or its local part: {leaked}"
    # What the line carries instead: the exception CLASS.
    assert all("exception=DBAPIError" in line for line in not_recorded), not_recorded
