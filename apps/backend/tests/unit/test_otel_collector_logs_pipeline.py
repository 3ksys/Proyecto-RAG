"""The in-cluster collector has a ``logs`` pipeline that mirrors ``traces``.

Spec: signoz-helm-deploy §el-collector-tiene-pipeline-de-logs.

Without a ``logs`` pipeline the collector answers the SDK's log export with
``Unimplemented``. The pipeline does NOT make logs reach SigNoz where the traces
do not: with SigNoz off (``values-aws.yaml``, ``values-local-minimal.yaml``) both
go to ``debug`` only, i.e. the collector's stdout.

Like ``test_values_dev_observability.py``, this reads the chart instead of calling
``helm template``: the backend suite does not depend on the helm binary. The
collector config block of the template only branches on ``.Values.signoz.enabled``,
so the test resolves exactly that conditional per profile and fails if any other
template expression appears in the block (that would mean this mini-render no
longer matches what helm renders).

``values-local.yaml`` ships with ``otelCollector.enabled: false``, so plain
``helm template -f values-local.yaml`` renders no collector at all. Its case here is
the SigNoz in-cluster branch as rendered with ``--set otelCollector.enabled=true``.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parents[4]
_CHART = _REPO_ROOT / "charts" / "mobeats-kb"
_SELF_COLLECTOR_ENDPOINT = "mobeats-kb-otel-collector:4317"

_IF_SIGNOZ = re.compile(r"^\s*\{\{-?\s*if \.Values\.signoz\.enabled\s*-?\}\}\s*$")
_ELSE = re.compile(r"^\s*\{\{-?\s*else\s*-?\}\}\s*$")
_END = re.compile(r"^\s*\{\{-?\s*end\s*-?\}\}\s*$")


def _signoz_enabled(profile: str) -> bool:
    defaults = yaml.safe_load((_CHART / "values.yaml").read_text(encoding="utf-8"))
    values = yaml.safe_load((_CHART / profile).read_text(encoding="utf-8"))
    signoz = values.get("signoz") or defaults.get("signoz") or {}
    return bool(signoz.get("enabled", False))


def _collector_config(*, signoz_enabled: bool) -> dict[str, Any]:
    """Render the ``config.yaml`` block of the collector ConfigMap for one branch."""
    template = (_CHART / "templates" / "otel-collector.yaml").read_text(encoding="utf-8")
    lines = template.splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == "config.yaml: |") + 1
    end = next(i for i in range(start, len(lines)) if lines[i].strip() == "---")

    rendered: list[str] = []
    branches: list[bool] = []
    for line in lines[start:end]:
        if _IF_SIGNOZ.match(line):
            branches.append(signoz_enabled)
        elif _ELSE.match(line):
            branches[-1] = not branches[-1]
        elif _END.match(line):
            branches.pop()
        elif all(branches):
            assert "{{" not in line, f"unexpected template expression: {line!r}"
            rendered.append(line)
    assert branches == [], "unbalanced if/end in the collector config block"

    loaded = yaml.safe_load("\n".join(rendered))
    assert isinstance(loaded, dict)
    return loaded


@pytest.mark.parametrize(
    ("profile", "expected_exporters"),
    [
        ("values-local.yaml", ["otlp", "debug"]),
        ("values-aws.yaml", ["debug"]),
        ("values-local-minimal.yaml", ["debug"]),
    ],
)
def test_otel_collector_logs_pipeline_mirrors_traces_per_profile(
    profile: str, expected_exporters: list[str]
) -> None:
    config = _collector_config(signoz_enabled=_signoz_enabled(profile))
    pipelines = config["service"]["pipelines"]

    assert "logs" in pipelines, "the collector has no logs pipeline: the SDK gets Unimplemented"
    logs = pipelines["logs"]
    traces = pipelines["traces"]
    assert logs["receivers"] == traces["receivers"] == ["otlp"]
    assert logs["processors"] == traces["processors"] == ["memory_limiter", "batch"]
    assert logs["exporters"] == traces["exporters"] == expected_exporters

    # Never an otlp exporter that points back at this same collector (feedback loop).
    otlp = config["exporters"].get("otlp")
    if otlp is not None:
        assert _SELF_COLLECTOR_ENDPOINT not in otlp["endpoint"]
