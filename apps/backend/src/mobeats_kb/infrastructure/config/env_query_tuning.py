"""``EnvQueryTuningProvider`` — today's ``QueryTuningPort``: the environment, for every org.

Design D7. The six tunables are environment variables read through ``Settings``
(ConfigMap ``mobeats-kb-app-config``, ``charts/mobeats-kb/templates/configmaps.yaml``).
Changing one is an env var plus a pod restart, exactly like
``AGGREGATE_GUARD_ENABLED``: ``get_settings()`` is ``lru_cache(maxsize=1)``.

The value is built ONCE, at construction, so an out-of-range environment fails
there (and ``Settings`` already refuses it at boot through the same
``QueryTuning`` rule). ``org_id`` is accepted and ignored: every organization
gets the same values until the persisted settings screen replaces this class —
the signature already carries the key it will need.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from mobeats_kb.ports.query_tuning_port import QueryTuning, QueryTuningPort

if TYPE_CHECKING:
    from mobeats_kb.api.settings import Settings


class EnvQueryTuningProvider(QueryTuningPort):
    """Serve one environment-derived ``QueryTuning`` to every organization."""

    def __init__(self, tuning: QueryTuning) -> None:
        self._tuning = tuning

    @classmethod
    def from_settings(cls, settings: Settings) -> EnvQueryTuningProvider:
        return cls(
            QueryTuning(
                history_turns=settings.history_turns,
                history_answer_max_chars=settings.history_answer_max_chars,
                streaming_enabled=settings.streaming_enabled,
                heartbeat_interval_s=settings.heartbeat_interval_s,
                turn_max_duration_s=settings.turn_max_duration_s,
                inventory_enabled=settings.inventory_intent_enabled,
            )
        )

    async def for_org(self, org_id: str) -> QueryTuning:
        del org_id  # one value for every org until the persisted implementation exists
        return self._tuning
