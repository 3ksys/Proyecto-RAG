"""Shared JSON attack-corpus builders (ingest-json-source-type review Unit 6).

Unifies constructors previously triplicated, with DIVERGENT parameters, across
``test_json_parser.py``, ``test_json_memory_ceiling.py``, and
``test_json_time_ceiling.py`` — ``key_size`` 84_000/80_000/80_000, fanout
20/1_000/296_000, and ``8_388_608`` hardcoded independently in three modules.
That drift is the exact mechanism that let a correct fixture live in one
module behind an ``except ParseError: pass`` while another test's docstring
claimed the case was covered elsewhere.

Every builder takes its cap/scale as an EXPLICIT parameter — no module here
imports ``Settings`` or hardcodes a cap. Callers derive the cap from
``get_settings().json_max_input_bytes`` themselves (at MODULE import time,
before any test's ``monkeypatch.setenv`` has run), so the corpus tracks
whatever value ships instead of a stale copy.
"""

from __future__ import annotations

KEY_SIZE_LARGE = 80_000  # bytes per key, deep-nesting-large-keys shape
DEPTH_100 = 100  # matches json_max_depth's shipped default


def array_of_at_least(item: bytes, min_bytes: int) -> bytes:
    """``[item,item,...,item]`` sized at LEAST ``min_bytes`` — built via bytes
    multiplication and one join, never ``json.dumps`` of a materialized
    Python list (design.md D7: that construction alone took >600s for a
    large corpus)."""
    n = min_bytes // (len(item) + 1) + 1000
    body = (item + b",") * n
    return b"[" + body[:-1] + b"]"


def array_of_at_most(item: bytes, max_bytes: int) -> bytes:
    """``[item,item,...,item]`` sized as close to (but never over) ``max_bytes``."""
    n = max_bytes // (len(item) + 1)
    while True:
        body = (item + b",") * n
        raw = b"[" + body[:-1] + b"]"
        if len(raw) <= max_bytes:
            return raw
        n -= 1


def deep_nested_large_keys(*, key_size: int = KEY_SIZE_LARGE, depth: int = DEPTH_100) -> bytes:
    """``{"<key>": {"<key>": ... 1 ...}}``, ``depth`` container levels, one leaf."""
    single_open = b'{"' + b"k" * key_size + b'": '
    return single_open * depth + b"1" + b"}" * depth


def deep_nested_large_keys_at_most(*, depth: int, max_bytes: int) -> bytes:
    """``deep_nested_large_keys`` with the per-level key size SOLVED so the
    total stays as close to (but never over) ``max_bytes`` — used where the
    fixture must reach an AT-CAP scale regardless of what the cap is (rather
    than the fixed ``KEY_SIZE_LARGE`` used to build an OVERSIZED fixture)."""
    key_size = max(max_bytes // depth - 6, 1)
    while True:
        raw = deep_nested_large_keys(key_size=key_size, depth=depth)
        if len(raw) <= max_bytes:
            return raw
        key_size -= 1


def giant_benign_string(*, max_bytes: int) -> bytes:
    """``{"body": "<string>"}`` sized as close to (but never over) ``max_bytes`` —
    the false-positive guard: one large, cheap-to-render string leaf."""
    overhead = len(b'{"body": ""}')
    size = max(max_bytes - overhead, 0)
    return b'{"body": "' + b"a" * size + b'"}'


def empty_container_fanout(*, outer_key_bytes: int, sibling_count: int) -> bytes:
    """``{"<key>": {"0": {}, "1": {}, ...}}`` — design.md D7's shape: zero
    leaves, zero output bytes, every ``child_prefix`` still constructed."""
    outer_key = "k" * outer_key_bytes
    siblings = ",".join(f'"{i}":{{}}' for i in range(sibling_count))
    return ('{"' + outer_key + '": {' + siblings + "}}").encode()


def empty_container_fanout_at_most(*, outer_key_bytes: int, max_bytes: int) -> bytes:
    """``empty_container_fanout`` with ``sibling_count`` SOLVED (binary
    search) so the total stays as close to (but never over) ``max_bytes`` —
    used where the fixture must reach a design-scale fanout regardless of
    what the input cap is (rather than a fixed sibling count picked against
    one specific cap value, which silently becomes an OVERSIZED fixture the
    moment the cap shrinks — review Unit 6: exactly what happened to the
    time-ceiling regression pin when review Unit 1 lowered
    json_max_input_bytes)."""
    lo, hi = 0, max_bytes  # sibling_count can never exceed max_bytes itself
    best = 0
    while lo <= hi:
        mid = (lo + hi) // 2
        raw = empty_container_fanout(outer_key_bytes=outer_key_bytes, sibling_count=mid)
        if len(raw) <= max_bytes:
            best = mid
            lo = mid + 1
        else:
            hi = mid - 1
    return empty_container_fanout(outer_key_bytes=outer_key_bytes, sibling_count=best)


def nested_lists(*, depth: int) -> bytes:
    """``[[[...[]...]]]`` — ``depth`` levels of single-element list nesting.

    Structural ``json.loads`` parse-amplification shape (review Unit 1,
    RISK-001): each nesting level costs only 2 raw bytes (``[`` + ``]`` — no
    comma is paid, unlike a flat sibling array where every element pays a
    separator), while CPython allocates a full list object per level
    (``sys.getsizeof([[]])`` = 64 bytes). Neither ``json_max_depth`` nor any
    ``FlattenBudget`` counter can see this shape: the depth guard runs in
    ``_flatten``, strictly AFTER ``json.loads`` has already built the whole
    tree, and a pure nesting chain (no leaves) never reaches
    ``charge_leaf``/``charge_output``, and its per-edge key (an array index,
    1-2 digits) never accumulates enough to trip ``charge_prefix`` either.
    The pre-parse byte-length cap is the ONLY defense against this shape.
    """
    return (b"[" * depth) + (b"]" * depth)


def nested_lists_siblings_at_most(*, depth: int, max_bytes: int) -> bytes:
    """``[unit,unit,...]`` where ``unit`` is ``nested_lists(depth=depth)`` —
    an array of siblings, each an independently-amplifying nested-list unit,
    sized as close to (but never over) ``max_bytes``."""
    unit = nested_lists(depth=depth)
    return array_of_at_most(unit, max_bytes)
