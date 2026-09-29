"""A Drive folder that is already linked to another folder of the org.

vincular-carpeta-mensaje-de-duplicado. ``ux_collections_drive_folder`` (RISK-004)
makes "one Drive folder in two collections" impossible; this is the error that
violation becomes on ``PUT /areas/{area_id}/folders/{sensitivity}/link``.

A DEDICATED exception, not ``HTTPException(409)``, for the same reason as
``AreaInUseError`` (``area_deletion.py``): the generic HTTP handler forces
``type="about:blank"`` and masks every 409 ``detail`` to ``"Conflict."``, so the
client could not tell this conflict apart and the UI said "try again", which
never works.

``area_name``/``sensitivity`` name the place where the folder is ALREADY linked.
Both are ``None`` together when the lookup that runs after the rollback found no
such folder (a concurrent unlink or relink won the race): the conflict is still
real, it just cannot be located any more.
"""

from __future__ import annotations


class DriveFolderAlreadyLinkedError(Exception):
    """The Drive folder is linked to another folder of the org; nothing changed."""

    def __init__(self, *, area_name: str | None, sensitivity: str | None) -> None:
        super().__init__("drive folder already linked")
        self.area_name = area_name
        self.sensitivity = sensitivity
