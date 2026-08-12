# Delta for ingestion-pipeline

| Field | Value |
|---|---|
| Capability | `ingestion-pipeline` |
| Base spec | `openspec/changes/bloque-3-api-ingesta/specs/ingestion-pipeline/spec.md` |
| Change | `web-source-upload-and-delete` |
| Design ref | `design.md` — I-2, I-3, D8, D9, D10, fence interleaving table |
| Why affected | The worker's pipeline (`IngestDocumentUseCase.execute`) gains delete-awareness (D8 fences) and a storage-key parity guard (D9/D10); this modifies the existing pipeline's behavior rather than adding a separate capability. |

## MODIFIED Requirements

### Requirement: pipeline-descarga-raw-parsea-chunk-persiste

`IngestDocumentUseCase.execute(source)` DEBE implementar el pipeline en este orden:

0. Antes de descargar el objeto raw, verificar si el source fue soft-deleteado; si lo fue, abortar de inmediato — sin escribir status y sin lanzar excepción (no se reintenta).
1. Descargar el contenido raw del source desde storage.
2. Guardar la copia canónica del raw en storage antes del parseo, usando la misma clave ya registrada en el `storage_key` del source.
3. Pasar los bytes raw al parser correspondiente (PDF/DOCX/TXT).
4. Pasar el texto parseado al servicio de chunking.
5. Inmediatamente antes de persistir los chunks, volver a verificar bajo row lock si el source fue soft-deleteado; si lo fue, abortar — sin escribir status y sin lanzar excepción.
6. Persistir los chunks resultantes e indexarlos.
7. Marcar el source como `completed`.

El use case DEBE depender solo de puertos, nunca directamente de `boto3`/`arq`/`aioboto3`/`pypdf`/`python-docx`. El objeto raw que el pipeline escribe en storage DEBE usar la misma clave ya registrada en el `storage_key` del source: un source NO DEBE terminar nunca con dos objetos raw distintos.

(Antes: el pipeline no tenía conciencia del borrado — un delete commiteado mientras un job estaba en vuelo dejaba chunks plenamente consultables y podía recrear un objeto raw ya purgado. Ver design.md I-3, D8, D9.)

#### Scenario: un source manual PDF/DOCX/TXT produce chunks con metadata correcta

- GIVEN un source con contenido real ya almacenado
- WHEN el worker ejecuta el pipeline
- THEN los chunks se persisten con `org_id`/`project_id`/`source_id` correctos, texto no vacío y todavía sin embedding

#### Scenario: el raw del documento se guarda antes del parseo, sin crear un segundo objeto

- GIVEN un source cuya clave canónica coincide con su `storage_key`
- WHEN el pipeline corre
- THEN la copia canónica del raw queda guardada antes de que el parser reciba los bytes, y el bucket contiene exactamente un objeto raw para ese source

#### Scenario: el objeto raw se descarga usando la propia storage_key del source

- GIVEN un source con `storage_key`
- WHEN el pipeline corre
- THEN el objeto descargado de storage es exactamente el que referencia esa clave, y no se crea ningún objeto separado para el mismo source

#### Scenario: un delete commiteado antes de la descarga aborta el pipeline sin efectos

- GIVEN un source cuyo delete ya commiteó
- WHEN el worker llega a la verificación previa a la descarga
- THEN el pipeline aborta antes de descargar el objeto raw; sin chunks, sin documentos en OpenSearch, sin escritura de status y sin lanzar excepción

#### Scenario: un delete commiteado entre la descarga y el lock de persistencia aborta sin escrituras

- GIVEN un delete que commitea después de que el worker descargó el objeto raw pero antes de que tome el lock previo a persistir
- WHEN el worker llega a la verificación previa a persistir
- THEN aborta antes de persistir chunks — sin chunks, sin documentos en OpenSearch, sin objeto raw duplicado y sin lanzar excepción

#### Scenario: un delete que llega mientras el worker ya tiene el lock espera y después limpia lo commiteado

- GIVEN un worker que ya pasó la verificación previa a persistir y está completando la transacción de ingesta
- WHEN se emite un delete para el mismo source
- THEN el delete procede solo después de que la transacción de ingesta commitea, y entonces soft-deletea exactamente esos chunks y purga el índice y el objeto raw — el source termina no consultable
