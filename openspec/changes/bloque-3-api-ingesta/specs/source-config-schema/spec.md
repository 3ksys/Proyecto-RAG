# Spec: source-config-schema (delta — bloque-3-api-ingesta)

| Campo | Valor |
|-------|-------|
| Capability | `source-config-schema` |
| Change | `bloque-3-api-ingesta` |
| Tarea roadmap | B3.6 (AD-003) |
| Trazabilidad proposal | §What Changes §6 "AD-003 — JSON Schema de config por source.type"; §Módulos afectados `api/schemas/` |
| Decisiones resueltas | AD-003: Pydantic discriminated unions (`Field(discriminator="type")`) para validar `config` por `source_type`; tipos: `google_drive`, `openproject`, `transcript`, `video`, `manual`; validación en la capa API (la entidad `Source.config` queda `dict` opaco); `transcript`/`video` se validan+encolan (no se parsean en B3, decisión G7) |
| ADR relacionados | AD-003 (config schema por source.type) |
| Archivos afectados | `apps/backend/src/mobeats_kb/api/schemas/source_config.py` (nuevo) |
| Depende de | B3.0 (gate), B3.1 (RFC 7807 para el 422) |
| Habilita | B3.2 (`POST /sources` valida config), B3.7 (worker sabe qué tipo de source parsear) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/test_source_config_schema.py -v --tb=short` |

---

## Nota de testing (Strict TDD)

Tests son **puramente unit** (sin HTTP ni DB): instanciar los schemas Pydantic con payloads válidos e inválidos y verificar comportamiento. El test de `google_drive` con `folder_id` faltante DEBE fallar (RED) antes de definir el schema; luego el discriminated union lo hace pasar (GREEN).

Fixtures de test: dicts Python con configs válidas e inválidas por cada `source_type` — definidos en `conftest.py` o en el propio test module.

Runner: `uv run pytest apps/backend/tests/unit/test_source_config_schema.py -v --tb=short`

---

## ADDED Requirements

### Requirement: discriminated-union-por-source-type

MUST existir un schema Pydantic con discriminated union que valide el campo `config` según el `source_type` de la `Source`. Cada tipo MUST tener su propio modelo Pydantic con los campos requeridos y opcionales definidos. El discriminador MUST ser el campo `type` dentro del `config` dict (o el `source_type` del payload padre, según el diseño de `sdd-design`).

#### Scenario: config válido para google_drive pasa la validación

- **GIVEN** payload `{"source_type": "google_drive", "config": {"type": "google_drive", "folder_id": "1aBcDeFgHiJkL"}}`
- **WHEN** se valida con el schema Pydantic
- **THEN** la validación pasa sin errores
- **AND** el objeto resultante tiene `config.folder_id == "1aBcDeFgHiJkL"`
- _Verificación pytest:_ `test_google_drive_valid_config_passes`

#### Scenario: config de google_drive sin folder_id retorna error de validación

- **GIVEN** payload `{"source_type": "google_drive", "config": {"type": "google_drive"}}` (sin `folder_id`)
- **WHEN** se valida con el schema Pydantic
- **THEN** se lanza `ValidationError` con mensaje que menciona `folder_id`
- _Verificación pytest:_ `test_google_drive_missing_folder_id_raises_validation_error`

#### Scenario: config válido para openproject pasa la validación

- **GIVEN** payload con `source_type = "openproject"` y config que incluye `project_url` y `api_key`
- **WHEN** se valida
- **THEN** la validación pasa; el objeto tiene los campos esperados
- _Verificación pytest:_ `test_openproject_valid_config_passes`

#### Scenario: config de openproject sin project_url retorna error de validación

- **GIVEN** payload con `source_type = "openproject"` y config sin `project_url`
- **WHEN** se valida
- **THEN** se lanza `ValidationError`
- _Verificación pytest:_ `test_openproject_missing_project_url_raises_error`

#### Scenario: config válido para manual pasa la validación

- **GIVEN** payload con `source_type = "manual"` y config que incluye `text` (string no vacío)
- **WHEN** se valida
- **THEN** la validación pasa
- _Verificación pytest:_ `test_manual_valid_config_passes`

#### Scenario: config de manual con texto vacío retorna error de validación

- **GIVEN** payload con `source_type = "manual"` y `config = {"type": "manual", "text": ""}`
- **WHEN** se valida
- **THEN** se lanza `ValidationError` (texto vacío no es válido)
- _Verificación pytest:_ `test_manual_empty_text_raises_error`

#### Scenario: config válido para transcript pasa la validación (sin parseo en B3)

- **GIVEN** payload con `source_type = "transcript"` y config que incluye `meeting_id`
- **WHEN** se valida
- **THEN** la validación pasa (transcript se acepta en B3, parseo real es B4)
- _Verificación pytest:_ `test_transcript_valid_config_passes`

#### Scenario: config válido para video pasa la validación (sin parseo en B3)

- **GIVEN** payload con `source_type = "video"` y config que incluye `video_url`
- **WHEN** se valida
- **THEN** la validación pasa (video se acepta en B3, parseo real es B4)
- _Verificación pytest:_ `test_video_valid_config_passes`

---

### Requirement: config-invalido-retorna-422-via-http

Cuando `POST /projects/{id}/sources` recibe un `config` inválido para el `source_type` declarado, el endpoint MUST retornar HTTP 422 en formato `application/problem+json` (RFC 7807). La validación MUST ocurrir en la capa API antes de llegar al use case.

#### Scenario: POST /sources con config inválido retorna 422 problem+json

- **GIVEN** un JWT válido con rol `analyst`
- **AND** body `{"name": "Test", "source_type": "google_drive", "config": {"type": "google_drive"}}` (sin `folder_id`)
- **WHEN** se hace `POST /projects/proj-1/sources`
- **THEN** la response es HTTP 422
- **AND** `Content-Type` contiene `application/problem+json`
- **AND** el body contiene `"status": 422` y `"detail"` describiendo el campo faltante
- _Verificación pytest:_ `test_post_sources_invalid_config_returns_422_problem_json`

#### Scenario: source_type desconocido retorna 422

- **GIVEN** payload con `source_type = "unknown_type"` (no en `SourceType`)
- **WHEN** se hace `POST /projects/{id}/sources`
- **THEN** la response es HTTP 422
- _Verificación pytest:_ `test_post_sources_unknown_source_type_returns_422`

---

### Requirement: config-opaco-en-la-entidad

La entidad `Source.config` MUST seguir siendo `dict[str, object]` opaco (sin cambio al dominio, como documenta su docstring). La validación con discriminated union ocurre SOLO en la capa API; el use case recibe el dict ya validado sin revalidar.

#### Scenario: use case recibe config como dict, no como modelo Pydantic

- **GIVEN** una request válida que pasa la validación del schema
- **WHEN** el use case `IngestDocumentUseCase.execute()` recibe la `Source`
- **THEN** `source.config` es de tipo `dict`, no un subclase de `BaseModel`
- _Verificación pytest:_ `test_use_case_receives_config_as_dict` — unit test del use case con Source construida; assert `isinstance(source.config, dict)`
