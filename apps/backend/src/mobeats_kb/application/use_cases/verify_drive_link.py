"""VerifyDriveLinkUseCase — prove EFFECTIVE read access before persisting a link (D5).

WHY THIS IS A USE CASE AND NOT THREE LINES IN THE ROUTER
--------------------------------------------------------
The Drive round trip itself is one ``resolve_link`` call. What needs a home of
its own is the POLICY around it: whether a failed verification blocks the save
or degrades to a warning. ``api-endpoints`` states it as a MUST
(§put-carpetas-vincula-o-cambia-el-link-de-drive):

    "La verificación MUST poder degradarse a advertencia sin bloquear el
    guardado **por configuración**, sin revertir código. El default MUST ser
    bloquear."

That is the rollback lever of the whole cycle. Left inline in the router it
would be an ``if`` inside a request handler, reachable only through HTTP and
only against a live Postgres; here it is a pure object with a two-line unit
test (``tests/unit/test_verify_drive_link.py``).

WHAT IT DELIBERATELY DOES *NOT* DO
----------------------------------
It does not translate failures into HTTP status codes. The distinction between
"your link is unreadable" (the client can fix it) and "our credential is broken
or Drive is down" (the client cannot) is carried by the EXCEPTION TYPE from
``ports/drive_port.py``, and collapsing it into a number here would throw away
exactly the information the taxonomy exists to preserve. The router maps type →
status; this layer keeps the type.

THE NETWORK CALL RUNS OUTSIDE ANY TRANSACTION
---------------------------------------------
This object never receives a session. That is the design constraint made
structural: ``put_folder_link`` used to do everything inside
``async with sm() as session, session.begin()``, and issuing a Drive request in
there would hold a transaction with locks open across a network round trip
(design §Diagrama 1). A use case with no session cannot be called from inside
one by accident.
"""

from __future__ import annotations

import logging

from mobeats_kb.ports.drive_port import DriveError, DrivePort, DriveTarget

logger = logging.getLogger(__name__)


class VerifyDriveLinkUseCase:
    """Resolve a user-typed Drive link into a verified folder identity.

    Args:
        drive: the read-only Drive port. Only ``resolve_link`` is used.
        enforced: when ``True`` (the normative default) a verification failure
            propagates and the caller MUST NOT persist anything. When ``False``
            the failure is logged as a warning and ``execute`` returns ``None``.
    """

    def __init__(self, drive: DrivePort, *, enforced: bool = True) -> None:
        self._drive = drive
        self._enforced = enforced

    async def execute(self, link: str) -> DriveTarget | None:
        """Return the resolved identity, or ``None`` when verification is degraded.

        ``None`` is NOT "the link is fine". It means "we could not prove access
        and policy says to save anyway", which leaves the folder in the state
        D13 already names: ``drive_link IS NOT NULL AND drive_id IS NULL`` ≡
        *linked legacy, not syncable*. The caller MUST NOT enqueue a sync for a
        ``None`` result — there is no folder identity for the job to read.

        Raises:
            DriveError: any subclass, unchanged, when ``enforced`` is ``True``.
        """
        try:
            return await self._drive.resolve_link(link)
        except DriveError as exc:
            if self._enforced:
                raise
            # Degraded mode is an operator decision, so it is logged at WARNING
            # with the concrete cause: the whole point of the lever is that
            # someone can see afterwards what it let through.
            logger.warning(
                "drive_link_verification_degraded: saving an unverified link because "
                "DRIVE_LINK_VALIDATION_ENFORCED is off (cause=%s: %s)",
                type(exc).__name__,
                exc,
            )
            return None
