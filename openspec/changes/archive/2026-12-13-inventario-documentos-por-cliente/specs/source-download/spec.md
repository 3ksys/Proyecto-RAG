# Delta: source-download (capability nueva)

> **Change:** `inventario-documentos-por-cliente` — enmienda del diseño del 2026-12-11 (D14, D16–D21).
> Carril **Grande**: es una **superficie nueva de salida de datos** (entrega originales completos,
> incluidos los de sensibilidad restringido/confidencial cuando los grants lo permiten). Tier de
> review: 4R completo. Trazabilidad PRD: §3 (RBAC).
> Decisión de producto 5 (normativa): un usuario puede descargar el original de **cualquier** fuente que
> esté autorizado a ver, con sus permisos vigentes completos.

## Purpose

Entregar el archivo original de una fuente al usuario autorizado, desde el inventario del chat, sin
exponer URLs al portador, sin oráculo de existencia y con auditoría.

## ADDED Requirements

### Requirement: get-sources-download-autoriza-con-los-permisos-vigentes

`GET /sources/{source_id}/download` MUST autorizar con la dependencia `require_content_reader()`, que
entrega los `Claims` y el conjunto de colecciones legibles del perfil (`profile.collection_ids`),
resuelto desde Postgres **en cada request** (ADR-038), nunca del token. La descarga MUST responder 200
**solo si**, evaluado bajo el GUC de la org del token, la fila de la fuente existe, `deleted_at IS NULL`
**y** su `collection_id` pertenece a `profile.collection_ids`. El alcance seleccionado de una
conversación MUST NOT intervenir: no es una frontera de autorización. Quien abre una conversación
compartida descarga con **sus propios** permisos. La ruta no lleva `collection_id`. Sin bearer válido
MUST responder 401 como el resto del API. Unos claims con `sub` vacío MUST rechazarse antes del handler,
nunca con 200 ni con 500.

> Supuesto de spec: el rechazo por `sub` vacío es el 403 genérico, igual que en
> `require_admin_subject_many()`. `design.md` exige la guarda pero no fija el status; el `sub` es una
> propiedad del llamante, no del recurso, así que no abre un oráculo de existencia.

#### Scenario: un usuario autorizado descarga el original, incluida sensibilidad restringida

- **GIVEN** fuentes vivas en colecciones de sensibilidad pública, restringida y confidencial, y un usuario con grant sobre las tres
- **WHEN** pide la descarga de cada una
- **THEN** las tres responden 200 y el cuerpo es byte a byte el objeto crudo almacenado
- _Verificación pytest (integración, MinIO real):_ `test_download_returns_the_raw_object_for_every_granted_sensitivity` — **a crear**

#### Scenario: el alcance seleccionado no restringe la descarga

- **GIVEN** un usuario con A y B cuya conversación tiene seleccionado solo A
- **WHEN** descarga una fuente de B
- **THEN** responde 200
- _Verificación pytest (integración):_ `test_download_uses_full_grants_not_the_selected_scope` — **a crear**

#### Scenario: el receptor de una conversación compartida sin grant no descarga

- **GIVEN** una respuesta de inventario compartida con un usuario sin acceso a la colección del documento
- **WHEN** ese usuario pide la descarga del `source_id` del enlace
- **THEN** responde 404
- _Verificación pytest (integración):_ `test_shared_conversation_reader_downloads_with_own_grants` — **a crear**

### Requirement: toda-denegacion-es-el-mismo-404

Toda denegación MUST producir **la misma** respuesta 404 problem+json —mismo status, mismo cuerpo y
mismo conjunto de cabeceras con los mismos valores— para estas causas: id que no parsea como UUID,
fuente inexistente, fuente de otra org, fuente borrada, colección no concedida, grant revocado
después de producida la respuesta que contiene el enlace, y objeto crudo ausente en storage. La
comparación MUST normalizar solo `instance` (que por contrato RFC 7807 es el path pedido) y la
`Content-Length` derivada de él. Ninguna consulta a storage MUST ocurrir antes de autorizar. Los 404
MUST NOT auditarse uno por uno ni llevar el motivo en telemetría
(`§auditoria-al-terminar-sin-ruta-ni-sensibilidad`).

#### Scenario: las siete causas son indistinguibles

- **GIVEN** un usuario de la org 1 con acceso a A, y: un id `no-es-uuid`, un UUID inexistente, una fuente de la org 2, una fuente borrada de A, una fuente viva de B (no concedida), una fuente de A cuyo grant se revocó, y una fuente viva de A cuyo objeto crudo se eliminó de storage
- **WHEN** pide la descarga de cada una
- **THEN** las siete responden 404 con cuerpo idéntico byte a byte (tras normalizar `instance`) y las mismas cabeceras con los mismos valores
- _Verificación pytest (integración, frontera de seguridad, mutación obligatoria de cada conjunción de la condición de autorización):_ `test_every_download_denial_is_the_same_404` — **a crear**

#### Scenario: una denegación no toca storage

- **GIVEN** un `StoragePort` espía y una fuente de una colección no concedida
- **WHEN** se pide la descarga
- **THEN** responde 404 y `open_object` no se llamó
- _Verificación pytest (unit):_ `test_download_denial_never_calls_storage` — **a crear**

### Requirement: la-clave-de-storage-sale-de-la-fila-autorizada

La clave del objeto crudo MUST derivarse **solo** de la fila autorizada: su `storage_key`, o, si falta,
la derivación legada a partir de `org_id`, `source_id` y `config->>'filename'` con la **misma** función
compartida que usa el borrado de fuentes. Ningún valor del request (path, query, cabeceras) MUST
intervenir en la clave salvo el `source_id` ya resuelto a la fila.

#### Scenario: la descarga y el borrado derivan la misma clave legada

- **GIVEN** una fuente legada sin `storage_key`
- **WHEN** se derivan la clave de descarga y la de borrado
- **THEN** son iguales y provienen de la misma función
- _Verificación pytest (unit):_ `test_download_and_delete_share_the_raw_key_derivation` — **a crear**

### Requirement: entrega-por-streaming-sin-retener-la-conexion

El cuerpo MUST entregarse por streaming en bloques de 64 KiB desde `StoragePort.open_object`, nunca
cargando el objeto completo en memoria. La conexión de Postgres usada para autorizar MUST devolverse al
pool (COMMIT) **antes** de abrir el objeto en storage. MUST NOT emitirse redirect ni URL prefirmada.

#### Scenario: la conexión se libera antes del stream

- **GIVEN** un pool de tamaño 1 y una descarga en curso detenida a mitad del cuerpo
- **WHEN** llega una segunda request que necesita la base
- **THEN** la segunda progresa mientras la primera sigue transmitiendo
- _Verificación pytest (integración):_ `test_download_releases_the_pool_connection_before_streaming` — **a crear**

#### Scenario: nunca hay redirect

- **GIVEN** una fuente autorizada
- **WHEN** se pide la descarga sin seguir redirects
- **THEN** el status es 200, no 3xx, y no hay cabecera `Location`
- _Verificación pytest (integración):_ `test_download_streams_and_never_redirects` — **a crear**

### Requirement: cabeceras-de-descarga-seguras

Una respuesta 200 MUST llevar:

- `Content-Disposition: attachment; filename="<fallback ASCII>"; filename*=UTF-8''<pct-encoded>`, con
  el nombre tomado del basename de la clave cruda efectiva y saneado (sin CR, LF, comillas, `\`, `/` ni
  caracteres de control);
- `Content-Type` igual al `content_type` de la fuente solo si pertenece al conjunto cerrado de formatos
  soportados; si no, `application/octet-stream`;
- `Content-Length` del objeto, `X-Content-Type-Options: nosniff` y `Cache-Control: private, no-store`.

La configuración CORS del API MUST exponer `Content-Disposition` y `Retry-After`
(`Access-Control-Expose-Headers`): el primero para que el frontend lea el nombre; el segundo porque el
aviso del 429 ("reintentá en N segundos", `chat-query`) lee `Retry-After` desde una request
cross-origin, y un navegador oculta toda cabecera no expuesta.

#### Scenario: nombre UTF-8 y nombre hostil

- **GIVEN** fuentes cuyos nombres son `Límite de crédito.pdf` y `a"b\r\nSet-Cookie: x=1.pdf`
- **WHEN** se descargan
- **THEN** la primera trae `filename*=UTF-8''L%C3%ADmite%20de%20cr%C3%A9dito.pdf` y un fallback ASCII; la segunda no contiene CR, LF ni comillas en ninguna cabecera y no existe cabecera `Set-Cookie`
- _Verificación pytest (unit, mutación obligatoria del saneo):_ `test_download_content_disposition_is_encoded_and_sanitized` — **a crear**

#### Scenario: tipo fuera del conjunto cerrado cae a octet-stream

- **GIVEN** una fuente con `content_type = "text/html"`
- **WHEN** se descarga
- **THEN** `Content-Type` es `application/octet-stream`, y lleva `nosniff`, `private, no-store` y `attachment`
- _Verificación pytest (unit):_ `test_download_content_type_outside_the_closed_set_is_octet_stream` — **a crear**

#### Scenario: CORS expone Content-Disposition

- **GIVEN** una request con `Origin` permitido
- **WHEN** se descarga
- **THEN** `Access-Control-Expose-Headers` incluye `Content-Disposition`
- _Verificación pytest (integración):_ `test_cors_exposes_content_disposition` — **a crear**

#### Scenario: CORS expone Retry-After

- **GIVEN** una request con `Origin` permitido
- **WHEN** se descarga
- **THEN** `Access-Control-Expose-Headers` incluye `Retry-After` (el mismo test afirma ambas cabeceras; quitar `Retry-After` de `expose_headers` en `api/main.py` lo pone en rojo)
- _Verificación pytest (integración):_ `test_cors_exposes_content_disposition`

### Requirement: auditoria-al-terminar-sin-ruta-ni-sensibilidad

Al **terminar** el stream, el logger `mobeats_kb.audit` MUST emitir a nivel INFO una línea
`source_downloaded` con `org_id`, `actor_id` (= `claims.sub`), `source_id`, `collection_id`, `bytes` y
`outcome` (`complete` o `aborted`). La línea MUST NOT llevar nombre de archivo, ruta ni sensibilidad. El
span `source.download` MUST llevar solo `outcome`, bytes, `source.download.denied` y
`source.download.ratelimit_degraded`; MUST NOT llevar ids de actor ni de colección. Un 404 MUST NOT
producir línea de auditoría.

#### Scenario: una descarga completa deja una línea con sus campos y sin nombre

- **GIVEN** el logger raíz real capturado (nunca `caplog`)
- **WHEN** una descarga termina completa y otra se corta a mitad
- **THEN** hay exactamente dos líneas `source_downloaded`, con `outcome=complete` y `outcome=aborted`, y ninguna contiene el nombre del archivo, su ruta ni su sensibilidad
- _Verificación pytest (integración):_ `test_download_audit_line_is_emitted_at_stream_end_without_name_or_path` — **a crear**

#### Scenario: un 404 no se audita y el span no dice el motivo

- **GIVEN** el logger raíz real y el fixture `span_exporter`
- **WHEN** se pide la descarga de una fuente no concedida
- **THEN** no hay línea `source_downloaded` y el span tiene `source.download.denied = true` sin ningún atributo de motivo, actor ni colección
- _Verificación pytest (unit):_ `test_download_denial_is_counted_not_audited` — **a crear**

### Requirement: limite-de-tasa-por-usuario-en-valkey

> **Supuesto confirmado como tal (no medido):** umbrales 30 por minuto y 300 por hora; ajustables por
> `SOURCE_DOWNLOAD_LIMIT_PER_MINUTE` / `SOURCE_DOWNLOAD_LIMIT_PER_HOUR` en el ConfigMap.

Cada request autenticada a la descarga —incluidas las que terminan en 404— MUST contar en dos ventanas
fijas en Valkey por `(org_id, sub)`: una por minuto y una por hora. Superada cualquiera, MUST responder
429 problem+json con `Retry-After` en segundos, sin tocar la base ni storage. Si Valkey no responde, la
request MUST seguir (fail-open) con un WARNING y `source.download.ratelimit_degraded = true` en el span:
el límite es defensa en profundidad, no la frontera.

#### Scenario: la request 31 del minuto es 429 con Retry-After

- **GIVEN** un usuario que hizo 30 descargas en el minuto en curso
- **WHEN** hace la 31.ª
- **THEN** responde 429 problem+json con `Retry-After` entero positivo, y el storage no se llamó
- _Verificación pytest (unit):_ `test_download_rate_limit_returns_429_with_retry_after` — **a crear**

#### Scenario: el límite es por usuario y por org

- **GIVEN** el usuario U1 en su límite
- **WHEN** descarga U2 de la misma org
- **THEN** U2 recibe 200
- _Verificación pytest (unit):_ `test_download_rate_limit_is_keyed_by_org_and_user` — **a crear**

#### Scenario: con Valkey caído la descarga pasa y se marca

- **GIVEN** un rate limiter cuyo Valkey lanza error de conexión
- **WHEN** se pide una descarga autorizada
- **THEN** responde 200, hay un WARNING y el span lleva `source.download.ratelimit_degraded = true`
- _Verificación pytest (unit):_ `test_download_rate_limit_fails_open_when_valkey_is_down` — **a crear**

### Requirement: storage-no-disponible-tras-autorizar-es-503

Si la autorización ya pasó y storage no está disponible **al abrir el objeto** (antes de enviar
cabeceras o bytes), la ruta MUST responder 503 `application/problem+json` genérico: sin clave, bucket,
ruta ni causa (la causa se registra, nunca se devuelve). La respuesta lleva las cabeceras CORS como
cualquier otro error del API. El span `source.download` MUST cerrarse con `outcome =
storage_unavailable` y `source.download.denied = false`, sin ids. No se escribe línea de auditoría
`source_downloaded`: no hubo descarga. `StorageKeyNotFoundError` MUST seguir siendo el mismo 404 de
toda denegación, y `StoragePermanentError` (configuración rota, no transitorio) MUST seguir siendo 500.

Un fallo de storage **a mitad del stream** no puede cambiar el status (las cabeceras ya salieron): el
cuerpo se cierra, el span y la línea de auditoría llevan `outcome=aborted` y MUST NOT figurar como
`complete`.

#### Scenario: storage caído al abrir devuelve un 503 genérico

- **GIVEN** una fuente autorizada y un storage que lanza `StorageUnavailableError` al abrir
- **WHEN** se pide la descarga
- **THEN** responde 503 problem+json sin la clave, el bucket ni la causa, sin `Content-Disposition`, y el span lleva `outcome = storage_unavailable`; con storage recuperado la misma request responde 200
- _Verificación pytest (unit):_ `test_download_storage_unavailable_on_open_is_a_generic_503_problem`
- _Verificación pytest (integración, MinIO y Postgres reales):_ `test_download_storage_unavailable_is_a_generic_503_with_cors`

#### Scenario: un error permanente de storage sigue siendo 500

- **GIVEN** una fuente autorizada y un storage que lanza `StoragePermanentError` al abrir
- **WHEN** se pide la descarga
- **THEN** responde 500 sin filtrar la causa
- _Verificación pytest (unit):_ `test_download_storage_permanent_error_stays_a_500`

#### Scenario: un fallo a mitad del stream no se audita como éxito

- **GIVEN** una descarga cuyo storage falla después del primer bloque
- **WHEN** el stream termina
- **THEN** hay exactamente una línea `source_downloaded` con `outcome=aborted`, ninguna con `outcome=complete`, y el span lleva `outcome = aborted`
- _Verificación pytest (unit):_ `test_download_storage_failure_mid_stream_never_audits_a_success`

### Requirement: la-descarga-figura-en-openapi

La ruta MUST figurar en el esquema OpenAPI con sus respuestas 200 (binaria), 401, 404, 429 y 503.

#### Scenario: el esquema publica la ruta y sus respuestas

- **GIVEN** la app de producción
- **WHEN** se genera `openapi.json`
- **THEN** existe `GET /sources/{source_id}/download` con respuestas 200, 401, 404, 429 y 503
- _Verificación pytest (unit):_ `test_openapi_documents_the_source_download_route` — **a crear**
