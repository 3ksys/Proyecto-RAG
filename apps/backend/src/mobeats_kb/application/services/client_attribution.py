"""Attribution guard (D9) and alias consolidation (D10) — pure functions.

Spec: client-catalog-extraction
  §la-guarda-de-atribucion-solo-puede-quitar
  §solo-el-tema-principal-atribuye-un-documento-a-un-cliente
  §consolidacion-de-alias-determinista-primero

No I/O, no clock, no randomness: the same inputs give the same output, which is
what makes both mutation-testable.

THE GUARD CAN ONLY REMOVE
-------------------------
``guard_attributions`` returns a subset of what the LLM offered (an item may
also lose its ``catalog_client_id`` or have an unknown ``location`` blanked, but
no item is ever created). An item is REJECTED when:

0. its ``role`` is not exactly ``main_subject``. A client the document only
   mentions in passing (a status meeting, a report naming several companies) is
   not an attribution; a missing or unknown role fails closed the same way. This
   runs before alias resolution, so a mention can never create a catalog client;
 its normalized ``evidence`` is not a token sequence of the normalized input;
2. its normalized ``mention`` is not a token sequence of its normalized evidence;
3. its normalized mention is on the denylist, or it looks like a placeholder;
4. (extra, protects the DB CHECK, not in the spec) its evidence exceeds 300
   characters. An item that would make the whole write fail is dropped instead.

A ``catalog_client_id`` outside the candidates actually sent is IGNORED (the
item survives as a bare mention), so the LLM cannot point a link at a client it
was never shown.

CONSOLIDATION: DETERMINISTIC FIRST
----------------------------------
``resolve_attributions`` maps each surviving item to a plan: (1) its normalized
mention equals an existing alias -> that client, whatever the LLM said; (2) else
a valid ``catalog_client_id`` -> the mention becomes a new alias of that client;
(3) else a new client whose canonical name is the mention as written. Two items
that land on the same client collapse into one link (the link key is
``(source_id, client_id)``).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from mobeats_kb.domain.value_objects.client_name import (
    contains_token_sequence,
    normalize_client_name,
)

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping, Sequence

#: Mirrors ``CHECK (char_length(evidence) <= 300)`` on ``source_clients``.
EVIDENCE_MAX_LENGTH = 300

#: Mirrors the CHECK on ``source_clients.evidence_location``.
EVIDENCE_LOCATIONS = frozenset({"filename", "path", "content"})

#: Normalized mentions that are never a client (Tekiio, the vendor, Mobeats).
DENYLIST = frozenset({"tekiio", "oracle", "netsuite", "oracle netsuite", "mobeats"})

_PLACEHOLDER_CHARS = ("[", "<", "{")
_PLACEHOLDER_TEXT = "xxx"
_PLACEHOLDER_NAME = "cliente"

#: The only role that attributes a document to a client (check 0).
ROLE_MAIN_SUBJECT = "main_subject"


@dataclass(frozen=True)
class ExtractedClientItem:
    """One item as the LLM returned it (untrusted)."""

    mention: str
    evidence: str
    location: str | None = None
    catalog_client_id: str | None = None
    #: ``main_subject`` or ``mention``; anything else (including ``None``) is dropped.
    role: str | None = None


@dataclass(frozen=True)
class GuardResult:
    accepted: tuple[ExtractedClientItem, ...]
    rejected: int


@dataclass(frozen=True)
class ClientResolution:
    """What to do for one accepted item.

    ``client_id`` is the existing client, or ``None`` when a new one must be
    created. ``add_alias`` says whether ``mention`` must be registered as an alias.
    """

    mention: str
    mention_normalized: str
    evidence: str
    location: str | None
    client_id: str | None
    canonical_name: str
    add_alias: bool


def _looks_like_placeholder(mention: str, mention_normalized: str) -> bool:
    folded = mention.casefold()
    return (
        any(char in mention for char in _PLACEHOLDER_CHARS)
        or _PLACEHOLDER_TEXT in folded
        or mention_normalized == _PLACEHOLDER_NAME
    )


def guard_attributions(
    items: Sequence[ExtractedClientItem],
    *,
    extractor_input: str,
    candidate_client_ids: Collection[str],
) -> GuardResult:
    """Drop every item that is not verifiably a client present in the input."""
    normalized_input = normalize_client_name(extractor_input)
    candidates = frozenset(candidate_client_ids)
    accepted: list[ExtractedClientItem] = []
    rejected = 0
    for item in items:
        mention_normalized = normalize_client_name(item.mention)
        evidence_normalized = normalize_client_name(item.evidence)
        if (
            item.role != ROLE_MAIN_SUBJECT  # check 0: a passing mention is no attribution
            or len(item.evidence) > EVIDENCE_MAX_LENGTH
            or not contains_token_sequence(normalized_input, evidence_normalized)  # check 1
            or not contains_token_sequence(evidence_normalized, mention_normalized)  # check 2
            or mention_normalized in DENYLIST  # check 3
            or _looks_like_placeholder(item.mention, mention_normalized)
        ):
            rejected += 1
            continue
        catalog_id = item.catalog_client_id if item.catalog_client_id in candidates else None
        location = item.location if item.location in EVIDENCE_LOCATIONS else None
        accepted.append(replace(item, catalog_client_id=catalog_id, location=location))
    return GuardResult(accepted=tuple(accepted), rejected=rejected)


def resolve_attributions(
    items: Sequence[ExtractedClientItem],
    *,
    alias_index: Mapping[str, str],
) -> tuple[ClientResolution, ...]:
    """Resolve each guarded item to a client, deterministic alias first.

    ``alias_index`` maps a normalized alias to the id of the client that owns it.
    The result keeps the order of the first appearance and has one entry per
    resulting client (or per normalized new mention).
    """
    plans: list[ClientResolution] = []
    seen_clients: set[str] = set()
    seen_new: set[str] = set()
    for item in items:
        normalized = normalize_client_name(item.mention)
        existing = alias_index.get(normalized)
        if existing is not None:
            client_id, add_alias = existing, False
        elif item.catalog_client_id is not None:
            client_id, add_alias = item.catalog_client_id, True
        else:
            client_id, add_alias = None, True
        if client_id is not None:
            if client_id in seen_clients:
                continue
            seen_clients.add(client_id)
        else:
            if normalized in seen_new:
                continue
            seen_new.add(normalized)
        plans.append(
            ClientResolution(
                mention=item.mention,
                mention_normalized=normalized,
                evidence=item.evidence,
                location=item.location,
                client_id=client_id,
                canonical_name=item.mention.strip(),
                add_alias=add_alias,
            )
        )
    return tuple(plans)
