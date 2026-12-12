# Delta: storage-s3

> **Change:** `inventario-documentos-por-cliente` (diseño D18). La descarga entrega el original por
> streaming; `StoragePort` suma `open_object`, que no carga el objeto en memoria (el pod API tiene
> límite de 1 Gi).

## MODIFIED Requirements

### Requirement: storageport-adaptador-s3

MUST existir `S3StorageAdapter` que implementa `StoragePort` (`put_object`, `get_object`, `delete_object`, `open_object`) usando la API S3 (compatible con MinIO y AWS S3). `aioboto3` (o `boto3` en modo sync si aplica) MUST ser la única dependencia de storage, importada SOLO dentro del adaptador. El dominio/aplicación MUST depender solo del `StoragePort` ABC.

(Previously, `inventario-documentos-por-cliente`: el puerto tenía tres operaciones, sin `open_object`.)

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

## ADDED Requirements

### Requirement: open-object-entrega-el-objeto-por-bloques

`open_object(bucket, key)` MUST devolver un `StoredObject` con `content_length` (del objeto en S3) y
`chunks`, un iterador asíncrono de bloques de a lo sumo 64 KiB cuya concatenación es exactamente el
objeto. MUST NOT leer el objeto completo en memoria. Una clave inexistente MUST lanzar
`StorageKeyNotFoundError` **al abrir**, antes de entregar ningún bloque; un error de conexión MUST
lanzar `StorageUnavailableError`. Si el consumidor deja de iterar, el cuerpo subyacente MUST cerrarse.

#### Scenario: los bloques reconstruyen el objeto y respetan el tamaño máximo

- **GIVEN** un objeto de 200 KiB en MinIO
- **WHEN** se abre con `open_object` y se iteran los bloques
- **THEN** ningún bloque supera 64 KiB, la concatenación es byte a byte el objeto y `content_length == 204800`
- _Verificación pytest (integración, MinIO):_ `test_open_object_streams_bounded_chunks_that_rebuild_the_object` — **a crear**

#### Scenario: una clave inexistente falla al abrir

- **GIVEN** un bucket sin la clave pedida
- **WHEN** se llama `open_object`
- **THEN** lanza `StorageKeyNotFoundError` sin haber entregado ningún bloque
- _Verificación pytest (integración):_ `test_open_object_missing_key_raises_before_any_chunk` — **a crear**

#### Scenario: abandonar la iteración cierra el cuerpo

- **GIVEN** un objeto abierto con `open_object`
- **WHEN** el consumidor lee un bloque y cierra el iterador
- **THEN** el cuerpo de la respuesta S3 queda cerrado
- _Verificación pytest (unit):_ `test_open_object_closes_the_body_when_iteration_stops` — **a crear**
