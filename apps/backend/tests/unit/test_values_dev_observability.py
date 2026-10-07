"""El perfil dev exporta trazas directo a signoz-dev (query-latency-baseline, unidad A).

Spec: signoz-helm-deploy §perfil-dev-exporta-directo-a-signoz-dev.

Se lee el YAML del perfil en vez de renderizar con ``helm template``: la suite de
backend no depende del binario de helm. El cableado perfil → ConfigMap → env del
api se afirma sobre el TEXTO de los templates, que es lo que helm renderiza.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

_REPO_ROOT = Path(__file__).resolve().parents[4]
_CHART = _REPO_ROOT / "charts" / "mobeats-kb"
_SIGNOZ_DEV_ENDPOINT = "http://signoz-dev.mobeats.io:4317"


def _values_dev() -> dict[str, Any]:
    loaded = yaml.safe_load((_CHART / "values-dev.yaml").read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def _template(name: str) -> str:
    return (_CHART / "templates" / name).read_text(encoding="utf-8")


def test_values_dev_exports_directly_to_signoz_dev() -> None:
    """OTel encendido en dev, apuntando a signoz-dev, y el api sigue siendo ``mobeats-kb-api``."""
    observability = _values_dev()["observability"]

    assert observability["enabled"] is True
    assert observability["otlpEndpoint"] == _SIGNOZ_DEV_ENDPOINT

    # El ConfigMap toma los dos valores del perfil (lo que helm renderiza).
    configmaps = _template("configmaps.yaml")
    assert "OTEL_ENABLED: {{ .Values.observability.enabled" in configmaps
    assert "OTEL_EXPORTER_OTLP_ENDPOINT: {{ .Values.observability.otlpEndpoint" in configmaps

    # service.name del api: fijo en el template, para cualquier perfil.
    api_deployment = _template("api-deployment.yaml")
    service_name_line = api_deployment.index("- name: OTEL_SERVICE_NAME")
    following = api_deployment[service_name_line : service_name_line + 120]
    assert 'value: "mobeats-kb-api"' in following


def test_values_dev_does_not_deploy_collector_or_signoz() -> None:
    """Export directo: ni collector in-cluster ni SigNoz propio en dev."""
    values = _values_dev()

    assert values["otelCollector"]["enabled"] is False
    assert values["signoz"]["enabled"] is False
