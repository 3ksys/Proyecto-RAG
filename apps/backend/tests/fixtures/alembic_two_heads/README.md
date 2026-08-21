# `alembic_two_heads` — a deliberately forked revision tree

This is NOT a migration directory the application ever runs. It exists so the
single-head guard in `tests/unit/test_alembic_single_head.py` can be proven to
FAIL when a fork exists.

Why a fixture tree is required: a guard that only ever looks at the real
`versions/` directory passes on the day it is written and passes forever, even
if the helper it calls returns a hard-coded `1`. The fork below is the negative
case that makes the guard load-bearing (design.md Decision 12, gotcha 2).

Shape: one base revision plus TWO children that share the same
`down_revision`, which is exactly how a second head appears in real life — two
branches each adding a migration on top of the same tip.
