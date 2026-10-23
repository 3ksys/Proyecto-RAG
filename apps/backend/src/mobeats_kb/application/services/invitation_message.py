"""Invitation message builder (usuarios-invitacion-y-borrado, D7).

Spec: ``user-invitations`` §el-contenido-de-la-invitacion-es-fijo-y-escapa-los-nombres.
Copy: product decision Engram #3309 (voseo), literal.

Pure: no I/O, no settings. ``app_url`` is ``settings.frontend_origin``, resolved by
the caller; nothing in the message comes from the HTTP request.

The HTML part is minimal on purpose — no images, no stylesheet, no remote resource of
any kind — and EVERY interpolated value (both names and the ``href``) goes through
``html.escape(..., quote=True)``: a display name is user-controlled text, and the
link sits inside a double-quoted attribute.
"""

from __future__ import annotations

import html

from mobeats_kb.ports.invitation_mailer_port import InvitationMessage

INVITATION_SUBJECT = "Te dieron acceso a la Base de Conocimiento de Tekiio"
_FALLBACK_INVITER = "Un administrador"


def _greeting(recipient_name: str) -> str:
    return f"Hola {recipient_name}," if recipient_name else "Hola,"


def build_invitation_message(
    *, to: str, recipient_name: str, inviter_name: str, app_url: str
) -> InvitationMessage:
    """Build the invitation for ``to``; blank names fall back to fixed copy."""
    recipient = recipient_name.strip()
    inviter = inviter_name.strip() or _FALLBACK_INVITER

    text = (
        f"{_greeting(recipient)} {inviter} te dio acceso a la Base de Conocimiento de "
        f"Tekiio. Ingresá con tu cuenta de Google de Tekiio en {app_url}."
    )

    recipient_html = html.escape(recipient, quote=True)
    inviter_html = html.escape(inviter, quote=True)
    link_html = html.escape(app_url, quote=True)
    body_html = (
        f"<!DOCTYPE html>\n"
        f'<html lang="es"><head><meta charset="utf-8"></head><body>'
        f"<p>{_greeting(recipient_html)} {inviter_html} te dio acceso a la Base de "
        f"Conocimiento de Tekiio. Ingresá con tu cuenta de Google de Tekiio en "
        f'<a href="{link_html}">{link_html}</a>.</p>'
        f"</body></html>\n"
    )

    return InvitationMessage(to=to, subject=INVITATION_SUBJECT, text=text, html=body_html)
