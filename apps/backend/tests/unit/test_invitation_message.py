"""Invitation message content (usuarios-invitacion-y-borrado, D7; product decision 2026-10-27).

Spec: ``user-invitations`` §el-contenido-de-la-invitacion-es-fijo-y-escapa-los-nombres.

The subject and body are the literal product copy (voseo); the message does not name
the inviter. Every value interpolated into the HTML — the recipient name AND the
``href`` — goes through ``html.escape(quote=True)``.
"""

from __future__ import annotations

import pytest

from mobeats_kb.application.services.invitation_message import build_invitation_message

_SUBJECT = "Acceso habilitado a la Base de Conocimiento de Tekiio"
_WELCOME = "Te damos la bienvenida a la Base de Conocimiento de Tekiio. Ya podés empezar a usarla."


def test_invitation_message_has_the_exact_subject_text_and_html() -> None:
    message = build_invitation_message(
        to="lucia@tekiio.com",
        recipient_name="Lucía",
        app_url="https://kb.example.com",
    )

    assert message.to == "lucia@tekiio.com"
    assert message.subject == _SUBJECT
    assert message.text == (
        "Hola Lucía:\n\n"
        f"{_WELCOME}\n\n"
        "Para ingresar, entrá a https://kb.example.com con tu cuenta de Google de Tekiio.\n\n"
        "El equipo de Tekiio"
    )
    assert message.html == (
        "<!DOCTYPE html>\n"
        '<html lang="es"><head><meta charset="utf-8"></head><body>'
        "<p>Hola Lucía:</p>"
        f"<p>{_WELCOME}</p>"
        '<p>Para ingresar, entrá a <a href="https://kb.example.com">https://kb.example.com</a> '
        "con tu cuenta de Google de Tekiio.</p>"
        "<p>El equipo de Tekiio</p>"
        "</body></html>\n"
    )


@pytest.mark.parametrize("recipient_name", ["", " \t "])
def test_invitation_message_falls_back_to_a_bare_hola(recipient_name: str) -> None:
    message = build_invitation_message(
        to="x@tekiio.com",
        recipient_name=recipient_name,
        app_url="https://kb.example.com",
    )

    assert message.text.startswith("Hola:\n\n")
    assert "<p>Hola:</p>" in message.html


def test_invitation_message_strips_the_name_it_keeps() -> None:
    """Triangulation of the fallback: a padded name is kept, trimmed, not replaced."""
    message = build_invitation_message(
        to="x@tekiio.com",
        recipient_name="  Lucía ",
        app_url="https://kb.example.com",
    )

    assert message.text.startswith("Hola Lucía:\n\n")
    assert "<p>Hola Lucía:</p>" in message.html


def test_invitation_message_escapes_name_and_link_in_html() -> None:
    message = build_invitation_message(
        to="x@tekiio.com",
        recipient_name='<script>alert("1")</script>',
        app_url='https://x"><script>alert(2)</script>',
    )

    html = message.html
    # The quotes pin quote=True on the name too, not only on the link.
    assert "&lt;script&gt;alert(&quot;1&quot;)&lt;/script&gt;" in html
    assert "<script>alert(" not in html
    escaped_link = "https://x&quot;&gt;&lt;script&gt;alert(2)&lt;/script&gt;"
    assert f'<a href="{escaped_link}">{escaped_link}</a>' in html
    assert 'https://x"><script>' not in html
    assert "<script" not in html
    # The plain-text part is not markup: it keeps the values verbatim.
    assert message.text.startswith('Hola <script>alert("1")</script>:')
    assert 'entrá a https://x"><script>alert(2)</script> con' in message.text


def test_invitation_message_html_has_no_remote_resources() -> None:
    message = build_invitation_message(
        to="x@tekiio.com",
        recipient_name="Lucía",
        app_url="https://kb.example.com",
    )

    assert message.html  # an empty body would pass the three checks below vacuously
    for forbidden in ("<img", "src=", "url("):
        assert forbidden not in message.html.casefold()
