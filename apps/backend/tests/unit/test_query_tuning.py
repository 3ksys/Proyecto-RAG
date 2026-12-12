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
    "turn_max_duration_s": (30.0, 120.0),
}

_OUT_OF_RANGE = (
    ("history_turns", 11),
    ("history_turns", -1),
    ("history_answer_max_chars", 199),
    ("history_answer_max_chars", 8001),
    ("heartbeat_interval_s", 30.0),
    ("heartbeat_interval_s", 4.9),
    ("turn_max_duration_s", 29.0),
    ("turn_max_duration_s", 121.0),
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
        tuning.turn_max_duration_s,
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
        turn_max_duration_s=60.0,
    )
    provider = EnvQueryTuningProvider.from_settings(settings)

    assert isinstance(provider, QueryTuningPort)
    for org_id in ("org-a", "org-b"):
        assert await provider.for_org(org_id) == QueryTuning(
            history_turns=0,
            history_answer_max_chars=500,
            streaming_enabled=False,
            heartbeat_interval_s=10.0,
            turn_max_duration_s=60.0,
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


def test_the_turn_ceiling_has_a_transport_neutral_name() -> None:
    """RELIABILITY-003: the ceiling bounds BOTH transports -- ``/query`` inherits it
    through the shared orchestrator, and that is deliberate (it protects the
    workers) -- so neither the port, the settings nor the chart may call it a
    stream setting. A stream-only name hid that ``/query`` answers 503 past it."""
    from pathlib import Path

    import yaml

    from mobeats_kb.api.settings import Settings

    names = {field.name for field in dataclasses.fields(QueryTuning)}
    assert "turn_max_duration_s" in names
    assert "stream_max_duration_s" not in names
    assert "turn_max_duration_s" in Settings.model_fields
    assert "stream_max_duration_s" not in Settings.model_fields

    chart = Path(__file__).resolve().parents[4] / "charts" / "mobeats-kb"
    configmaps = (chart / "templates" / "configmaps.yaml").read_text(encoding="utf-8")
    assert "TURN_MAX_DURATION_S: {{ (.Values.appConfig).turnMaxDurationS | quote }}" in configmaps
    assert "STREAM_MAX_DURATION_S" not in configmaps
    for profile in ("values.yaml", "values-dev.yaml"):
        app_config = yaml.safe_load((chart / profile).read_text(encoding="utf-8"))["appConfig"]
        assert app_config.get("turnMaxDurationS") == 120, profile
        assert "streamMaxDurationS" not in app_config, profile


def test_settings_cap_the_turn_ceiling_at_120_seconds() -> None:
    """User decision (2026-10-09): the turn ceiling's maximum is its default, 120 s.
    The top of the range sizes the pod's shutdown budget, so 121 MUST stop the pod."""
    from pydantic import ValidationError

    from mobeats_kb.api.settings import Settings

    assert Settings(turn_max_duration_s=120.0).turn_max_duration_s == 120.0
    with pytest.raises(ValidationError, match="turn_max_duration_s"):
        Settings(turn_max_duration_s=121.0)


def test_query_tuning_inventory_enabled_defaults_true_and_reads_env(monkeypatch) -> None:
    """spec §Scenario: inventory_enabled tiene default verdadero y se lee del entorno.

    Through ``Settings`` and the provider, like production: the env var is
    ``INVENTORY_INTENT_ENABLED`` (the name the chart's ConfigMap exposes)."""
    import asyncio

    from mobeats_kb.api.settings import Settings
    from mobeats_kb.infrastructure.config.env_query_tuning import EnvQueryTuningProvider

    def _resolved() -> bool:
        provider = EnvQueryTuningProvider.from_settings(Settings())
        return asyncio.run(provider.for_org("org-a")).inventory_enabled

    monkeypatch.delenv("INVENTORY_INTENT_ENABLED", raising=False)
    assert QueryTuning().inventory_enabled is True
    assert _resolved() is True

    monkeypatch.setenv("INVENTORY_INTENT_ENABLED", "false")
    assert _resolved() is False

    monkeypatch.setenv("INVENTORY_INTENT_ENABLED", "true")
    assert _resolved() is True


@pytest.mark.parametrize("value", [1, 0, "false", None])
def test_query_tuning_rejects_a_non_bool_inventory_enabled(value: object) -> None:
    """Same rule as ``streaming_enabled``: a truthy non-bool MUST NOT switch the path on."""
    with pytest.raises(ValueError, match="inventory_enabled"):
        QueryTuning(inventory_enabled=value)  # type: ignore[arg-type]


async def test_env_query_tuning_provider_serves_inventory_enabled_for_any_org() -> None:
    from mobeats_kb.api.settings import Settings
    from mobeats_kb.infrastructure.config.env_query_tuning import EnvQueryTuningProvider

    provider = EnvQueryTuningProvider.from_settings(Settings(inventory_intent_enabled=False))

    for org_id in ("org-a", "org-b"):
        assert (await provider.for_org(org_id)).inventory_enabled is False
