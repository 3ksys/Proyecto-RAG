"""NullInvitationMailer — the mailer composed while the invitation flag is off (D7).

Callers check ``enabled`` and never call ``send`` on it. If one does anyway, that is a
composition bug, not a delivery failure: the mailer still honours the port contract
(returns ``failed``/``unexpected``, never raises) so the operation that triggered it
keeps its status, and logs ERROR so the bug is visible. The log line carries no part
of the message: the recipient address is PII.
"""

from __future__ import annotations

import logging

from mobeats_kb.ports.invitation_mailer_port import (
    InvitationErrorCode,
    InvitationMailerPort,
    InvitationMessage,
    SendOutcome,
)

_logger = logging.getLogger("mobeats_kb.invitations")


class NullInvitationMailer(InvitationMailerPort):
    """Disabled mailer: ``enabled`` is false and ``send`` only reports the misuse."""

    @property
    def enabled(self) -> bool:
        return False

    async def send(self, message: InvitationMessage) -> SendOutcome:
        _logger.error(
            "invitation_send_on_disabled_mailer: INVITATION_EMAIL_ENABLED is false; "
            "callers must check `enabled` before sending"
        )
        return SendOutcome.failed(InvitationErrorCode.UNEXPECTED)
