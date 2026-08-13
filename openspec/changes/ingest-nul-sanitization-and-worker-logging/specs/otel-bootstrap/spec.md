# Delta for otel-bootstrap

## MODIFIED Requirements

### Requirement: settings-otel-campos-nuevos

`mobeats_kb/api/settings.py` MUST agregar 4 campos al bloque OTel de la clase `Settings`
(`BaseSettings`, `env_prefix=""`):

1. `otel_enabled: bool = False` — apagado por defecto (fail-safe; la app corre idéntica sin OTel). NO usa alias: su env var es `OTEL_ENABLED`.
2. `otel_otlp_endpoint: str` con `Field(default="http://mobeats-kb-otel-collector:4317", validation_alias="OTEL_EXPORTER_OTLP_ENDPOINT")` — el alias permite que el ConfigMap K8s use el nombre estándar OTel que los auto-instrumentors también leen del entorno.
3. `otel_service_name: str` con `Field(default="mobeats-kb-api", validation_alias="OTEL_SERVICE_NAME")` — difiere por deployment (api/worker/rag); llega como env inline por workload (AD-B7-7), NO del ConfigMap compartido.
4. `environment: str = "local"` con `Field(default="local", validation_alias="APP_ENV")` — alimenta `deployment.environment` del Resource OTel; reutiliza la env var `APP_ENV` que los deployments ya inyectan.

`mobeats_kb/api/settings.py` MUST agregar además un campo `log_level: str`, leído de env, con
default `"INFO"` — coincidiendo con el default de `arq` y de `uvicorn`, de modo que el
comportamiento sea consistente entre los tres namespaces sin configuración adicional. Este campo
gobierna el nivel pasado a `configure_logging()` (capability `logging-bootstrap`), un helper
distinto de `configure_otel` pero que comparte el mismo bloque de Settings de bootstrap de
observabilidad por convención de este requirement.

**Nota validation_alias (W10):** Un campo con `validation_alias` explícito se puebla ÚNICAMENTE por ese alias. Por ejemplo `environment` con `validation_alias="APP_ENV"` solo se popula con `APP_ENV=...` — settear `ENVIRONMENT=...` NO lo puebla. Lo mismo aplica a `otel_otlp_endpoint` (solo `OTEL_EXPORTER_OTLP_ENDPOINT`) y `otel_service_name` (solo `OTEL_SERVICE_NAME`). Tenerlo en cuenta al escribir tests y al configurar los deployments K8s.

Los tests MUST overridear estos campos vía env var + `get_settings.cache_clear()` (patrón existente).
MUST NOT cambiar ningún campo existente ni el comportamiento de Settings fuera de este bloque.
El contrato del backend (`/query`, `/validate`, `/sources`) MUST permanecer intacto — B7 es puramente aditivo, y la adición de `log_level` también lo es.

(Previously: el bloque OTel de `Settings` tenía 4 campos —`otel_enabled`, `otel_otlp_endpoint`, `otel_service_name`, `environment`— y ningún campo de nivel de log; `api/settings.py` no tenía `log_level`.)

#### Scenario: settings carga otel_enabled desde env var OTEL_ENABLED

- **GIVEN** env var `OTEL_ENABLED=true` seteada
- **AND** `get_settings.cache_clear()` llamado
- **WHEN** `settings = get_settings()`
- **THEN** `settings.otel_enabled` es `True`
- _Verificación pytest:_ `test_settings_loads_otel_enabled_from_env`

#### Scenario: settings usa OTEL_EXPORTER_OTLP_ENDPOINT como alias para otel_otlp_endpoint

- **GIVEN** env var `OTEL_EXPORTER_OTLP_ENDPOINT=http://custom-collector:4317`
- **AND** `get_settings.cache_clear()` llamado
- **WHEN** `settings = get_settings()`
- **THEN** `settings.otel_otlp_endpoint` es `"http://custom-collector:4317"`
- _Verificación pytest:_ `test_settings_otel_endpoint_alias_from_standard_env`

#### Scenario: settings usa OTEL_SERVICE_NAME como alias para otel_service_name

- **GIVEN** env var `OTEL_SERVICE_NAME=mobeats-kb-worker`
- **AND** `get_settings.cache_clear()` llamado
- **WHEN** `settings = get_settings()`
- **THEN** `settings.otel_service_name` es `"mobeats-kb-worker"`
- _Verificación pytest:_ `test_settings_service_name_alias_from_otel_env`

#### Scenario: settings usa APP_ENV como alias para environment

- **GIVEN** env var `APP_ENV=production`
- **AND** `get_settings.cache_clear()` llamado
- **WHEN** `settings = get_settings()`
- **THEN** `settings.environment` es `"production"`
- _Verificación pytest:_ `test_settings_environment_alias_from_app_env`

#### Scenario: defaults son fail-safe (otel_enabled=false, endpoint al collector in-cluster)

- **GIVEN** ninguna env var OTel seteada
- **AND** `get_settings.cache_clear()` llamado
- **WHEN** `settings = get_settings()`
- **THEN** `settings.otel_enabled` es `False`
- **AND** `settings.otel_otlp_endpoint` es `"http://mobeats-kb-otel-collector:4317"`
- **AND** `settings.otel_service_name` es `"mobeats-kb-api"`
- **AND** `settings.environment` es `"local"`
- _Verificación pytest:_ `test_settings_otel_defaults_are_fail_safe`

#### Scenario: settings agrega log_level con default INFO

- **GIVEN** ninguna env var de nivel de log seteada
- **AND** `get_settings.cache_clear()` llamado
- **WHEN** `settings = get_settings()`
- **THEN** `settings.log_level` es `"INFO"`
- _Verificación pytest:_ `test_settings_log_level_defaults_to_info`
