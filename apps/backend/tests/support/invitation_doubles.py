"""Doble del puerto de invitaciones (usuarios-invitacion-y-borrado, D7).

Andamiaje de tests, NO código de producción. Vive en ``tests/support`` (molde
``drive_sync_doubles.py``) porque lo usan los tests unit de B2a y los de integración de
B2b: dos copias de un doble son dos definiciones de "así se comporta el mailer", libres
de divergir sin que ningún test lo note.

``FakeInvitationMailer`` registra cada mensaje en ``sent_messages`` (también los que
devuelve como fallidos: el envío se INTENTÓ) y devuelve el resultado programado.
``on_send`` permite observar el mundo en el instante del envío, p. ej. buscar la fila
por otra conexión para probar que el mail sale después del commit.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from mobeats_kb.ports.invitation_mailer_port import (
    InvitationMailerPort,
    InvitationMessage,
    SendOutcome,
)

FAKE_MESSAGE_ID = "fake-message-id-0001"


class FakeInvitationMailer(InvitationMailerPort):
    def __init__(
        self,
        *,
        enabled: bool = True,
        outcome: SendOutcome | None = None,
        on_send: Callable[[InvitationMessage], Awaitable[None]] | None = None,
    ) -> None:
        self._enabled = enabled
        self.outcome = outcome if outcome is not None else SendOutcome.sent(FAKE_MESSAGE_ID)
        self.on_send = on_send
        self.sent_messages: list[InvitationMessage] = []

    @property
    def enabled(self) -> bool:
        return self._enabled

    async def send(self, message: InvitationMessage) -> SendOutcome:
        self.sent_messages.append(message)
        if self.on_send is not None:
            await self.on_send(message)
        return self.outcome
