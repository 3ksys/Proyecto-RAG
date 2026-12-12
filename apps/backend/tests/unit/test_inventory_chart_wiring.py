"""El chart CABLEA los cinco settings de inventario-documentos-por-cliente.

Sin cablearlos, el pod nunca recibe la variable y los kill switches (INVENTORY_INTENT_ENABLED,
CLIENT_EXTRACTION_ENABLED) quedan inapagables sin tocar codigo; los limites de descarga
(D21) tomarian el default de ``settings.py`` sin que ``values.yaml`` los gobierne. Mismo hueco
que cierran ``test_drive_chart_wiring.py`` y ``test_invitation_chart_wiring.py``.

Los cinco van al ConfigMap ``mobeats-kb-app-config``, que consumen por ``envFrom`` el API
(inventario + limites + la ingesta que encola la extraccion) y el worker (la extraccion).
Ninguno lleva ``default`` en el template (SCOPED-001: sprig trata ``false`` como vacio).
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from mobeats_kb.api.settings import Settings

_CHART = Path(__file__).resolve().parents[2].parents[1] / "charts" / "mobeats-kb"

_ENV_TO_VALUE = {
    "INVENTORY_INTENT_ENABLED": ("inventoryIntentEnabled", True),
    "CLIENT_EXTRACTION_ENABLED": ("clientExtractionEnabled", True),
    "SOURCE_DOWNLOAD_LIMIT_PER_MINUTE": ("sourceDownloadLimitPerMinute", 30),
    "SOURCE_DOWNLOAD_LIMIT_PER_HOUR": ("sourceDownloadLimitPerHour", 300),
    "CLIENT_EXTRACTION_LLM_TIMEOUT_S": ("clientExtractionLlmTimeoutS", 60),
}


def _app_configmap() -> str:
    text = (_CHART / "templates" / "configmaps.yaml").read_text(encoding="utf-8")
    matches = [d for d in text.split("\n---") if "name: mobeats-kb-app-config" in d]
    assert len(matches) == 1
    return matches[0]


@pytest.mark.parametrize(("env", "expected"), _ENV_TO_VALUE.items())
def test_the_app_configmap_wires_the_inventory_setting_from_values(
    env: str, expected: tuple[str, object]
) -> None:
    key, _ = expected
    lines = [ln.strip() for ln in _app_configmap().splitlines() if ln.strip().startswith(f"{env}:")]
    assert lines == [f"{env}: {{{{ (.Values.appConfig).{key} | quote }}}}"]


@pytest.mark.parametrize(("env", "expected"), _ENV_TO_VALUE.items())
def test_values_ship_the_settings_default_for_each_inventory_setting(
    env: str, expected: tuple[str, object]
) -> None:
    key, default = expected
    values = yaml.safe_load((_CHART / "values.yaml").read_text(encoding="utf-8"))
    assert values["appConfig"][key] == default
    # ...and it is the SAME default the Settings class declares (no silent drift).
    assert Settings.model_fields[env.lower()].default == default
