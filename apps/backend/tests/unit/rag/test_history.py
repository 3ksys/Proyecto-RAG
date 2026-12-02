"""Unit tests for rag/history.py — the thread history as it enters a prompt.

query-answering §el-historial-del-hilo-respeta-d8-y-saltea-turnos-fallidos: every
prior answer is truncated to ``history_answer_max_chars`` and loses its citation
markers BEFORE it reaches any prompt. Visibility (D8) is NOT decided here: the
repository's ``list_history`` already returned only visible, answered turns.
"""

from __future__ import annotations

from mobeats_kb.ports.conversation_repository_port import ConversationHistoryTurn

_X = "11111111-0000-0000-0000-00000000000a"
_Y = "11111111-0000-0000-0000-00000000000b"


def _turn(
    index: int, question: str, answer: str, provenance: tuple[str, ...] = ()
) -> ConversationHistoryTurn:
    return ConversationHistoryTurn(
        turn_index=index, question=question, answer=answer, source_collection_ids=provenance
    )


def test_history_answers_are_truncated_and_stripped_of_citation_markers() -> None:
    """A 5000-char answer citing ``[source: a.pdf]`` enters with <= 2000 chars, no marker."""
    from mobeats_kb.rag.history import build_history

    answer = "El alta tiene tres pasos [source: a.pdf]. " + "x" * 5000

    history = build_history([_turn(0, "¿cómo es el alta?", answer)], answer_max_chars=2000)

    assert len(history) == 1
    assert history[0]["question"] == "¿cómo es el alta?"
    assert len(history[0]["answer"]) <= 2000
    assert "[source: " not in history[0]["answer"]
    assert history[0]["answer"].startswith("El alta tiene tres pasos.")


def test_history_strips_every_marker_form_the_frontend_parses() -> None:
    """Bracket, ``source_url`` and legacy parenthesized forms all go: each would cite
    a source that is not in this turn's ``sources``."""
    from mobeats_kb.rag.history import build_history

    answer = (
        "Uno [source: a.pdf]. Dos [SOURCE_URL : b.md]. Tres (source: c.xlsx). "
        "Cuatro (fuente: informe (1).pdf). Cinco."
    )

    history = build_history([_turn(0, "q", answer)], answer_max_chars=2000)

    assert history == [
        {
            "question": "q",
            "answer": "Uno. Dos. Tres. Cuatro. Cinco.",
            "source_collection_ids": (),
            "cited_sources": ("a.pdf", "b.md", "c.xlsx", "informe (1).pdf"),
        }
    ]


def test_history_strips_markers_before_truncating() -> None:
    """Truncating first could cut a marker in half (``[source: a.p``) and leave a
    fragment the stripper no longer recognises."""
    from mobeats_kb.rag.history import build_history

    answer = "abcde [source: a-very-long-file-name.pdf] fin"

    history = build_history([_turn(0, "q", answer)], answer_max_chars=12)

    assert history == [
        {
            "question": "q",
            "answer": "abcde fin",
            "source_collection_ids": (),
            "cited_sources": ("a-very-long-file-name.pdf",),
        }
    ]


def test_history_truncation_limit_is_the_given_one_and_short_answers_are_untouched() -> None:
    """The limit is a parameter (tunable per org), not a constant of the module."""
    from mobeats_kb.rag.history import build_history

    turns = [_turn(0, "q1", "a" * 300), _turn(1, "q2", "corta")]

    history = build_history(turns, answer_max_chars=200)

    assert [len(t["answer"]) for t in history] == [200, 5]
    assert [t["question"] for t in history] == ["q1", "q2"]


def test_history_keeps_the_ascending_order_of_the_turns() -> None:
    from mobeats_kb.rag.history import build_history

    turns = [_turn(2, "q2", "a2"), _turn(3, "q3", "a3"), _turn(5, "q5", "a5")]

    history = build_history(turns, answer_max_chars=2000)

    assert history == [
        {"question": "q2", "answer": "a2", "source_collection_ids": (), "cited_sources": ()},
        {"question": "q3", "answer": "a3", "source_collection_ids": (), "cited_sources": ()},
        {"question": "q5", "answer": "a5", "source_collection_ids": (), "cited_sources": ()},
    ]


def test_history_chars_counts_questions_and_answers_after_truncation() -> None:
    """``rag.history.chars``: what actually entered the prompt, not what was stored."""
    from mobeats_kb.rag.history import build_history, history_chars

    history = build_history(
        [_turn(0, "abc", "x" * 50), _turn(1, "de", "y" * 5)], answer_max_chars=10
    )

    assert history_chars(history) == 3 + 10 + 2 + 5
    assert history_chars([]) == 0


def test_history_messages_alternate_user_and_assistant_in_order() -> None:
    from mobeats_kb.rag.history import history_messages

    messages = history_messages(
        [{"question": "q1", "answer": "a1"}, {"question": "q2", "answer": "a2"}]
    )

    assert messages == [
        {"role": "user", "content": "q1"},
        {"role": "assistant", "content": "a1"},
        {"role": "user", "content": "q2"},
        {"role": "assistant", "content": "a2"},
    ]
    assert history_messages([]) == []


def test_no_rag_module_fetches_history_itself() -> None:
    """D8 is decided ONCE, by ``list_history`` in the caller's T0: the graph only
    formats what it is handed in the state. A node that read history on its own
    would bypass the visibility predicate the caller applied, so no rag module may
    reference the repository's read methods or the repository port itself (the
    turn TYPE is the one allowed import, in rag/history.py)."""
    import pathlib

    import mobeats_kb.rag as rag_pkg

    root = pathlib.Path(rag_pkg.__file__).parent
    offenders = []
    for path in sorted(root.rglob("*.py")):
        source = path.read_text(encoding="utf-8")
        for needle in ("list_history", "ConversationRepository", "list_turns", "find_own"):
            if needle in source:
                offenders.append(f"{path.relative_to(root)}: {needle}")

    assert offenders == []


def test_history_carries_the_provenance_of_each_turn() -> None:
    """Each prompt-ready turn keeps the provenance it was persisted with (RISK-001):
    the generator adds it to the follow-up's own provenance."""
    from mobeats_kb.rag.history import build_history

    history = build_history(
        [_turn(0, "q0", "a0", (_X,)), _turn(1, "q1", "a1", (_X, _Y)), _turn(2, "q2", "a2")],
        answer_max_chars=2000,
    )

    assert [t.get("source_collection_ids") for t in history] == [(_X,), (_X, _Y), ()]


def test_history_skips_a_turn_whose_answer_is_empty_after_stripping_citations() -> None:
    """An answer made only of citation markers, or of whitespace, would enter the prompt
    as an EMPTY assistant message. Anthropic and Bedrock reject it, and since the turn
    stays in the thread, every later follow-up would fail the same way. The turn is
    skipped -- and so its provenance does not enter the follow-up's union either."""
    from mobeats_kb.rag.history import build_history

    turns = [
        _turn(0, "q0", "[source: a.pdf] [source: b.pdf]", (_X,)),
        _turn(1, "q1", "  \n\t ", (_X,)),
        _turn(2, "q2", "Tres pasos [source: c.pdf]", (_Y,)),
    ]

    history = build_history(turns, answer_max_chars=2000)

    assert history == [
        {
            "question": "q2",
            "answer": "Tres pasos",
            "source_collection_ids": (_Y,),
            "cited_sources": ("c.pdf",),
        }
    ]


def test_no_prompt_builder_carries_the_history_provenance() -> None:
    """The provenance rides in each turn for the generator's union, never into a
    prompt: neither the generator's messages nor the analyzer's quoted block
    contain the collection ids."""
    from mobeats_kb.rag.history import build_history, history_block, history_messages

    history = build_history([_turn(0, "q0", "a0", (_X, _Y))], answer_max_chars=2000)

    rendered = history_block(history) + repr(history_messages(history))
    assert _X not in rendered
    assert _Y not in rendered
    assert "source_collection_ids" not in rendered


# ---------------------------------------------------------------------------
# cited_sources (OpenProject #55742): the analyzer must learn WHICH documents a
# prior answer cited, or a follow-up is rewritten without naming them and
# retrieval over every collection returns unrelated chunks.
# ---------------------------------------------------------------------------


def test_history_extracts_cited_sources_from_every_marker_form() -> None:
    """Bracket, ``source_url`` and legacy parenthesized forms, including a name with
    one level of balanced parentheses, all yield their name -- and the stripped
    answer is exactly what it was before names were extracted."""
    from mobeats_kb.rag.history import build_history

    answer = (
        "Uno [source: a.pdf]. Dos [SOURCE_URL : b.md]. Tres (source: c.xlsx). "
        "Cuatro (fuente: informe (1).pdf). Cinco."
    )

    history = build_history([_turn(0, "q", answer)], answer_max_chars=2000)

    assert history[0]["cited_sources"] == ("a.pdf", "b.md", "c.xlsx", "informe (1).pdf")
    assert history[0]["answer"] == "Uno. Dos. Tres. Cuatro. Cinco."


def test_history_cited_sources_are_deduplicated_in_first_appearance_order() -> None:
    """A document cited several times (any form, any surrounding whitespace) appears
    once, where it first appeared; an empty marker contributes no name."""
    from mobeats_kb.rag.history import build_history

    answer = (
        "x [source: b.pdf] y [source: a.pdf] z [source:   b.pdf  ] "
        "w (fuente: a.pdf) v [source: ] fin"
    )

    history = build_history([_turn(0, "q", answer)], answer_max_chars=2000)

    assert history[0]["cited_sources"] == ("b.pdf", "a.pdf")


def test_history_cited_sources_are_capped_in_count_and_length() -> None:
    """At most ``CITED_SOURCES_MAX_PER_TURN`` names per turn (the first ones), each at
    most ``CITED_SOURCE_MAX_CHARS`` characters: a prior answer cannot inflate the
    analyzer prompt without bound."""
    from mobeats_kb.rag.history import (
        CITED_SOURCE_MAX_CHARS,
        CITED_SOURCES_MAX_PER_TURN,
        build_history,
    )

    assert CITED_SOURCES_MAX_PER_TURN == 10
    assert CITED_SOURCE_MAX_CHARS == 200
    long_name = "n" * 300
    names = [f"doc{i}.pdf" for i in range(12)]
    answer = f"Largo [source: {long_name}]. " + " ".join(f"[source: {n}]" for n in names)

    history = build_history([_turn(0, "q", answer + " fin")], answer_max_chars=2000)

    cited = history[0]["cited_sources"]
    assert len(cited) == 10
    assert cited[0] == "n" * 200
    assert cited[1:] == tuple(names[:9])


def test_history_cited_sources_come_from_the_untruncated_answer() -> None:
    """The names are read from the persisted answer BEFORE truncation: a citation
    past ``answer_max_chars`` still tells the analyzer which document was used."""
    from mobeats_kb.rag.history import build_history

    answer = "abc " + "x" * 50 + " [source: tardio.pdf]"

    history = build_history([_turn(0, "q", answer)], answer_max_chars=10)

    assert history[0]["answer"] == "abc " + "x" * 6
    assert history[0]["cited_sources"] == ("tardio.pdf",)


def test_history_block_carries_cited_sources_but_history_messages_never_do() -> None:
    """The analyzer's quoted block names the cited documents of each turn; the
    generator's messages never do -- the generator must not see a citation that is
    absent from the current turn's sources."""
    import json

    from mobeats_kb.rag.history import (
        HISTORY_CLOSE_TAG,
        HISTORY_OPEN_TAG,
        build_history,
        history_block,
        history_messages,
    )

    history = build_history(
        [
            _turn(0, "¿límite de crédito?", "Es 5000 [source: lopez-hermanos.pdf]."),
            _turn(1, "¿y el plazo?", "30 días (fuente: condiciones (2).pdf)."),
        ],
        answer_max_chars=2000,
    )

    block = history_block(history)
    payload = json.loads(block.removeprefix(HISTORY_OPEN_TAG).removesuffix(HISTORY_CLOSE_TAG))
    assert [t["cited_sources"] for t in payload] == [
        ["lopez-hermanos.pdf"],
        ["condiciones (2).pdf"],
    ]
    for message in history_messages(history):
        assert "lopez-hermanos" not in message["content"]
        assert "condiciones (2)" not in message["content"]
        assert "cited_sources" not in message["content"]
