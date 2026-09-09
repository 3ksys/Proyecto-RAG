# Delta for source-config-schema

> `OpenProjectConfig.project_identifier`/`api_url` (`openproject` connector) MUST NOT tocarse en
> este cambio — coincide léxicamente con "project" pero nombra el identificador del proyecto en el
> sistema OpenProject externo, un campo distinto por definición (ADR-040, exclusión explícita).

## MODIFIED Requirements

### Requirement: config-invalido-retorna-422-via-http

Cuando `POST /collections/{id}/sources` recibe un `config` inválido para el `source_type`
declarado, el endpoint MUST retornar HTTP 422 problem+json. La validación MUST ocurrir en la capa
API antes del use case. El payload NO incluye `source_type` en el nivel padre — el discriminador es
`config.type`.
(Previously: `POST /projects/{id}/sources`.)

#### Scenario: POST /sources con config inválido retorna 422 problem+json

- **GIVEN** un JWT válido con el permiso nombrado de alta de fuentes
- **AND** body `{"name": "Test", "config": {"type": "google_drive"}}` (sin `folder_id`)
- **WHEN** se hace `POST /collections/col-1/sources`
- **THEN** HTTP 422, `Content-Type: application/problem+json`, `detail` describe el campo faltante
- _Verificación pytest:_ `test_post_sources_invalid_config_returns_422`

#### Scenario: type desconocido retorna 422

- **GIVEN** body `{"name": "Test", "config": {"type": "rss_feed", "url": "..."}}`
- **WHEN** se hace `POST /collections/{id}/sources`
- **THEN** HTTP 422
- _Verificación pytest:_ `test_post_sources_unknown_type_returns_422`
