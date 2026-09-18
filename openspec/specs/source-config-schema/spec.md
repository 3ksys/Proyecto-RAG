# Spec: source-config-schema

> **Capability:** `source-config-schema`
> **Origen:** `openspec/changes/bloque-3-api-ingesta/specs/source-config-schema/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-3-api-ingesta`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Reconciliación spec ↔ design (aplicada en Fase 4)` (antes de los requirements); `Nota de testing (Strict TDD)` (antes de los requirements)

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
| Estado | **IMPLEMENTADO** (Fase 4 / B3.6 cerrada) |

---

## Reconciliación spec ↔ design (aplicada en Fase 4)

> **Fuente de verdad:** design §6 (AD-003). Los tres puntos siguientes divergían entre la spec y el design. Se resolvieron a favor del design. Los scenarios de la spec fueron actualizados para alinearlos.

### 1. openproject: campos renombrados

| | Spec original | Design §6 (implementado) |
|---|---|---|
| Campo 1 | `project_url` | `project_identifier` |
| Campo 2 | `api_key` | `api_url` |

Razón: `project_identifier` refleja el identificador de proyecto en OpenProject (no una URL); `api_url` es la URL base de la API (no una clave secreta). El design §6 fija el contrato del worker y del payload del job — la spec estaba usando un borrador anterior.

### 2. manual: campos renombrados

| | Spec original | Design §6 (implementado) |
|---|---|---|
| Campo único | `text` (string no vacío) | `filename` (str) + `content_type` (str) |

Razón: el design §6 modela la metadata del archivo a subir (`filename` + `content_type` como `application/pdf`, DOCX MIME, o `text/plain`). La spec original modelaba el contenido ya extraído (`text`), lo que no corresponde al flujo de ingesta (el texto lo extrae el worker en B3.8, no el API). El scenario de validación "texto vacío → error" se reemplaza por "filename/content_type faltante → error".

### 3. Discriminador: solo `config.type` (sin `source_type` redundante)

| | Spec original | Design §6 (implementado) |
|---|---|---|
| Discriminador | mezcla `source_type` (payload padre) + `config.type` | solo `config.type` (Field(discriminator="type")) |
| Payload ejemplo | `{"name": "...", "source_type": "google_drive", "config": {"type": "google_drive", ...}}` | `{"name": "...", "config": {"type": "google_drive", ...}}` |

Razón: `source_type` en el payload padre es redundante y crea una inconsistencia (dos fuentes del mismo discriminador). El design §6 fija un solo discriminador (`config.type`) con `CreateSourceRequest = {name, config: SourceConfig}` sin `source_type` en el cuerpo de la request. Pydantic resuelve el tipo concreto por `config.type` solo.

---

## Nota de testing (Strict TDD)

Tests son **puramente unit** (sin HTTP ni DB): instanciar los schemas Pydantic con payloads válidos e inválidos y verificar comportamiento. El test de `google_drive` con `folder_id` faltante DEBE fallar (RED) antes de definir el schema; luego el discriminated union lo hace pasar (GREEN).

Fixtures de test: dicts Python con configs válidas e inválidas por cada `source_type` — definidos directamente en el test module.

Runner: `uv run pytest apps/backend/tests/unit/test_source_config_schema.py -v --tb=short`

---

## Requirements

### Requirement: discriminated-union-por-source-type

MUST existir un schema Pydantic con discriminated union que valide el campo `config` según el `source_type` de la `Source`. Cada tipo MUST tener su propio modelo Pydantic con los campos requeridos y opcionales definidos. El discriminador MUST ser el campo `type` dentro del `config` dict (`Field(discriminator="type")`). **NO** existe `source_type` en el payload padre — solo `config.type` discrimina.

Los 5 modelos con sus campos EXACTOS (design §6):
- `GoogleDriveConfig`: `type=Literal["google_drive"]`, `folder_id: str`, y la **identidad de archivo**
  que el sync necesita: `file_id: str | None`, `drive_id: str | None`, `relative_path: str | None`
- `OpenProjectConfig`: `type=Literal["openproject"]`, `project_identifier: str`, `api_url: str`
- `TranscriptConfig`: `type=Literal["transcript"]`, `meeting_id: str`
- `VideoConfig`: `type=Literal["video"]`, `video_url: str`
- `ManualConfig`: `type=Literal["manual"]`, `filename: str`, `content_type: str`

`folder_id` MUST seguir siendo requerido: es lo que el alta manual de una fuente `google_drive` ya
pide y no se rompe. Los tres campos de identidad de archivo MUST ser opcionales en el schema —
una fuente creada a mano no los tiene— pero toda fuente **creada por el motor de sync** MUST
traerlos poblados. `file_id` MUST ser el identificador de Drive, no el link ni el nombre.

(Previously: `GoogleDriveConfig` era `{type, folder_id}` — identidad de carpeta únicamente, sin
ninguna forma de identificar el archivo concreto que originó la fuente.)

#### Scenario: config válido para google_drive pasa la validación

- **GIVEN** payload `{"config": {"type": "google_drive", "folder_id": "1aBcDeFgHiJkL"}}`
- **WHEN** se valida con el schema Pydantic
- **THEN** la validación pasa sin errores
- **AND** el objeto resultante tiene `config.folder_id == "1aBcDeFgHiJkL"`
- _Verificación pytest:_ `test_google_drive_config_valid`

#### Scenario: config de google_drive sin folder_id retorna error de validación

- **GIVEN** payload `{"config": {"type": "google_drive"}}` (sin `folder_id`)
- **WHEN** se valida con el schema Pydantic
- **THEN** se lanza `ValidationError` con mensaje que menciona `folder_id`
- _Verificación pytest:_ `test_google_drive_missing_folder_id_raises`

#### Scenario: config de google_drive acepta identidad de archivo

- **GIVEN** payload `{"config": {"type": "google_drive", "folder_id": "1aB", "file_id": "9zY", "drive_id": "0AF", "relative_path": "Confidencial/x.docx"}}`
- **WHEN** se valida
- **THEN** la validación pasa y los cuatro campos quedan accesibles en el objeto
- _Verificación pytest:_ `test_google_drive_config_accepts_file_identity` — **a crear**

#### Scenario: una fuente creada por el sync trae identidad de archivo poblada

- **GIVEN** una corrida de sync que crea una fuente desde un archivo de Drive
- **WHEN** se lee el `config` persistido de esa fuente
- **THEN** `file_id`, `drive_id` y `relative_path` son no nulos
- _Verificación pytest:_ `test_sync_created_source_config_carries_file_identity` — **a crear**

#### Scenario: config válido para openproject pasa la validación

- **GIVEN** payload con config `{"type": "openproject", "project_identifier": "my-project", "api_url": "https://op.example.com"}`
- **WHEN** se valida
- **THEN** la validación pasa; el objeto tiene `project_identifier` y `api_url`
- **RECONCILIACIÓN:** la spec original tenía `project_url` y `api_key`; el design §6 usa `project_identifier` y `api_url`. Se implementa según el design.
- _Verificación pytest:_ `test_openproject_config_valid`

#### Scenario: config de openproject sin project_identifier retorna error de validación

- **GIVEN** payload con config `{"type": "openproject", "api_url": "https://op.example.com"}` (sin `project_identifier`)
- **WHEN** se valida
- **THEN** se lanza `ValidationError`
- **RECONCILIACIÓN:** la spec original validaba la ausencia de `project_url`; este scenario valida `project_identifier` (design §6).
- _Verificación pytest:_ `test_openproject_missing_project_identifier_raises`

#### Scenario: config válido para manual pasa la validación

- **GIVEN** payload con config `{"type": "manual", "filename": "report.pdf", "content_type": "application/pdf"}`
- **WHEN** se valida
- **THEN** la validación pasa
- **RECONCILIACIÓN:** la spec original tenía `text` (string no vacío); el design §6 usa `filename` + `content_type`. Se implementa según el design.
- _Verificación pytest:_ `test_manual_config_valid`

#### Scenario: config de manual sin filename retorna error de validación

- **GIVEN** payload con config `{"type": "manual", "content_type": "application/pdf"}` (sin `filename`)
- **WHEN** se valida
- **THEN** se lanza `ValidationError`
- **RECONCILIACIÓN:** la spec original tenía el scenario "texto vacío → error"; se reemplaza por "filename faltante → error" (design §6).
- _Verificación pytest:_ `test_manual_missing_filename_raises`

#### Scenario: config válido para transcript pasa la validación (sin parseo en B3)

- **GIVEN** payload con config `{"type": "transcript", "meeting_id": "meet-xyz-123"}`
- **WHEN** se valida
- **THEN** la validación pasa (transcript se acepta en B3, parseo real es B4 / G7)
- _Verificación pytest:_ `test_transcript_config_valid`

#### Scenario: config válido para video pasa la validación (sin parseo en B3)

- **GIVEN** payload con config `{"type": "video", "video_url": "https://example.com/video.mp4"}`
- **WHEN** se valida
- **THEN** la validación pasa (video se acepta en B3, parseo real es B4 / G7)
- _Verificación pytest:_ `test_video_config_valid`

#### Scenario: discriminador enruta al modelo correcto

- **GIVEN** payloads de cada uno de los 5 tipos
- **WHEN** se valida con `SourceConfig` (TypeAdapter)
- **THEN** cada payload resuelve a su clase Pydantic concreta (`GoogleDriveConfig`, `OpenProjectConfig`, etc.)
- _Verificación pytest:_ `test_discriminator_routes_to_correct_model`

#### Scenario: type desconocido → ValidationError

- **GIVEN** payload con `{"type": "unknown_type", ...}`
- **WHEN** se valida con `SourceConfig`
- **THEN** se lanza `ValidationError`
- _Verificación pytest:_ `test_unknown_type_raises_validation_error`

---

### Requirement: config-invalido-retorna-422-via-http

Cuando `POST /collections/{id}/sources` recibe un `config` inválido para el `source_type` declarado, el endpoint MUST retornar HTTP 422 en formato `application/problem+json` (RFC 7807). La validación MUST ocurrir en la capa API antes de llegar al use case.

El payload de la request NO incluye `source_type` en el nivel padre — el discriminador es solo `config.type` (**RECONCILIACIÓN** respecto a los ejemplos originales de la spec).

#### Scenario: POST /sources con config inválido retorna 422 problem+json

- **GIVEN** un JWT válido con rol `analyst`
- **AND** body `{"name": "Test", "config": {"type": "google_drive"}}` (sin `folder_id`)
- **WHEN** se hace `POST /collections/proj-1/sources`
- **THEN** la response es HTTP 422
- **AND** `Content-Type` contiene `application/problem+json`
- **AND** el body contiene `"status": 422` y `"detail"` describiendo el campo faltante
- _Verificación pytest:_ `test_post_sources_invalid_config_returns_422`

#### Scenario: type desconocido retorna 422

- **GIVEN** body `{"name": "Test", "config": {"type": "rss_feed", "url": "..."}}`
- **WHEN** se hace `POST /collections/{id}/sources`
- **THEN** la response es HTTP 422
- _Verificación pytest:_ `test_post_sources_unknown_type_returns_422`

---

### Requirement: config-opaco-en-la-entidad

La entidad `Source.config` MUST seguir siendo `dict[str, object]` opaco (sin cambio al dominio, como documenta su docstring). La validación con discriminated union ocurre SOLO en la capa API; el handler llama `config.model_dump()` antes de encolar/persistir para que el dominio nunca reciba un modelo Pydantic.

#### Scenario: el handler serializa config a dict antes de encolar

- **GIVEN** una request válida con `config: SourceConfig`
- **WHEN** el handler llama `queue.enqueue(...)` con el payload del job
- **THEN** `payload["config"]` es de tipo `dict`, no una subclase de `BaseModel`
- _Verificación:_ `body.config.model_dump()` en el handler de `POST /sources` (verificado en `api/routers/sources.py`)

#### Scenario: SourceConfig.model_dump() produce dict serializable

- **GIVEN** una instancia de cualquiera de los 5 modelos
- **WHEN** se llama `cfg.model_dump()`
- **THEN** el resultado es un `dict` con los campos del modelo
- _Verificación pytest:_ `test_source_config_model_dump_produces_dict`
