"""Pydantic schemas for the three ``/users`` routes (design §7 S3/S3b).

Spec: api-endpoints
  §get-users-gestion-de-org-admin
  §get-users-directory-solo-autenticado-sin-datos-sensibles
  §post-users-crea-usuario-pending-con-area-y-nivel-o-admin

TWO DISTINCT SURFACES, TWO DISTINCT PAYLOADS — DO NOT MERGE THEM
------------------------------------------------------------------
``GET /users`` (management, ``require_org("crear_editar_desactivar_usuarios")``)
and ``GET /users/directory`` (recipient picker, authenticated only) share the
same underlying table but MUST expose different shapes. The directory model
(``UserDirectoryItem``) declares ONLY ``id``/``display_name``/``email`` —
never ``role``, ``status``, or ``idp_subject`` — so that omission is
enforced BY CONSTRUCTION (same precedent as
``api/schemas/conversations.py``'s field-by-field mapping: naming the
fields makes it impossible for a future projection change to leak one of
them through this model).

``idp_subject`` is barred from EVERY projection in this module, including
the admin management one: it is the raw OIDC subject, an external identifier,
and nothing in any API response has a use for it. (This paragraph used to
justify the rule by analogy with ``owner_sub`` "barred everywhere else" —
corrected 2026-08-25, READ-010: this very change RENAMED that column to
``owner_user_id`` (migration ``b9c0d1e2f3a4``), so the analogy pointed at a
name that no longer exists. The rule never needed the analogy: the reason is
that ``idp_subject`` is an IdP-side identifier, full stop.)

PR2b — ``role`` Y ``grants`` SALEN DEL PAYLOAD, Y ES UN CAMBIO DE CONTRATO
---------------------------------------------------------------------------
``UserManagementItem`` tenia ``role: str`` + ``grants: list[RoleGrantOut]``,
los dos leidos de ``role_grants``. Esa tabla se dropea en la unidad 2b.4 y el
enum ``Role`` con ella, asi que el payload no es "renombrable": lo que el
requirement pide ahora es el **SUJETO** del usuario —Area, Sub-area y Nivel, o
la marca de administrador— y su ``status``.

Cualquier cliente que hoy lea ``item.role`` deja de funcionar. Es deliberado y
esta declarado en el delta (`api-endpoints` §get-users-gestion-de-org-admin:
*"MUST NOT devolver un campo `role` con un valor del enum retirado"*).

``UserSubjectOut`` es un objeto ANIDADO y no seis campos planos, por la misma
razon que ``AccessProfile`` es un objeto: los seis se resuelven juntos, del
mismo JOIN, y aplanarlos abre la puerta a que uno quede desactualizado respecto
de los otros. Ademas hace expresable la disyuncion —Admin **o** Area+Nivel— en
un solo lugar: ``is_admin=True`` con los otros cinco en ``None``.

POR QUE EL AREA VIAJA PERO NO SE PERSISTE EN ``users``
--------------------------------------------------------
``users`` tiene ``is_admin``, ``level_id`` y ``subarea_id``; NO tiene
``area_id``. El Area se DERIVA (``area_levels.area_id`` / ``subareas.area_id``),
que es lo correcto: dos fuentes para el mismo hecho divergen. Viaja en el
payload porque el requirement lo pide y porque la UI lo necesita para dibujar
la fila sin un segundo request.
"""

from __future__ import annotations

from pydantic import BaseModel, field_validator, model_validator


class UserSubjectOut(BaseModel):
    """El SUJETO de un usuario: Admin, o Area+Sub-area+Nivel, o nada todavia.

    Los tres estados son reales y distinguibles:

    - ``is_admin=True`` y los demas en ``None`` — el sujeto Admin. La
      constraint ``users_subject_shape`` garantiza que un Admin no puede tener
      Nivel.
    - ``is_admin=False`` con ``level_id`` poblado — un Miembro de area.
    - ``is_admin=False`` y todo en ``None`` — un usuario **sin sujeto asignado
      todavia**, que es el estado normal de un alta self-service (PR2a cerro su
      fail-open: no recibe ningun acceso hasta que un Admin le asigna Area y
      Nivel). NO es un error, y la UI tiene que poder dibujarlo.
    """

    is_admin: bool
    area_id: str | None = None
    area_name: str | None = None
    subarea_id: str | None = None
    subarea_name: str | None = None
    level_id: str | None = None
    level_number: int | None = None
    level_alias: str | None = None


class UserManagementItem(BaseModel):
    """One row of the ``GET /users`` admin listing.

    Deliberately NO ``idp_subject`` field: privacy-barred on this model even
    though the caller is an administrator. And deliberately NO ``role``: el enum
    se retiro y el sujeto lo reemplaza (ver el docstring del modulo).
    """

    id: str
    email: str
    display_name: str
    status: str
    subject: UserSubjectOut


class ListUsersResponse(BaseModel):
    users: list[UserManagementItem]


class CreateUserRequest(BaseModel):
    """Body for ``POST /users`` — UC-R1.

    La forma la fija `api-endpoints` §post-users-crea-usuario-pending-con-area-y-nivel-o-admin:
    nombre, apellido y email siempre; y despues una DISYUNCION estricta:

    - con la marca de administrador, el cuerpo MUST NOT aceptar Area, Sub-area
      ni Nivel;
    - sin la marca, los tres MUST ser obligatorios.

    POR QUE "MUST NOT ACEPTAR" Y NO "IGNORA"
    ------------------------------------------
    Un campo que el servidor recibe y descarta en silencio es la peor de las dos
    opciones: el cliente cree haber configurado algo. Un 422 dice que el cuerpo
    era incoherente, que es la verdad. Es la misma razon por la que
    ``users_subject_shape`` es un CHECK y no una convencion.

    ``display_name`` NO viaja en el cuerpo: se DERIVA de nombre + apellido. Antes
    se derivaba del local-part del email (``email.split("@")[0]``), que era el
    unico dato disponible; ahora que el alta pide nombre y apellido, seguir
    saludando a la gente con su usuario de correo seria peor con la informacion
    a la vista.
    """

    first_name: str
    last_name: str
    email: str
    is_admin: bool = False
    area_id: str | None = None
    subarea_id: str | None = None
    level_id: str | None = None

    @field_validator("email", "first_name", "last_name")
    @classmethod
    def _must_not_be_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("must not be blank")
        return v

    @model_validator(mode="after")
    def _subject_shape(self) -> CreateUserRequest:
        """La disyuncion Admin / Area+Sub-area+Nivel, en un solo lugar.

        El espejo en Pydantic de ``users_subject_shape``. Las dos capas hacen
        falta y no son redundantes: el CHECK cubre `is_admin` + `level_id`
        (lo que la tabla puede expresar), y esto cubre ademas la Sub-area y el
        rechazo del cuerpo incoherente, que la tabla no puede ver.
        """
        subject_fields = {
            "area_id": self.area_id,
            "subarea_id": self.subarea_id,
            "level_id": self.level_id,
        }
        if self.is_admin:
            named = [key for key, value in subject_fields.items() if value is not None]
            if named:
                raise ValueError(
                    "an administrator takes no area, subarea or level; "
                    f"remove: {', '.join(sorted(named))}"
                )
            return self
        missing = [key for key, value in subject_fields.items() if value is None]
        if missing:
            raise ValueError(
                f"a member requires area, subarea and level; missing: {', '.join(sorted(missing))}"
            )
        return self


class CreateUserResponse(BaseModel):
    """Response for ``POST /users`` — the freshly created ``pending`` row.

    Devuelve el sujeto con la MISMA forma que ``GET /users``
    (``UserSubjectOut``) en vez de repetir los campos planos del request: un
    cliente que acaba de crear un usuario y otro que lista usuarios leen la
    misma estructura. ``area_name``/``subarea_name``/``level_number`` van
    poblados desde el JOIN de verificacion que el handler ya hizo, asi que no
    son un segundo request ni un campo vacio decorativo.
    """

    id: str
    email: str
    display_name: str
    status: str
    subject: UserSubjectOut


class UserDirectoryItem(BaseModel):
    """One row of ``GET /users/directory`` — the recipient picker (R10).

    ONLY these three fields, by construction. NEVER ``role``, ``status``,
    or ``idp_subject`` — see module docstring.
    """

    id: str
    display_name: str
    email: str


class ListUsersDirectoryResponse(BaseModel):
    users: list[UserDirectoryItem]
