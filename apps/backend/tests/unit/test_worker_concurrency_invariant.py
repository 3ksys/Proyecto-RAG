"""The ingest worker is the ONLY consumer of the shared Bedrock embeddings quota.

Ingestion and queries share one Bedrock tokens-per-minute quota. On 2026-11-12 the
throttling that killed eight ingest jobs came from back-to-back sub-batches inside ONE
job; a second concurrent job — another `max_jobs` slot or another worker replica —
would double the burst against the same quota and starve the query path too.
Ingestion throughput is not a requirement, and losing worker redundancy in the AWS
profile is an accepted cost (user decision). Changing either value must break a test.

Spec: queue-arq §un-solo-consumidor-de-la-cuota-de-embeddings.
"""

from __future__ import annotations

from pathlib import Path

import yaml

_REPO_ROOT = Path(__file__).resolve().parents[4]
_VALUES_AWS = _REPO_ROOT / "charts" / "mobeats-kb" / "values-aws.yaml"


def test_worker_processes_one_job_at_a_time() -> None:
    from mobeats_kb.infrastructure.adapters.queue.worker_settings import WorkerSettings

    assert WorkerSettings.max_jobs == 1


def test_values_aws_runs_a_single_worker_replica() -> None:
    values = yaml.safe_load(_VALUES_AWS.read_text(encoding="utf-8"))

    assert values["worker"]["replicaCount"] == 1
    # Only the worker consumes the embeddings quota in bulk: api and rag keep their
    # redundancy.
    assert values["api"]["replicaCount"] == 2
    assert values["rag"]["replicaCount"] == 2
