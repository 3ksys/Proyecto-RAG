# Delta for source-config-schema

Base: `openspec/specs/source-config-schema/spec.md`. El requirement de abajo se copia COMPLETO desde
esa spec merge (`:71-155`, con sus 8 scenarios y sus notas de RECONCILIACIÓN) y luego se edita.

## MODIFIED Requirements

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
