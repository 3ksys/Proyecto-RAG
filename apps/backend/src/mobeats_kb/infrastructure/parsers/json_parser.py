"""JSON parser — key-path flattening with a depth guard and a four-part memory bound.

ingest-json-source-type, design.md. Replaces a prior `JSONParser` that was
deleted after a bounded 4R review escalated: its `_flatten` built
`child_prefix = f"{prefix}.{key}"` entirely OUTSIDE any budget, and every
level's prefix stayed alive on the recursion stack — see
`reference/json_parser.py.txt` for the retired implementation and the exact
measured defect.

Behaviour (carried forward from the reviewed reference, design.md "what is
reused"):
    - One line per leaf, always: ``key.path: value``.
    - Separator: ``.``; delimiter: ``: ``; arrays are dot-indexed
      (``items.0.sku``), never bracket-indexed.
    - NO escaping. ``{"a.b": 1}`` and ``{"a": {"b": 1}}`` both render
      ``a.b: 1`` — an ACCEPTED, TESTED ambiguity, not an oversight.
    - Root object -> normal flattening. Root array -> index-addressed
      (``0: a``). Root bare scalar -> the bare value, no key prefix.
    - A leaf ``null`` INSIDE a structure renders the literal ``null``
      (``status: null``). Root ``null``, and ``{}``/``[]`` at any level with
      no leaves, render/contribute ``""``.
    - Booleans render as the JSON literals ``true``/``false`` — the ``bool``
      check runs BEFORE the generic scalar fallback (bare ``str(value)``),
      because ``bool`` is a subclass of ``int`` in Python: without this
      order, the fallback would render Python's ``True``/``False``
      (capitalized, not valid JSON) — NOT ``1``/``0``; there is no dedicated
      numeric branch here that would produce ``1``/``0``.
    - Malformed JSON -> ``ParseError``, no partial output.

Depth guard: checked ON ENTRY to a container, BEFORE descending into its
children, so the explicit ``ParseError`` fires before any ``RecursionError``
could. Default 100 (``Settings.json_max_depth``).

Memory bound (design.md D1-D3, NEW work this parser does): a pre-parse,
plain-byte-length cap (``assert_input_within_bounds``) that runs BEFORE
``json.loads`` is ever called, plus a flatten-time ``FlattenBudget`` charging
prefix bytes, leaf count, and rendered-output bytes incrementally — never by
accumulating full output and measuring at the end (mirrors
``archive_bounds.assert_decompression_within_bounds``'s governed-read
discipline). Prefix bytes are charged BEFORE each ``child_prefix`` string is
built (design.md D2, closing the escalated defect where a prior parser built
these prefixes entirely outside any budget); ``prefix_bytes`` is threaded
through ``_flatten`` incrementally so the projected length is computed as
``prefix_bytes + 1 + len(key_bytes)`` rather than re-encoding the whole
prefix per level.

Encoding: raw bytes that are not valid UTF-8 raise ``ParseError`` — a
deliberate REJECT, not encoding auto-detection like ``TXTParser``'s
``charset_normalizer`` path. JSON is conventionally a UTF-8 exchange format
(RFC 8259). Enforced by decoding ``raw.decode("utf-8")`` OURSELVES before
handing a ``str`` to ``json.loads`` (review Unit 5, RISK-003) — calling
``json.loads(raw)`` directly on ``bytes`` would run its OWN
``detect_encoding`` (``json/decoder.py``) and silently accept a
BOM-prefixed UTF-16/UTF-32 payload, which is exactly the auto-detection this
module claims not to do.

CPython 3.12 limits int<->str conversion to 4300 digits
(``sys.set_int_max_str_digits``); ``json.loads`` can raise a bare
``ValueError`` for an oversized integer literal (e.g. a 5000-digit number).
That is wrapped into ``ParseError`` too — no exception type other than
``ParseError`` may escape ``parse()``, per the ``Parser`` ABC contract
(``base.py``).
"""

from __future__ import annotations

import json
from collections.abc import Iterable

from mobeats_kb.api.settings import get_settings
from mobeats_kb.infrastructure.parsers.base import ParseError, Parser
from mobeats_kb.infrastructure.parsers.json_bounds import (
    FlattenBudget,
    assert_input_within_bounds,
)


class JSONParser(Parser):
    """Flattens well-formed JSON into one `key.path: value` line per leaf."""

    def parse(self, raw: bytes) -> str:
        """Parse and flatten raw JSON bytes.

        Args:
            raw: Raw bytes of a JSON document.

        Returns:
            One line per leaf, joined by ``\\n``. ``""`` for a root `null`,
            `{}`, or `[]` (no leaves to extract).

        Raises:
            ParseError: Input over ``json_max_input_bytes``, malformed JSON,
                non-UTF-8 bytes, nesting beyond ``json_max_depth``, an
                oversized integer literal, a value CPython cannot re-encode
                as UTF-8 (e.g. a lone surrogate code point — RISK-002), or
                flattened output beyond ``json_max_leaves``/
                ``json_max_output_bytes``/``json_max_prefix_bytes``.
        """
        settings = get_settings()

        # Outside try/except (design.md Data Flow): the diagnostic reaches the
        # operator verbatim instead of being relabelled by a broader except.
        assert_input_within_bounds(raw, max_input_bytes=settings.json_max_input_bytes)

        try:
            # Review Unit 5, RISK-003 fix: decode ourselves, strictly, as
            # UTF-8, and hand `json.loads` the resulting `str` — NOT the raw
            # bytes. `json.loads(bytes)` runs its OWN `detect_encoding`
            # (json/decoder.py) and transparently accepts a BOM-prefixed
            # UTF-16/UTF-32 payload, which contradicted this module's own
            # documented contract ("raw bytes that are not valid UTF-8 raise
            # ParseError...not encoding auto-detection"). Decoding here first
            # makes that claim true: only strict UTF-8 is ever accepted.
            data = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise ParseError(f"Malformed JSON: {exc}") from exc
        except UnicodeDecodeError as exc:
            raise ParseError(f"JSON bytes are not valid UTF-8: {exc}") from exc
        except RecursionError as exc:
            raise ParseError(f"JSON nested too deeply to parse: {exc}") from exc
        except ValueError as exc:
            # CPython 3.12's int<->str digit limit surfaces as a bare
            # ValueError from json.loads for an oversized integer literal.
            raise ParseError(f"JSON contains a value CPython cannot parse: {exc}") from exc

        if data is None:
            return ""

        budget = FlattenBudget(
            max_leaves=settings.json_max_leaves,
            max_output_bytes=settings.json_max_output_bytes,
            max_prefix_bytes=settings.json_max_prefix_bytes,
        )

        # Review Unit 5, RISK-002: `json.loads(bytes)` accepts a lone UTF-16
        # surrogate embedded in the input (CPython's `json` module does not
        # reject it, even though a strict UTF-8 decode of the SAME bytes
        # would) — a Python str containing that surrogate raises a bare
        # `UnicodeEncodeError` the first time anything calls `.encode
        # ("utf-8")` on it (a key's `str.encode` in `_flatten`, or a
        # rendered line's `.encode` in `FlattenBudget.charge_output`). No
        # exception type other than `ParseError` may escape `parse()` (see
        # module docstring) — wrap both call sites that can raise it.
        try:
            if isinstance(data, dict | list):
                if not data:
                    return ""
                lines: list[str] = []
                _flatten(data, "", 0, 1, settings.json_max_depth, lines, budget)
                return "\n".join(lines)

            # Bare scalar root (str/int/float/bool) — the bare value, no key prefix.
            rendered = _render_leaf(data)
            budget.charge_output(rendered)
            return rendered
        except UnicodeEncodeError as exc:
            raise ParseError(
                f"JSON contains a value CPython cannot encode as UTF-8: {exc}"
            ) from exc


def _flatten(
    value: dict[str, object] | list[object],
    prefix: str,
    prefix_bytes: int,
    depth: int,
    max_depth: int,
    lines: list[str],
    budget: FlattenBudget,
) -> None:
    """Recursively flatten a non-empty dict/list into ``lines``.

    ``depth`` is the depth of ``value`` ITSELF (root container = 1). Checked
    on entry, before iterating ``value``'s children — the guard fires before
    descending one level further, never after.

    ``prefix_bytes`` is the UTF-8 byte length of ``prefix`` already known by
    the caller, threaded incrementally so a child's projected prefix length
    is computed as ``prefix_bytes + 1 + len(key_bytes)`` rather than
    re-encoding the whole (potentially very long) prefix string at every
    level — see design.md D2.
    """
    if depth > max_depth:
        raise ParseError(
            f"JSON nesting exceeds the configured maximum depth of {max_depth} (json_max_depth)."
        )

    items: Iterable[tuple[object, object]]
    if isinstance(value, dict):
        items = value.items()
    else:
        items = enumerate(value)

    for key, child in items:
        key_str = str(key)
        key_bytes = len(key_str.encode("utf-8"))
        child_prefix_bytes = prefix_bytes + 1 + key_bytes if prefix else key_bytes

        # Charged BEFORE the child_prefix string is actually built (design.md
        # D2) — a prefix that would cross the cap is never constructed.
        budget.charge_prefix(child_prefix_bytes)
        child_prefix = f"{prefix}.{key_str}" if prefix else key_str

        if isinstance(child, dict | list):
            if child:  # non-empty nested container — descend
                _flatten(
                    child, child_prefix, child_prefix_bytes, depth + 1, max_depth, lines, budget
                )
            # empty nested container ({} / []) has no leaves — contributes nothing
        else:
            budget.charge_leaf()
            line = f"{child_prefix}: {_render_leaf(child)}"
            budget.charge_output(line)
            lines.append(line)


def _render_leaf(value: object) -> str:
    """Render a scalar/None leaf value as embedding-friendly text.

    ``bool`` is checked BEFORE the generic ``str(value)`` fallback: ``bool``
    is a subclass of ``int`` in Python, so without this order the fallback
    would render Python's ``True``/``False`` (capitalized, not the JSON
    literal ``true``/``false``) — not ``1``/``0``, since there is no
    dedicated numeric branch here.
    """
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)
