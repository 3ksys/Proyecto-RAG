"""Pydantic schemas for the ``/personal-projects`` routes.

Spec: personal-projects
  §crear-proyecto-nace-personal-y-esta-gateado-por-permiso
  §fijar-proyecto-es-personal-y-observable
  §el-orden-de-la-lista-viaja-en-la-respuesta
  §el-proyecto-es-estrictamente-personal-y-no-compartible

THE PROJECTION IS ``{id, name, pinned, updated_at}`` — ALL FOUR, AND ONLY FOUR
------------------------------------------------------------------------------
``updated_at`` IS PART OF THE CONTRACT, not a convenience. The requirement
``el-orden-de-la-lista-viaja-en-la-respuesta`` says it literally: *"El campo que
sostiene ese orden MUST viajar en la respuesta de la API. Un orden que el
cliente no puede reproducir con los datos recibidos MUST NOT considerarse
implementado."* This repo has already shipped the opposite once — a list ordered
by ``created_at DESC`` whose ordering field never left the server, so the client
could not reconstruct the order it was being shown.

And ONLY four. Two omissions, each for its own reason:

* No ``owner_user_id`` and no ``org_id``, same rule and same precedent as
  ``api/schemas/conversations.py``: emitting the internal user identifier hands
  anyone who finds a write path the exact literal that satisfies the policy's
  ``WITH CHECK``, and ``org_id`` is a tenancy fact the client must not learn.
  Here there is a second reason on top: a personal project has no owner FIELD in
  its payload precisely so that no client can express "somebody else's".
* No ``created_at``. It is not the ordering field and nothing renders it, and a
  second timestamp in the payload is an invitation to sort by the wrong one.

``pinned`` IS A BOOLEAN AND MUST STAY ONE
-------------------------------------------
§7.4 declares the *"criterio de orden entre fijados"* out of scope and forbids
inventing it in apply. A ``pinned_at`` would express a total order over the
pinned set by construction, whether or not anybody meant to decide it.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

#: Same shape of bound as every other name in this codebase: non-empty (the
#: column is ``NOT NULL`` and an empty name is not a name) and capped so a
#: pathological payload cannot become a row.
PROJECT_NAME_MAX_LEN = 200


class CreatePersonalProjectRequest(BaseModel):
    """UC-P1: *"Crear un proyecto MUST requerir únicamente un nombre"*.

    ONE field, and that is the whole point of the model. The same requirement
    adds *"MUST NOT tener paso de configuración de compartido"*, so there is
    deliberately nothing here to configure: no visibility, no area, no level, no
    recipient. A client cannot ask for a shared project because the request
    cannot say it.
    """

    name: str = Field(min_length=1, max_length=PROJECT_NAME_MAX_LEN)


class UpdatePersonalProjectRequest(BaseModel):
    """Rename (UC-P2) and pin (§6.5.3) — the two mutable fields, both optional.

    One endpoint and not two because they are the same write to the same row
    under the same policy, and splitting them would give ``updated_at`` two
    writers to stay consistent between. Both optional so a client can send
    either without having to echo the other back; an empty body is rejected by
    the handler rather than silently touching the row.
    """

    name: str | None = Field(default=None, min_length=1, max_length=PROJECT_NAME_MAX_LEN)
    pinned: bool | None = None


class PersonalProjectOut(BaseModel):
    """One project, as every route that returns one returns it.

    A single model for create, read, update and each list element: three shapes
    for one resource is three places for the projection to drift, and the
    drift that matters here — ``updated_at`` quietly missing from one of them —
    is invisible to a test that only reads the other two.
    """

    id: str
    name: str
    pinned: bool
    updated_at: datetime


class ListPersonalProjectsResponse(BaseModel):
    """``GET /personal-projects``.

    Wrapped in an object rather than returned as a bare array, matching
    ``ListConversationsResponse`` and for the same reason: a top-level array is
    a contract that cannot grow a field later without breaking every client.
    """

    projects: list[PersonalProjectOut]
