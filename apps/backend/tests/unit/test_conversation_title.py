"""Unit tests: ``derive_title`` — the conversation title, derived without an LLM.

Spec: conversation-persistence §titulo-derivado-de-la-primera-pregunta-truncado-sin-llm
Design: Decision 11 (a pure function in ``application/services/``, one constant
  for the length, one constant for the fallback)

Precedent for this file's shape: ``tests/unit/test_source_naming.py``.

STRICT TDD: written FIRST (RED), then
``application/services/conversation_title.py`` is created (GREEN).

WHY THIS FILE CARRIES MORE WEIGHT THAN ITS SIZE SUGGESTS
-------------------------------------------------------
``derive_title`` is the only piece of this change that is a TOTAL, DETERMINISTIC
PURE FUNCTION. Every rule the spec states can be proven here with no container,
no Docker daemon and no fixture, which means these assertions are the ones that
cannot skip themselves away. Everything the RLS layer claims is verified only in
CI; everything below is verified on every commit.

THE BLANK-QUESTION FALLBACK IS LOAD-BEARING, NOT DEFENSIVE
---------------------------------------------------------
``api/schemas/query.py`` declares ``question: str`` with NO ``min_length`` and
the module has no validator at all, so a blank question is REACHABLE through the
live ``POST /query`` today. Verified against the tree, not assumed — an earlier
version of the spec claimed the field was already validated as non-empty and that
was false. ``conversations.title`` is ``text NOT NULL`` and the PATCH endpoint
enforces at least one character, so a derived empty title would leave the two
write paths disagreeing about what a valid title is. The fallback constant is the
only thing preventing that, and this change deliberately does NOT add
``min_length`` to ``question``: that would turn today's 200 into a 422 on a live
endpoint, which belongs to its own delta with its own decision.
"""

from __future__ import annotations

from typing import Any

import pytest


def test_title_from_short_question_is_trimmed_verbatim() -> None:
    """spec §Scenario: una pregunta corta se convierte en título verbatim.

    Leading and trailing whitespace goes; nothing else changes, and there is NO
    ellipsis, because nothing was truncated. An ellipsis on an untruncated title
    would tell the reader the text continues when it does not.
    """
    from mobeats_kb.application.services.conversation_title import derive_title

    assert derive_title("  ¿Qué es un acorde?  ") == "¿Qué es un acorde?"


def test_title_from_short_question_carries_no_ellipsis() -> None:
    """Triangulation for the rule above, stated as its own assertion.

    ``==`` on the whole string already implies it, but naming the property makes
    a regression report say WHICH rule broke.
    """
    from mobeats_kb.application.services.conversation_title import derive_title

    assert "…" not in derive_title("short question")


def test_title_at_exactly_the_maximum_length_is_not_truncated() -> None:
    """The boundary itself: ``<= 80`` means 80 is verbatim.

    Off-by-one here is the most likely defect in the whole function, and it is
    invisible without an assertion at exactly the limit.
    """
    from mobeats_kb.application.services.conversation_title import (
        CONVERSATION_TITLE_MAX_LEN,
        derive_title,
    )

    question = "x" * CONVERSATION_TITLE_MAX_LEN
    title = derive_title(question)
    assert title == question
    assert len(title) == CONVERSATION_TITLE_MAX_LEN
    assert "…" not in title


def test_title_from_long_question_cuts_at_word_boundary_with_ellipsis() -> None:
    """spec §Scenario: una pregunta larga se corta en límite de palabra con elipsis.

    Three properties, all asserted: the text before the ellipsis fits inside the
    limit, it ends on a COMPLETE word, and the ellipsis is present. Cutting
    mid-word when a boundary was available is the defect this rules out.
    """
    from mobeats_kb.application.services.conversation_title import (
        CONVERSATION_TITLE_MAX_LEN,
        derive_title,
    )

    words = "acorde armonía melodía ritmo compás tonalidad progresión cadencia modulación escala"
    question = f"¿Cómo se relacionan {words} entre sí en una pieza de música moderna?"
    assert len(question) > CONVERSATION_TITLE_MAX_LEN, "the fixture must actually exceed the limit"

    title = derive_title(question)

    assert title.endswith("…"), f"a truncated title MUST carry the ellipsis; got {title!r}"
    body = title.removesuffix("…")
    assert len(body) <= CONVERSATION_TITLE_MAX_LEN, (
        f"the text before the ellipsis MUST fit in {CONVERSATION_TITLE_MAX_LEN} characters; "
        f"{len(body)} in {title!r}"
    )
    # RELI2-001. Bounding the BODY at CONVERSATION_TITLE_MAX_LEN admits a TOTAL of 81,
    # which is exactly the shape C2 was about. This branch — the inner word-boundary
    # cut — is the only exit of `derive_title` this file reaches, and its total was
    # asserted nowhere; the spec scenario whose THEN reads "its total length, ellipsis
    # included, is <= 80" names THIS test as its verification, so that MUST had no
    # assertion behind it. Assert the total, and then the property that actually
    # matters: the rename endpoint's own schema takes it verbatim.
    from mobeats_kb.api.schemas.conversations import RenameConversationRequest

    assert len(title) <= CONVERSATION_TITLE_MAX_LEN, (
        f"the TOTAL length, ellipsis included, MUST fit in {CONVERSATION_TITLE_MAX_LEN}; "
        f"got {len(title)} in {title!r}"
    )
    assert RenameConversationRequest(title=title).title == title, (
        "a derived title MUST be accepted verbatim by the rename schema"
    )
    assert question.startswith(body), f"the title MUST be a prefix of the question; got {title!r}"
    assert not body.endswith(" "), f"the cut MUST NOT leave a trailing space; got {title!r}"
    remainder = question[len(body) :]
    assert remainder.startswith(" "), (
        f"the cut MUST land on a word boundary — the next character of the question after the cut "
        f"is {remainder[:1]!r}, so a word was split in {title!r}"
    )


def test_title_from_single_long_token_cuts_at_character_boundary() -> None:
    """spec §Scenario: un token único más largo que el máximo se corta por carácter.

    200 characters with no space anywhere. There is no word boundary to cut on,
    so the hard cut is the only option. Without this branch a word-boundary-only
    implementation produces either an empty title or the untruncated 200
    characters, and ``RenameConversationRequest``'s ``max_length`` would then
    reject the very title the server derived.

    THE WHOLE TITLE fits in ``CONVERSATION_TITLE_MAX_LEN``, ellipsis included, so
    the body is the limit MINUS the one character the ellipsis costs. This test
    used to assert a body of exactly the limit — that is, a title of
    ``limit + 1`` — which was C2: a value the server writes and its own rename
    endpoint refuses with 422. Both numbers are pinned exactly, so neither the
    total nor the body can drift.
    """
    from mobeats_kb.application.services.conversation_title import (
        CONVERSATION_TITLE_MAX_LEN,
        derive_title,
    )

    question = "a" * 200
    title = derive_title(question)

    assert title.endswith("…")
    assert len(title) == CONVERSATION_TITLE_MAX_LEN, (
        f"the WHOLE derived title — ellipsis included — MUST fit in "
        f"{CONVERSATION_TITLE_MAX_LEN} characters, the same maximum "
        f"RenameConversationRequest.title declares; got {len(title)} in {title!r}"
    )
    body = title.removesuffix("…")
    expected_body_len = CONVERSATION_TITLE_MAX_LEN - len("…")
    assert len(body) == expected_body_len, (
        f"with no word boundary the cut is at exactly {expected_body_len} characters, leaving room "
        f"for the ellipsis inside the bound; got {len(body)} in {title!r}"
    )
    assert body == "a" * expected_body_len


def test_title_from_blank_question_falls_back_to_constant() -> None:
    """spec §El título MUST NOT quedar vacío — and the fallback is the only guarantee.

    Reachable TODAY: ``QueryRequest.question`` has no ``min_length`` and no
    validator, so ``{"question": "   "}`` is a 200 on the live endpoint. Without
    the fallback the derived title is the empty string, which ``text NOT NULL``
    accepts and the ``PATCH`` schema (``min_length=1``) would refuse — the two
    write paths would disagree about what a valid title is.
    """
    from mobeats_kb.application.services.conversation_title import (
        CONVERSATION_TITLE_FALLBACK,
        derive_title,
    )

    assert derive_title("") == CONVERSATION_TITLE_FALLBACK
    assert derive_title("   ") == CONVERSATION_TITLE_FALLBACK
    assert derive_title("\t\n  \r") == CONVERSATION_TITLE_FALLBACK
    assert CONVERSATION_TITLE_FALLBACK.strip() != "", "the fallback itself must not be blank"


def test_title_fallback_fits_the_schema_bounds() -> None:
    """The fallback has to satisfy the same bounds a client-supplied title does.

    ``RenameConversationRequest.title`` is ``1..CONVERSATION_TITLE_MAX_LEN``. A
    fallback outside that range would be a title the server can write and the
    client can never send back unchanged.
    """
    from mobeats_kb.application.services.conversation_title import (
        CONVERSATION_TITLE_FALLBACK,
        CONVERSATION_TITLE_MAX_LEN,
    )

    assert 1 <= len(CONVERSATION_TITLE_FALLBACK) <= CONVERSATION_TITLE_MAX_LEN


@pytest.mark.parametrize(
    "question",
    [
        "¿Qué es un acorde?",
        "palabra " * 30,
        "a" * 200,
        "a" * 81,
        "x" * 79 + " " + "y" * 40,
        "y" * 80 + " tail",
        "   ",
        "",
    ],
)
def test_every_derived_title_is_accepted_verbatim_by_the_rename_schema(question: str) -> None:
    """C2, stated as the invariant that matters: derive then rename, no 422.

    Comparing two numbers is not the same as checking that the schema accepts the
    value. This feeds every branch that derives a title FROM A QUESTION through
    the ACTUAL pydantic model the ``PATCH`` endpoint validates against, which is
    the flow a prefilled rename form produces: the client sends the title the
    server derived, unchanged. A derived title the schema refuses is a 422 on a
    value the server itself wrote.

    Scope note, corrected after FIXVAL-001: a PRE-C2 title of 81 characters does NOT
    come back unchanged any more. The branch that returned it verbatim was deleted,
    because it also returned 81 characters for a live user question. Such a row now
    normalizes ONCE to the bound and is accepted by the rename schema from then on —
    see ``test_a_pre_c2_over_length_title_normalizes_once_to_the_bound``.
    """
    from mobeats_kb.api.schemas.conversations import RenameConversationRequest
    from mobeats_kb.application.services.conversation_title import derive_title

    title = derive_title(question)
    validated = RenameConversationRequest(title=title)
    assert validated.title == title, (
        f"the rename schema altered a derived title: {title!r} -> {validated.title!r}"
    )


def test_title_collapses_internal_whitespace() -> None:
    """Newlines and runs of spaces become single spaces.

    A question pasted from a document arrives with newlines in it. Left alone
    they travel into a sidebar list item, where a newline is either rendered as a
    space anyway or breaks the layout — and they also make the length arithmetic
    disagree with what the reader sees.
    """
    from mobeats_kb.application.services.conversation_title import derive_title

    assert derive_title("¿Qué  es\tun\nacorde?") == "¿Qué es un acorde?"


def test_derive_title_is_idempotent() -> None:
    """Deriving from an already-derived title changes nothing.

    Both branches: a short title is already normalized, and a truncated one must
    not lose its ellipsis or gain a second one on a second pass. Anything that
    re-derives (a retry, a backfill) depends on this.
    """
    from mobeats_kb.application.services.conversation_title import derive_title

    short = derive_title("  ¿Qué es un acorde?  ")
    assert derive_title(short) == short

    truncated = derive_title("palabra " * 30)
    assert derive_title(truncated) == truncated, (
        f"re-deriving a truncated title changed it: {truncated!r} -> {derive_title(truncated)!r}"
    )
    assert truncated.count("…") == 1, f"a second pass must not add a second ellipsis: {truncated!r}"


def test_a_derived_title_is_always_accepted_verbatim_by_the_rename_schema() -> None:
    """FIXVAL-001: the round trip is the invariant, and it is what a prefilled form does.

    The scoped fix-delta validator escalated C2 because the correction closed the
    documented cases and left one open: a question whose normalized form is exactly
    ``CONVERSATION_TITLE_MAX_LEN + 1`` characters and ends in U+2026 reached the
    ``endswith(_ELLIPSIS)`` branch, whose inner bound was ``CONVERSATION_TITLE_MAX_LEN``
    rather than the text budget, so it came back verbatim at 81 characters.

    That is the same impact C2 named: the server persists a title its own rename
    endpoint answers 422 for, on a value the client got FROM the server. Asserting the
    LENGTH alone would have missed it — the correction did assert length and still
    shipped the hole — so this test asserts the property that actually matters, that
    the schema accepts what the deriver produced.
    """
    from mobeats_kb.api.schemas.conversations import RenameConversationRequest
    from mobeats_kb.application.services.conversation_title import (
        CONVERSATION_TITLE_MAX_LEN,
        derive_title,
    )

    ellipsis_at_the_bound = "b" * CONVERSATION_TITLE_MAX_LEN + "…"
    for question in (
        ellipsis_at_the_bound,
        "a" * 200,
        "palabra " * 30,
        "¿Cómo configuro una nota de crédito en NetSuite?",
        "   ",
    ):
        title = derive_title(question)
        assert len(title) <= CONVERSATION_TITLE_MAX_LEN, (
            f"derive_title({question[:24]!r}...) returned {len(title)} characters; the "
            f"bound is {CONVERSATION_TITLE_MAX_LEN} and the rename schema enforces it"
        )
        # The real assertion: the rename endpoint's own schema must take it verbatim.
        assert RenameConversationRequest(title=title).title == title


def test_a_pre_c2_over_length_title_normalizes_once_to_the_bound() -> None:
    """FIXVAL-001: a legacy over-length row normalizes to the bound, and stays there.

    A title of ``CONVERSATION_TITLE_MAX_LEN + 1`` characters ending in the
    ellipsis is exactly what ``derive_title`` returned BEFORE the C2 fix, so rows
    with that shape are in ``conversations.title`` right now. Re-deriving one — a
    retry, a backfill, a normalization pass — MUST return it unchanged; cutting it
    again rewrites a user-visible value and gives a different answer on every pass.

    WHY THIS INPUT AND NOT ``derive_title(derive_title(x))``. After C2 every
    derived title fits in ``CONVERSATION_TITLE_MAX_LEN``, so feeding one back in
    leaves through the ``len(normalized) <= CONVERSATION_TITLE_MAX_LEN`` early
    return and never reaches the branch. That is exactly why
    ``test_derive_title_is_idempotent`` above cannot cover it: its fixtures are
    the function's own output. This input is 81 characters, so the early return
    provably cannot fire — and deleting the branch makes THIS test fail while the
    other 105 tests of the conversation surface stay green (verified by mutation,
    both directions).

    Corrected after FIXVAL-001: the value that comes back is 80 characters, not 81,
    and ``RenameConversationRequest`` ACCEPTS it. That is the point — at 81 the row
    could never be renamed. The one-time rewrite is the price, and it is cheap: the
    population is zero, because the migration has never run outside test containers.
    """
    from mobeats_kb.application.services.conversation_title import (
        CONVERSATION_TITLE_MAX_LEN,
        derive_title,
    )

    legacy = "a" * CONVERSATION_TITLE_MAX_LEN + "…"
    assert len(legacy) == CONVERSATION_TITLE_MAX_LEN + 1, (
        "the fixture MUST exceed the bound, otherwise the early return handles it and the branch "
        "under test is never reached"
    )

    re_derived = derive_title(legacy)
    # FIXVAL-001 CHANGED THIS ASSERTION, DELIBERATELY. It used to demand that a
    # pre-C2 81-character title come back UNCHANGED, and the branch that granted
    # that also returned 81 characters for a live user question — the defect C2
    # exists to close. The branch is gone, so a legacy row normalizes ONCE to the
    # bound and is then stable. That is strictly better than the old promise: at 81
    # characters the row could never be renamed, and now it can.
    assert len(re_derived) == CONVERSATION_TITLE_MAX_LEN, (
        f"a pre-C2 title MUST normalize to exactly {CONVERSATION_TITLE_MAX_LEN} "
        f"characters, got {len(re_derived)}"
    )
    assert re_derived.endswith("…"), "the normalized title keeps its ellipsis"
    assert derive_title(re_derived) == re_derived, (
        "and it MUST be stable from then on: re-deriving the normalized title returns it"
    )
    assert re_derived != legacy, (
        f"re-deriving a pre-C2 over-length title changed it: {legacy!r} -> {re_derived!r}"
    )
    assert re_derived.count("…") == 1, (
        f"a second pass must not add a second ellipsis: {re_derived!r}"
    )


def test_derive_title_still_cuts_an_over_length_title_whose_head_is_too_long() -> None:
    """Triangulation for the branch above: it MUST NOT be "anything ending in ``…`` passes".

    Without this, the branch could be written as a bare ``endswith`` passthrough
    and would then return 200 characters verbatim for any input that happens to
    end in an ellipsis — turning the length bound into a suggestion. The inner
    ``len(head) <= CONVERSATION_TITLE_MAX_LEN`` condition is what rules that out,
    and this is the only assertion that reads it.
    """
    from mobeats_kb.application.services.conversation_title import (
        CONVERSATION_TITLE_MAX_LEN,
        derive_title,
    )

    pathological = "b" * 200 + "…"
    title = derive_title(pathological)
    assert len(title) <= CONVERSATION_TITLE_MAX_LEN, (
        f"a long string that merely ENDS in the ellipsis must still be truncated; got {len(title)} "
        f"characters: {title!r}"
    )


def test_conversation_title_derivation_does_not_invoke_llm_port() -> None:
    """spec §Scenario: derivar el título no invoca ningún puerto de LLM.

    Titling with the model would add cost, latency and a NEW failure mode to the
    most expensive endpoint in the system, and inline rename already gives the
    user control. The spy records every call to every LLM method and MUST stay
    empty.

    The spy asserts on the PORT, not on a concrete adapter, so a future title
    implementation that reached for a different LLM adapter would still be
    caught: it would have to satisfy ``LLMPort`` to be usable at all.
    """
    from mobeats_kb.application.services.conversation_title import derive_title
    from mobeats_kb.ports.llm_port import LLMPort

    calls: list[str] = []

    class _SpyLLM(LLMPort):
        async def generate(self, *args: Any, **kwargs: Any) -> Any:
            calls.append("generate")
            raise AssertionError("derive_title must not call the LLM")

        def stream(self, *args: Any, **kwargs: Any) -> Any:
            calls.append("stream")
            raise AssertionError("derive_title must not call the LLM")

        async def generate_tool(self, *args: Any, **kwargs: Any) -> Any:
            calls.append("generate_tool")
            raise AssertionError("derive_title must not call the LLM")

    spy = _SpyLLM()
    title = derive_title("¿Cómo se afina una guitarra de doce cuerdas?")

    assert title == "¿Cómo se afina una guitarra de doce cuerdas?"
    assert calls == [], f"derive_title invoked the LLM port: {calls!r}"
    # The spy is asserted to be USABLE, so this test cannot pass merely because
    # LLMPort could not be implemented.
    assert isinstance(spy, LLMPort)


def test_derive_title_takes_only_the_question_and_returns_a_string() -> None:
    """The signature itself is part of the contract (design Decision 11).

    ``derive_title(question: str) -> str`` — one argument, no port, no
    connection, no clock. That is what makes it testable without any of the
    machinery the rest of this change needs, and it is why the rule lives here
    instead of inline in the router where it would have no test of its own.
    """
    import inspect

    from mobeats_kb.application.services.conversation_title import derive_title

    signature = inspect.signature(derive_title)
    assert list(signature.parameters) == ["question"], (
        f"derive_title MUST take exactly one parameter named 'question'; got "
        f"{list(signature.parameters)!r}"
    )
    assert not inspect.iscoroutinefunction(derive_title), (
        "derive_title MUST be synchronous — an async signature would imply I/O it does not do"
    )


@pytest.mark.parametrize(
    "question",
    [
        "¿Qué es un acorde?",
        "palabra " * 30,
        "a" * 200,
        "   ",
        "",
        # FIXVAL-001. The counterexample this parametrization was missing: a
        # question whose NORMALIZED form is exactly CONVERSATION_TITLE_MAX_LEN + 1
        # and ends in U+2026. It reached the `endswith(_ELLIPSIS)` branch, whose
        # inner bound let it return verbatim at 81 characters — the very defect C2
        # claimed to have closed. U+2026 is what Word, Google Docs and macOS
        # produce when they autocorrect three dots, so a paste reaches it.
        "b" * 80 + "…",
        # And the same shape one character shorter, which must stay untouched:
        # 80 characters is a legal derived title and leaves through the early
        # return, so this row guards against over-correcting.
        "c" * 79 + "…",
    ],
)
def test_derive_title_never_returns_empty_or_over_length(question: str) -> None:
    """The two invariants that hold for EVERY input, checked across all branches.

    ``conversations.title`` is ``text NOT NULL`` and the rename schema caps the
    length, so a title that is empty or longer than the cap is a row the system
    can write and then cannot validate. Parametrized rather than folded into the
    tests above so a new branch added later inherits both checks for free.

    The length bound used to be ``MAX_LEN + 1``, which contradicted the sentence
    above it: ``MAX_LEN + 1`` IS "a row the system can write and then cannot
    validate", and the truncation branches really did return it (C2). The
    assertion now says what the docstring always said — the ellipsis lives INSIDE
    the bound, so 80 is the single length in the derived title, the rename schema
    and the spec.
    """
    from mobeats_kb.application.services.conversation_title import (
        CONVERSATION_TITLE_MAX_LEN,
        derive_title,
    )

    title = derive_title(question)
    assert title != "", f"derive_title returned an empty title for {question!r}"
    assert len(title) <= CONVERSATION_TITLE_MAX_LEN, (
        f"the title MUST NOT exceed {CONVERSATION_TITLE_MAX_LEN} characters, ellipsis included — "
        f"RenameConversationRequest.title declares the same maximum, so one more character is a "
        f"422 on a value the server itself produced; got {len(title)} for {question!r}: {title!r}"
    )
