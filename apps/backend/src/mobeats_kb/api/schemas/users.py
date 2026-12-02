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

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

from mobeats_kb.api.schemas.problem import ProblemDetail

#: The ONE length limit of ``users.display_name`` (edit-user-display-name).
#:
#: Shared by the two writers that take a name from a client: the derived name of
#: ``POST /users`` and the body of ``PUT /users/{user_id}/display-name``. One
#: constant, so the two limits cannot drift apart. The column has no length
#: CHECK; existing rows are not touched by it. The frontend mirrors it in
#: ``types/api.ts`` (``DISPLAY_NAME_MAX_LENGTH``).
DISPLAY_NAME_MAX_LENGTH = 200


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


class InvitationState(BaseModel):
    """The invitation state of a ``pending`` user (usuarios-invitacion-y-borrado D4/D9).

    ``sends_last_24h`` is COUNTED when answering, with the app clock, over the
    stored send list: the list keeps sends older than 24 h until the next claim
    prunes it, so its length is not the count. ``last_error`` is a code of the
    closed set, never SES text.
    """

    last_sent_at: datetime | None
    sends_last_24h: int
    last_error: str | None


class UserManagementItem(BaseModel):
    """One row of the ``GET /users`` admin listing.

    Deliberately NO ``idp_subject`` field: privacy-barred on this model even
    though the caller is an administrator. And deliberately NO ``role``: el enum
    se retiro y el sujeto lo reemplaza (ver el docstring del modulo).

    ``invitation`` is an object for a ``pending`` user and ``null`` for any other
    status (spec api-endpoints §get-users-gestion-de-org-admin). Every route that
    answers this model fills it from the same columns, so "the same shape as
    ``GET /users``" holds for the mutation responses too.
    """

    id: str
    email: str
    display_name: str
    status: str
    subject: UserSubjectOut
    invitation: InvitationState | None


class ListUsersResponse(BaseModel):
    """``invitations_enabled`` is the EFFECTIVE flag (the composed mailer's
    ``enabled``): the UI offers "Reenviar invitación" only when the backend sends."""

    users: list[UserManagementItem]
    invitations_enabled: bool


class SubjectAssignmentMixin(BaseModel):
    """La forma del sujeto de un Miembro, compartida por el alta y la asignacion.

    Vive en un mixin y no duplicada en los dos modelos porque
    ``POST /users`` y ``PATCH /users/{id}`` MUST aceptar exactamente la MISMA
    forma. Dos copias del predicado divergen, y la forma de la divergencia seria
    la peor posible: un cuerpo que el alta rechaza y la asignacion acepta deja
    filas que el alta declaro imposibles.

    LAS TRES REGLAS, Y DE DONDE SALE CADA UNA
    ------------------------------------------
    1. **Area y Nivel van juntos o no van.** Los grants de contenido estan
       keyeados por ``(area, nivel)`` en ``level_area_access``, asi que un
       usuario con Area y sin Nivel no tiene NINGUN grant posible: "Area sola"
       no denota nada. Son un par OPCIONAL — los dos, o ninguno— y el par
       incompleto es 422 nombrando el campo que falta.
    2. **La Sub-area es opcional por si misma**, porque el requerimiento la
       declara informativa y no filtrante (§1, UC-A3): no condiciona ningun
       acceso.
    3. **Pero "opcional" es "se puede omitir", NO "se puede mandar sola".** Una
       fila con Sub-area y sin Nivel DERIVA un Area en ``GET /users``
       (``COALESCE(lv.area_id, sa.area_id)``), asi que la pantalla de gestion
       mostraria el nombre de un Area para alguien que no tiene ni un grant —
       una etiqueta que promete un acceso inexistente. Y la coherencia
       cross-area (el Nivel y la Sub-area de la MISMA Area) no se podria
       verificar, porque no habria Area declarada contra la cual comparar.

    DIVERGENCIA DELIBERADA DE UC-R1 — A VALIDAR CON TEKIIO
    -------------------------------------------------------
    UC-R1 dice textualmente: *"Si no tilda: se muestran y son **obligatorios**:
    Area, Sub-area, Nivel."* Este modelo NO lo cumple, a proposito: el
    auto-aprovisionamiento no obliga a asignar Area, asi que la creacion
    tampoco. Un usuario creado sin sujeto queda en el MISMO estado que un
    auto-aprovisionado —existe, sin acceso, esperando asignacion— y
    ``PATCH /users/{id}`` es la via de asignacion. Esta declarado como
    divergencia en el delta de ``api-endpoints``, no reescrito como si el spec
    siempre hubiera dicho esto.
    """

    area_id: str | None = None
    subarea_id: str | None = None
    level_id: str | None = None

    def _validate_member_subject_shape(self) -> None:
        """Las tres reglas del docstring, escritas UNA vez.

        Se llama desde el ``model_validator`` de cada modelo concreto en vez de
        ser ella misma el validator: el alta tiene ademas la rama de
        administrador (que MUST NOT aceptar ninguno de los tres) y la asignacion
        no la tiene, asi que el orden de las comprobaciones no es el mismo.
        """
        if self.area_id is None and self.level_id is not None:
            raise ValueError("area and level are a pair; missing: area_id")
        if self.level_id is None and self.area_id is not None:
            raise ValueError("area and level are a pair; missing: level_id")
        if self.level_id is None and self.subarea_id is not None:
            # Los dos son None acá (la regla 1 ya paso), asi que el mensaje
            # nombra los dos campos: la Sub-area sola no alcanza para ninguno.
            raise ValueError(
                "a subarea requires the area and level pair; missing: area_id, level_id"
            )


class CreateUserRequest(SubjectAssignmentMixin):
    """Body for ``POST /users`` — UC-R1.

    La forma la fija `api-endpoints` §post-users-crea-usuario-pending-con-area-y-nivel-o-admin:
    nombre, apellido y email siempre; y despues:

    - con la marca de administrador, el cuerpo MUST NOT aceptar Area, Sub-area
      ni Nivel;
    - sin la marca, el sujeto es OPCIONAL, con la forma que fija
      ``SubjectAssignmentMixin`` (par ``(Area, Nivel)`` completo o ausente,
      Sub-area opcional pero nunca sola).

    LO QUE CAMBIO, Y POR QUE NO ES UN RENOMBRE
    --------------------------------------------
    Antes de este cambio los tres campos eran OBLIGATORIOS sin la marca. Esa
    rama era **inalcanzable en todo despliegue**: ``subareas`` nace vacia y no
    tiene ningun escritor —cero ``INSERT INTO subareas`` en ``src/``, en
    ``scripts/`` y en las 16 versiones de Alembic— asi que el ``JOIN subareas``
    de la verificacion devolvia 0 filas y el handler respondia 422 para
    CUALQUIER cuerpo de Miembro. El unico alta que funcionaba era la de
    administrador.

    POR QUE "MUST NOT ACEPTAR" Y NO "IGNORA" (la rama de administrador)
    -------------------------------------------------------------------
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

    @field_validator("email", "first_name", "last_name")
    @classmethod
    def _must_not_be_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("must not be blank")
        return v

    def derived_display_name(self) -> str:
        """The ``display_name`` the row gets: first name, one space, last name, both stripped.

        The handler writes THIS value and ``_derived_display_name_fits`` measures
        THIS value, so what is checked and what is stored cannot diverge.
        """
        return f"{self.first_name.strip()} {self.last_name.strip()}"

    @model_validator(mode="after")
    def _derived_display_name_fits(self) -> CreateUserRequest:
        """spec api-endpoints §post-users-crea-usuario-pending-con-area-y-nivel-o-admin.

        The DERIVED value is what is capped, not each field: a 150-character
        first name with a short last name is fine, two 150-character halves are
        not. A shape rejection like the admin-with-Area one: 422, no ``code``,
        before any database work. The message names both fields because neither
        alone is "the" culprit.
        """
        if len(self.derived_display_name()) > DISPLAY_NAME_MAX_LENGTH:
            raise ValueError(
                "first_name and last_name together (stripped, joined by one space) "
                f"must be at most {DISPLAY_NAME_MAX_LENGTH} characters"
            )
        return self

    @model_validator(mode="after")
    def _subject_shape(self) -> CreateUserRequest:
        """La disyuncion Admin / Miembro, en un solo lugar.

        El espejo en Pydantic de ``users_subject_shape``. Las dos capas hacen
        falta y no son redundantes: el CHECK cubre `is_admin` + `level_id`
        (lo que la tabla puede expresar), y esto cubre ademas la Sub-area y el
        rechazo del cuerpo incoherente, que la tabla no puede ver.
        """
        if self.is_admin:
            named = [
                key
                for key, value in (
                    ("area_id", self.area_id),
                    ("subarea_id", self.subarea_id),
                    ("level_id", self.level_id),
                )
                if value is not None
            ]
            if named:
                raise ValueError(
                    "an administrator takes no area, subarea or level; "
                    f"remove: {', '.join(sorted(named))}"
                )
            return self
        self._validate_member_subject_shape()
        return self


class AssignUserSubjectRequest(SubjectAssignmentMixin):
    """Body for ``PATCH /users/{user_id}`` — asignar sujeto a una fila existente.

    Hereda la forma del sujeto del mixin, asi que la regla del par y la de la
    Sub-area son LITERALMENTE las mismas que las del alta. No es una comodidad:
    los dos endpoints producen el MISMO estado en la MISMA tabla, y dos copias
    del predicado divergirian — la forma de la divergencia seria que la
    asignacion aceptara una fila que el alta declara imposible.

    ``extra="forbid"`` Y NO EL DEFAULT DE PYDANTIC
    -----------------------------------------------
    El default DESCARTA los campos desconocidos en silencio. Aca eso significa
    que un cuerpo con ``is_admin: true`` recibiria 200 y el servidor no habria
    convertido a nadie en administrador: el cliente cree haber cambiado el tipo
    de sujeto y no cambio nada. Con ``forbid`` es 422, que es la verdad. Misma
    razon por la que la rama de administrador del alta RECHAZA Area/Nivel en vez
    de ignorarlos.

    POR QUE NO HAY UN CAMPO ``is_admin`` NI UN CAMPO ``status``
    -----------------------------------------------------------
    Admin y Miembro son tipos de sujeto MUTUAMENTE EXCLUYENTES (§3), y el CHECK
    ``NOT (is_admin AND level_id IS NOT NULL)`` lo sostiene en la base. Ofrecer
    el cambio de tipo por esta via obligaria a limpiar el eje que sale
    (``level_id``/``subarea_id`` al volverse Admin) y ese "limpiar" es
    exactamente el tipo de escritura correlacionada que se olvida. Este endpoint
    hace UNA cosa: el sujeto de Miembro. El cambio de tipo tiene su propia ruta
    y su propio requirement: ``PUT /users/{user_id}/admin``
    (``api-endpoints §put-users-admin-cambia-el-tipo-de-sujeto``, cuerpo
    ``SetAdminRoleRequest``), que escribe ``is_admin`` y limpia Nivel y Sub-area
    en UNA sentencia.

    ``status`` tampoco: activar es del primer login (D6, la constraint
    ``users_active_requires_idp_subject``), no de la pantalla de gestion.

    TODOS LOS CAMPOS SON OPCIONALES Y EL CUERPO VACIO ES SIGNIFICATIVO: ``{}``
    RETIRA el sujeto. Es la rama "o ninguno" del par, y hace falta — sin ella
    una asignacion equivocada no se revierte por API.
    """

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def _subject_shape(self) -> AssignUserSubjectRequest:
        self._validate_member_subject_shape()
        return self


class SetAdminRoleRequest(BaseModel):
    """Body for ``PUT /users/{user_id}/admin`` — change the subject TYPE of a user.

    Spec: api-endpoints §put-users-admin-cambia-el-tipo-de-sujeto (design D7).

    ``is_admin`` IS REQUIRED AND HAS NO DEFAULT. With ``False`` as default, ``{}``
    would DEMOTE the target: a silent loss triggered by an empty body. Without a
    default, ``{}`` is 422.

    ``StrictBool`` AND NOT ``bool``: plain ``bool`` coerces ``"true"``, ``1`` and
    ``"yes"``, so a client sending the wrong JSON type would change a user's type
    by accident. Only a JSON boolean is accepted.

    ``extra="forbid"``: same reason as ``AssignUserSubjectRequest`` — an unknown
    field (a ``level_id`` sent along, say) is a 422, not a field silently dropped
    while the client believes it was applied.
    """

    model_config = ConfigDict(extra="forbid")

    is_admin: StrictBool


class DeactivationRequest(BaseModel):
    """Body for ``PUT /users/{user_id}/deactivation`` (usuarios-invitacion-y-borrado D5).

    Same mould as ``SetAdminRoleRequest``, and for the same three reasons:

    - REQUIRED, no default: with a default, ``{}`` would silently pick a state
      — for this route, cutting somebody's access or giving it back.
    - ``StrictBool``: plain ``bool`` coerces ``"true"`` and ``1``.
    - ``extra="forbid"``: a ``status`` sent along is a 422, never dropped while
      the client believes it chose the resulting state. The resulting state is
      NOT the client's to choose: a never-logged-in user returns to ``pending``.
    """

    model_config = ConfigDict(extra="forbid")

    deactivated: StrictBool


class RenameUserRequest(BaseModel):
    """Body for ``PUT /users/{user_id}/display-name`` (edit-user-display-name).

    spec api-endpoints §put-users-display-name-edita-el-nombre-de-un-usuario.

    - ``extra="forbid"``: an ``email`` (or anything else) sent along is a 422,
      never a field silently dropped while the client believes it changed it.
    - The value is STRIPPED BEFORE its length is measured (``mode="before"``):
      ``"  Ana  "`` is the 3-character ``"Ana"``, and 200 characters surrounded
      by spaces fit. Inner spaces are kept.
    - A non-string is rejected, not coerced: ``5`` MUST NOT become ``"5"``.
    - After the strip: 1..``DISPLAY_NAME_MAX_LENGTH``, so a blank value is a 422.
    """

    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(min_length=1, max_length=DISPLAY_NAME_MAX_LENGTH)

    @field_validator("display_name", mode="before")
    @classmethod
    def _strip_before_measuring(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("display_name must be a string")
        return value.strip()


class UserManagementProblem(ProblemDetail):
    """The problem body of a ``UserManagementError`` (usuarios-invitacion-y-borrado D3).

    ``allowed_domains`` and ``retry_after_seconds`` are RFC 7807 §3.2 EXTENSION
    members, like those of ``DriveFolderAlreadyLinkedProblem``. Each belongs to
    its own rows of the ``code`` table and is ABSENT, not null, everywhere else:
    the handler excludes them by name.
    """

    type: str = "https://mobeats.io/problems/user-management"
    allowed_domains: list[str] | None = None
    retry_after_seconds: int | None = None


class CreateUserInvitation(BaseModel):
    """What happened to the signup's invitation (spec user-invitations D7).

    ``disabled``: sending is off, nothing was attempted. ``sent``/``failed``: the
    send was attempted after the commit. It never changes the 201.
    """

    status: Literal["sent", "failed", "disabled"]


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
    invitation: CreateUserInvitation


class ResendInvitationResponse(BaseModel):
    """Response for ``POST /users/{user_id}/invitation`` (spec user-invitations).

    Only the outcome and, when it failed, a code of the CLOSED set: never the SES
    message or raw response, which can contain the address.
    """

    status: Literal["sent", "failed"]
    error: Literal["timeout", "rejected", "throttled", "unavailable", "unexpected"] | None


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
