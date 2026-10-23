"""Invitation orchestration: claim, send after the commit, record (usuarios-invitacion-y-borrado).

Spec: ``user-invitations`` §el-envio-es-best-effort-y-ocurre-despues-del-commit,
§el-reenvio-se-limita-por-ventana-deslizante, §los-registros-de-invitacion-nunca-contienen-emails.
Design D4 and D7.

Shared by ``POST /users`` (the signup claims in its ``INSERT``) and
``POST /users/{user_id}/invitation`` (the resend claims with ``_CLAIM_INVITATION_SQL``).
It lives in ``api/`` because it is composition-root work: it talks to the database
through the request's sessionmaker and GUC, and to the mailer port.

THE ORDER IS THE CONTRACT
-------------------------
1. CLAIM inside the transaction that creates or locks the row. The claim is what
   counts toward the limits, and it counts whatever the send's result (D4).
2. COMMIT. A mail never leaves for a row that does not exist.
3. SEND (the port never raises).
4. RECORD a failure in a SHORT transaction, guarded by ``invitation_last_sent_at =
   :claimed_at``: the result of an old send never overwrites a later claim. A
   database error here is logged and changes nothing in the response.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession, async_sessionmaker

from mobeats_kb.application.services.invitation_message import build_invitation_message
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.invitation_mailer_port import (
    InvitationErrorCode,
    InvitationMailerPort,
    SendOutcome,
)

#: Where the send orchestration logs. Ids and exception CLASS names only, never
#: ``str(exc)``: a Postgres constraint error carries the failing row, email included.
_invitation_logger = logging.getLogger("mobeats_kb.invitations")

#: Which route triggered a send; it travels to the ``invitation_sent`` audit line.
InvitationVia = Literal["post_users", "resend"]

_ACTOR_NAME_SQL = text("SELECT display_name FROM users WHERE id = :id")

# Recorded ONLY on failure, and only if the row still carries THIS claim: a later
# claim moved `invitation_last_sent_at`, and its own send owns the error column.
_RECORD_INVITATION_ERROR_SQL = text(
    "UPDATE users SET invitation_last_error = :code "
    "WHERE id = :id AND invitation_last_sent_at = CAST(:claimed_at AS timestamptz)"
)


@dataclass(frozen=True)
class ClaimedInvitation:
    """A committed claim: whom to write to, and the instant that guards its result.

    ``email`` and ``recipient_name`` come from the ROW, never from the request.
    """

    user_id: str
    email: str
    recipient_name: str
    claimed_at: datetime


async def actor_display_name(conn: AsyncConnection, actor_id: str) -> str:
    """The inviter's name as their own row stores it; ``""`` falls back in the message."""
    row = (await conn.execute(_ACTOR_NAME_SQL, {"id": actor_id})).first()
    return "" if row is None else str(row.display_name)


async def send_claimed_invitation(
    *,
    mailer: InvitationMailerPort,
    sm: async_sessionmaker[AsyncSession],
    claims: Claims,
    claim: ClaimedInvitation,
    inviter_name: str,
    app_url: str,
    via: InvitationVia,
) -> SendOutcome:
    """Send a COMMITTED claim and record a failure. Never raises; returns the outcome."""
    del via  # travels to the audit line
    message = build_invitation_message(
        to=claim.email,
        recipient_name=claim.recipient_name,
        inviter_name=inviter_name,
        app_url=app_url,
    )
    outcome = await mailer.send(message)
    if outcome.status == "failed":
        await _record_failure(sm, claims, claim, outcome.error or InvitationErrorCode.UNEXPECTED)
    return outcome


async def _record_failure(
    sm: async_sessionmaker[AsyncSession],
    claims: Claims,
    claim: ClaimedInvitation,
    error: InvitationErrorCode,
) -> None:
    try:
        async with sm() as session, session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL
            await conn.execute(
                _RECORD_INVITATION_ERROR_SQL,
                {"id": claim.user_id, "code": error.value, "claimed_at": claim.claimed_at},
            )
    except Exception as exc:  # noqa: BLE001 - best-effort by contract: the user already exists
        _invitation_logger.warning(
            "invitation_failure_not_recorded: target_id=%s error=%s exception=%s",
            claim.user_id,
            error.value,
            type(exc).__name__,
        )
