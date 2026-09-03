"""Enumeration value objects for the domain layer.

Only stdlib imports. No external SDKs.

EL ENUM ``Role`` SE RETIRO (PR2b, unidad 2b.4)
------------------------------------------------
Tenia 6 miembros (`org_admin`, `project_manager`, `analyst`, `qa`, `viewer`,
`none`) y era el indice de la matriz `rol x accion` de `RbacService`. Se retira
completo, no se renombra: lo que sobraba era su FORMA — una escalera monotona
donde el tier alto contenia a los bajos — y §3 del requerimiento dice que los
permisos de un Nivel son libres y sin restricciones cruzadas.

Su reemplazo son los `permission_key` de
``domain/value_objects/access.py``: 11 booleanos INDEPENDIENTES, 5 de
plataforma y 6 de administracion, sin ningun orden entre ellos. El sujeto que
los porta tampoco es el mismo: era una persona por proyecto, ahora es un Nivel
de un Area, o la marca de administrador.

ADR-040 dec. 3. La ultima persistencia del enum —``role_grants.role``— muere en
la misma unidad, con la tabla.
"""

from __future__ import annotations

import enum


class SourceType(enum.StrEnum):
    """Type of a knowledge source."""

    GOOGLE_DRIVE = "google_drive"
    OPENPROJECT = "openproject"
    TRANSCRIPT = "transcript"
    VIDEO = "video"
    MANUAL = "manual"
