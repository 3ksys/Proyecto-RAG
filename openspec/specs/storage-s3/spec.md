# Spec: storage-s3

> **Capability:** `storage-s3`
> **Origen:** `openspec/changes/bloque-3-api-ingesta/specs/storage-s3/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-3-api-ingesta`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)

| Campo | Valor |
|-------|-------|
| Capability | `storage-s3` |
| Change | `bloque-3-api-ingesta` |
| Tarea roadmap | B3.5 |
| Trazabilidad proposal | §What Changes §5 "StoragePort + adaptador S3 (MinIO local / S3 AWS)"; §Riesgos R7 (acoplamiento a vendor) |
| Decisiones resueltas | Agnosticidad MinIO↔S3: solo cambia config, no código; `boto3`/`aioboto3` MUST NOT importarse fuera del adaptador; bucket `mobeats-kb-raw`; put/get/delete son las 3 operaciones requeridas en B3 |
| ADR relacionados | ADR-001 (hexagonal, ports & adapters), B1 (MinIO `mobeats-kb-minio` corriendo) |
| Archivos afectados | `apps/backend/src/mobeats_kb/infrastructure/adapters/storage/s3_adapter.py` (nuevo) |
| Depende de | B1 (MinIO corriendo), B3.0 (gate) |
| Habilita | B3.7 (ingestion worker guarda raw en S3/MinIO) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/test_s3_adapter.py apps/backend/tests/integration/test_storage_s3.py -v --tb=short` |

---

## Nota de testing (Strict TDD)

- **Unit tests** (`test_s3_adapter.py`): con `moto` (mock de S3 API) o fixture de MinIO test — verifican put, get, delete.
- **Integration tests** (`test_storage_s3.py`): testcontainer con MinIO real — verifican el ciclo completo put → get → delete sobre el bucket `mobeats-kb-raw`.

Los tests de integración DEBEN correr contra MinIO (no contra S3 real de AWS en CI). El endpoint y credenciales de MinIO de test MUST venir de variables de entorno / fixtures, nunca hardcodeados.

Runner: `uv run pytest apps/backend/tests/ -k "storage or s3" -v --tb=short`

---

## Requirements

### Requirement: storageport-adaptador-s3

MUST existir `S3StorageAdapter` que implementa `StoragePort` (`put_object`, `get_object`, `delete_object`) usando la API S3 (compatible con MinIO y AWS S3). `aioboto3` (o `boto3` en modo sync si aplica) MUST ser la única dependencia de storage, importada SOLO dentro del adaptador. El dominio/aplicación MUST depender solo del `StoragePort` ABC.

#### Scenario: put_object sube bytes al bucket

- **GIVEN** un `S3StorageAdapter` configurado con endpoint MinIO de test
- **AND** bucket `mobeats-kb-raw` existente
- **WHEN** se llama `await adapter.put_object(bucket="mobeats-kb-raw", key="raw/source-1.pdf", data=b"%PDF...", content_type="application/pdf")`
- **THEN** no se lanza excepción
- **AND** el objeto existe en el bucket (verificable con `get_object`)
- _Verificación pytest:_ `test_put_object_uploads_bytes` — put + head_object o get; assert objeto existe

#### Scenario: get_object descarga los bytes exactos subidos

- **GIVEN** un objeto subido con `put_object(key="raw/source-1.pdf", data=b"original_bytes")`
- **WHEN** se llama `await adapter.get_object(bucket="mobeats-kb-raw", key="raw/source-1.pdf")`
- **THEN** retorna exactamente `b"original_bytes"`
- _Verificación pytest:_ `test_get_object_returns_exact_bytes` — assert `result == b"original_bytes"`

#### Scenario: delete_object elimina el objeto

- **GIVEN** un objeto existente en el bucket
- **WHEN** se llama `await adapter.delete_object(bucket="mobeats-kb-raw", key="raw/source-1.pdf")`
- **THEN** el objeto ya no existe en el bucket (get_object lanza error de not found)
- _Verificación pytest:_ `test_delete_object_removes_object` — delete + get; assert get lanza excepción de not found

#### Scenario: aioboto3/boto3 no se importa fuera del adaptador

- **GIVEN** el codebase completo
- **WHEN** se buscan imports de `boto3`, `aioboto3`, `botocore` fuera de `infrastructure/adapters/storage/`
- **THEN** no se encuentra ningún import en dominio, aplicación, ni en otros adaptadores
- _Verificación pytest:_ `test_boto_not_imported_outside_adapter`

---

### Requirement: agnosticidad-minio-s3

El adaptador MUST poder apuntar tanto a MinIO local (con `endpoint_url` custom) como a AWS S3 (sin `endpoint_url`) mediante cambio de configuración ÚNICAMENTE. El código del adaptador NO cambia entre ambos entornos.

#### Scenario: misma codebase, MinIO local y AWS S3 se diferencian solo por config

- **GIVEN** dos conjuntos de `Settings`: `{endpoint_url: "http://minio:9000", ...}` y `{endpoint_url: None, region: "us-east-1", ...}`
- **WHEN** se instancia `S3StorageAdapter` con cada uno
- **THEN** el adaptador opera correctamente en ambos (no hay `if endpoint_url` en la lógica de negocio)
- _Verificación pytest:_ `test_adapter_works_with_minio_endpoint` + `test_adapter_works_without_endpoint_url` — ambos contra moto/MinIO fake

#### Scenario: credenciales y endpoint vienen de Settings (nunca hardcoded)

- **GIVEN** el código fuente del adaptador
- **WHEN** se inspeccionan los valores de endpoint, access_key, secret_key
- **THEN** todos provienen de `Settings` (inyectados); no existe ningún string literal de URL o credential en el adaptador
- _Verificación pytest:_ `test_no_hardcoded_credentials_in_adapter` — inspección AST o revisión de código

---

### Requirement: manejo-de-errores-de-storage

El adaptador MUST propagar errores de storage como excepciones tipadas (no como dicts ni strings). Un key inexistente en `get_object` MUST lanzar una excepción que el llamador pueda manejar sin importar `boto3`.

#### Scenario: get_object de key inexistente lanza StorageKeyNotFoundError

- **GIVEN** un bucket vacío
- **WHEN** se llama `await adapter.get_object(bucket="mobeats-kb-raw", key="nonexistent/file.pdf")`
- **THEN** se lanza `StorageKeyNotFoundError` (excepción del dominio, no `ClientError` de boto3)
- _Verificación pytest:_ `test_get_nonexistent_key_raises_domain_error` — assert `raises(StorageKeyNotFoundError)` no `ClientError`

#### Scenario: error de conexión con MinIO/S3 lanza StorageUnavailableError

- **GIVEN** un `S3StorageAdapter` con endpoint inexistente
- **WHEN** se llama cualquier operación
- **THEN** se lanza `StorageUnavailableError` (excepción del dominio)
- _Verificación pytest:_ `test_connection_error_raises_storage_unavailable`
