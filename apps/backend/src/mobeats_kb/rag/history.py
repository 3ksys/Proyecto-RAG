"""Thread history as it enters a prompt (design D5).

The repository's history read, in the caller's T0, already decided WHICH turns a
follow-up may see: visible to the reader (D8), answered, last N, ascending. This
module only decides HOW they enter a prompt:

- each answer loses its citation markers, so the model cannot copy a citation to a
  source that is absent from this turn's ``sources``;
- each answer is truncated to ``answer_max_chars`` (characters, not tokens: there is
  no tokenizer in process, and a token figure would be invented);
- stripping happens BEFORE truncating, otherwise the cut could leave half a marker
  (``[source: a.p``) that no pattern recognises any more;
- a turn whose answer is EMPTY after that (only markers, or only whitespace) is
  skipped: it would become an empty ``assistant`` message, which Anthropic and
  Bedrock reject -- and since the turn stays in the thread, every later
  follow-up would fail the same way;
- each turn keeps its persisted provenance, which the generator adds to the
  follow-up's own (``history_provenance``). A skipped turn never reached the
  prompt, so its provenance does not count;
- each turn keeps the NAMES its answer cited (``cited_sources``), read from the
  persisted answer before stripping and truncating. Only the analyzer's quoted
  block carries them, so a follow-up rewrite can name the document a prior answer
  used; the generator's messages never do.

Nothing here fetches history: the caller hands it in through the state.

Hexagonal rule: MUST NOT import mobeats_kb.infrastructure or any vendor SDK.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence

from mobeats_kb.ports.conversation_repository_port import ConversationHistoryTurn
from mobeats_kb.rag.state import HistoryTurn

# Every marker form the chat renders as a citation (apps/frontend/lib/citations.ts):
# ``[source: X]`` / ``[source_url: X]`` and the legacy parenthesized
# ``(source: X)`` / ``(fuente: X)``, whose X may hold one level of balanced
# parentheses (``informe (1).pdf``). The leading whitespace goes with the marker.
# The named groups only CAPTURE the cited name: what the pattern matches, and so
# what stripping removes, is the same as without them.
_CITATION_MARKER = re.compile(
    r"\s*(?:"
    r"\[\s*source(?:_url)?\s*:\s*(?P<bracket>.*?)\s*\]"
    r"|\(\s*(?:source(?:_url)?|fuente)\s*:\s*(?P<paren>(?:[^()]|\([^()]*\))*?)\s*\)"
    r")",
    re.IGNORECASE,
)

# Bounds on what a prior answer can push into the analyzer prompt through its
# citations: the first N distinct names per turn, each cut to M characters.
CITED_SOURCES_MAX_PER_TURN = 10
CITED_SOURCE_MAX_CHARS = 200


def _prompt_answer(answer: str, max_chars: int) -> str:
    return _CITATION_MARKER.sub("", answer)[:max_chars]


def _cited_sources(answer: str) -> tuple[str, ...]:
    """The distinct names the answer cites, in first-appearance order, capped."""
    names: list[str] = []
    for match in _CITATION_MARKER.finditer(answer):
        raw = match.group("bracket")
        if raw is None:
            raw = match.group("paren")
        name = raw.strip()[:CITED_SOURCE_MAX_CHARS]
        if not name or name in names:
            continue
        names.append(name)
        if len(names) == CITED_SOURCES_MAX_PER_TURN:
            break
    return tuple(names)


def build_history(
    turns: Sequence[ConversationHistoryTurn], *, answer_max_chars: int
) -> list[HistoryTurn]:
    """The prompt-ready history: same order, answers stripped then truncated, and
    every turn whose answer ends up empty or whitespace-only left out."""
    history: list[HistoryTurn] = []
    for turn in turns:
        answer = _prompt_answer(turn.answer, answer_max_chars)
        if not answer.strip():
            continue
        history.append(
            HistoryTurn(
                question=turn.question,
                answer=answer,
                source_collection_ids=tuple(turn.source_collection_ids),
                cited_sources=_cited_sources(turn.answer),
            )
        )
    return history


def history_provenance(history: Sequence[HistoryTurn]) -> frozenset[str]:
    """The collections whose content entered the prompt through the history (RISK-001).

    The model can restate a prior answer, so a follow-up's provenance is its own
    citations PLUS this set. Every turn here was D8-visible to the reader in T0, so
    the union never exceeds what the reader can read. Read with ``[...]``, not
    ``.get``: a history turn without its provenance is a bug, and a silent ``()``
    would be exactly the bypass this closes.
    """
    return frozenset(c for turn in history for c in turn["source_collection_ids"])


def history_chars(history: Sequence[HistoryTurn]) -> int:
    """Characters of questions and answers that entered the prompt (``rag.history.chars``)."""
    return sum(len(t["question"]) + len(t["answer"]) for t in history)


def history_messages(history: Sequence[HistoryTurn]) -> list[dict[str, str]]:
    """The history as alternating ``user``/``assistant`` messages, in order.

    Never a ``system`` message: prior answers are model output plus document text,
    i.e. data, and the grounding rules in ``system`` stay the only instructions.
    Never the turns' ``cited_sources`` either: the generator must not see a
    citation that is absent from this turn's sources.
    """
    messages: list[dict[str, str]] = []
    for turn in history:
        messages.append({"role": "user", "content": turn["question"]})
        messages.append({"role": "assistant", "content": turn["answer"]})
    return messages


HISTORY_OPEN_TAG = "<conversation_history>"
HISTORY_CLOSE_TAG = "</conversation_history>"


def history_block(history: Sequence[HistoryTurn]) -> str:
    """The history as ONE delimited, quoted data block (for the analyzer's user message).

    The turns are serialised as JSON and every ``<``/``>`` is escaped, so no prior
    answer can close the block early and have what follows read as being outside
    it: whatever a prior answer says stays quoted content. Each turn also lists
    the documents its answer cited (``cited_sources``), so a follow-up rewrite can
    name them.
    """
    payload = json.dumps(
        [
            {
                "question": t["question"],
                "answer": t["answer"],
                # ``.get``, unlike the provenance: a turn without the key only
                # loses the rewrite hint, which is the pre-#55742 behaviour.
                "cited_sources": list(t.get("cited_sources", ())),
            }
            for t in history
        ],
        ensure_ascii=False,
        indent=1,
    )
    escaped = payload.replace("<", r"\u003c").replace(">", r"\u003e")
    return f"{HISTORY_OPEN_TAG}\n{escaped}\n{HISTORY_CLOSE_TAG}"
