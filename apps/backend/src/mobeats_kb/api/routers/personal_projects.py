"""Router for ``/personal-projects`` — el agrupador ESTRICTAMENTE PERSONAL (PR4).

Spec: personal-projects
  §el-proyecto-es-estrictamente-personal-y-no-compartible
  §quitar-o-eliminar-no-destruye-conversaciones
  §crear-proyecto-nace-personal-y-esta-gateado-por-permiso
  §fijar-proyecto-es-personal-y-observable
  §el-orden-de-la-lista-viaja-en-la-respuesta

LA RUTA ES ``/personal-projects`` Y NO ``/collections``
---------------------------------------------------------
(ACTUALIZADO por ADR-040 rename-restante PR3a: cuando este parrafo se escribio,
la ruta de coleccion todavia era ``/projects/{project_id}`` y ese era el
prefijo del que este agrupador tenia que distinguirse. PR3a renombro esa ruta
a ``/collections/{collection_id}`` y el resolver a ``_resolve_collection_id``;
el argumento de abajo sigue siendo el mismo, solo con el nombre nuevo.)

``/collections/{collection_id}`` significa COLECCION en este codebase, y no por
convencion: ``_resolve_collection_id`` (``api/dependencies/rbac.py``) LEE ese
segmento y se lo pasa a ``rbac.authorize(collection_id=...)``. El delta de
``conversation-endpoints`` de este mismo cambio reafirma las cuatro rutas
anidadas ahi, y ``sources-management`` lo menciona 47 veces.

Montar el agrupador personal en ese prefijo produciria URLs que se VEN legales y
dan 403 sistematico —``GET /collections/{personal_id}/conversations`` es la
obvia— y el sintoma seria indistinguible de un problema de permisos. El prefijo
propio cuesta CERO deltas de spec y vuelve el grep inequivoco.

``GET /collections`` (``api/routers/projects.py``, ruta renombrada por esta
misma PR) NO se toca en su AUTORIZACION ni en su forma: sirve colecciones en
produccion hoy y tiene cinco llamadores de producto en el frontend.

LA AUTORIZACION: ``require_scope()`` MAS UN PREDICADO LOCAL, Y LAS OTRAS
CUATRO VIAS ESTAN DESCARTADAS POR MECANICA, NO POR GUSTO
---------------------------------------------------------------------------
Crear lo puede el sujeto Admin **o** un Miembro cuyo Nivel tiene
``crear_proyectos`` (``personal-projects``
``§crear-proyecto-nace-personal-y-esta-gateado-por-permiso``). Ninguna factory
expresa ese OR, y no debe: el Admin NUNCA tiene una clave de plataforma
(``is_permission_granted`` devuelve ``not is_admin and ...``), y eso no cambia. Las cinco vias:

* ``require("crear_proyectos")`` da **403 a todo el mundo, siempre**: esta ruta
  no tiene ``collection_id``, ``_resolve_collection_id`` devuelve ``None`` y eso es un
  ``ForbiddenError`` incondicional (cerrado en identity-authz-and-areas §7 S3, y
  relajarlo esta PROHIBIDO por ``general-query-scope``).
* ``require_org("crear_proyectos")`` exige el sujeto **Admin**, y
  ``is_permission_granted`` devuelve ``not is_admin and ...`` para una clave de
  plataforma. O sea que un Admin NUNCA puede tener ``crear_proyectos`` y un
  Miembro no es Admin: 403 en las dos direcciones.
* ``require_admin_subject()`` es admin + coleccion.
* ``require_scope("crear_proyectos")`` —lo que esta ruta usaba hasta
  ``sesion-multipestana-y-proyectos-admin``— deja pasar al Miembro con la clave
  pero **mata al Admin**, por la misma regla de ejes disjuntos.
* Queda ``require_scope()`` **sin permiso nombrado** —el precedente EXACTO de
  ``GET /conversations``: la unica factory que resuelve el ``AccessProfile``
  contra la base sin exigir un ``collection_id``— y la decision la toma
  ``_can_create_personal_project`` en la primera linea del handler. Es una de
  las excepciones ENUMERADAS de
  ``rbac-authorization §autorizacion-por-sujeto-y-permiso-nombrado``, mismo
  molde que ``_can_view_usage`` (``conversations.py``): local, grepeable, y
  MUST NOT moverse a ``is_permission_granted``.

La eleccion NO se afirma leyendo este comentario: la fijan en
``tests/integration/test_personal_projects_endpoints.py`` dos controles
positivos (el Miembro con la clave y el Admin sin ninguna) y uno negativo (el
Miembro sin la clave, 403 antes de abrir la sesion), que son el unico
instrumento capaz de distinguir las cinco desde afuera.

Las rutas de LECTURA y de mutacion del propio proyecto van con
``require_scope()`` **sin permiso nombrado** y sin predicado. El requirement
gatea CREAR y nada mas; exigirlo tambien para listar dejaria a un usuario que
perdio el permiso sin poder ver ni borrar los proyectos que ya tiene, que es
una perdida de capacidad que ningun requirement pide. La frontera de esas rutas
es RLS por ``owner_user_id``, igual que la del historial.

POR QUE HAY UNA RUTA DE ASOCIACION Y NO SE REUSA ``PATCH /collections/{id}/conversations/{id}``
---------------------------------------------------------------------------------------------
Porque una conversacion en modo General no tiene coleccion: no existe valor
legal para el segmento ``{collection_id}`` de la ruta anidada, asi que por ahi es
INALCANZABLE. Y el spec exige explicitamente que un proyecto pueda agrupar
*"conversaciones de distintas áreas, incluidas conversaciones en modo General"*.
La asociacion cuelga entonces del recurso que SI la nombra.

HEXAGONAL BOUNDARY: este modulo esta en ``api/`` —la raiz de composicion— asi que
PUEDE hablar con la base via el sessionmaker compartido + ``set_tenant_guc``,
igual que ``api/routers/users.py``, ``api/routers/areas.py`` y
``api/routers/projects.py``. No hay puerto ni adaptador: son SIETE sentencias
(``_INSERT_SQL``, ``_LIST_SQL``, ``_GET_SQL``, ``_UPDATE_SQL``, ``_DELETE_SQL``,
``_ATTACH_SQL``, ``_DETACH_SQL``) sin ninguna logica de resolucion, y un puerto
para eso seria estructura sin contenido.

Este parrafo decia "cinco" y son siete desde que llegaron las dos de asociacion
(``_ATTACH_SQL``/``_DETACH_SQL``). El argumento NO se apoya en el numero: lo que
obligaria a introducir un puerto es que alguna de estas sentencias empiece a
DECIDIR algo — resolver acceso, elegir entre variantes, componer con otra
tabla — no que sean ocho en vez de siete. Corregido el numero, el argumento
sigue en pie.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.sql.elements import TextClause

from mobeats_kb.api.dependencies.rbac import AuthorizedScope, require_scope
from mobeats_kb.api.schemas.personal_projects import (
    CreatePersonalProjectRequest,
    ListPersonalProjectsResponse,
    PersonalProjectOut,
    UpdatePersonalProjectRequest,
)
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.application.services.access_resolution import is_permission_granted
from mobeats_kb.domain.exceptions import ForbiddenError
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.identity_port import AccessProfile

router = APIRouter()

_AUTH_RESPONSES: dict[int | str, dict[str, object]] = {
    401: {"model": ProblemDetail, "description": "Not authenticated"},
    404: {"model": ProblemDetail, "description": "No such project for this caller"},
}

_CREATE_RESPONSES: dict[int | str, dict[str, object]] = {
    401: {"model": ProblemDetail, "description": "Not authenticated"},
    403: {
        "model": ProblemDetail,
        "description": "Forbidden — el llamante no es Admin ni tiene `crear_proyectos`",
    },
}

#: La proyeccion, escrita UNA vez. Las cuatro rutas que devuelven un proyecto
#: leen esta constante, asi que `updated_at` no puede desaparecer de una sola de
#: ellas — que es exactamente la forma que tendria la regresion del orden.
_PROJECTION = "id, name, pinned, updated_at"


def _sql(template: str) -> TextClause:
    """Build a statement with the shared projection substituted in.

    ONE function so there is ONE ``noqa`` with ONE reason, instead of four
    interpolated f-strings each carrying its own suppression. ``S608`` fires on
    any string-built SQL and cannot tell a module constant from a request value;
    ``_PROJECTION`` is a literal defined three lines up and no caller can reach
    it. Every actual VALUE below travels as a bound parameter, never as text.
    """
    return text(template.format(projection=_PROJECTION))  # noqa: S608


# Sin `WHERE org_id` ni `WHERE owner_user_id`: RLS hace ese trabajo
# (`tenant_owner_isolation_personal_projects`), igual que `_LIST_USERS_SQL` y
# `_LIST_AREAS_SQL`. Repetirlo aca daria una segunda fuente para el mismo filtro,
# y la peor divergencia posible seria que el WHERE quedara mas laxo que la
# politica y nadie lo notara porque la politica lo tapa.
_INSERT_SQL = _sql(
    "INSERT INTO personal_projects (id, org_id, owner_user_id, name) "
    "VALUES (:id, :org, :owner, :name) RETURNING {projection}"
)
_LIST_SQL = _sql("SELECT {projection} FROM personal_projects ORDER BY updated_at DESC")
_GET_SQL = _sql("SELECT {projection} FROM personal_projects WHERE id = :id")
# `COALESCE` y no dos sentencias: los dos campos son opcionales y un NULL
# significa "no lo mandaste", no "ponelo en NULL" (`name` es NOT NULL y `pinned`
# tambien, asi que ninguno de los dos tiene un NULL legal que perder).
# `updated_at` NO se escribe aca: lo pone el trigger, que es lo que impide que
# un escritor futuro se olvide y congele el orden de la lista.
_UPDATE_SQL = _sql(
    "UPDATE personal_projects "
    "SET name = COALESCE(:name, name), pinned = COALESCE(:pinned, pinned) "
    "WHERE id = :id RETURNING {projection}"
)
_DELETE_SQL = text("DELETE FROM personal_projects WHERE id = :id RETURNING id")

# LA MITAD QUE LA FK NO CIERRA, Y ES CONTRAINTUITIVA.
#
# La validacion de integridad referencial NO esta sujeta a RLS (`20260820_0001`
# lo documenta, y es el mecanismo que cierra la integridad cross-tenant de
# `chunks`). O sea que un `UPDATE conversations SET project_id = :pid` pelado
# CON el id de un proyecto de un colega TENDRIA EXITO: la FK compuesta solo
# comprueba que el par `(project_id, org_id)` exista, y existe.
#
# No filtra nada —B nunca podria leer el proyecto de A, ni A la conversacion de
# B— pero es una escritura que cruza la frontera personal, y el requirement dice
# "MUST NOT existir NINGUN camino", sin excepcion para los invisibles.
#
# El `EXISTS` corre bajo la politica del llamante, asi que solo ve SUS proyectos.
# En la MISMA sentencia y no en un SELECT previo: dos sentencias abren una
# ventana entre comprobar y escribir.
_ATTACH_SQL = text(
    "UPDATE conversations SET project_id = :pid "
    "WHERE id = :cid "
    "  AND EXISTS (SELECT 1 FROM personal_projects WHERE id = :pid) "
    "RETURNING id"
)
# El `AND project_id = :pid` no es decorativo: quitar una conversacion de un
# proyecto al que NO pertenece es un 404, no un no-op silencioso con 204.
_DETACH_SQL = text(
    "UPDATE conversations SET project_id = NULL WHERE id = :cid AND project_id = :pid RETURNING id"
)


def _canonical_id(raw: str, *, what: str) -> str:
    """Validate a path id as a UUID and return its canonical form.

    A malformed id is a 404 and not a 422, matching ``conversations.py``: the
    answer to "does this project exist for me" is NO for a string that cannot
    name a row, and a 422 would confirm that well-formed ids are the ones worth
    guessing. It also keeps a hostile value from reaching the driver's uuid
    coercion and surfacing as a 500.
    """
    try:
        return str(uuid.UUID(raw))
    except (ValueError, AttributeError, TypeError) as exc:
        raise HTTPException(status_code=404, detail=f"No such {what}") from exc


def _to_out(row: Row[Any]) -> PersonalProjectOut:
    """The ONE place a database row becomes the wire projection.

    Written once and shared by all four routes that return a project: a second
    hand-written mapping is where ``updated_at`` would quietly go missing from
    exactly one of them, and the list is the one route where that regression is
    a product bug rather than a cosmetic one.
    """
    return PersonalProjectOut(
        id=str(row.id),
        name=str(row.name),
        pinned=bool(row.pinned),
        updated_at=row.updated_at,
    )


def _can_create_personal_project(profile: AccessProfile) -> bool:
    """``crear_proyectos`` OR Admin — an ENUMERATED exception, and it lives HERE.

    ``rbac-authorization §autorizacion-por-sujeto-y-permiso-nombrado`` lists the
    decision points allowed to OR "the subject is Admin" with one platform
    permission; ``POST /personal-projects`` is one, and
    ``personal-projects §crear-proyecto-nace-personal-y-esta-gateado-por-permiso``
    is the spec that names it. The Admin is NOT given ``crear_proyectos``:
    ``is_permission_granted`` keeps answering ``False`` for that subject, and
    the frontend's ``canDo("crear_proyectos")`` too.

    THIS DOES NOT GENERALIZE — same warning, same reason as ``_can_view_usage``
    (``conversations.py``). Moving the OR into ``is_permission_granted`` or
    ``resolve_platform_permissions`` would make an Admin pass EVERY platform
    check, which is the escalation §6.4 forbids. A new decision point that needs
    the same shape MUST be added to that spec's list first.
    """
    return profile.is_admin or is_permission_granted(
        permission="crear_proyectos",
        platform_permissions=profile.platform_permissions,
        admin_permissions=profile.admin_permissions,
        is_admin=profile.is_admin,
    )


@router.post(
    "/personal-projects",
    status_code=201,
    response_model=PersonalProjectOut,
    summary="Create a personal project (name only, never shared)",
    tags=["personal-projects"],
    responses=_CREATE_RESPONSES,
)
async def create_personal_project(
    body: CreatePersonalProjectRequest,
    authorized: AuthorizedScope = Depends(require_scope()),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> PersonalProjectOut:
    """UC-P1. The ONLY route in this module with a gate beyond the scope.

    The gate is ``_can_create_personal_project`` (Admin OR ``crear_proyectos``),
    and it is the FIRST line: a refused caller gets the same 403 in Problem
    Details the factory used to produce, before any session is opened —
    pinned by ``test_a_member_without_the_key_is_refused_before_a_session_opens``.
    It reads ``authorized.profile``, the profile this same request was
    authorized on, never a second resolution of it.

    ``authorized.collection_ids`` is deliberately unused: a personal project has
    no content axis, so the authorized SET is not an input here.

    The owner is taken from the verified ``claims.sub`` and NEVER from the body —
    for an Admin too, so an Admin's project lives under the same RLS ownership
    as anybody's. The body has no field for it, and even if a client sent one
    the policy's ``WITH CHECK`` would refuse the row — two independent reasons,
    which is the point.
    """
    if not _can_create_personal_project(authorized.profile):
        raise ForbiddenError("Forbidden")
    claims = authorized.claims
    project_id = str(uuid.uuid4())
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL
        row = (
            await conn.execute(
                _INSERT_SQL,
                {
                    "id": project_id,
                    "org": claims.org_id,
                    "owner": claims.sub,
                    "name": body.name,
                },
            )
        ).one()
    return _to_out(row)


@router.get(
    "/personal-projects",
    status_code=200,
    response_model=ListPersonalProjectsResponse,
    summary="List the caller's own personal projects, most recently updated first",
    tags=["personal-projects"],
    responses=_AUTH_RESPONSES,
)
async def list_personal_projects(
    authorized: AuthorizedScope = Depends(require_scope()),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> ListPersonalProjectsResponse:
    """The caller's own projects, ``updated_at DESC``.

    The ordering field TRAVELS in every element
    (``el-orden-de-la-lista-viaja-en-la-respuesta``): an order the client cannot
    reproduce from the payload does not count as implemented, and this repo has
    already shipped that bug once with ``created_at DESC``.

    No named permission. ``crear_proyectos`` gates CREATING; requiring it here
    would leave somebody whose permission was revoked unable to see — or delete —
    the projects they already own, a capability loss no requirement asks for.

    Unpaginated on purpose. A personal grouping is a handful of rows per person,
    and adding a ``limit`` here would suggest a page the sidebar does not have.
    """
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, authorized.claims)  # RLS — BEFORE any business SQL
        rows = (await conn.execute(_LIST_SQL)).all()
    return ListPersonalProjectsResponse(projects=[_to_out(row) for row in rows])


@router.get(
    "/personal-projects/{project_id}",
    status_code=200,
    response_model=PersonalProjectOut,
    summary="Read one of the caller's own personal projects",
    tags=["personal-projects"],
    responses=_AUTH_RESPONSES,
)
async def get_personal_project(
    project_id: str,
    authorized: AuthorizedScope = Depends(require_scope()),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> PersonalProjectOut:
    """404 for a project that is not the caller's — never 403, and never its name.

    The two cases "does not exist" and "belongs to somebody else" are the SAME
    response on purpose: distinguishing them would turn this route into an
    oracle for which ids are real, which is precisely what
    §Scenario "otro usuario no ve el proyecto ni por API directa" rules out.

    Nothing in the handler decides that. RLS does: the row is not in the
    caller's view, so the ``SELECT`` returns nothing.
    """
    canonical = _canonical_id(project_id, what="personal project")
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, authorized.claims)  # RLS — BEFORE any business SQL
        row = (await conn.execute(_GET_SQL, {"id": canonical})).first()
    if row is None:
        raise HTTPException(status_code=404, detail="No such personal project")
    return _to_out(row)


@router.patch(
    "/personal-projects/{project_id}",
    status_code=200,
    response_model=PersonalProjectOut,
    summary="Rename or pin one of the caller's own personal projects",
    tags=["personal-projects"],
    responses=_AUTH_RESPONSES,
)
async def update_personal_project(
    project_id: str,
    body: UpdatePersonalProjectRequest,
    authorized: AuthorizedScope = Depends(require_scope()),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> PersonalProjectOut:
    """Rename (UC-P2) and pin (§6.5.3) — one write to one row.

    Pinning is NOT gated by a platform permission, and the requirement says so:
    *"Fijar un proyecto MUST ser una capacidad libre del dueño: MUST NOT ser un
    permiso de plataforma y MUST NOT tocar el eje de acceso de contenido."*

    An empty body is a 422 rather than a silent no-op that still bumps
    ``updated_at`` — the list order is a thing the user reads, so a write that
    changes nothing must not reorder it.
    """
    if body.name is None and body.pinned is None:
        raise HTTPException(status_code=422, detail="Send at least one of: name, pinned")
    canonical = _canonical_id(project_id, what="personal project")
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, authorized.claims)  # RLS — BEFORE any business SQL
        row = (
            await conn.execute(
                _UPDATE_SQL, {"id": canonical, "name": body.name, "pinned": body.pinned}
            )
        ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="No such personal project")
    return _to_out(row)


@router.delete(
    "/personal-projects/{project_id}",
    status_code=204,
    summary="Delete a personal project — the grouping only, never its conversations",
    tags=["personal-projects"],
    responses=_AUTH_RESPONSES,
)
async def delete_personal_project(
    project_id: str,
    authorized: AuthorizedScope = Depends(require_scope()),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> Response:
    """UC-P4: deleting a project deletes ONLY the grouping.

    There is no second statement here that touches ``conversations``, and that
    is the design: the FK's ``ON DELETE SET NULL (project_id)`` returns every
    conversation to the general history, so the guarantee belongs to the
    DATABASE rather than to this handler remembering. A handler-side cascade
    would be one refactor away from becoming a content deletion.

    The column list on that ``SET NULL`` is what makes it possible at all — a
    bare ``SET NULL`` would also null ``org_id``, which is ``NOT NULL``, and the
    ``DELETE`` would abort.
    """
    canonical = _canonical_id(project_id, what="personal project")
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, authorized.claims)  # RLS — BEFORE any business SQL
        row = (await conn.execute(_DELETE_SQL, {"id": canonical})).first()
    if row is None:
        raise HTTPException(status_code=404, detail="No such personal project")
    return Response(status_code=204)


@router.put(
    "/personal-projects/{project_id}/conversations/{conversation_id}",
    status_code=204,
    summary="Group one of the caller's own conversations into one of their projects",
    tags=["personal-projects"],
    responses=_AUTH_RESPONSES,
)
async def attach_conversation(
    project_id: str,
    conversation_id: str,
    authorized: AuthorizedScope = Depends(require_scope()),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> Response:
    """UC-P2. Idempotent by construction — ``PUT`` on the membership itself.

    Hangs off ``/personal-projects`` and not off the nested conversation routes
    because a General conversation has NO collection, so there is no legal value
    for the ``{collection_id}`` segment of ``/collections/{collection_id}/...`` and it
    would be unreachable there. The spec requires exactly that case: *"un
    proyecto agrupa conversaciones de distintas áreas, incluidas conversaciones
    en modo General"*.

    The ``EXISTS`` in ``_ATTACH_SQL`` runs under the caller's own policy, which
    is the half the composite foreign key does NOT cover — see the long note on
    that constant.
    """
    canonical_project = _canonical_id(project_id, what="personal project")
    canonical_conversation = _canonical_id(conversation_id, what="conversation")
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, authorized.claims)  # RLS — BEFORE any business SQL
        row = (
            await conn.execute(
                _ATTACH_SQL, {"pid": canonical_project, "cid": canonical_conversation}
            )
        ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="No such project or conversation")
    return Response(status_code=204)


@router.delete(
    "/personal-projects/{project_id}/conversations/{conversation_id}",
    status_code=204,
    summary="Remove a conversation from a project — it stays in the general history",
    tags=["personal-projects"],
    responses=_AUTH_RESPONSES,
)
async def detach_conversation(
    project_id: str,
    conversation_id: str,
    authorized: AuthorizedScope = Depends(require_scope()),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> Response:
    """UC-P3: undo the grouping and NOTHING else.

    The conversation is not touched beyond its ``project_id``: it goes back to
    the *historial general del usuario*, which ``GET /conversations`` serves,
    intact.
    """
    canonical_project = _canonical_id(project_id, what="personal project")
    canonical_conversation = _canonical_id(conversation_id, what="conversation")
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, authorized.claims)  # RLS — BEFORE any business SQL
        row = (
            await conn.execute(
                _DETACH_SQL, {"pid": canonical_project, "cid": canonical_conversation}
            )
        ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="No such project or conversation")
    return Response(status_code=204)
