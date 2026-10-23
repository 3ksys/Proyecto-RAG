"""InvitationMailerPort — sends one invitation e-mail (usuarios-invitacion-y-borrado, D7).

Spec: ``user-invitations`` §el-envio-de-invitaciones-se-embarca-inerte-detras-de-un-flag
and §el-adapter-de-ses-tiene-techo-de-tiempo-y-errores-cerrados.

THE PORT NEVER RAISES
---------------------
``send`` returns a :class:`SendOutcome` for EVERY result, failures included. The send
happens AFTER the transaction that created or claimed the row committed, and its
result must never change the HTTP status of the operation that triggered it (a
``POST /users`` answers 201 always). An exception escaping ``send`` would turn that
201 into a 500 for a user that already exists, so each adapter translates every
error — including the unexpected ones — into one code of the CLOSED set below.

The closed set is also the only set the ``users_invitation_last_error_check``
constraint accepts, so a code outside it cannot even be recorded.

``enabled`` tells callers whether sending exists at all. With the flag off the
composition root builds the disabled mailer and callers MUST NOT call ``send``.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal


class InvitationErrorCode(StrEnum):
    """Closed set of send failures; mirrors ``users_invitation_last_error_check``."""

    TIMEOUT = "timeout"
    REJECTED = "rejected"
    THROTTLED = "throttled"
    UNAVAILABLE = "unavailable"
    UNEXPECTED = "unexpected"


@dataclass(frozen=True)
class InvitationMessage:
    """A fully built invitation: one recipient, plain-text and HTML bodies."""

    to: str
    subject: str
    text: str
    html: str


@dataclass(frozen=True)
class SendOutcome:
    """Result of one send. ``error`` is set exactly when ``status == "failed"``."""

    status: Literal["sent", "failed"]
    message_id: str | None
    error: InvitationErrorCode | None

    @classmethod
    def sent(cls, message_id: str | None) -> SendOutcome:
        return cls(status="sent", message_id=message_id, error=None)

    @classmethod
    def failed(cls, error: InvitationErrorCode) -> SendOutcome:
        return cls(status="failed", message_id=None, error=error)


class InvitationMailerPort(abc.ABC):
    """Outbound invitation e-mail. Implementations MUST NOT raise from ``send``."""

    @property
    @abc.abstractmethod
    def enabled(self) -> bool:
        """Whether sending is configured; callers skip ``send`` when it is false."""

    @abc.abstractmethod
    async def send(self, message: InvitationMessage) -> SendOutcome:
        """Send ``message`` and report the outcome. Never raises."""
