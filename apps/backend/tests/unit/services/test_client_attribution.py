"""Unit: the attribution guard (D9) and the alias consolidation (D10). Pure functions.

Spec: client-catalog-extraction
  §la-guarda-de-atribucion-solo-puede-quitar
  §consolidacion-de-alias-determinista-primero
Design: D9, D10.

THE GUARD CAN ONLY REMOVE. Every test below feeds items and asserts what is
dropped or neutralized; none can make the guard produce a client the LLM did
not offer, and ``test_the_guard_never_adds_an_item`` pins that as a property.
"""

from __future__ import annotations

import pytest

from mobeats_kb.application.services.client_attribution import (
    ExtractedClientItem,
    guard_attributions,
    resolve_attributions,
)

INPUT = (
    "Tekiio - Lopez Hermanos - BRD - Limite de credito\n"
    "Clientes/Restringido/Ripio/brd.pdf\n"
    "Contrato con Ripio para la conciliacion bancaria."
)


def _item(
    mention: str = "Ripio",
    evidence: str = "Contrato con Ripio para la conciliacion",
    location: str | None = "content",
    catalog_client_id: str | None = None,
    role: str | None = "main_subject",
) -> ExtractedClientItem:
    return ExtractedClientItem(
        mention=mention,
        evidence=evidence,
        location=location,
        catalog_client_id=catalog_client_id,
        role=role,
    )


def test_attribution_guard_drops_a_client_that_is_only_mentioned() -> None:
    # Checks 1-3 all pass: only the role can be what drops it.
    item = _item(role="mention")
    result = guard_attributions([item], extractor_input=INPUT, candidate_client_ids=())
    assert result.accepted == ()
    assert result.rejected == 1


@pytest.mark.parametrize("role", [None, "", "other", "Main_Subject", "main subject"])
def test_attribution_guard_drops_an_item_without_a_known_main_subject_role(
    role: str | None,
) -> None:
    # Fail closed: only the exact ``main_subject`` attributes a document to a client.
    item = _item(role=role)
    result = guard_attributions([item], extractor_input=INPUT, candidate_client_ids=())
    assert result.accepted == ()
    assert result.rejected == 1


def test_attribution_guard_keeps_only_the_main_subjects_of_a_mixed_list() -> None:
    main = _item(mention="Ripio", role="main_subject")
    passing = _item(
        mention="Lopez Hermanos", evidence="Tekiio - Lopez Hermanos - BRD", role="mention"
    )
    result = guard_attributions([passing, main], extractor_input=INPUT, candidate_client_ids=())
    assert [item.mention for item in result.accepted] == ["Ripio"]
    assert result.rejected == 1


def test_attribution_guard_rejects_evidence_absent_from_input() -> None:
    item = _item(mention="Acme Corp", evidence="contrato con Acme Corp")
    result = guard_attributions([item], extractor_input=INPUT, candidate_client_ids=())
    assert result.accepted == ()
    assert result.rejected == 1


def test_attribution_guard_rejects_mention_absent_from_evidence() -> None:
    # The evidence IS in the input; the mention is not in the evidence.
    item = _item(mention="Ripio", evidence="Tekiio - Lopez Hermanos - BRD")
    result = guard_attributions([item], extractor_input=INPUT, candidate_client_ids=())
    assert result.accepted == ()
    assert result.rejected == 1


@pytest.mark.parametrize(
    "mention",
    [
        "Tekiio",
        "Oracle NetSuite",
        "NetSuite",
        "Mobeats",
        "[Cliente]",
        "<cliente>",
        "XXX S.A.",
        "cliente",
    ],
)
def test_attribution_guard_rejects_denylisted_and_placeholder_mentions(mention: str) -> None:
    # Evidence is the mention itself, and the input carries it: checks 1 and 2 pass,
    # so only check 3 can be what rejects.
    text = f"Documento de {mention} para revision"
    item = _item(mention=mention, evidence=text)
    result = guard_attributions([item], extractor_input=text, candidate_client_ids=())
    assert result.accepted == ()
    assert result.rejected == 1


def test_attribution_guard_keeps_a_valid_item_and_counts_both_sides() -> None:
    good = _item()
    bad = _item(mention="Acme", evidence="Acme no esta")
    result = guard_attributions([good, bad], extractor_input=INPUT, candidate_client_ids=())
    assert [i.mention for i in result.accepted] == ["Ripio"]
    assert result.rejected == 1


def test_attribution_guard_ignores_a_catalog_id_outside_the_candidates() -> None:
    item = _item(catalog_client_id="not-a-candidate")
    result = guard_attributions([item], extractor_input=INPUT, candidate_client_ids=("c-1",))
    assert [i.mention for i in result.accepted] == ["Ripio"]  # kept as a mention ...
    assert result.accepted[0].catalog_client_id is None  # ... without the id
    [plan] = resolve_attributions(result.accepted, alias_index={})
    assert plan.client_id is None and plan.add_alias is True  # resolved as a NEW client


def test_attribution_guard_keeps_a_catalog_id_among_the_candidates() -> None:
    item = _item(catalog_client_id="c-1")
    result = guard_attributions([item], extractor_input=INPUT, candidate_client_ids=("c-1",))
    assert result.accepted[0].catalog_client_id == "c-1"


def test_attribution_guard_neutralizes_an_unknown_location_and_rejects_long_evidence() -> None:
    odd = _item(location="somewhere")
    long_evidence = "Ripio " + "x" * 300
    long = _item(evidence=long_evidence)
    result = guard_attributions(
        [odd, long],
        extractor_input=INPUT + long_evidence,
        candidate_client_ids=(),
    )
    assert [i.location for i in result.accepted] == [None]
    assert result.rejected == 1


def test_the_guard_never_adds_an_item() -> None:
    items = [_item(), _item(mention="Acme", evidence="Acme")]
    result = guard_attributions(items, extractor_input=INPUT, candidate_client_ids=())
    assert len(result.accepted) + result.rejected == len(items)
    assert set(result.accepted) <= set(items)  # only ever a subset (ids aside)


def test_existing_alias_wins_over_the_llm_catalog_choice() -> None:
    item = _item(mention="López Hermanos", evidence="Lopez Hermanos", catalog_client_id="C2")
    [plan] = resolve_attributions([item], alias_index={"lopez hermanos": "C1"})
    assert plan.client_id == "C1"
    assert plan.add_alias is False


def test_a_valid_catalog_id_adds_the_mention_as_an_alias_of_that_client() -> None:
    item = _item(mention="Ripio SA", catalog_client_id="C2")
    [plan] = resolve_attributions([item], alias_index={"lopez hermanos": "C1"})
    assert plan.client_id == "C2"
    assert plan.add_alias is True
    assert plan.mention_normalized == "ripio"


def test_without_alias_or_id_a_new_client_is_planned_with_the_mention_as_canonical() -> None:
    item = _item(mention="  Ripio S.A. ")
    [plan] = resolve_attributions([item], alias_index={})
    assert plan.client_id is None
    assert plan.canonical_name == "Ripio S.A."
    assert plan.add_alias is True


def test_two_items_for_the_same_client_collapse_to_one_link() -> None:
    items = [_item(mention="Ripio"), _item(mention="RIPIO S.A.")]
    plans = resolve_attributions(items, alias_index={})
    assert len(plans) == 1
    items2 = [_item(mention="Lopez"), _item(mention="López Hnos", catalog_client_id="C1")]
    plans2 = resolve_attributions(items2, alias_index={"lopez": "C1"})
    assert [p.client_id for p in plans2] == ["C1"]
