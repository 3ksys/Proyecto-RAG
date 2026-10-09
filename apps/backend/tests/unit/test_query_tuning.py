"""Unit tests: ``QueryTuningPort`` — the single seam for the turn's tunables.

Spec: query-answering
  §los-tunables-del-turno-se-resuelven-una-vez-por-request-detras-de-un-puerto
Design: D7 (``QueryTuning`` validated in ``__post_init__``; ``for_org`` is async and
keyed by organization so a persisted implementation does not touch callers; today
the implementation reads the environment through ``Settings``).

An out-of-range value MUST be refused when the configuration is BUILT, never
clamped in silence: a clamp would turn ``heartbeat_interval_s = 30`` (which the
ALB's 60 s idle timeout cannot afford) into a value nobody wrote.
``test_query_tuning_is_resolved_once_per_request_from_claims_org`` closes in B3b,
with the handler that resolves it.
"""

from __future__ import annotations

import dataclasses

import pytest

from mobeats_kb.ports.query_tuning_port import QueryTuning, QueryTuningPort

_IN_RANGE_EDGES = {
    "history_turns": (0, 10),
    "history_answer_max_chars": (200, 8000),
    "heartbeat_interval_s": (5.0, 20.0),
    "stream_max_duration_s": (30.0, 300.0),
}

_OUT_OF_RANGE = (
    ("history_turns", 11),
    ("history_turns", -1),
    ("history_answer_max_chars", 199),
    ("history_answer_max_chars", 8001),
    ("heartbeat_interval_s", 30.0),
    ("heartbeat_interval_s", 4.9),
    ("stream_max_duration_s", 29.0),
    ("stream_max_duration_s", 301.0),
)


@pytest.mark.parametrize(("field", "value"), _OUT_OF_RANGE)
def test_query_tuning_rejects_out_of_range_values(field: str, value: float) -> None:
    """spec §Scenario: un valor fuera de rango falla al construir."""
    with pytest.raises(ValueError, match=field):
        QueryTuning(**{field: value})


def test_query_tuning_defaults_and_inclusive_edges_are_accepted() -> None:
    """Triangulation: the defaults are the design's, and both edges of every range are legal."""
    tuning = QueryTuning()
    assert (
        tuning.history_turns,
        tuning.history_answer_max_chars,
        tuning.streaming_enabled,
        tuning.heartbeat_interval_s,
        tuning.stream_max_duration_s,
    ) == (3, 2000, True, 15.0, 120.0)
    for field, (low, high) in _IN_RANGE_EDGES.items():
        assert getattr(QueryTuning(**{field: low}), field) == low
        assert getattr(QueryTuning(**{field: high}), field) == high
    with pytest.raises(dataclasses.FrozenInstanceError):
        tuning.history_turns = 5  # type: ignore[misc]


def test_query_tuning_rejects_a_bool_where_a_count_is_expected() -> None:
    """``True`` is an ``int`` in Python; a ``history_turns: true`` env typo MUST NOT become 1."""
    with pytest.raises(ValueError, match="history_turns"):
        QueryTuning(history_turns=True)


async def test_env_query_tuning_provider_serves_the_settings_values_for_any_org() -> None:
    """Today's implementation reads the environment once, through ``Settings``."""
    from mobeats_kb.api.settings import Settings
    from mobeats_kb.infrastructure.config.env_query_tuning import EnvQueryTuningProvider

    settings = Settings(
        history_turns=0,
        history_answer_max_chars=500,
        streaming_enabled=False,
        heartbeat_interval_s=10.0,
        stream_max_duration_s=60.0,
    )
    provider = EnvQueryTuningProvider.from_settings(settings)

    assert isinstance(provider, QueryTuningPort)
    for org_id in ("org-a", "org-b"):
        assert await provider.for_org(org_id) == QueryTuning(
            history_turns=0,
            history_answer_max_chars=500,
            streaming_enabled=False,
            heartbeat_interval_s=10.0,
            stream_max_duration_s=60.0,
        )


def test_settings_refuse_an_out_of_range_tuning_at_boot() -> None:
    """The environment is validated by the SAME rule at startup: a bad env var stops
    the pod instead of failing every request later (bounds have ONE owner, ``QueryTuning``)."""
    from pydantic import ValidationError

    from mobeats_kb.api.settings import Settings

    with pytest.raises(ValidationError, match="heartbeat_interval_s"):
        Settings(heartbeat_interval_s=30.0)


def test_get_query_tuning_is_the_single_cached_seam() -> None:
    """``get_query_tuning`` is the dependency the handlers resolve once per request."""
    from mobeats_kb.api.dependencies import get_query_tuning

    assert get_query_tuning() is get_query_tuning()
    assert isinstance(get_query_tuning(), QueryTuningPort)
