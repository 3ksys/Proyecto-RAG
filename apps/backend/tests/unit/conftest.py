"""Shared fixtures for tests/unit (see tests/conftest.py for suite-wide ones).

BGE tokenizer perf fixtures
---------------------------
``BgeTokenCounter()`` loads a real ``tokenizer.json`` in ``__init__``
(~0.7s per instance). ``test_bge_token_counter.py`` and
``test_chunking_service_bge.py`` together construct it well over a dozen
times; most of those tests only USE the tokenizer to count/chunk text and
gain nothing from a fresh instance each time.

``bge_token_counter`` below is a single session-scoped instance for exactly
that "uses the tokenizer" category. It must NOT be used by any test that
verifies tokenizer LOADING or ROUTING behaviour — those tests exist to prove
``__init__`` loads exactly once, that a local file path routes to
``from_file`` (not ``from_pretrained``), or that the branch taken is logged;
sharing the instance there would make the test pass regardless of whether
that behaviour still holds. Concretely, keep constructing a fresh
``BgeTokenCounter()`` in:
``TestBgeTokenCounterSingleLoad``, ``TestBgeTokenCounterLocalPathRouting``,
and ``TestBgeTokenCounterBranchLogging`` (all in test_bge_token_counter.py).
"""

from __future__ import annotations

import pytest

from mobeats_kb.infrastructure.tokenizers.bge_token_counter import BgeTokenCounter


@pytest.fixture(scope="session")
def bge_token_counter() -> BgeTokenCounter:
    """One BgeTokenCounter (default hub-id) shared by tests that only count/chunk.

    Do NOT use this fixture in a test that verifies tokenizer loading, local-path
    routing, or branch logging — those must construct their own instance to
    remain meaningful (see module docstring).
    """
    return BgeTokenCounter()


@pytest.fixture(scope="session")
def bge_512_exact_text(bge_token_counter: BgeTokenCounter) -> str:
    """A text of exactly 512 real BGE-m3 tokens, computed once per session.

    Finds the repetition count of the word "word" that yields exactly 512
    tokens via binary search (token count is monotonic non-decreasing in the
    number of repetitions). The tokenizer is pinned (loaded from a baked-in
    tokenizer.json), so the result is deterministic across runs of the same
    image — but the value is intentionally NOT hardcoded: if the pinned
    tokenizer ever changed, a hardcoded literal would silently lie, whereas
    this fixture recomputes and fails loudly instead.
    """
    lo, hi = 1, 600
    while lo < hi:
        mid = (lo + hi + 1) // 2
        count = bge_token_counter.count(" ".join(["word"] * mid))
        if count <= 512:
            lo = mid
        else:
            hi = mid - 1
    text = " ".join(["word"] * lo)
    actual = bge_token_counter.count(text)
    assert actual == 512, (
        f"Could not construct a 512-exact-token text out of 'word' repetitions "
        f"(closest: {actual} tokens at {lo} repetitions). The pinned tokenizer "
        f"must have changed — this must fail, not skip."
    )
    return text
