"""Unit tests: permission resolution — three scope levels, most-specific-wins.

Spec: identity-provisioning
  §resolucion-de-permisos-a-tres-niveles-mas-especifico-gana

Pure function, no I/O, no container — see
``application/services/permission_resolution.py`` for the rule.

MUTATION TARGET (task 2.1/2.8): flipping the specificity comparison to
"most permissive wins" MUST kill
``test_collection_scope_wins_over_org_scope_even_if_less_permissive`` — that
is the whole point of the test, not incidental coverage.
"""

from __future__ import annotations

from mobeats_kb.application.services.permission_resolution import (
    Grant,
    resolve_effective_grants,
)

ORG_ADMIN = "org_admin"
VIEWER = "viewer"
ANALYST = "analyst"


def test_collection_scope_wins_over_org_scope_even_if_less_permissive() -> None:
    """A collection-scoped `viewer` grant degrades an org-scoped `org_admin`."""
    grants = (
        Grant(scope_type="org", scope_id=None, role=ORG_ADMIN),
        Grant(scope_type="collection", scope_id="c1", role=VIEWER),
    )
    resolved = resolve_effective_grants(
        grants=grants, areas={}, all_collection_ids=("c1", "c2", "c3")
    )
    assert resolved["c1"] == VIEWER, (
        "the MORE SPECIFIC grant (collection) MUST win over the org grant, even "
        "though org_admin is the more permissive role — specificity decides, not "
        "permissiveness"
    )
    # The org grant still covers the collections nothing more specific touches.
    assert resolved["c2"] == ORG_ADMIN
    assert resolved["c3"] == ORG_ADMIN


def test_area_grant_expands_to_its_collections() -> None:
    """An area grant expands to every collection that area contains."""
    grants = (Grant(scope_type="area", scope_id="area-1", role=ANALYST),)
    areas = {"area-1": ("c1", "c2")}
    resolved = resolve_effective_grants(grants=grants, areas=areas, all_collection_ids=())
    assert resolved == {"c1": ANALYST, "c2": ANALYST}


def test_area_grant_for_area_with_no_collections_resolves_to_empty_set() -> None:
    """An area grant for an area with NO collections expands to nothing — not an error.

    ``areas.get(scope_id, ())`` MUST return the empty tuple, not raise and not
    fall back to every collection in the org — an area that owns zero
    collections grants zero access, silently (design.md §2 Paso 1; task 6.1).
    """
    grants = (Grant(scope_type="area", scope_id="area-empty", role=ANALYST),)
    resolved = resolve_effective_grants(
        grants=grants, areas={}, all_collection_ids=("c1", "c2", "c3")
    )
    assert resolved == {}, (
        "an area grant for an area absent from the `areas` mapping (no collections) "
        "must resolve to an empty set, never to every org collection and never a crash"
    )


def test_org_grant_covers_all_org_collections_when_no_more_specific_grant() -> None:
    """A lone org grant covers every collection in the org."""
    grants = (Grant(scope_type="org", scope_id=None, role=VIEWER),)
    resolved = resolve_effective_grants(
        grants=grants, areas={}, all_collection_ids=("c1", "c2", "c3")
    )
    assert resolved == {"c1": VIEWER, "c2": VIEWER, "c3": VIEWER}


def test_area_scope_wins_over_org_scope_but_loses_to_collection_scope() -> None:
    """Middle specificity: area beats org, collection beats area — same collection."""
    grants = (
        Grant(scope_type="org", scope_id=None, role=ORG_ADMIN),
        Grant(scope_type="area", scope_id="area-1", role=ANALYST),
        Grant(scope_type="collection", scope_id="c2", role=VIEWER),
    )
    areas = {"area-1": ("c1", "c2")}
    resolved = resolve_effective_grants(
        grants=grants, areas=areas, all_collection_ids=("c1", "c2", "c3")
    )
    assert resolved["c1"] == ANALYST  # area beats org
    assert resolved["c2"] == VIEWER  # collection beats area beats org
    assert resolved["c3"] == ORG_ADMIN  # only org reaches it


def test_unknown_scope_type_is_ignored_defensively() -> None:
    """A grant with an unrecognized scope_type never crashes and never expands."""
    grants = (Grant(scope_type="bogus", scope_id="whatever", role=ORG_ADMIN),)
    resolved = resolve_effective_grants(grants=grants, areas={}, all_collection_ids=("c1",))
    assert resolved == {}


def test_no_grants_resolves_to_empty() -> None:
    resolved = resolve_effective_grants(grants=(), areas={}, all_collection_ids=("c1", "c2"))
    assert resolved == {}
