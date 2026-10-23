"""Invitation mailer: the disabled mailer and the composition root (usuarios-invitacion-y-borrado, D7).

Spec: ``user-invitations`` §el-envio-de-invitaciones-se-embarca-inerte-detras-de-un-flag.

Log assertions read a handler attached to the REAL root logger, never ``caplog``:
``caplog`` installs its own handler and lets a level change (ERROR -> DEBUG) pass.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator

import pytest

from mobeats_kb.infrastructure.adapters.email.null_invitation_mailer import NullInvitationMailer
from mobeats_kb.ports.invitation_mailer_port import (
    InvitationErrorCode,
    InvitationMessage,
    SendOutcome,
)
from tests.support.invitation_doubles import FakeInvitationMailer

_MESSAGE = InvitationMessage(
    to="ana@tekiio.com",
    subject="Te dieron acceso a la Base de Conocimiento de Tekiio",
    text="Hola Ana, ...",
    html="<p>Hola Ana, ...</p>",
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
    root.addHandler(handler)
    try:
        yield handler
    finally:
        root.removeHandler(handler)


async def test_null_invitation_mailer_send_returns_failed_unexpected_without_raising(
    root_records: _RootRecords,
) -> None:
    mailer = NullInvitationMailer()

    outcome = await mailer.send(_MESSAGE)

    assert mailer.enabled is False
    assert outcome == SendOutcome(
        status="failed", message_id=None, error=InvitationErrorCode.UNEXPECTED
    )
    errors = [r for r in root_records.records if r.levelno == logging.ERROR]
    assert len(errors) == 1, "a send on the disabled mailer is a composition bug: log ERROR once"
    rendered = errors[0].getMessage()
    assert "ana" not in rendered.casefold(), "the log line must not carry the address"


async def test_fake_invitation_mailer_records_messages_and_returns_the_programmed_outcome() -> None:
    """Control of the test double B2b relies on: default accepts, programmable failure."""
    accepting = FakeInvitationMailer()
    failing = FakeInvitationMailer(outcome=SendOutcome.failed(InvitationErrorCode.TIMEOUT))

    sent = await accepting.send(_MESSAGE)
    failed = await failing.send(_MESSAGE)

    assert accepting.enabled is True
    assert sent.status == "sent" and sent.message_id is not None
    assert failed == SendOutcome.failed(InvitationErrorCode.TIMEOUT)
    assert [m.to for m in accepting.sent_messages] == ["ana@tekiio.com"]
    assert [m.to for m in failing.sent_messages] == ["ana@tekiio.com"]
