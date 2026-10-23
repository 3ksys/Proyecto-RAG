"""Invitation message content (usuarios-invitacion-y-borrado, D7; product decision Engram #3309).

Spec: ``user-invitations`` §el-contenido-de-la-invitacion-es-fijo-y-escapa-los-nombres.

The subject and body are the literal product copy (voseo). Every value interpolated
into the HTML — both names AND the ``href`` — goes through ``html.escape(quote=True)``.
"""

from __future__ import annotations

import pytest

from mobeats_kb.application.services.invitation_message import build_invitation_message

_SUBJECT = "Te dieron acceso a la Base de Conocimiento de Tekiio"


def test_invitation_message_has_the_exact_subject_and_body() -> None:
    message = build_invitation_message(
        to="lucia@tekiio.com",
        recipient_name="Lucía",
        inviter_name="Martín",
        app_url="https://kb.example.com",
    )

    assert message.to == "lucia@tekiio.com"
    assert message.subject == _SUBJECT
    assert message.text == (
        "Hola Lucía, Martín te dio acceso a la Base de Conocimiento de Tekiio. "
        "Ingresá con tu cuenta de Google de Tekiio en https://kb.example.com."
    )
    assert (
        "Hola Lucía, Martín te dio acceso a la Base de Conocimiento de Tekiio. "
        'Ingresá con tu cuenta de Google de Tekiio en <a href="https://kb.example.com">'
        "https://kb.example.com</a>."
    ) in message.html


@pytest.mark.parametrize("recipient_name", ["", "   "])
@pytest.mark.parametrize("inviter_name", ["", " \t "])
def test_invitation_message_falls_back_to_hola_and_un_administrador(
    recipient_name: str, inviter_name: str
) -> None:
    message = build_invitation_message(
        to="x@tekiio.com",
        recipient_name=recipient_name,
        inviter_name=inviter_name,
        app_url="https://kb.example.com",
    )

    assert message.text.startswith("Hola, Un administrador te dio acceso")
    assert "Hola, Un administrador te dio acceso" in message.html


def test_invitation_message_strips_the_names_it_keeps() -> None:
    """Triangulation of the fallbacks: a padded name is kept, trimmed, not replaced."""
    message = build_invitation_message(
        to="x@tekiio.com",
        recipient_name="  Lucía ",
        inviter_name=" Martín  ",
        app_url="https://kb.example.com",
    )

    assert message.text.startswith("Hola Lucía, Martín te dio acceso")


def test_invitation_message_escapes_names_and_link_in_html() -> None:
    message = build_invitation_message(
        to="x@tekiio.com",
        recipient_name="<script>alert(1)</script>",
        inviter_name='"><img src=x>',
        app_url='https://kb.example.com/"onmouseover="alert(1)',
    )

    html = message.html
    assert "<script" not in html
    assert "<img" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "&quot;&gt;&lt;img src=x&gt;" in html
    assert 'href="https://kb.example.com/&quot;onmouseover=&quot;alert(1)"' in html
    assert '"onmouseover' not in html
    # The plain-text part is not markup: it keeps the values verbatim.
    assert message.text.startswith('Hola <script>alert(1)</script>, "><img src=x> te dio')


def test_invitation_message_html_has_no_remote_resources() -> None:
    message = build_invitation_message(
        to="x@tekiio.com",
        recipient_name="Lucía",
        inviter_name="Martín",
        app_url="https://kb.example.com",
    )

    assert message.html  # an empty body would pass the three checks below vacuously
    for forbidden in ("<img", "src=", "url("):
        assert forbidden not in message.html.casefold()
