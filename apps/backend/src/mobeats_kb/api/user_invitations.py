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
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession, async_sessionmaker

from mobeats_kb.application.services.email_domain import allowed_email_domain, sorted_domains
from mobeats_kb.application.services.invitation_message import build_invitation_message
from mobeats_kb.application.services.invitation_throttle import INVITATION_COOLDOWN, retry_after
from mobeats_kb.application.services.user_lifecycle_audit import log_invitation_sent
from mobeats_kb.application.services.user_management_errors import (
    UserManagementError,
    UserManagementErrorCode,
)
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

# The resend target, LOCKED: the status check, the domain check and the claim all
# read the same committed version, and a concurrent resend waits here.
_SELECT_INVITATION_TARGET_SQL = text(
    "SELECT id, email, display_name, status, invitation_last_sent_at, "
    "invitation_recent_sends FROM users WHERE id = :id FOR UPDATE"
)

# THE CLAIM OF D4: one conditional statement, so two concurrent resends claim once
# (the second waits on the row lock, re-reads the claimed row and matches nothing).
# Its boundaries MIRROR `invitation_throttle` exactly — any change goes to both:
# - cooldown: claimable when `last_sent_at <= :now - 60 s` (exactly 60 s is allowed);
# - window: a send counts while `s > :now - 24 h`; claimable while fewer than 5 count.
# The kept list is pruned to the window (oldest first) plus `:now`, so the
# `cardinality <= 5` CHECK can never trip. A new claim clears `last_error`.
# `status = 'pending'` is the second guard on the status (the first is the check on
# the locked row, which answers the 409).
_CLAIM_INVITATION_SQL = text(
    """
    UPDATE users u SET
      invitation_recent_sends = array_append(
          ARRAY(SELECT s FROM unnest(u.invitation_recent_sends) s
                 WHERE s > CAST(:now AS timestamptz) - interval '24 hours' ORDER BY s),
          CAST(:now AS timestamptz)),
      invitation_last_sent_at = CAST(:now AS timestamptz),
      invitation_last_error = NULL
    WHERE u.id = :id AND u.status = 'pending'
      AND (u.invitation_last_sent_at IS NULL
           OR u.invitation_last_sent_at <= CAST(:now AS timestamptz) - interval '60 seconds')
      AND (SELECT count(*) FROM unnest(u.invitation_recent_sends) s
            WHERE s > CAST(:now AS timestamptz) - interval '24 hours') < 5
    RETURNING u.email, u.display_name
    """
)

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


async def claim_resend(
    conn: AsyncConnection, *, target_id: str, now: datetime, allowed_domains: Sequence[str]
) -> ClaimedInvitation:
    """Lock, check and CLAIM a resend. NO commit (the caller sends after committing).

    Order (spec api-endpoints §post-users-invitation-reenvia-la-invitacion-de-un-pending):
    exists (404, the same for another organization under RLS) -> ``pending`` (409
    ``user_not_pending``) -> the ROW's email in the Workspace domains (422) -> claim.
    """
    target = (await conn.execute(_SELECT_INVITATION_TARGET_SQL, {"id": target_id})).first()
    if target is None:
        raise HTTPException(404, detail="No such user.")
    if str(target.status) != "pending":
        raise UserManagementError(UserManagementErrorCode.USER_NOT_PENDING)
    domains = tuple(allowed_domains)
    if not allowed_email_domain(str(target.email), domains):
        raise UserManagementError(
            UserManagementErrorCode.EMAIL_DOMAIN_NOT_ALLOWED,
            allowed_domains=sorted_domains(domains),
        )
    claimed = (await conn.execute(_CLAIM_INVITATION_SQL, {"id": target_id, "now": now})).first()
    if claimed is None:
        # Refused by a limit. The wait is computed over the SAME locked row with the
        # SAME `now`, by the pure function whose boundaries the SQL mirrors.
        refusal = retry_after(
            now, target.invitation_last_sent_at, target.invitation_recent_sends or ()
        )
        code, seconds = refusal or (
            # Unreachable while SQL and `retry_after` agree; fail closed as a cooldown.
            UserManagementErrorCode.INVITATION_COOLDOWN,
            int(INVITATION_COOLDOWN.total_seconds()),
        )
        raise UserManagementError(code, retry_after_seconds=seconds)
    return ClaimedInvitation(
        user_id=target_id,
        email=str(claimed.email),
        recipient_name=str(claimed.display_name),
        claimed_at=now,
    )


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
    """Send a COMMITTED claim, record a failure, audit. Never raises; returns the outcome."""
    message = build_invitation_message(
        to=claim.email,
        recipient_name=claim.recipient_name,
        inviter_name=inviter_name,
        app_url=app_url,
    )
    outcome = await mailer.send(message)
    error = None
    if outcome.status == "failed":
        error = outcome.error or InvitationErrorCode.UNEXPECTED
        await _record_failure(sm, claims, claim, error)
    log_invitation_sent(
        org_id=claims.org_id,
        actor_id=claims.sub,
        target_id=claim.user_id,
        via=via,
        outcome=outcome.status,
        error=None if error is None else error.value,
        message_id=outcome.message_id,
    )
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
