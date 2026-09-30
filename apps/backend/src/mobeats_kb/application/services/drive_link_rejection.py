"""Why a Drive link was refused -- the closed set of reasons (lote-chico-rutas-y-errores).

Spec: api-endpoints §put-carpetas-vincula-o-cambia-el-link-de-drive.

``PUT /areas/{area_id}/folders/{sensitivity}/link`` verifies the link against
Drive before persisting it. When Drive refuses, the response carries a ``code``
from this closed set, which the frontend translates. Before this module the
refusal went out as ``HTTPException(422|503)``, whose ``detail`` the generic
handler replaces with ``"HTTP Error"``: the Admin could not tell a malformed
link from a folder the service account cannot read (hallazgo 63).

Same shape as ``area_deletion.py``: pure vocabulary, no ``api`` and no
``infrastructure`` imports. The router maps the Drive error TYPE to a code and
the dedicated handler owns the HTTP shape.
"""

from __future__ import annotations

from enum import StrEnum


class DriveLinkRejectedCode(StrEnum):
    """The ``code`` extension member of the drive-link-rejected problem."""

    #: The string carries no Drive folder identifier. The client can fix it.
    NOT_PARSEABLE = "not_parseable"
    #: The folder does not exist or is not visible to the service account.
    NOT_FOUND = "not_found"
    #: The service account cannot read the folder.
    ACCESS_DENIED = "access_denied"
    #: OUR credential failed: the link may be perfectly fine.
    CREDENTIAL_ERROR = "credential_error"
    #: Drive did not answer (5xx, timeout, quota): the verdict is UNKNOWN. Also
    #: the fail-closed fallback for a Drive error nobody classified -- claiming
    #: "your link is wrong" about a cause we do not recognize would invent a
    #: diagnosis.
    UNAVAILABLE = "unavailable"


#: The codes the CLIENT can fix (422). Every other code is 503: we could not
#: find out, and sending the Admin to re-check a link that is probably fine is
#: the mistake the 422/503 split exists to prevent.
CLIENT_FIXABLE_CODES: frozenset[DriveLinkRejectedCode] = frozenset(
    {
        DriveLinkRejectedCode.NOT_PARSEABLE,
        DriveLinkRejectedCode.NOT_FOUND,
        DriveLinkRejectedCode.ACCESS_DENIED,
    }
)


class DriveLinkRejectedError(Exception):
    """Drive refused the link, or could not be asked; nothing was persisted."""

    def __init__(self, code: DriveLinkRejectedCode) -> None:
        super().__init__(code.value)
        self.code = code
