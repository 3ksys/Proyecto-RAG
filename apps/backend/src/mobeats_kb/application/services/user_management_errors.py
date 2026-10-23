"""The business rejections of the user-management routes, with a CLOSED ``code``.

Design D3 (``usuarios-invitacion-y-borrado``), spec api-endpoints
§los-errores-de-gestion-de-usuarios-llevan-un-code-cerrado.

WHY AN EXCEPTION OF ITS OWN AND NOT ``HTTPException``
-----------------------------------------------------
``_http_exception_handler`` masks the ``detail`` of every ``HTTPException`` and
forces ``type="about:blank"`` (a security chokepoint that stays as it is), so a
409 or a 422 raised that way reaches the client as "Conflict." or "HTTP Error":
the frontend could not tell a duplicate from a last-Admin refusal. A dedicated
exception goes through its own handler instead (precedent: ``AreaInUseError``).

404 stays an ``HTTPException(404)`` on purpose: an unknown id and an id of
another organization MUST answer the same thing (RLS), with no ``code``.

Stdlib only: ``application`` sits below ``api`` and imports no FastAPI.
"""

from __future__ import annotations

from enum import StrEnum


class UserManagementErrorCode(StrEnum):
    """The closed ``code`` extension member. The HTTP status is the handler's."""

    EMAIL_DOMAIN_NOT_ALLOWED = "email_domain_not_allowed"
    SELF_ACTION_FORBIDDEN = "self_action_forbidden"
    USER_NOT_PENDING = "user_not_pending"
    USER_REFERENCED = "user_referenced"
    LAST_ACTIVE_ADMIN = "last_active_admin"
    INVITATIONS_DISABLED = "invitations_disabled"
    INVITATION_COOLDOWN = "invitation_cooldown"
    INVITATION_DAILY_LIMIT = "invitation_daily_limit"


class UserManagementError(Exception):
    """A user-management request refused for a business reason; nothing was written.

    ``allowed_domains`` travels only with ``email_domain_not_allowed`` and
    ``retry_after_seconds`` only with the two 429 codes; the handler decides
    which extension members exist BY ``code``, so a value passed with another
    code never reaches the body.

    ``str(exc)`` is the code and nothing else: no email, no id, so the
    exception is safe to log as-is.
    """

    def __init__(
        self,
        code: UserManagementErrorCode,
        *,
        allowed_domains: tuple[str, ...] = (),
        retry_after_seconds: int | None = None,
    ) -> None:
        super().__init__(code.value)
        self.code = code
        self.allowed_domains = allowed_domains
        self.retry_after_seconds = retry_after_seconds
