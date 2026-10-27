"""Invitation message builder (usuarios-invitacion-y-borrado, D7).

Spec: ``user-invitations`` §el-contenido-de-la-invitacion-es-fijo-y-escapa-los-nombres.
Copy: product decision 2026-10-27 (voseo), literal. The message no longer names
the inviter.

Pure: no I/O, no settings. ``app_url`` is ``settings.frontend_origin``, resolved by
the caller; nothing in the message comes from the HTTP request.

The HTML part is minimal on purpose — no images, no stylesheet, no remote resource of
any kind — and EVERY interpolated value (the recipient name and the link) goes through
``html.escape(..., quote=True)``: a display name is user-controlled text, and the
link sits inside a double-quoted attribute.
"""

from __future__ import annotations

import html

from mobeats_kb.ports.invitation_mailer_port import InvitationMessage

INVITATION_SUBJECT = "Acceso habilitado a la Base de Conocimiento de Tekiio"
_WELCOME = "Te damos la bienvenida a la Base de Conocimiento de Tekiio. Ya podés empezar a usarla."


def _greeting(recipient_name: str) -> str:
    return f"Hola {recipient_name}:" if recipient_name else "Hola:"


def build_invitation_message(*, to: str, recipient_name: str, app_url: str) -> InvitationMessage:
    """Build the invitation for ``to``; a blank name falls back to ``Hola:``."""
    recipient = recipient_name.strip()

    text = "\n\n".join(
        (
            _greeting(recipient),
            _WELCOME,
            f"Para ingresar, entrá a {app_url} con tu cuenta de Google de Tekiio.",
            "El equipo de Tekiio",
        )
    )

    recipient_html = html.escape(recipient, quote=True)
    link_html = html.escape(app_url, quote=True)
    paragraphs = (
        _greeting(recipient_html),
        _WELCOME,
        f'Para ingresar, entrá a <a href="{link_html}">{link_html}</a> '
        "con tu cuenta de Google de Tekiio.",
        "El equipo de Tekiio",
    )
    body_html = (
        "<!DOCTYPE html>\n"
        '<html lang="es"><head><meta charset="utf-8"></head><body>'
        + "".join(f"<p>{paragraph}</p>" for paragraph in paragraphs)
        + "</body></html>\n"
    )

    return InvitationMessage(to=to, subject=INVITATION_SUBJECT, text=text, html=body_html)
