"""Whether an email belongs to one of the Workspace domains (design D6).

Spec api-endpoints §post-users-crea-usuario-pending-con-area-y-nivel-o-admin.

THE SAME RULE AS THE LOGIN, ON PURPOSE
--------------------------------------
The login requires the ID token's ``hd`` to be EXACTLY one member of
``google_workspace_hds`` (``oidc_adapter.py``). Creating a user whose email is
outside that set creates a row the person can never use, so ``POST /users`` (and
the invitation resend) apply the same predicate before touching the database:

- an EMPTY tuple restricts nothing (Keycloak local emits no ``hd``), exactly
  like the login;
- the domain is what follows the LAST ``@``;
- comparison is ``casefold()`` on both sides and EXACT: a subdomain, a prefix
  or a suffix of an allowed domain is a different domain.

Pure and stdlib-only: ``application`` imports no FastAPI and no settings; the
caller passes the filtered tuple.
"""

from __future__ import annotations


def allowed_email_domain(email: str, allowed: tuple[str, ...]) -> bool:
    """True if ``email``'s domain is one of ``allowed``, or if ``allowed`` is empty.

    Without an ``@`` (or with nothing after the last one) there is no domain,
    and under a restriction that is a rejection.
    """
    if not allowed:
        return True
    _local, at, domain = email.rpartition("@")
    if not at or not domain:
        return False
    return domain.casefold() in {candidate.casefold() for candidate in allowed}


def sorted_domains(allowed: tuple[str, ...]) -> tuple[str, ...]:
    """``allowed`` in alphabetical order: the 422's ``allowed_domains`` and the
    message the frontend derives from it are built from this, never by hand."""
    return tuple(sorted(allowed))
