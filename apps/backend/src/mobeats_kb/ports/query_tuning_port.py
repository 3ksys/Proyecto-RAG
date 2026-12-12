"""QueryTuningPort — the single seam for the tunables of a query turn (design D7).

Spec: query-answering
  §los-tunables-del-turno-se-resuelven-una-vez-por-request-detras-de-un-puerto

ONE PORT, RESOLVED ONCE PER REQUEST, PASSED AS A VALUE
------------------------------------------------------
Every tunable of a turn — how much thread a follow-up sees, whether the stream is
on, the heartbeat, the hard ceiling of a turn and the inventory kill switch — comes from
``QueryTuningPort.for_org(org_id)``. The handler resolves it ONCE, with the
``org_id`` of the verified claims, and passes the ``QueryTuning`` value down. No
graph node and no adapter reads settings on its own: a second reader is a second
place where the value can disagree with the first.

``for_org`` is ASYNC AND KEYED BY ORGANIZATION ON PURPOSE. Today the only
implementation reads the environment (``infrastructure/config/env_query_tuning.py``:
a change is an env var plus a restart, like ``aggregate_guard_enabled``). The
settings screen of the next workflow will persist these per organization; with
this signature that implementation replaces the provider and no caller changes.

BOUNDS HAVE ONE OWNER: ``QueryTuning.__post_init__``
----------------------------------------------------
An out-of-range value is REFUSED when the configuration is built, never clamped:
``heartbeat_interval_s = 30`` cannot be quietly turned into 20 because the ALB's
60 s idle timeout is the reason the bound exists, and whoever wrote 30 has to
find out. ``Settings`` validates the environment through this same class at boot,
so the bounds are written once.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass, fields

#: The accepted range of ``turn_max_duration_s``. Its TOP sizes the api pod's
#: shutdown budget (Dockerfile + chart, ``tests/unit/test_shutdown_budget.py``):
#: raising it means re-sizing that budget. The top equals the default (120 s) by
#: user decision: a longer turn is not worth a ~640 s pod termination wait.
TURN_MAX_DURATION_RANGE_S: tuple[float, float] = (30.0, 120.0)

#: ``(minimum, maximum)``, both inclusive, per bounded field (design D7).
_BOUNDS: dict[str, tuple[float, float]] = {
    "history_turns": (0, 10),
    "history_answer_max_chars": (200, 8000),
    "heartbeat_interval_s": (5.0, 20.0),
    "turn_max_duration_s": TURN_MAX_DURATION_RANGE_S,
}

_INTEGER_FIELDS = frozenset({"history_turns", "history_answer_max_chars"})

_BOOLEAN_FIELDS = frozenset({"streaming_enabled", "inventory_enabled"})


@dataclass(frozen=True)
class QueryTuning:
    """The tunables of ONE turn, validated at construction.

    - ``history_turns``: how many prior VISIBLE answered turns a follow-up sees
      (0 disables the thread AND the rewrite, and keeps the parallel topology).
    - ``history_answer_max_chars``: per-answer truncation of that thread (chars,
      not tokens: there is no in-process tokenizer, design D5).
    - ``streaming_enabled``: ``POST /query/stream`` answers 503
      ``streaming-disabled`` when ``False`` and the client falls back to ``/query``.
    - ``heartbeat_interval_s``: silence after which the stream sends ``: ping``;
      the client's idle timeout is three of these (``meta`` announces it).
    - ``turn_max_duration_s``: hard ceiling of a turn's retrieval + generation, on
      BOTH transports; past it the turn is persisted as failed and answered 503
      (``/query``: problem+json; ``/query/stream``: an ``error`` event). Kept on
      ``/query`` too on purpose: a hung provider would otherwise pin a worker.
    - ``inventory_enabled``: kill switch of the ``inventory`` intent
      (inventario-documentos-por-cliente, design D3; env ``INVENTORY_INTENT_ENABLED``).
      Off, a question the analyzer classifies ``inventory`` is answered by the generator
      as it was before the intent existed.
    """

    history_turns: int = 3
    history_answer_max_chars: int = 2000
    streaming_enabled: bool = True
    heartbeat_interval_s: float = 15.0
    turn_max_duration_s: float = 120.0
    inventory_enabled: bool = True

    def __post_init__(self) -> None:
        for field in fields(self):
            value = getattr(self, field.name)
            if field.name in _BOOLEAN_FIELDS:
                if not isinstance(value, bool):
                    raise ValueError(f"{field.name} must be a bool, got {value!r}")
                continue
            # ``bool`` is an ``int`` in Python: a ``true`` typo MUST NOT become ``1``.
            if isinstance(value, bool) or not isinstance(value, int | float):
                raise ValueError(f"{field.name} must be a number, got {value!r}")
            if field.name in _INTEGER_FIELDS and not isinstance(value, int):
                raise ValueError(f"{field.name} must be an integer, got {value!r}")
            low, high = _BOUNDS[field.name]
            if not low <= value <= high:
                raise ValueError(f"{field.name} must be between {low} and {high}, got {value!r}")


class QueryTuningPort(abc.ABC):
    """Where a turn's tunables come from. Resolved ONCE per request by the handler."""

    @abc.abstractmethod
    async def for_org(self, org_id: str) -> QueryTuning:
        """Return the tunables in force for ``org_id`` (from the verified claims)."""
