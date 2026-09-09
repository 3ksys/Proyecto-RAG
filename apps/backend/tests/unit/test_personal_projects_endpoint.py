"""Unit tests: the ``/personal-projects`` contract — no Docker, no container.

Spec: personal-projects
  §el-proyecto-es-estrictamente-personal-y-no-compartible
  §crear-proyecto-nace-personal-y-esta-gateado-por-permiso
  §el-orden-de-la-lista-viaja-en-la-respuesta

Precedent for this file's shape: ``tests/unit/test_conversations_endpoint.py``.

WHAT IS PROVEN HERE VERSUS IN THE INTEGRATION FILE
---------------------------------------------------
Here: the OpenAPI schema carries no sharing surface, the routes do NOT live
under ``/collections``, the response models cannot leak ``owner_user_id``/``org_id``,
and the create payload has exactly one required field. All of that is decidable
from the app object alone, so none of it can skip itself away when Docker is
down — which matters most for the sharing assertion, the one whose whole job is
to notice something that got ADDED.

There: real RLS, the real permission gate, real ordering, real cascade.
"""

from __future__ import annotations

from typing import Any

from fastapi.routing import APIRoute

from mobeats_kb.api.main import app

#: Words that would betray a sharing surface if any of them appeared in an
#: operation id, a path, or a field name under ``/personal-projects``. Deliberately
#: broader than the Spanish product vocabulary: the axis this capability must not
#: acquire is "somebody other than the owner", however it ends up spelled.
_SHARING_VOCABULARY = (
    "share",
    "shared",
    "compartir",
    "compartid",
    "recipient",
    "destinatario",
    "area",
    "level",
    "nivel",
    "owner",
    "user_id",
    "org_id",
    "collaborat",
    "invite",
    "member",
    "permission",
    "visibility",
    "public",
)

_PERSONAL_PREFIX = "/personal-projects"


def _personal_project_routes() -> list[APIRoute]:
    return [
        route
        for route in app.routes
        if isinstance(route, APIRoute) and route.path.startswith(_PERSONAL_PREFIX)
    ]


def _schema_leaf_names(schema: dict[str, Any], components: dict[str, Any]) -> set[str]:
    """Every property name reachable from ``schema``, following ``$ref`` once.

    Following refs matters: a sharing field would arrive nested inside a
    response model, not at the top level of the path item, so a scan that only
    read the operation object would miss exactly the thing it is looking for.
    """
    names: set[str] = set()
    seen: set[str] = set()

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            ref = node.get("$ref")
            if isinstance(ref, str):
                key = ref.rsplit("/", 1)[-1]
                if key not in seen:
                    seen.add(key)
                    walk(components.get(key, {}))
                return
            for key, value in node.items():
                if key == "properties" and isinstance(value, dict):
                    names.update(value.keys())
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(schema)
    return names


def test_openapi_has_no_project_sharing_surface() -> None:
    """Spec §Scenario: no existe endpoint ni campo de compartición de proyectos.

    Read off the GENERATED OpenAPI and not off the router source, because the
    schema is the contract a client actually sees: a field added to a Pydantic
    model that nobody remembered to document in the router would still show up
    here.

    NON-VACUITY FIRST. A loop over an empty route set passes while proving
    nothing — this repo has measured that class three times — so the number of
    ``/personal-projects`` operations is asserted to be non-zero before anything
    is checked about them.
    """
    schema = app.openapi()
    components = schema.get("components", {}).get("schemas", {})
    paths = {p: item for p, item in schema["paths"].items() if p.startswith(_PERSONAL_PREFIX)}

    assert paths, (
        "no /personal-projects operations in the OpenAPI schema — this test would pass "
        "vacuously and assert that a surface it never looked at is absent"
    )

    for path, item in paths.items():
        for method, operation in item.items():
            haystack = f"{path} {method} {operation.get('operationId', '')}".lower()
            for word in ("share", "compartir", "recipient", "destinatario", "invite"):
                assert word not in haystack, (
                    f"{method.upper()} {path} looks like a sharing operation ({word!r})"
                )
            fields = {n.lower() for n in _schema_leaf_names(operation, components)}
            offenders = {f for f in fields for w in _SHARING_VOCABULARY if w in f}
            assert not offenders, (
                f"{method.upper()} {path} exposes field(s) that could express sharing or "
                f"leak identity: {sorted(offenders)}. A personal project has no area, no "
                f"level and no recipient — there must be no VALUE a client can write to "
                f"share one."
            )


def test_personal_projects_do_not_live_under_the_collection_namespace() -> None:
    """``/collections/{collection_id}`` means COLLECTION, and it must keep meaning that.

    ``_resolve_collection_id`` reads that path segment and hands it to
    ``rbac.authorize(collection_id=...)``. A personal project mounted there
    would produce URLs that look legal and 403 systematically —
    ``GET /collections/{personal_id}/conversations`` being the obvious one — and
    the failure would be indistinguishable from a permissions problem.

    THIS TEST ALREADY EXISTED BEFORE ADR-040 rename-restante, asserting the
    same property against the OLD ``/projects`` prefix. Renaming only the
    prefix literal (``/projects`` -> ``/collections``) without ALSO adding the
    non-vacuity assertion on ``collection_routes`` would have been exactly the
    vacuous-guard trap this change's own brief warns about: after the route
    rename, a query for routes still starting with the OLD prefix returns an
    empty list, the ``for`` loop below iterates zero times, and the test stays
    green whether or not the property it claims to check is real. The
    ``assert collection_routes`` line is what turns that silent pass back into
    a real failure if the collection routes ever disappear or get renamed
    again out from under this test.

    The guard runs in BOTH directions on purpose: the personal routes must exist
    under their own prefix (non-vacuity again), and the collection routes must
    not have grown a personal-project operation.
    """
    personal = _personal_project_routes()
    assert personal, "the /personal-projects routes are missing entirely"

    collection_routes = [
        route
        for route in app.routes
        if isinstance(route, APIRoute) and route.path.startswith("/collections")
    ]
    assert collection_routes, (
        "no route starts with /collections — either the rename regressed, or this "
        "query itself is broken; either way the loop below would pass vacuously"
    )
    for route in collection_routes:
        assert "personal" not in route.path, (
            f"{route.path} mixes the personal grouping into the collection namespace"
        )
        assert "personal" not in (route.name or ""), (
            f"handler {route.name} is mounted under /collections but names the personal axis"
        )


def test_the_listing_projection_is_exactly_id_name_pinned_and_updated_at() -> None:
    """Spec §el-orden-de-la-lista-viaja-en-la-respuesta, and its converse.

    ``updated_at`` MUST be there — a list ordered by a field the client never
    receives is an order the client cannot reproduce, which the requirement says
    MUST NOT count as implemented. The repo has already shipped that exact bug
    once, with ``created_at DESC``.

    The projection is asserted as an EXACT set rather than by presence, because
    the other direction is a requirement too: no ``owner_user_id``, no
    ``org_id``, and no ``pinned_at`` — a timestamp on the pin would smuggle in
    the ordering rule §7.4 declares out of scope.
    """
    schema = app.openapi()
    components = schema["components"]["schemas"]
    list_operation = schema["paths"][_PERSONAL_PREFIX]["get"]
    ref = list_operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
    envelope = components[ref.rsplit("/", 1)[-1]]

    item_ref = envelope["properties"]["projects"]["items"]["$ref"]
    item = components[item_ref.rsplit("/", 1)[-1]]

    assert set(item["properties"]) == {"id", "name", "pinned", "updated_at"}


def test_creating_a_project_requires_only_a_name() -> None:
    """Spec §Scenario: crear un proyecto no ofrece opciones de compartido.

    UC-P1: *"Crear un proyecto MUST requerir únicamente un nombre y MUST NOT
    tener paso de configuración de compartido"*. The API half of that is a
    request body with exactly one property.
    """
    schema = app.openapi()
    components = schema["components"]["schemas"]
    body = schema["paths"][_PERSONAL_PREFIX]["post"]["requestBody"]
    ref = body["content"]["application/json"]["schema"]["$ref"]
    model = components[ref.rsplit("/", 1)[-1]]

    assert set(model["properties"]) == {"name"}
    assert model.get("required") == ["name"]
