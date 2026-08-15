"""Format-agnostic memory-bound helper for JSON ingestion.

ingest-json-source-type, design.md D1-D3. Mirrors ``archive_bounds.py``'s
discipline (format-agnostic, no ``Settings`` import, only raw bytes + numeric
bounds in) so a future format that needs the same shape of budget can reuse
this unmodified. ``JSONParser`` is the only caller today; it reads
``Settings`` itself and passes the numbers in.

Two independent mechanisms, closing two independently-measured attack
classes (design.md D1/D2/D3, exploration.md):

1. ``assert_input_within_bounds`` — a pre-parse, plain byte-length check that
   MUST run BEFORE ``json.loads`` is ever called. ``json.loads`` materialises
   the full parse tree before any budget below can see it, and NEITHER
   ``json_max_depth`` NOR any counter below can bound that cost: the depth
   guard runs in ``_flatten``, strictly AFTER ``json.loads`` has already
   built the entire tree (review Unit 1, RISK-001). The worst-case
   amplification is a STRUCTURAL ceiling — a nested empty-list chain costs 2
   raw bytes per level (``[`` + ``]``, no separator) against one real
   CPython list object per level (``sys.getsizeof([[]])`` = 64 bytes) —
   measured at ~45x (``Settings.json_max_input_bytes``'s own derivation
   comment has the full arithmetic), not the 25.1x a sibling-array shape
   (``[[0],[0],...]``) alone would suggest; a cap that runs only
   during/after flattening cannot bound either amplification.
2. ``FlattenBudget`` — three INDEPENDENT counters, each with its own cap and
   its own ``ParseError`` message naming its own setting:
   - ``charge_prefix`` — charged with the projected UTF-8 byte length of each
     recursively-constructed key-path prefix (``child_prefix = f"{prefix}.
     {key}"``), BEFORE the prefix string is actually built. Closes the
     escalated defect: a prior parser recursed and built these prefixes
     entirely outside any budget, and every level stayed live on the
     recursion stack — keys of L bytes at depth D sum to ``L*D*(D+1)/2`` live
     bytes against an input of only ``L*D`` (measured (D+1)/2 = 50.5x
     amplification at D=100).
   - ``charge_leaf`` — charged once per leaf, BEFORE the leaf's value is
     rendered to a string, so a payload that exists only to inflate leaf
     count never pays the string-construction cost past the cap.
   - ``charge_output`` — charged with the rendered line's UTF-8 byte length,
     AFTER rendering but BEFORE it is appended to the output, so the caller
     never appends (or joins) a line that pushed the cumulative total over
     the cap.

Every charge precedes the allocation it pays for, never accumulate-then-
measure (``archive_bounds.assert_decompression_within_bounds``'s governed-read
discipline).
"""

from __future__ import annotations

from mobeats_kb.infrastructure.parsers.base import ParseError


def assert_input_within_bounds(raw: bytes, *, max_input_bytes: int) -> None:
    """Raise ``ParseError`` if ``raw``'s byte length exceeds ``max_input_bytes``.

    Args:
        raw: Raw bytes of the document, BEFORE any parsing is attempted.
        max_input_bytes: Maximum allowed raw byte length, inclusive.

    Returns:
        ``None`` if ``raw`` is at or under the cap — the caller may proceed
        to the real parse step (e.g. ``json.loads``).

    Raises:
        ParseError: If ``len(raw) > max_input_bytes``.
    """
    if len(raw) > max_input_bytes:
        raise ParseError(
            f"Input is {len(raw)} bytes, exceeding the configured limit of "
            f"{max_input_bytes} bytes (json_max_input_bytes)."
        )


class FlattenBudget:
    """Cumulative prefix/leaf/output-byte accounting for one ``parse()`` call.

    Three INDEPENDENT counters, each with its own cap and its own
    ``ParseError`` message naming its own setting — see module docstring for
    why each exists and what it charges.
    """

    __slots__ = (
        "prefix_bytes",
        "leaves",
        "output_bytes",
        "max_prefix_bytes",
        "max_leaves",
        "max_output_bytes",
    )

    def __init__(self, *, max_leaves: int, max_output_bytes: int, max_prefix_bytes: int) -> None:
        self.prefix_bytes = 0
        self.leaves = 0
        self.output_bytes = 0
        self.max_leaves = max_leaves
        self.max_output_bytes = max_output_bytes
        self.max_prefix_bytes = max_prefix_bytes

    def charge_prefix(self, n_bytes: int) -> None:
        """Charge ``n_bytes`` of projected key-path prefix, BEFORE it is built.

        Called with the incrementally-computed projected UTF-8 length of the
        NEXT ``child_prefix`` string, before that string is actually
        constructed — so a prefix that would cross the cap is never built.
        """
        self.prefix_bytes += n_bytes
        if self.prefix_bytes > self.max_prefix_bytes:
            raise ParseError(
                f"JSON key-path prefixes accumulate to {self.prefix_bytes} bytes, "
                f"exceeding the configured limit of {self.max_prefix_bytes} bytes "
                "(json_max_prefix_bytes)."
            )

    def charge_leaf(self) -> None:
        """Register one more leaf, BEFORE its value is rendered.

        Raises ``ParseError`` if over the cap — a payload that exists only to
        inflate leaf count never pays the render cost past the cap.
        """
        self.leaves += 1
        if self.leaves > self.max_leaves:
            raise ParseError(
                f"JSON flattens to more than {self.max_leaves} leaves (json_max_leaves exceeded)."
            )

    def charge_output(self, line: str) -> None:
        """Charge a rendered leaf line's UTF-8 byte size, AFTER render, BEFORE append.

        Raises ``ParseError`` if the cumulative flattened output crosses the
        cap — the caller must never append (or join) the offending line.
        """
        self.output_bytes += len(line.encode("utf-8"))
        if self.output_bytes > self.max_output_bytes:
            raise ParseError(
                f"JSON flattened output exceeds the configured cap of "
                f"{self.max_output_bytes} bytes (json_max_output_bytes)."
            )
