"""Conversation title derivation — one pure function, no LLM (design Decision 11).

Precedent for the location: ``application/services/source_naming.py``, which
owns naming rules for the same reason.

WHY NOT THE LLM
---------------
Generating a label with the model adds cost, latency and a NEW failure mode to
the most expensive endpoint in the system, on a string the user can rename inline
in one click. The rule below is deterministic, total, and free.

WHY NOT INLINE IN THE ROUTER
----------------------------
Two reasons, and the second is the one that matters. First, a rule inline in a
handler has no unit test of its own — it can only be exercised through an HTTP
round trip with a database behind it. Second, ``CONVERSATION_TITLE_MAX_LEN``
needs exactly ONE owner: the router imports it to derive, and
``api/schemas/conversations.py`` imports it for the rename endpoint's
``max_length``. If the two disagreed, the server could derive a title the client
could never send back unchanged, and a 200 would become a 422 for no reason the
user could see.

WHY THE FALLBACK IS LOAD-BEARING AND NOT DEFENSIVE
--------------------------------------------------
``api/schemas/query.py`` declares ``question: str`` with NO ``min_length``, and
that module has no validator at all — checked against the tree, because an
earlier version of the spec asserted the opposite. So ``{"question": "   "}`` is
a 200 on the live endpoint today. ``conversations.title`` is ``text NOT NULL``
and the rename schema requires at least one character, so an empty derived title
would leave the two write paths disagreeing about what a valid title is. The
constant below is the only thing that prevents it. This change deliberately does
NOT add ``min_length`` to ``question``: that would turn a 200 into a 422 on a
live endpoint, which is a contract change belonging to its own delta.
"""

from __future__ import annotations

#: The one owner of the title length. Imported by the router (to derive) and by
#: ``api/schemas/conversations.py`` (for the rename ``max_length``), so a change
#: to the limit is a one-line change rather than a three-file hunt.
CONVERSATION_TITLE_MAX_LEN = 80

#: Appended ONLY when text was actually removed. A single character (U+2026), and
#: it counts INSIDE the bound: the text budget for a truncated title is
#: ``CONVERSATION_TITLE_MAX_LEN - len(_ELLIPSIS)``, so the returned title never
#: exceeds ``CONVERSATION_TITLE_MAX_LEN``. It used to be appended on top of a
#: full-length window, which returned ``CONVERSATION_TITLE_MAX_LEN + 1`` — a
#: title this server writes and its own rename endpoint then refuses with 422
#: (C2). One number, everywhere.
_ELLIPSIS = "…"

#: The ONLY user-visible copy this backend owns, and deliberately a module
#: constant: the UI layer (#2b-2) may prefer to render its own placeholder for a
#: conversation with no meaningful title, and a constant is what lets it do that
#: without this module changing. English, matching every other string in
#: ``apps/backend``.
CONVERSATION_TITLE_FALLBACK = "Untitled conversation"


def derive_title(question: str) -> str:
    """Derive a conversation title from its FIRST question. Total and deterministic.

    Rules, exactly as the spec fixes them:

    =====================================================  ========================
    Case                                                   Result
    =====================================================  ========================
    Whitespace-normalized question of length <= 80         The question, verbatim
    Longer than 80, with a word boundary inside 79         Cut at the LAST such
                                                           boundary, plus ``…``
    Longer than 80, first token already exceeds 79         Hard cut at 79, plus
                                                           ``…``
    Blank or whitespace only                               ``CONVERSATION_TITLE_
                                                           FALLBACK``
    =====================================================  ========================

    The ellipsis is added ONLY when something was removed: putting it on an
    untruncated title tells the reader the text continues when it does not.

    Internal whitespace is collapsed to single spaces. A question pasted out of a
    document arrives with newlines and runs of spaces in it; left alone they
    travel into a sidebar list item and they also make the length arithmetic
    disagree with what the reader sees.

    The function is IDEMPOTENT: feeding it its own output returns that output
    unchanged, ellipsis included and never doubled. Anything that re-derives — a
    retry, a backfill — depends on that.

    Args:
        question: The raw question string as it arrived from the client. No
            validation is assumed: it may be empty, whitespace only, or far
            longer than any title.

    Returns:
        A non-empty title of at most ``CONVERSATION_TITLE_MAX_LEN`` characters,
        ELLIPSIS INCLUDED. That is the same maximum
        ``RenameConversationRequest.title`` declares, which is the point: a
        derived title is always a title the rename endpoint accepts verbatim, so
        a prefilled rename form can send it back unchanged.
    """
    # `str.split()` with no argument splits on ANY run of whitespace — spaces,
    # tabs, newlines, and the Unicode separators too — which is both the
    # normalization and the collapse in one step.
    normalized = " ".join(question.split())
    if not normalized:
        return CONVERSATION_TITLE_FALLBACK

    if len(normalized) <= CONVERSATION_TITLE_MAX_LEN:
        return normalized

    # FIXVAL-001 — THE BRANCH THAT USED TO LIVE HERE IS GONE, AND WHY.
    #
    # An `if normalized.endswith(_ELLIPSIS)` branch returned an already-ellipsised
    # title verbatim when its head fitted in `CONVERSATION_TITLE_MAX_LEN`. Its
    # stated purpose was idempotence for the 81-character titles the pre-C2 version
    # of this function wrote. Two measurements killed it:
    #
    # 1. It reproduced the very defect C2 exists to fix. A question whose normalized
    #    form is exactly `CONVERSATION_TITLE_MAX_LEN + 1` and ends in U+2026 — what
    #    Word, Google Docs and macOS produce from three dots, so a paste reaches it —
    #    came back verbatim at 81 characters, which `RenameConversationRequest`
    #    answers 422 for. The server persisted a title its own endpoint refused.
    # 2. Tightening its bound instead of removing it makes it UNREACHABLE: a head
    #    within the text budget means a total within the bound, and that already
    #    left through the early return above. There was no third behaviour to keep.
    #
    # Idempotence survives without it, and is asserted: every derived title now
    # fits in `CONVERSATION_TITLE_MAX_LEN`, so re-deriving one leaves through the
    # early return untouched. A legacy 81-character row normalizes ONCE, to 80 —
    # which is the point, because at 81 it could never be renamed.

    # C2: the ellipsis is part of the RETURNED title, so the text budget is the
    # bound MINUS its length. Cutting at the bound and then appending gave
    # `CONVERSATION_TITLE_MAX_LEN + 1` characters — a title this server persists
    # and `RenameConversationRequest.title` (same maximum) then rejects with 422,
    # on a value the client got FROM the server. Fixed here rather than by
    # widening the schema, so 80 stays the single length in the derived title, the
    # rename schema and the spec instead of becoming two numbers a reader has to
    # reconcile. One lost character of a display string is immaterial; a row the
    # system can write and cannot validate is not.
    budget = CONVERSATION_TITLE_MAX_LEN - len(_ELLIPSIS)
    window = normalized[:budget]
    # The character that FOLLOWS the window decides whether the window already
    # ends on a boundary: if it is a space, `window` is a whole number of words
    # and nothing needs trimming. Safe to index: this line is only reached when
    # `len(normalized) > CONVERSATION_TITLE_MAX_LEN`, and `budget` is smaller.
    if normalized[budget] == " ":
        return window + _ELLIPSIS

    boundary = window.rfind(" ")
    if boundary <= 0:
        # No word boundary inside the window at all — the first token is longer
        # than the whole budget. A hard character cut is the only option; without
        # this branch the title would come back empty and the rename schema would
        # then refuse the very value the server derived.
        return window + _ELLIPSIS

    return window[:boundary] + _ELLIPSIS
