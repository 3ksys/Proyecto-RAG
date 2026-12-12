"""Exception handlers — RFC 7807 application/problem+json for ALL errors (B3.1).

Maps domain/infra exceptions to HTTP responses. B3.1 migrates all handlers from
the plain ``{"detail": "..."}`` format (B2) to RFC 7807 ``application/problem+json``
as the SINGLE error format end-to-end (design §1.2, G5).

| Internal exception                          | HTTP | B2 format       | B3.1 format      |
|---------------------------------------------|------|-----------------|------------------|
| ``AuthError`` (bad sig / alg / iss / aud /  | 401  | plain {"detail"}| RFC 7807 problem |
|   exp / nbf / revoked / Valkey-down / ...)   |      |                 | +json            |
| ``ForbiddenError`` (RBAC: no role/membership)| 403 | plain {"detail"}| RFC 7807 problem |
| ``RequestValidationError`` (Pydantic/422)   | 422  | (FastAPI default)| RFC 7807 problem |
| ``HTTPException`` (Starlette 404/etc.)      | 4xx  | (FastAPI default)| RFC 7807 problem |
| ``DuplicateSourceNameError`` (source-dup.)   | 409  | n/a             | RFC 7807 problem |
|   detection — dedicated handler, NOT via     |      |                 | +extension members|
|   ``HTTPException(409)`` (D3)                |      |                 |                  |
| ``StaleOverwriteConflictError`` (source-dup. | 409  | n/a             | RFC 7807 problem |
|   detection — fail-closed overwrite id       |      |                 | (D7/D8)          |
|   validation, D7/D8)                         |      |                 |                  |
| ``ConversationVanishedError`` on ``POST      | 410  | n/a             | RFC 7807 problem |
|   /query`` (conversation-hard-delete, D3 —   |      |                 | +distinct `type` |
|   dedicated handler, NOT via                 |      |                 |                  |
|   ``HTTPException(410)``; the SAME class     |      |                 |                  |
|   maps to 409 on the DELETE endpoint, which   |      |                 |                  |
|   catches it inline BEFORE it reaches here)   |      |                 |                  |
| ``AreaInUseError`` on ``DELETE /areas/{id}`` | 409  | n/a             | RFC 7807 problem |
|   (areas-eliminar-y-ordenar, D2)             |      |                 | +`type` +`code`  |
| ``DriveLinkRejectedError`` on ``PUT          | 422/ | n/a             | RFC 7807 problem |
|   /areas/{id}/folders/{s}/link``             | 503  |                 | +`type` +`code`  |
|   (lote-chico-rutas-y-errores)               |      |                 |                  |
| ``DriveFolderAlreadyLinkedError`` on ``PUT  | 409  | n/a             | RFC 7807 problem |
|   .../folders/{sensitivity}/link``           |      |                 | +`type` +ext.    |
|   (vincular-carpeta-mensaje-de-duplicado)    |      |                 |  members         |
| ``UserManagementError`` on the ``/users``    | 409/ | n/a             | RFC 7807 problem |
|   routes (usuarios-invitacion-y-borrado, D3) | 422/ |                 | +`type` +`code`  |
|                                              | 429  |                 | +ext. members    |
| ``LLMError`` / ``EmbeddingAdapterError``     | 503  | (raw 500)       | RFC 7807 +CORS   |
| ``Exception`` (catch-all)                   | 500  | (raw 500)       | RFC 7807 problem |

SECURITY (design §3.2 / spec §compatibilidad-handlers-b2):
  - 401/403 bodies MUST NOT leak: no stack trace, no library internals, no role/action
    name, no JWT claim detail. The exact reason is logged; the client gets a GENERIC
    message.
  - 422 MAY be specific — input validation errors are client-visible by design (the
    client needs to fix their payload).
  - 500 MUST be generic: the internal stack trace goes to the log, never to the client.
  - The 401 carries ``WWW-Authenticate: Bearer`` (RFC 6750) — maintained from B2.

Registered via ``register_exception_handlers(app)`` in ``main.py``.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from mobeats_kb.api.schemas.areas import DriveFolderAlreadyLinkedProblem
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.api.schemas.sources import (
    DuplicateSourceNameProblem,
    StaleOverwriteConflictProblem,
)
from mobeats_kb.api.schemas.users import UserManagementProblem
from mobeats_kb.api.sse import StreamingDisabledError
from mobeats_kb.application.services.area_deletion import AreaInUseError
from mobeats_kb.application.services.drive_folder_link import DriveFolderAlreadyLinkedError
from mobeats_kb.application.services.drive_link_rejection import (
    CLIENT_FIXABLE_CODES,
    DriveLinkRejectedCode,
    DriveLinkRejectedError,
)
from mobeats_kb.application.services.rbac import ScopeRevokedError
from mobeats_kb.application.services.source_naming import (
    DuplicateSourceNameError,
    StaleOverwriteConflictError,
)
from mobeats_kb.application.services.user_management_errors import (
    UserManagementError,
    UserManagementErrorCode,
)
from mobeats_kb.domain.exceptions import ForbiddenError
from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthError
from mobeats_kb.infrastructure.adapters.embedding.exceptions import EmbeddingAdapterError
from mobeats_kb.ports.conversation_repository_port import ConversationVanishedError
from mobeats_kb.ports.identity_port import IdentityResolutionError
from mobeats_kb.ports.llm_port import LLMError

logger = logging.getLogger("mobeats_kb.auth")

# ---------------------------------------------------------------------------
# Generic, leak-free client messages (same contract as B2 — design §compatibilidad)
# ---------------------------------------------------------------------------
_GENERIC_401_DETAIL = "Invalid or missing credentials"
_GENERIC_403_DETAIL = "Forbidden"
_GENERIC_500_DETAIL = "An unexpected error occurred. Please try again later."
# 503 for upstream AI-service failures (LLM generation / embedding). Client-safe and
# actionable (retry); the real cause (timeout, model name, endpoint) is logged only.
_GENERIC_503_DETAIL = (
    "El servicio de IA no está disponible temporalmente. Reintentá en unos momentos."
)
_WWW_AUTHENTICATE = {"WWW-Authenticate": "Bearer"}

# SECURITY: whitelist of safe, generic client-facing detail strings for each HTTP
# status code. The _http_exception_handler MUST use these instead of forwarding
# exc.detail verbatim — any exc.detail may contain internal resource paths, table
# names, org IDs, role names, or other oracle data. The real detail is logged.
# Only 422 is intentionally absent — but READ-007 correction (web-source-
# upload-and-delete): that premise now only holds for FastAPI/Pydantic's OWN
# RequestValidationError -> _validation_error_handler path. The upload route
# (api/routers/sources.py, POST .../sources/upload) raises HTTPException(422)
# DIRECTLY for a missing/typo'd multipart part — that is a StarletteHTTPException,
# so it is routed to THIS handler, not _validation_error_handler, and therefore
# DOES fall through the whitelist to the `title`/generic-detail fallback below
# (client-safe, just less specific than the router's own detail string) rather
# than to Pydantic's client-safe-by-construction errors. See design §1.2 / spec
# §compatibilidad-handlers-b2 for the ORIGINAL (still valid) 422 rationale.
_GENERIC_HTTP_DETAIL: dict[int, str] = {
    400: "Bad Request",
    401: _GENERIC_401_DETAIL,
    403: _GENERIC_403_DETAIL,
    404: "The requested resource was not found.",
    405: "Method not allowed.",
    409: "Conflict.",
    410: "Gone.",
    # 413 (web-source-upload-and-delete): the upload endpoint's bounded-read cap
    # (design.md D7/I-1) raises HTTPException(413). Generic wording only — the
    # exact byte limit lives in GET .../sources/formats' max_bytes field, not here.
    413: "The request body exceeds the maximum allowed size.",
    415: "Unsupported Media Type.",
    429: "Too many requests. Please retry later.",
    # 503 for a route that raises ``HTTPException(503)`` itself (the source download, when
    # storage is down after the authorization). Generic on purpose: never the cause.
    503: "Service temporarily unavailable. Please retry later.",
}

_PROBLEM_MEDIA_TYPE = "application/problem+json"


_HTTP_TITLES: dict[int, str] = {
    400: "Bad Request",
    401: "Unauthorized",
    403: "Forbidden",
    404: "Not Found",
    405: "Method Not Allowed",
    409: "Conflict",
    410: "Gone",
    413: "Payload Too Large",
    415: "Unsupported Media Type",
    429: "Too Many Requests",
    503: "Service Unavailable",
}

#: The SAME text for every revoked follow-up: the frontend builds its message
#: from ``type``, and a per-case ``detail`` would name what was lost.
_SCOPE_REVOKED_DETAIL = (
    "None of the areas or folders of this conversation is available with your current access."
)

_CONVERSATION_VANISHED_DETAIL = (
    "The conversation was deleted while this answer was being generated. "
    "Do not retry — it no longer exists."
)

_STREAMING_DISABLED_DETAIL = "Streaming is disabled. Use POST /query instead."


def problem_for(exc: BaseException, *, instance: str) -> ProblemDetail:
    """The ``ProblemDetail`` of a turn failure — ONE builder for both transports.

    streaming-e-hilo-de-conversacion D1: what ``POST /query`` answers as an HTTP
    error and what ``POST /query/stream`` sends as an in-band ``error`` event
    after its 200 MUST be the same body, so a client maps both with the same code.
    The HTTP handlers below call this function; the stream calls it directly.

    PURE: no logging, no request. The cause (``str(exc)``) never reaches the body
    -- every ``detail`` here is a fixed, leak-free string. The dispatch order
    mirrors the handler registration (most specific first).
    """
    if isinstance(exc, StreamingDisabledError):
        return ProblemDetail(
            type="https://mobeats.io/problems/streaming-disabled",
            title="Service Unavailable",
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=_STREAMING_DISABLED_DETAIL,
            instance=instance,
        )
    if isinstance(exc, ScopeRevokedError):
        return ProblemDetail(
            type="https://mobeats.io/problems/scope-revoked",
            title="Forbidden",
            status=status.HTTP_403_FORBIDDEN,
            detail=_SCOPE_REVOKED_DETAIL,
            instance=instance,
        )
    if isinstance(exc, ConversationVanishedError):
        return ProblemDetail(
            type="https://mobeats.io/problems/conversation-vanished",
            title="Gone",
            status=status.HTTP_410_GONE,
            detail=_CONVERSATION_VANISHED_DETAIL,
            instance=instance,
        )
    if isinstance(exc, StarletteHTTPException):
        title = _HTTP_TITLES.get(exc.status_code, "HTTP Error")
        # SECURITY: NEVER forward exc.detail verbatim -- see _GENERIC_HTTP_DETAIL.
        return ProblemDetail(
            type="about:blank",
            title=title,
            status=exc.status_code,
            detail=_GENERIC_HTTP_DETAIL.get(exc.status_code, title),
            instance=instance,
        )
    if isinstance(exc, LLMError | EmbeddingAdapterError):
        return ProblemDetail(
            type="about:blank",
            title="Service Unavailable",
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=_GENERIC_503_DETAIL,
            instance=instance,
        )
    return ProblemDetail(
        type="about:blank",
        title="Internal Server Error",
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail=_GENERIC_500_DETAIL,
        instance=instance,
    )


def problem_body(problem: ProblemDetail) -> dict[str, Any]:
    """The JSON body of ``problem``: the HTTP response body AND the ``error`` event data.

    `code` is an OPTIONAL extension member (RFC 7807 §3.2). Where it does not apply
    it must be ABSENT, not serialized as null: an inapplicable member rendered as
    null still changes the document's shape, and this repo pins the exact key set of
    a generic problem response (`test_get_sources_no_auth_returns_401` and siblings).
    Excluded by NAME rather than with `exclude_none`, which would also drop `detail`
    and `instance` and quietly change every other response.
    """
    exclude = {"code"} if problem.code is None else None
    return problem.model_dump(mode="json", exclude=exclude)


def _problem_response(
    problem: ProblemDetail,
    *,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Serialize ``problem`` as ``application/problem+json`` (body: ``problem_body``)."""
    return JSONResponse(
        status_code=problem.status,
        content=problem_body(problem),
        media_type=_PROBLEM_MEDIA_TYPE,
        headers=headers,
    )


# ---------------------------------------------------------------------------
# 401 — authentication failure (migrated from B2)
# ---------------------------------------------------------------------------


async def _auth_error_handler(request: Request, exc: AuthError) -> JSONResponse:
    """401 for any authentication failure — generic body, Bearer challenge.

    SECURITY: the exact reason (str(exc)) is logged, NEVER returned to the client
    (no auth oracle). The ``detail`` is ALWAYS the same generic string.

    ``code`` (el-retorno-de-google-distingue-dominio-no-autorizado-de-otras-fallas,
    ``identity-provisioning``): forwarded from ``exc.code`` when the raiser set one
    — today only ``OIDCAuthAdapter._require_workspace_domain``, with
    ``code="unauthorized_domain"``. Every other ``AuthError`` still carries
    ``exc.code is None``, and ``_problem_response`` OMITS the ``code`` member
    entirely in that case (same "absent, never null" contract as
    ``_identity_resolution_error_handler`` below) — the frontend's fallback to
    ``callback_failed`` for "no code" is what keeps every OTHER crypto failure
    indistinguishable from a generic one.
    """
    logger.warning("auth failure on %s: %s", request.url.path, exc)
    problem = ProblemDetail(
        type="about:blank",
        title="Unauthorized",
        status=status.HTTP_401_UNAUTHORIZED,
        detail=_GENERIC_401_DETAIL,
        instance=request.url.path,
        code=exc.code,
    )
    return _problem_response(problem, headers=_WWW_AUTHENTICATE)


async def _identity_resolution_error_handler(
    request: Request, exc: IdentityResolutionError
) -> JSONResponse:
    """401 for every D6 identity-resolution rejection (identity-authz-and-areas).

    Same generic body/shape as ``_auth_error_handler`` — no such user, inactive,
    subject mismatch, or a token issued before ``tokens_valid_from`` all look
    identical to the caller (no auth oracle). ``IdentityResolutionError`` is a
    PORTS-layer exception (not a subclass of the infrastructure ``AuthError``)
    because ``ports/identity_port.py`` MUST NOT import from ``infrastructure`` —
    hence its own registration here instead of falling under ``AuthError``.
    """
    logger.warning("identity resolution failure on %s: %s", request.url.path, exc)
    problem = ProblemDetail(
        type="about:blank",
        title="Unauthorized",
        status=status.HTTP_401_UNAUTHORIZED,
        detail=_GENERIC_401_DETAIL,
        instance=request.url.path,
        # Machine-readable cause (design D11). SAFE here and NOT in
        # `_auth_error_handler`, and the asymmetry is the whole point: this exception
        # is only reachable AFTER a token we signed for that user has validated, so
        # the caller has already proven they are that person. A forged, expired or
        # badly signed token dies earlier, in `verify_token`, and leaves through the
        # generic handler above with no cause at all.
        #
        # `detail` stays the same generic string for every cause — the code is what a
        # client switches on, so there is no need to vary human prose per reason.
        code=exc.code,
    )
    return _problem_response(problem, headers=_WWW_AUTHENTICATE)


# ---------------------------------------------------------------------------
# 403 — authorization failure / RBAC (migrated from B2)
# ---------------------------------------------------------------------------


async def _forbidden_error_handler(request: Request, exc: ForbiddenError) -> JSONResponse:
    """403 for an authorization (RBAC) failure — body never names role/action.

    SECURITY: the exact reason (str(exc)) is logged, NEVER returned to the client.
    The ``detail`` is ALWAYS the generic "Forbidden".
    """
    logger.info("authorization denied on %s: %s", request.url.path, exc)
    problem = ProblemDetail(
        type="about:blank",
        title="Forbidden",
        status=status.HTTP_403_FORBIDDEN,
        detail=_GENERIC_403_DETAIL,
        instance=request.url.path,
    )
    return _problem_response(problem)


# ---------------------------------------------------------------------------
# 422 — request validation error (new in B3.1)
# ---------------------------------------------------------------------------


async def _validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """422 for Pydantic / FastAPI request validation errors.

    Unlike auth/RBAC errors, validation details MAY be specific — they tell the
    client what to fix in their payload (no security oracle risk here).
    """
    # Flatten Pydantic error details into a readable string
    errors = exc.errors()
    detail_parts = [
        f"{' -> '.join(str(loc) for loc in err['loc'])}: {err['msg']}" for err in errors
    ]
    detail = "; ".join(detail_parts) if detail_parts else "Validation failed"

    problem = ProblemDetail(
        type="about:blank",
        title="Unprocessable Entity",
        status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail=detail,
        instance=request.url.path,
    )
    return _problem_response(problem)


# ---------------------------------------------------------------------------
# 4xx — Starlette HTTP exceptions (404, 405, etc.) (new in B3.1)
# ---------------------------------------------------------------------------


async def _http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Convert Starlette HTTP exceptions (404, 405, …) to RFC 7807.

    Covers the case of a request to a non-existent path (404 Not Found) and also
    the ``HTTPException(401)`` raised by the auth middleware (missing/malformed
    Authorization header). Headers from the original exception (e.g.
    ``WWW-Authenticate: Bearer`` for 401) are preserved in the response.
    """
    problem = problem_for(exc, instance=request.url.path)
    # SECURITY: NEVER forward exc.detail verbatim to the client — it may carry
    # internal resource paths, table names, org IDs, role names or other oracle data.
    # `problem_for` uses the pre-approved whitelist; the real exc.detail is logged
    # here so diagnostics are not lost.
    if exc.detail is not None and exc.detail not in (problem.detail,):
        logger.warning(
            "HTTPException(%d) on %s suppressed internal detail: %r",
            exc.status_code,
            request.url.path,
            exc.detail,
        )
    # Preserve headers from the original exception (e.g. WWW-Authenticate: Bearer)
    extra_headers: dict[str, str] | None = exc.headers  # type: ignore[assignment]
    return _problem_response(problem, headers=extra_headers)


# ---------------------------------------------------------------------------
# 409 — duplicate source name conflict (source-duplicate-detection, D3)
# ---------------------------------------------------------------------------


async def _duplicate_source_name_error_handler(
    request: Request, exc: DuplicateSourceNameError
) -> JSONResponse:
    """409 for a duplicate source name — a DEDICATED handler, deliberately NOT
    routed through ``_http_exception_handler`` (design.md D3).

    ``_http_exception_handler`` REPLACES ``exc.detail`` with the generic 409
    whitelist string (``_GENERIC_HTTP_DETAIL[409] == "Conflict."``) and forces
    ``type="about:blank"`` — an ``HTTPException(409, detail={...})`` cannot
    carry the extension members the client needs (``existing_source_id``,
    ``existing_source_type``, ``overwrite_available``, ``suggested_name``) by
    construction. This handler builds the full
    ``DuplicateSourceNameProblem`` directly instead.

    SECURITY (design.md D3 "Fuga"): the extension members are a closed,
    non-sensitive set — ``existing_source_id``/``existing_source_type`` are
    already visible to the SAME caller via ``GET .../sources``, which
    requires the same RBAC tier. No new oracle.
    """
    problem = DuplicateSourceNameProblem(
        title="Duplicate source name",
        status=status.HTTP_409_CONFLICT,
        detail="Ya existe una fuente activa con ese nombre en el proyecto.",
        instance=request.url.path,
        existing_source_id=exc.existing_source_id,
        existing_source_type=exc.existing_source_type,
        overwrite_available=exc.overwrite_available,
        suggested_name=exc.suggested_name,
    )
    return _problem_response(problem)


# ---------------------------------------------------------------------------
# 409 — stale/invalid overwrite target (source-duplicate-detection, D7/D8)
# ---------------------------------------------------------------------------


async def _stale_overwrite_conflict_error_handler(
    request: Request, exc: StaleOverwriteConflictError
) -> JSONResponse:
    """409 for a fail-closed overwrite validation failure — a DEDICATED handler,
    same reasoning as ``_duplicate_source_name_error_handler`` above (design.md
    D3): an ``HTTPException(409)`` cannot carry the stable ``type`` URI the
    client discriminates on.

    SECURITY (design.md D7/I-DUP-4): the body carries NO echo of the client's
    supplied ``overwrite_source_id`` and no ``existing_source_id`` — this
    branch runs precisely because that id failed independent verification, so
    nothing about it is safe to affirm back to the caller. The body is
    uniform regardless of WHICH of ``resolve_overwrite_target``'s four checks
    failed (malformed UUID, wrong project, wrong type, or no active row at
    all) — a stale conflict is not an oracle for probing which one it was.

    OBSERVABILITY (SEV-OVERWRITE-UNOBSERVABLE): this handler logs at WARNING,
    like every other non-trivial handler in this module. It MUST NOT use INFO:
    ``mobeats_kb.*`` INFO records are dropped in this process (nothing under
    ``apps/backend/src`` configures a handler), so an INFO line here would be
    invisible in production — and this is the ONLY server-side record that a
    five-step overwrite failed at all. ``exc.storage_key``, when the raiser
    knew it, is the key an operator needs to enumerate anything left behind;
    it is deliberately logged and just as deliberately NOT put in the body.
    """
    logger.warning(
        "stale overwrite conflict on %s (stage=%s, storage_key=%s)",
        request.url.path,
        exc.stage,
        exc.storage_key,
    )
    problem = StaleOverwriteConflictProblem(
        title="Stale overwrite conflict",
        status=status.HTTP_409_CONFLICT,
        detail=(
            "The source you asked to overwrite could no longer be verified. Refresh and try again."
        ),
        instance=request.url.path,
    )
    return _problem_response(problem)


# ---------------------------------------------------------------------------
# 403 — a follow-up whose persisted selection kept nothing (consulta-multi-
# area-coleccion, design D3, P4)
# ---------------------------------------------------------------------------


async def _scope_revoked_error_handler(request: Request, exc: ScopeRevokedError) -> JSONResponse:
    """403 with its OWN ``type`` for a follow-up whose scope kept no available part.

    ``ScopeRevokedError`` subclasses ``ForbiddenError``, so without this
    registration it would still be a 403 — but with the generic
    ``about:blank`` type, indistinguishable from an illegal shape or a foreign
    entry, and the client could not show the clear P4 message. Starlette
    dispatches by MRO, so this more specific registration wins.

    SECURITY: only the owner of the conversation reaches this branch (``find_own``
    is RLS-scoped), and the body still names nothing: no area, no folder, no
    count. The reason goes to the log only.
    """
    logger.info("query: persisted scope revoked on %s: %s", request.url.path, exc)
    return _problem_response(problem_for(exc, instance=request.url.path))


# ---------------------------------------------------------------------------
# 410 — a conversation vanished mid-generation (conversation-hard-delete, D3)
# ---------------------------------------------------------------------------


async def _conversation_vanished_error_handler(
    request: Request, exc: ConversationVanishedError
) -> JSONResponse:
    """410 Gone for ``POST /query`` when the conversation was hard-deleted
    between the caller's ``find_own`` probe and the turn INSERT.

    A DEDICATED handler, deliberately NOT routed through
    ``_http_exception_handler`` — same reasoning as
    ``_duplicate_source_name_error_handler``/``_stale_overwrite_conflict_error_handler``
    above (design.md D3 for THAT change; design D3 of conversation-hard-delete
    for this one): that handler forces ``type="about:blank"`` on every bare
    ``HTTPException`` regardless of status code, and query-answering's
    "409 y 410 son distinguibles" scenario is explicit that the two responses
    MUST carry a DIFFERENT ``type`` — collapsing them would make "may I
    retry?" unanswerable from the response alone (410 is terminal, 409 —
    the sibling ``turn_index`` double-submit — is retryable).

    NOT registered for the DELETE endpoint's OWN use of the same exception
    class: ``api/routers/conversations.py`` catches ``ConversationVanishedError``
    INLINE and maps it to 409 BEFORE it would ever reach this handler — the
    same exception maps to two different statuses purely by which router
    catches it first (see the exception's own docstring).

    SECURITY: only a caller whose OWN ``find_own`` already matched the row
    (RLS-scoped to ``owner_user_id``) can ever reach this branch, so a generic,
    non-oracle message here leaks nothing the caller did not already know.
    """
    logger.info("query: conversation vanished mid-generation on %s: %s", request.url.path, exc)
    return _problem_response(problem_for(exc, instance=request.url.path))


# ---------------------------------------------------------------------------
# 409 — an Area that cannot be deleted (areas-eliminar-y-ordenar, D2)
# ---------------------------------------------------------------------------

#: The SAME text for every reason: the reason travels in ``code``, which is a
#: closed set the frontend translates. A per-reason ``detail`` would be a second,
#: free-text source of the same fact.
_AREA_IN_USE_DETAIL = "The area is linked to other data and cannot be deleted."


async def _area_in_use_error_handler(request: Request, exc: AreaInUseError) -> JSONResponse:
    """409 for ``DELETE /areas/{area_id}`` when the Area is linked to other data.

    A DEDICATED handler, not ``HTTPException(409)``: ``_http_exception_handler``
    forces ``type="about:blank"`` and masks every 409 ``detail`` to
    ``"Conflict."``, so the client could not tell WHY the delete was rejected.
    Same reasoning as ``_conversation_vanished_error_handler`` above.

    SECURITY (spec api-endpoints §delete-areas-rechaza-si-el-area-esta-en-uso):
    the body carries only the closed ``code`` — no counts, ids, user or
    conversation names, and never the name of a database constraint. The log
    carries the ``code`` and the path, never an id beyond the path itself.
    """
    logger.info("area in use on %s: code=%s", request.url.path, exc.code.value)
    problem = ProblemDetail(
        type="https://mobeats.io/problems/area-in-use",
        title="Conflict",
        status=status.HTTP_409_CONFLICT,
        detail=_AREA_IN_USE_DETAIL,
        code=exc.code.value,
        instance=request.url.path,
    )
    return _problem_response(problem)


# ---------------------------------------------------------------------------
# 422/503 — a Drive link refused by PUT .../folders/{sensitivity}/link
# (lote-chico-rutas-y-errores)
# ---------------------------------------------------------------------------

#: One FIXED text per code, written here and never taken from Drive: the raw
#: Drive diagnostic (and anything about the credential) goes to the log only.
#: The frontend translates ``code``; this text is for API clients that do not.
_DRIVE_LINK_REJECTED_DETAIL: dict[DriveLinkRejectedCode, str] = {
    DriveLinkRejectedCode.NOT_PARSEABLE: "The link is not a Google Drive folder link.",
    DriveLinkRejectedCode.NOT_FOUND: (
        "The folder does not exist or is not visible to the service account."
    ),
    DriveLinkRejectedCode.ACCESS_DENIED: "The service account cannot read that folder.",
    DriveLinkRejectedCode.CREDENTIAL_ERROR: (
        "The link could not be verified: the Drive credential failed."
    ),
    DriveLinkRejectedCode.UNAVAILABLE: (
        "The link could not be verified: Drive did not answer. Try again."
    ),
}


async def _drive_link_rejected_error_handler(
    request: Request, exc: DriveLinkRejectedError
) -> JSONResponse:
    """422 or 503 for a Drive link that ``PUT .../link`` could not accept.

    A DEDICATED handler, not ``HTTPException``: ``_http_exception_handler``
    masks the ``detail`` of every 422/503 as ``"HTTP Error"`` and forces
    ``type="about:blank"`` (hallazgo 63). That masking is a security chokepoint
    and stays as it is; this exception simply never goes through it. Same
    reasoning as ``_area_in_use_error_handler``.

    422 when the client can fix the link, 503 when we could not find out
    (``CLIENT_FIXABLE_CODES``): the status has one source, the ``code``.
    """
    status_code = (
        status.HTTP_422_UNPROCESSABLE_ENTITY
        if exc.code in CLIENT_FIXABLE_CODES
        else status.HTTP_503_SERVICE_UNAVAILABLE
    )
    logger.info("drive link rejected on %s: code=%s", request.url.path, exc.code.value)
    problem = ProblemDetail(
        type="https://mobeats.io/problems/drive-link-rejected",
        title=(
            "Unprocessable Entity"
            if status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
            else "Service Unavailable"
        ),
        status=status_code,
        detail=_DRIVE_LINK_REJECTED_DETAIL[exc.code],
        code=exc.code.value,
        instance=request.url.path,
    )
    return _problem_response(problem)


# ---------------------------------------------------------------------------
# 409 — Drive folder already linked elsewhere (vincular-carpeta-mensaje-de-duplicado)
# ---------------------------------------------------------------------------

#: Fixed, like ``_AREA_IN_USE_DETAIL``: the place travels in the extension
#: members, and the frontend builds its text from ``type`` plus those members.
_DRIVE_FOLDER_ALREADY_LINKED_DETAIL = (
    "That Drive folder is already linked to another folder of this organization."
)


async def _drive_folder_already_linked_error_handler(
    request: Request, exc: DriveFolderAlreadyLinkedError
) -> JSONResponse:
    """409 for ``PUT /areas/{area_id}/folders/{sensitivity}/link`` when the Drive
    folder is already linked to another folder of the org (RISK-004).

    A DEDICATED handler, not ``HTTPException(409)``: ``_http_exception_handler``
    forces ``type="about:blank"`` and masks the ``detail`` to ``"Conflict."``, so
    the modal said "try again" for a request that can never succeed.

    SECURITY: the route requires ``require_org(vincular_carpetas_drive)``, and that
    caller already sees every Area and its folders through ``GET /areas`` and
    ``GET /areas/{area_id}``; naming the Area and the sensitivity discloses
    nothing new. No ids, no Drive identifiers, no constraint name.

    When the place is unknown (the race documented on the exception) both
    extension members are ABSENT, not null — same rule as ``code`` in
    ``_problem_response``.
    """
    logger.info("drive folder already linked on %s", request.url.path)
    problem = DriveFolderAlreadyLinkedProblem(
        title="Conflict",
        status=status.HTTP_409_CONFLICT,
        detail=_DRIVE_FOLDER_ALREADY_LINKED_DETAIL,
        instance=request.url.path,
        linked_area_name=exc.area_name,
        linked_sensitivity=exc.sensitivity,
    )
    exclude = {"code"}
    if exc.area_name is None or exc.sensitivity is None:
        exclude |= {"linked_area_name", "linked_sensitivity"}
    return JSONResponse(
        status_code=problem.status,
        content=problem.model_dump(mode="json", exclude=exclude),
        media_type=_PROBLEM_MEDIA_TYPE,
    )


# ---------------------------------------------------------------------------
# 409/422/429 — user-management rejections (usuarios-invitacion-y-borrado, D3)
# ---------------------------------------------------------------------------

#: Status, title and FIXED English detail per closed ``code``. The detail never
#: carries an id or an email: the user-facing copy is built by the frontend from
#: ``code`` (and ``allowed_domains``), so this text is for API clients only.
_USER_MANAGEMENT_RESPONSES: dict[UserManagementErrorCode, tuple[int, str, str]] = {
    UserManagementErrorCode.EMAIL_DOMAIN_NOT_ALLOWED: (
        status.HTTP_422_UNPROCESSABLE_ENTITY,
        "Unprocessable Entity",
        "The email domain is not one of the workspace domains.",
    ),
    UserManagementErrorCode.SELF_ACTION_FORBIDDEN: (
        status.HTTP_422_UNPROCESSABLE_ENTITY,
        "Unprocessable Entity",
        "This action cannot target the caller's own user.",
    ),
    UserManagementErrorCode.USER_NOT_PENDING: (
        status.HTTP_409_CONFLICT,
        "Conflict",
        "The user is not pending.",
    ),
    UserManagementErrorCode.USER_REFERENCED: (
        status.HTTP_409_CONFLICT,
        "Conflict",
        "The user is referenced by other data and cannot be deleted.",
    ),
    UserManagementErrorCode.LAST_ACTIVE_ADMIN: (
        status.HTTP_409_CONFLICT,
        "Conflict",
        "The organization would be left without an active administrator.",
    ),
    UserManagementErrorCode.INVITATIONS_DISABLED: (
        status.HTTP_409_CONFLICT,
        "Conflict",
        "Invitation emails are disabled.",
    ),
    UserManagementErrorCode.INVITATION_COOLDOWN: (
        status.HTTP_429_TOO_MANY_REQUESTS,
        "Too Many Requests",
        "An invitation was sent less than a minute ago.",
    ),
    UserManagementErrorCode.INVITATION_DAILY_LIMIT: (
        status.HTTP_429_TOO_MANY_REQUESTS,
        "Too Many Requests",
        "The invitation limit for the last 24 hours was reached.",
    ),
}

#: Which extension member each code carries; every other one is ABSENT.
_USER_MANAGEMENT_EXTENSIONS: dict[UserManagementErrorCode, frozenset[str]] = {
    UserManagementErrorCode.EMAIL_DOMAIN_NOT_ALLOWED: frozenset({"allowed_domains"}),
    UserManagementErrorCode.INVITATION_COOLDOWN: frozenset({"retry_after_seconds"}),
    UserManagementErrorCode.INVITATION_DAILY_LIMIT: frozenset({"retry_after_seconds"}),
}
_USER_MANAGEMENT_EXTENSION_NAMES = frozenset({"allowed_domains", "retry_after_seconds"})


async def _user_management_error_handler(
    request: Request, exc: UserManagementError
) -> JSONResponse:
    """409/422/429 for a ``UserManagementError`` on the ``/users`` routes.

    A DEDICATED handler, not ``HTTPException``: ``_http_exception_handler`` masks
    every 4xx ``detail`` and forces ``type="about:blank"``, so the client could
    not tell a duplicate from a last-Admin refusal (design C3). Same reasoning
    as ``_area_in_use_error_handler``.

    The extension members are decided BY ``code`` and excluded by name when they
    do not apply: absent, never null. A 429 also carries ``Retry-After`` with
    the same value as ``retry_after_seconds``.

    ``instance`` is the ROUTE TEMPLATE (``/users/{user_id}``), not the concrete
    path: the spec forbids the id in ANY member, and the concrete path of these
    routes is exactly where the id lives. The log carries the template and the
    code, never an id or an email.
    """
    status_code, title, detail = _USER_MANAGEMENT_RESPONSES[exc.code]
    route = request.scope.get("route")
    instance = str(getattr(route, "path", "")) or None
    logger.info("user management rejected on %s: code=%s", instance, exc.code.value)

    extensions = _USER_MANAGEMENT_EXTENSIONS.get(exc.code, frozenset())
    problem = UserManagementProblem(
        title=title,
        status=status_code,
        detail=detail,
        instance=instance,
        code=exc.code.value,
        allowed_domains=list(exc.allowed_domains) if "allowed_domains" in extensions else None,
        retry_after_seconds=(
            exc.retry_after_seconds if "retry_after_seconds" in extensions else None
        ),
    )
    headers = (
        {"Retry-After": str(exc.retry_after_seconds)}
        if "retry_after_seconds" in extensions and exc.retry_after_seconds is not None
        else None
    )
    return JSONResponse(
        status_code=status_code,
        content=problem.model_dump(
            mode="json", exclude=set(_USER_MANAGEMENT_EXTENSION_NAMES - extensions)
        ),
        media_type=_PROBLEM_MEDIA_TYPE,
        headers=headers,
    )


# ---------------------------------------------------------------------------
# 503 — upstream AI service failures (LLM generation / embedding)
# ---------------------------------------------------------------------------


async def _service_unavailable_handler(request: Request, exc: Exception) -> JSONResponse:
    """503 for LLM / embedding upstream failures (timeout, connection, bad response).

    WHY a dedicated handler (not the Exception catch-all): Starlette routes the
    ``Exception`` catch-all through the OUTERMOST ``ServerErrorMiddleware`` — which
    sits ABOVE the CORS middleware, so its 500 response carries NO CORS headers and
    the browser reports an opaque "CORS error" instead of the real failure. Handlers
    for specific classes (``LLMError``, ``EmbeddingAdapterError``) run in the
    ``ExceptionMiddleware``, which sits BELOW CORS — so this 503 DOES carry CORS
    headers and the frontend can show the actionable ``detail`` message.

    SECURITY: ``str(exc)`` (may carry endpoint URLs / model names / timeouts) is
    logged, NEVER returned. The client gets the generic, retry-friendly detail.
    """
    logger.warning("AI service unavailable on %s: %s", request.url.path, exc)
    return _problem_response(problem_for(exc, instance=request.url.path))


async def _streaming_disabled_handler(
    request: Request, exc: StreamingDisabledError
) -> JSONResponse:
    """503 ``streaming-disabled`` for ``POST /query/stream`` with the switch off (D8)."""
    return _problem_response(problem_for(exc, instance=request.url.path))


# ---------------------------------------------------------------------------
# 500 — catch-all (new in B3.1)
# ---------------------------------------------------------------------------


async def _internal_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """500 catch-all for any unhandled exception.

    SECURITY: stack trace + internal details go to the log only, NEVER to the
    client. The client receives a generic, leak-free body.
    """
    logger.exception("unhandled exception on %s", request.url.path, exc_info=exc)
    return _problem_response(problem_for(exc, instance=request.url.path))


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------


def register_exception_handlers(app: FastAPI) -> None:
    """Register ALL exception handlers on ``app`` (RFC 7807 format).

    Handlers registered (in order of specificity):
    1. ``AuthError`` (and all subclasses) → 401 + WWW-Authenticate: Bearer
    2. ``ForbiddenError`` → 403
    3. ``RequestValidationError`` → 422 (with validation details)
    4. ``StarletteHTTPException`` → 4xx RFC 7807 (covers 404, 405, …)
    5. ``DuplicateSourceNameError`` → 409 with the duplicate-conflict contract
       (source-duplicate-detection, D3) — registered BEFORE the catch-all so
       this specific exception wins by MRO.
    6. ``StaleOverwriteConflictError`` → 409 with the stale-conflict contract
       (source-duplicate-detection, D7/D8) — also registered BEFORE the
       catch-all.
    7. ``ConversationVanishedError`` → 410 with a DEDICATED, non-generic
       ``type`` (conversation-hard-delete, D3) — registered BEFORE the
       catch-all for the same MRO reason. Only ``POST /query`` ever lets this
       exception reach here uncaught: the conversation DELETE endpoint
       catches the SAME exception class inline and maps it to 409 instead
       (see the exception's own docstring in
       ``ports/conversation_repository_port.py``), so this registration
       never fires for that path.
    8. ``AreaInUseError`` → 409 with the area-in-use ``type`` and the closed
       ``code`` of the reason (areas-eliminar-y-ordenar, D2) — registered
       BEFORE the catch-all for the same MRO reason.
    9. ``DriveLinkRejectedError`` → 422/503 with the drive-link-rejected
       ``type`` and the closed ``code`` (lote-chico-rutas-y-errores) —
       registered BEFORE the catch-all for the same MRO reason.
    10. ``DriveFolderAlreadyLinkedError`` → 409 with its own ``type`` and the place
       where the folder is already linked (vincular-carpeta-mensaje-de-duplicado).
    11. ``UserManagementError`` → 409/422/429 with the user-management ``type``,
       the closed ``code`` and its extension members (usuarios-invitacion-y-borrado).
    12. ``Exception`` catch-all → 500 (generic, no stack trace to client)
    """
    app.add_exception_handler(AuthError, _auth_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(IdentityResolutionError, _identity_resolution_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(ForbiddenError, _forbidden_error_handler)  # type: ignore[arg-type]
    # A subclass of ForbiddenError with its own problem `type` (consulta-multi-
    # area-coleccion D3); Starlette picks the most specific class by MRO.
    app.add_exception_handler(ScopeRevokedError, _scope_revoked_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, _validation_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)  # type: ignore[arg-type]
    # The two 409 registrations below carry `# type: ignore[arg-type]`, so mypy
    # verifies NEITHER. Deleting one, or reordering it behind the `Exception`
    # catch-all, silently turns its contract into a 500 with
    # `type="about:blank"` — which the frontend cannot discriminate, so the user
    # would get committal copy for a request that changed nothing. Both are
    # therefore pinned by HTTP-level tests that assert the status AND the `type`
    # URI: `test_upload_source_endpoint.py`'s
    # `test_upload_source_duplicate_conflict_detected_before_reading_bytes` and
    # its `test_stale_overwrite_over_http_*` block
    # (SEV-STALE-409-CONTRACT-UNTESTED). Do not remove those tests.
    app.add_exception_handler(DuplicateSourceNameError, _duplicate_source_name_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StaleOverwriteConflictError, _stale_overwrite_conflict_error_handler)  # type: ignore[arg-type]
    # 410 for a conversation vanished mid-generation (conversation-hard-delete,
    # D3) — registered BEFORE the catch-all for the same MRO reason as the two
    # 409s above. Pinned by
    # `test_conversation_vanished_error_maps_to_410_with_a_type_distinct_from_409`
    # (tests/unit/test_rfc7807_handlers.py): deleting this registration would
    # make the SAME exception fall through to the 500 catch-all instead.
    app.add_exception_handler(ConversationVanishedError, _conversation_vanished_error_handler)  # type: ignore[arg-type]
    # 409 for an Area that cannot be deleted (areas-eliminar-y-ordenar, D2).
    # Unverified by mypy like the ones above; pinned by
    # `test_area_in_use_error_maps_to_409_with_its_type_and_code`
    # (tests/unit/test_rfc7807_handlers.py).
    app.add_exception_handler(AreaInUseError, _area_in_use_error_handler)  # type: ignore[arg-type]
    # 422/503 for a refused Drive link (lote-chico-rutas-y-errores). Unverified by
    # mypy like the ones above; pinned by
    # `test_drive_link_rejected_error_maps_to_its_status_type_and_code`
    # (tests/unit/test_rfc7807_handlers.py).
    app.add_exception_handler(DriveLinkRejectedError, _drive_link_rejected_error_handler)  # type: ignore[arg-type]
    # 409 for a Drive folder already linked elsewhere (vincular-carpeta-mensaje-
    # de-duplicado). Unverified by mypy; pinned by
    # `test_drive_folder_already_linked_error_maps_to_409_naming_the_area_and_sensitivity`
    # (tests/unit/test_rfc7807_handlers.py).
    app.add_exception_handler(
        DriveFolderAlreadyLinkedError,
        _drive_folder_already_linked_error_handler,  # type: ignore[arg-type]
    )
    # 409/422/429 for a user-management rejection with a closed `code`
    # (usuarios-invitacion-y-borrado, D3). Unverified by mypy; pinned by
    # `test_user_management_error_maps_each_code_to_its_status_and_extensions`
    # (tests/unit/test_rfc7807_handlers.py).
    app.add_exception_handler(
        UserManagementError,
        _user_management_error_handler,  # type: ignore[arg-type]
    )
    # AI-service failures → 503 WITH CORS headers (run in ExceptionMiddleware, below CORS).
    # Registered BEFORE the Exception catch-all so the specific bases win by MRO.
    app.add_exception_handler(LLMError, _service_unavailable_handler)
    # streaming-e-hilo-de-conversacion D8: the server-side switch is off. A 503 with
    # its OWN `type`, so the client falls back to POST /query instead of retrying.
    app.add_exception_handler(StreamingDisabledError, _streaming_disabled_handler)  # type: ignore[arg-type]
    app.add_exception_handler(EmbeddingAdapterError, _service_unavailable_handler)
    app.add_exception_handler(Exception, _internal_error_handler)
