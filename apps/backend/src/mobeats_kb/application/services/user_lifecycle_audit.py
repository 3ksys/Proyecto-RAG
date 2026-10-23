"""The user-lifecycle audit line (usuarios-invitacion-y-borrado D5).

Spec api-endpoints §las-acciones-de-ciclo-de-vida-se-auditan-solo-con-ids.
Same mould as ``admin_role_audit.py``: one implementation is the only way that
"the same line for the three actions" survives an edit, and ``application``
imports no FastAPI.

Stdlib only.
"""

from __future__ import annotations

import logging
from typing import Literal

#: The three effective lifecycle actions.
UserLifecycleAction = Literal["deleted", "deactivated", "reactivated"]

#: The same logger as the admin-role line: ``mobeats_kb.audit`` can be filtered
#: or routed apart without touching the rest of the ``mobeats_kb`` tree.
_audit_logger = logging.getLogger("mobeats_kb.audit")


def log_user_lifecycle_change(
    *,
    org_id: str,
    actor_id: str,
    target_id: str,
    action: UserLifecycleAction,
    before_status: str,
    after_status: str,
) -> None:
    """Emit the ONE audit line of an effective lifecycle action.

    CALLED AFTER THE COMMIT, never inside the transaction: a line for a change
    that is then rolled back would be a false audit record. That is also why a
    rejection (403, 404, 409, 422) and a no-op never emit it — the router only
    calls this once the transaction has committed a change.

    Ids and statuses only, never an email or a name: the log must not become a
    PII store. ``after_status`` is ``absent`` after a delete. Format
    ``key=value`` on one line, at ``INFO`` (the default root level of
    ``configure_logging``).
    """
    _audit_logger.info(
        "user_lifecycle_changed: org_id=%s actor_id=%s target_id=%s action=%s "
        "before_status=%s after_status=%s",
        org_id,
        actor_id,
        target_id,
        action,
        before_status,
        after_status,
    )


#: Which route triggered an invitation send.
InvitationSentVia = Literal["post_users", "resend"]


def log_invitation_sent(
    *,
    org_id: str,
    actor_id: str,
    target_id: str,
    via: InvitationSentVia,
    outcome: Literal["sent", "failed"],
    error: str | None,
    message_id: str | None,
) -> None:
    """Emit the ONE audit line of an attempted invitation send (design D5/D7).

    Spec user-invitations §los-registros-de-invitacion-nunca-contienen-emails. Called
    after the send, which itself happens after the commit. Ids, the outcome, the
    closed error code and the SES ``MessageId`` only: never an email or a name. This
    is also the success log the spec asks for ("user_id and MessageId"): the SES
    adapter does not know the user. Absent values are the literal ``none``.
    """
    _audit_logger.info(
        "invitation_sent: org_id=%s actor_id=%s target_id=%s via=%s outcome=%s "
        "error=%s message_id=%s",
        org_id,
        actor_id,
        target_id,
        via,
        outcome,
        error or "none",
        message_id or "none",
    )
