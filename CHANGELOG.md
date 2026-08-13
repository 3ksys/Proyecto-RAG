# Changelog

Todos los cambios notables de **Mobeats Knowledge Platform** se documentan en este archivo.

El formato sigue [Keep a Changelog 1.1.0](https://keepachangelog.com/es-ES/1.1.0/)
y el proyecto adhiere a [Semantic Versioning 2.0.0](https://semver.org/lang/es/).

> **Manejo de versión.** La versión canónica del producto vive en
> [`apps/backend/pyproject.toml`](apps/backend/pyproject.toml) (`version`). Cada release etiquetado
> (`vX.Y.Z`) debe coincidir con esa versión y con el encabezado de sección correspondiente en este archivo.
> Mientras el producto sea pre-1.0.0, la API y el contrato de despliegue pueden cambiar entre versiones menores.

## [Unreleased]

Dos cambios sobre la gestión de fuentes ya están **mergeados en `dev` y desplegados en AWS `dev`**,
fuera del tag `v0.11.0`. Sus specs viven mergeados en [`openspec/specs/`](openspec/specs/) y sus
artefactos en [`openspec/changes/archive/`](openspec/changes/archive/).

### Added

- **Subida e ingesta de fuentes desde la UI** (`web-source-upload-and-delete`, merge `50b0dbfd`) —
  `POST /projects/{id}/sources/upload` multipart con lectura acotada y cap de 25 MiB (413/415/422/400),
  `GET /projects/{id}/sources/formats` derivado del registry de parsers, y un selector de tipos de
  archivo en el form. Formatos soportados hoy: PDF, DOCX, TXT.
- **Borrado de fuentes con confirmación y purga** — `DELETE /projects/{id}/sources/{source_id}`
  (`Action.DELETE`, 204 idempotente, 409 por timeout de lock). Purga el objeto raw de S3 y **todas** las
  referencias del índice de OpenSearch. No es borrado de nivel compliance: el texto de los chunks
  sobrevive en Postgres bajo `deleted_at`.
- **Vallas borrado-vs-ingesta** — re-chequeo bajo row lock antes de la **primera escritura de cualquier
  tipo** del pipeline, no sólo antes de persistir chunks. Cierra la carrera en que un borrado commiteado
  durante un job en vuelo dejaba chunks consultables o recreaba un objeto raw ya purgado.
- **Columna `sources.storage_key`** + migración `d5e6f7a8b9c0`, con la invariante de identidad de clave:
  el basename sanitizado es el único nombre de archivo que llega a `config`.
- **Límites de tiempo por operación en el `apiClient`** (`sources-debt-paydown`, merge `c7024e22`) —
  un único chokepoint de `fetch` con `AbortController` y un tramo por tipo de operación.
- **Campo `failure_code` en el listado de fuentes** — conjunto **cerrado** derivado en el servidor. La
  excepción cruda **nunca** cruza al cliente: queda en los logs y el frontend renderiza la copy. La query
  selecciona sólo `config->>'error'`, nunca el blob completo, porque `config` también guarda `api_key`
  para las fuentes `openproject`.
- **`content_type` y nombre derivados del archivo elegido** — el `content_type` sale del registry de
  formatos (MIME primero, extensión como respaldo) y el nombre se completa con el nombre del archivo sin
  la última extensión, sólo si está vacío. El select sigue visible como override y ofrece siempre una
  opción vacía, para que un estado sin tipo no se represente eligiendo la primera opción real.
- **Tokenizer BGE-m3 horneado en la imagen** — el builder baja `tokenizer.json` con
  `ADD --checksum=sha256:…` desde una revisión pineada de `BAAI/bge-m3` y el runtime lo carga de disco.
  La ingesta **ya no sale a Hugging Face en runtime**. Mueve [ADR-025](docs/adr/ADR-025-bge-token-counter-infra.md)
  de aspiración a comportamiento desplegado. Verificado en el worker desplegado: el archivo en la imagen
  tiene exactamente los 17098108 bytes de la revisión fijada.
- **Relevamiento de casos de uso RAG con análisis técnico por grupo** (`docs/planning/use-cases/`) —
  el relevamiento de mercado del equipo de análisis (`casos-de-uso-rag-empresas.md`, 30 casos en 6
  grupos + 4 funcionalidades transversales, con complejidad y notas por caso) más un análisis
  detallado por grupo (`01`-`06`) contrastado contra el código real de v0.11.0. Cada análisis
  documenta qué cubre la plataforma hoy (con evidencia en archivos), los gaps, y un catálogo
  acumulado de building blocks (BB1-BB35) con ranking de apalancamiento cruzado (doc `06`, §7).
  Hallazgos verificados destacables: el RLS solo aísla por `org_id` (el aislamiento por proyecto es
  100% capa de aplicación), el historial de versiones de ADR-021 es inalcanzable vía puertos (MinIO
  sobrescribe el RAW, OpenSearch borra físicamente), el campo `author` del PRD nunca se implementó,
  el conector OpenProject es solo schema, y `filters` del `query_analyzer` es código muerto.

### Changed

- **`openspec/specs/` ya no está vacío.** Primera ejecución de la fase archive del proyecto: los **11**
  cambios acumulados fueron archivados y sus **65** deltas consolidados en **57 capabilities**
  (340 requisitos, 811 escenarios). En los specs mergeados el encabezado es `## Requirements`, no
  `## ADDED Requirements` — un spec principal no es un delta.
  **Rompe enlaces**: lo que apuntaba a `openspec/changes/<nombre>/` ahora vive en
  `openspec/changes/archive/<nombre>/`. Detalle y salvedades en
  [`ARCHIVE-REPORT-2026-08-12.md`](openspec/changes/archive/ARCHIVE-REPORT-2026-08-12.md).

### Fixed

- **Una subida que expiraba afirmaba que la fuente no se había creado.** El texto era idéntico al de un
  rechazo confirmado del servidor, cuando el objeto en S3, la fila en `sources` y el job encolado pueden
  existir igual. Ahora la copy dice que el resultado es desconocido y pide revisar la lista, y el listado
  se refresca ante un timeout. Los 426 tests verdes no podían detectarlo: un test **fijaba** el
  comportamiento equivocado, afirmando la copy genérica para un error sin `status`.
- **UUIDs no canónicos en el path del `DELETE` filtraban contenido recuperable.** Devolvían 204 sin purgar
  nada de OpenSearch, sobre una fila que el listado ya ocultaba. Ambas purgas se manejan ahora desde el id
  canónico de la fila, no desde el string del path.
- **El cap de subida no era exigible.** Con `File(...)` de FastAPI, Starlette ya había spooleado el cuerpo
  antes de que el handler pudiera medirlo. Reemplazado por una lectura acotada que corta en el límite.

### Deuda técnica / pendientes

Backlog abierto post-0.10.0 (algunas arrastradas de las *Known limitations* de B8). Sin orden de prioridad estricto.

**Fuentes**
- **Carrera TOCTOU en la detección de duplicados por nombre** (`source-duplicate-detection`) —
  el chequeo de `(project_id, name)` corre a nivel aplicación, sin constraint única en la base de
  datos (decisión deliberada de esta iteración). Dos creaciones concurrentes con el mismo nombre
  pueden pasar ambas el chequeo y coexistir como dos fuentes activas con el mismo nombre. La
  ventana es más ancha en el camino multipart (`POST .../sources/upload` — abarca toda la subida
  del archivo, I-DUP-2) que en el JSON (`POST .../sources` — chequeo y `INSERT` en la misma
  transacción). Limitación aceptada y documentada, no un defecto a resolver acá — probada
  directamente en `tests/integration/test_duplicate_name_race.py::test_concurrent_same_name_creates_can_both_succeed`.
- **Dos overwrites simultáneos del mismo `source_id` bloquean, no fallan** (`source-duplicate-detection`) —
  `repoint_manual_payload` (design.md D8) no tiene `lock_timeout`, a diferencia del `DELETE`
  (`source_repository.py`, `SET LOCAL lock_timeout` vía `Settings.delete_lock_timeout_ms`, CF-2).
  El segundo request de overwrite espera a que el primero commitee o haga rollback en vez de
  recibir un 409 por timeout. Riesgo de latencia aceptado y documentado, no de corrección — la
  UPDATE guardada (`WHERE ... AND deleted_at IS NULL AND source_type = 'manual'`) sigue siendo
  segura bajo esa espera.

**CI/CD**
- **Build siempre-on** — `build:api`/`build:frontend` rebuildean en cada push a `dev`, incluso commits de solo-docs. El filtro por `changes` quedó DIFERIDO: `rules:changes` es inconsistente en los merge commits de `dev` (ver `infra.yml`) → riesgo de deploy stale silencioso. El fix robusto depende del runner in-VPC (abajo).
- **Runner dedicado dentro de la VPC del EKS** — `deploy:dev` usa un túnel SSM best-effort (el jump host rota). Un runner in-VPC elimina el túnel y habilita cache de registry + build selectivo seguro.
- **Security scan** — sumar trivy sobre las imágenes ECR + `pip-audit` / `npm audit`, antes de prod.
- **Camino a prod sin cablear** — `qa-gate` y `deploy-prod` son placeholders; `build` no corre en `main` (no hay imágenes prod).

**RAG / datos**
- **Connector de Google Drive** — la ingesta en AWS fue por script batch; falta el connector automático.
- **OCR de PDFs escaneados** — los PDFs sin capa de texto no se parsean.
- **Rotar el secret master de RDS**.
- **Validar calidad de Haiku en español** — el `generator` corre en Haiku 4.5; validar con más queries del corpus antes de darlo definitivo (revertir = `bedrockFastModelId`).

**Auth / seguridad**
- **Relevamiento de roles finos** — Tekiio accede con `viewer` genérico; definir qué personas necesitan `analyst`/`qa`/etc. (el RBAC ya soporta los 5 roles; solo se actualiza `roles_json`).
- **WAF para prod** — se sacó el filtro de IP del ALB (Cognito es el gate); sumar WAF como control de red flexible en prod.
- **MFA en Cognito** — el pool lo soporta; evaluar activarlo para prod.
- **Silent renew degradado con Cognito** — `prompt=none` no refresca transparente; al expirar el token el usuario re-loguea.

**Frontend / UX**
- **Grounding-scope (Phase 4) — DIFERIDO, no empezado.** Ojo con la redacción anterior de este ítem: decía que los checkboxes y el hover-excerpt "son de UI" y faltaba cablearlos, lo que sugiere que la interfaz existe y está desconectada. **No es así**: la afordancia nunca se construyó. `DocumentsSidebar` es read-only y lo declara en su docstring, hay un test que asserta que NO se renderizan checkboxes (`test_no_grounding_checkboxes_rendered`), y `lib/citations.ts` deriva los títulos del basename de la URL sin leer nunca `excerpt`/`page`. O sea que nadie ve una opción que no funcione. Construirlo es un feature de punta a punta y una decisión de producto, no un cableado pendiente: (a) afordancia de selección en el panel de Fuentes; (b) filtrado por documento en el retrieval — hoy `RetrievalPort.semantic_search(query_vector, project_id, top_k)` no acepta filtro por fuente, así que cambia el puerto, el adapter pgvector y el schema de `POST /query`; (c) servir el excerpt real del chunk para el hover.

**Observabilidad**
- **Observabilidad OFF en dev** — la imagen del OTel collector migró a GHCR (`ErrImagePull` en Docker Hub) y no hay backend OTLP; reactivar con la imagen de GHCR + endpoint OTLP externo.
- **Todo el logging `INFO` del worker se descarta en silencio.** El worker arranca por el CLI de `arq`, que configura **sólo** el logger `arq`; nada en `apps/backend/src` configura handlers (salvo `backfill_search_index.py:49`, que es un script aparte). Un `logger.info(...)` de cualquier logger `mobeats_kb.*` no tiene handler propio, propaga al raíz, el raíz tampoco tiene, y cae en `logging.lastResort` — **que sólo emite WARNING o superior**. Ya costó algo concreto: el log de rama del tokenizer (`bge_token_counter.py:110,116`) se agregó como `RESIL-005` precisamente para hacer observable un fallback silencioso a la red, y **nunca se imprime**; los `logger.warning(...)` de `ingest_document.py` (`RESIL-003`) sí salen. Dos arreglos del mismo lote, uno entregado y el otro no, separados sólo por el nivel. Arreglo preferido: configurar logging en el composition root del worker (`basicConfig(level=INFO)` o un `dictConfig` que cubra `mobeats_kb.*`) en lugar de subir esa línea a `warning` — el problema de fondo es que el worker está mudo entero, no esa línea. **Lección transferible: un test con `caplog` prueba que la llamada ocurre, nunca que el registro se emite; sólo es end-to-end si además verifica que existe un handler al nivel correcto.**
- **Desviación de toggles de B7 sin resolver** — el requisito `doble-toggle-por-perfil-correcto` ([`openspec/specs/signoz-helm-deploy/spec.md`](openspec/specs/signoz-helm-deploy/spec.md), nota `DESVIACIÓN CONOCIDA`) manda `observability.enabled: true` / `otelCollector.enabled: true`, y `charts/mobeats-kb/values-local.yaml:326,333` tienen `false`. **No fue descuido**: el comentario del propio archivo explica que con `observability.enabled: true` y sin Service del collector, el exporter OTLP de la api reintenta y degrada a CrashLoop. Los otros dos perfiles sí satisfacen la tabla. Decisión pendiente: enmendar el requisito para registrar la excepción del perfil demo, o restaurar el values.

**Tests / calidad**
- **2 tests de `ChatPanel` en cuarentena (`it.skip`)** — el mock da `isSuccess`+`data` pero el panel renderiza la respuesta desde el historial de mensajes (al enviar), no del data; reescribir simulando el submit. El componente funciona en prod.
- **Flake de vitest en Windows — NO REPRODUCIBLE (investigado 2026-07-28).** El ítem decía que `ChatComposer`/`ChatPanel`/`CreateSourceForm` daban timeouts intermitentes con el pool default y que había que fijar `--pool=threads` en la config. **No se pudo reproducir**: 11 corridas verdes seguidas con el pool default (3 sobre los archivos señalados en aislamiento + 8 de suite completa), 294 passed / 2 skipped en todas. Descartadas las explicaciones fáciles: vitest **nunca se actualizó** (4.1.8 desde el scaffold, o sea el flake se observó con esta misma versión), y los 2 tests de `ChatPanel` en cuarentena lo están por otro motivo documentado (el mock del `isSuccess`), no por flakiness. Tampoco se cambió el pool a `threads`: medido, no es materialmente más rápido (35.0 s vs 33.3 s de promedio, con una varianza intra-pool de hasta 10.4 s que se come la diferencia), y `forks` es el default de vitest por aislamiento — apartarse sin evidencia sería cargo cult. **Dato relevante para quien lo retome**: el workaround `--pool=threads` NO está escrito en ninguna parte del repo, y CI corre `npm test` → `vitest run` con el pool DEFAULT, siempre en verde. O sea que el pipeline nunca usó la mitigación y aun así no falla, lo que apunta a que era una condición local de la máquina Windows y no un problema del suite. Si reaparece: capturar el log del timeout ANTES de cambiar config, y anotar la carga de la máquina.

## [0.11.0] - 2026-07-29

Release de **confiabilidad**: se cierra el falso verde de CI (la integración ahora se
ejercita de verdad, con gate que lo hace irreversible), se destraba el **retrieval
híbrido en AWS** —que venía degradado a semantic-only en silencio desde B8— y se suma
**logout server-side** con revocación inmediata de JTI.

### Added

- **Gate de cobertura de integración** — el suite de integración ya no puede saltarse en
  silencio. `tests/support/integration_gate.py` + hooks en `conftest.py` imprimen **siempre**
  un resumen cuando hay tests de integración skipeados, y con `KB_REQUIRE_INTEGRATION=1`
  cualquier skip falla la sesión. Arranca **apagado**: sin la variable, el resultado del
  pipeline no cambia (solo se suma la línea de aviso al log). Dos exenciones explícitas:
  `requires_docker_cluster` (tests que necesitan un **cluster** Postgres dedicado, no solo
  una base — los roles son cluster-wide) y los skips declarados por el autor
  (`@pytest.mark.skip`/`skipif`), que son exclusiones deliberadas y no fallas de entorno.

- **La cobertura de integración ahora se ejercita de verdad en CI, y no puede volver a
  saltarse en silencio** — `test:backend` levanta Postgres (pgvector), Valkey, MinIO y
  OpenSearch como `services:` del job, y `KB_REQUIRE_INTEGRATION=1` hace que un skip por
  falta de infraestructura FALLE el job. Antes las ~23 suites de integración se colectaban,
  se skipeaban una por una y `pytest` salía 0: el pipeline daba verde sin haber ejercitado
  RLS multi-tenant, pgvector, la cola ARQ ni la blacklist de JWT. Verificado en dev: 998
  tests, los 2 únicos skips restantes son exenciones explícitas.
- **`scripts/validate-ci-yaml.py` (+ `task ci:validate`)** — valida el contrato de GitLab CI
  antes del push: que cada item de `script` sea un string, y que los nombres de variables de
  job sean identificadores exportables por bash. Corre LOCAL por necesidad: cuando un archivo
  de pipeline es inválido GitLab no ejecuta NINGÚN job, así que un job de CI que lo validara
  nunca llegaría a correr. Las dos clases de error que cubre ya rompieron el pipeline una vez
  cada una.

- **Logout server-side: revocación inmediata del JTI** — nuevo `POST /auth/logout` que revoca
  el token con el que se llama. Antes el logout era 100% client-side: se borraba la sesión OIDC
  del navegador pero el access token seguía VÁLIDO hasta expirar, así que quien lo hubiera
  capturado podía seguir usándolo. Toda la infraestructura de revocación ya existía sin usar
  (`BlacklistPort`, `ValkeyBlacklistAdapter` con TTL = exp - now, `AuthPort.revoke`, y la
  consulta fail-closed de `is_revoked` en cada request): faltaba únicamente la ruta HTTP, así
  que `revoke` era código muerto. El frontend ahora la llama desde `logout()`, **best-effort**:
  si el backend falla el logout local sucede igual, porque abortarlo dejaría al usuario
  atrapado con la sesión abierta — peor que el comportamiento anterior. Revoca el `jti` de los
  claims YA verificados (nunca uno del body) y no tiene gate de RBAC, porque cerrar tu propia
  sesión no es una acción privilegiada y gatearla dejaría sin salida al rol `viewer`, que es
  con el que accede Tekiio.

### Changed

- **Los servicios de infraestructura de los tests son dual-mode: testcontainer o servicio
  externo** — `tests/support/{postgres,valkey,s3,opensearch}_endpoint.py` unifican fixtures que
  estaban duplicadas en 14 módulos. En local siguen usando testcontainers; con
  `KB_TEST_*_HOST` se conectan a servicios provistos, que es lo que permite correr integración
  en un runner sin daemon Docker. Cada uno trae un guard **fail-closed** para que una variable
  mal apuntada a una instancia real se detenga en vez de destruir datos: Valkey se niega a
  `FLUSHDB` una base con keys, MinIO a usar un bucket con objetos (y sólo borra el bucket si lo
  creó él), y OpenSearch a tocar un cluster que ya tenga índices bajo `mobeats-kb-chunks*` —
  que es el nombre de índice de PRODUCCIÓN. NOTA sobre el runner: medido con un job probe, es
  **docker+machine PRIVILEGIADO con `network_mode = "host"`**, no Kubernetes executor como dice
  ADR-010. O sea `docker:dind` era técnicamente viable; se eligió igual el camino de servicios
  externos porque no depende de privilegios (revocables), evita Docker anidado y evita la
  fricción de testcontainers+Ryuk dentro de dind. **ADR-010 quedó desactualizado y conviene
  corregirlo.**
- **Fixtures Postgres dual-mode: testcontainer o servicio externo** —
  `tests/support/postgres_endpoint.py` unifica las fixtures que estaban duplicadas en 12
  módulos de integración. En local siguen usando testcontainers; con `KB_TEST_POSTGRES_HOST`
  se conectan a un Postgres ya provisto (un `services:` de CI), provisionando **una base
  throwaway por fixture** para preservar el aislamiento que daba un contenedor por módulo.
  Es seguro porque la migración RLS crea el rol `mobeats_app` de forma idempotente. Colapsa
  además el armado de URL, el subprocess de `alembic upgrade head` y el retry de conexión
  (los tres estaban copiados en ~10 archivos). Modo externo ~2.4x más rápido: no arranca un
  contenedor por módulo.

- **Los fakes de `LLMPort` HEREDAN del puerto en vez de duck-typearlo** — los 5 fakes del
  suite (`_FakeLLM` de conftest, `_FakeLLM` de test_query_endpoint, `_FakeLLMValidate`,
  `_FakeLLMAdapter`, `_FakeLLMAdapterB3`) ahora extienden `LLMPort`. Mientras eran
  duck-typed, cada método nuevo del puerto podía driftear en silencio en cualquiera de
  ellos — y así fue: cuando el puerto ganó `generate_with_usage`, faltó en 3 fakes y dejó
  7 tests de integración rotos que nadie vio porque la integración no corría en CI.
  Heredando, Python exige los métodos abstractos al instanciar y los concretos llegan
  gratis, así que los overrides redundantes de `generate_with_usage` se borraron. El bug
  deja de ser posible en vez de depender de un test que haya que acordarse de correr.
  GOTCHA al migrar: el default del puerto llama `generate(system, messages, max_tokens,
  temperature)` **posicionalmente**, así que hubo que corregir las firmas `(self, system,
  messages, **kwargs)` que de otro modo explotaban con `TypeError`.

### Fixed

- **Login en bucle infinito sin ningún mensaje de error** — un usuario provisionado sin los
  custom attributes en el IdP (`custom:org_id` / `custom:project_ids`) quedaba rebotando entre
  `/login` y `/auth/callback` para siempre, con la pantalla de login en blanco y la consola
  vacía. Tres fallas mudas encadenadas: `authStore.setSession()` descartaba el token con un
  `clear()` que no devolvía ni logueaba nada; `handleCallback()` navegaba a `/chat` **igual**,
  aunque el store hubiera quedado `anon`, y ahí el `AuthGuard` lo pateaba de vuelta a `/login`
  (el IdP seguía con sesión válida, así que el siguiente intento volvía al callback). Ahora
  `setSession` devuelve el motivo (`missing_claims` con los claims faltantes / `expired` /
  `malformed_token`), `handleCallback` sólo va a `/chat` cuando la sesión quedó realmente
  autenticada y si no redirige con `?error=<código>` + un `console.error` que nombra los claims
  ausentes, y la página de login muestra el mensaje correspondiente — `no_access` (falta
  provisioning: el usuario no puede hacer nada, tiene que verlo un operador) se distingue de
  `invalid_token` y de `callback_failed` (falló el intercambio del code). `silentRenew` tenía el
  mismo agujero: podía resolver bien y recibir un token que el store rechazaba, dejando al
  usuario en una página protegida con el store en `anon`; ahora también redirige con el motivo.
  Del review salieron dos endurecimientos más: un claim **presente pero vacío** (`org_id: ""`,
  `project_ids: []`) se rechaza igual que uno ausente — antes llegaba a `authed` con scope vacío y
  el usuario entraba sin ver nada, porque la RLS lo dejaba afuera de todas las filas —, y el guard
  de códigos de error usa `Object.hasOwn` en vez de `in`, que recorría la cadena de prototipos y
  dejaba pasar `?error=constructor` resolviendo a una función en lugar de a un mensaje.
- **Runbook de alta de usuarios: comandos que no corrían y tenant equivocado** — los comandos
  manuales de `docs/setup/auth-access.md` (§4 Opción B y §5) usaban la sintaxis shorthand
  `Name=…,Value=…` para `custom:roles_json`, que el AWS CLI **no puede parsear** cuando el valor
  es JSON: fallaban con `Expected: '=', received: '"'`. Peor, la doc daba como tenant de dev los
  UUIDs del seed job (`…a1` / `…b1`) mientras que `provision_cognito_users.sh` usa el tenant real
  de Tekiio (`455de1e7…` / `0a258514…`), que es donde están ingestados los docs — seguir la doc a
  mano daba un usuario que loguea bien y no ve nada, porque la RLS lo deja afuera. Ahora los
  comandos pasan `--user-attributes` como lista JSON (verificado: la forma vieja muere en el
  parseo, la nueva llega hasta la validación de credenciales) y la tabla de tenants dice cuál usar
  para usuarios reales.
- **`generate_with_usage` faltante en 3 fakes de LLM** — el nodo `generator` migró a
  `LLMPort.generate_with_usage` (B8-usage), pero los fakes del suite son duck-typed y **no
  heredan** la implementación default del puerto. 7 tests de integración de `/query` fallaban
  con `AttributeError`, sin que nadie lo viera porque el suite nunca corrió en CI. Corregidos
  `_FakeLLM` (conftest), `_FakeLLM` de `test_query_endpoint` (clase **local** que tapaba a la
  compartida) y `_FakeLLMValidate`. Se agrega un guard que deriva la superficie de `LLMPort`
  con `inspect`, para que el próximo método del puerto falle en un unit test rápido en vez de
  romper en silencio un test de integración.
- **URL con base hardcodeada en `test_vector_persistence`** — armaba la URL de conexión con
  `_DB_NAME` en lugar de la base real, así que contra un Postgres externo apuntaba a una base
  inexistente y el assert de RLS fallaba con *"database does not exist"* en vez de la
  violación de política. Ahora deriva la base de la conexión viva.

- **Retrieval híbrido caía a semantic-only en AWS por firmar un header hop-by-hop** — el
  dominio OpenSearch managed devolvía `403 The request signature we calculated does not
  match`, el `retriever` atrapaba la excepción y seguía con semantic-only, así que el RAG
  perdía el aporte de BM25 **sin ningún síntoma visible** (y con OTel apagado en dev, el
  atributo `rag.lexical_degraded` tampoco se veía). Cadena de causa, verificada leyendo el
  código de las libs instaladas: `opensearchpy/_async/http_aiohttp.py` hace
  `headers.setdefault("connection", "keep-alive")`; esos headers se le pasan tal cual al
  signer; botocore **no** excluye `connection` al firmar (su `SIGNED_HEADERS_BLACKLIST` es
  solo `expect`/`transfer-encoding`/`user-agent`/`x-amzn-trace-id`); y aiohttp manda
  `Connection: close` en el cable. Se firmaba un valor y se enviaba otro. El fix envuelve el
  signer para excluir los headers hop-by-hop (RFC 9110 §7.6.1), que no deben firmarse: no
  describen el mensaje de punta a punta y cualquier proxy puede reescribirlos. Verificado
  con el signer REAL de botocore: sin el fix, `SignedHeaders` es
  `connection;content-type;host;x-amz-content-sha256;x-amz-date;x-amz-security-token` —
  idéntico al que AWS reportó en el 403 de dev — y con el fix `connection` desaparece
  mientras `content-type` se sigue firmando.

## [0.10.0] - 2026-07-02

Restyle **Tekiio** del frontend (sources-first + branding), indicador de usuario y logout, email
de invitación de Cognito branded, script de provisioning de usuarios, **LLM por-nodo** (Haiku en el
hot path, Sonnet como safety-net), docs de arquitectura AWS y endurecimiento del CI (frontend en el
pipeline). Todo sobre el deploy de B8 (EKS privado, embeddings por Bedrock).

### Added

- **Restyle Tekiio del frontend — sources-first (P1/P2/P3)** — tokens de marca navy/teal/naranja en
  `globals.css` + `tailwind.config.ts`, tipografías vía `next/font` (Familjen Grotesk + Inter),
  app-shell navy con nav + wordmark **TEKIIO** y branding en el home (reemplaza "Mobeats"). Layout
  **two-pane** en `/chat` (chat + panel de Fuentes con search/filtro/contexto) + follow-up chips.
  Migración a primitivos **shadcn** (badge/skeleton/etc). Purga de blue/indigo → tokens semánticos.
- **Citas `[n]` inline + cards de fuentes** — chips teal `[n]` dentro de la respuesta (markdown),
  cards de fuentes numeradas agrupadas/dedupeadas por documento, pill "Fundamentado en N fuentes" y
  estado "sin contexto" cuando no hay grounding.
- **Panel de Documentos + `GET /projects/{id}/sources`** — endpoint read-only que lista las fuentes
  embebidas del tenant (con `chunk_count`, gateado por RLS + `require READ`) y panel de Documentos en
  `/sources` (hook `useSources`).
- **Indicador de usuario logueado + logout** — el header muestra el usuario (email/nombre del claim)
  y dispara el logout OIDC contra Cognito.
- **Email de invitación de Cognito branded (Tekiio)** — `AdminCreateUser` con subject
  "RAG Tekiio - Nuevo usuario" y body HTML con link a la plataforma
  (`admin_create_user_config.invite_message_template` en Terraform). Update **in-place** del pool.
- **Script de alta de usuarios en Cognito** — `scripts/provision_cognito_users.sh`: provisioning
  idempotente con `custom:org_id`/`custom:project_ids`/`custom:roles_json` (defaults = tenant real
  Tekiio dev) + doc de auth/roles/acceso.
- **Frontend en el CI** — `lint:frontend` (ESLint + `tsc --noEmit`) y `test:frontend` (vitest) en el
  pipeline (`node:20-bookworm-slim`, cache de npm por `package-lock.json`, `rules:changes` de
  `apps/frontend/**`). Cierra el gap: los tests del frontend (oidc, badge de tokens, RBAC) entran a CI.
- **Docs de arquitectura AWS (B8)** — diagrama + servicios + costos reales de dev, vista HTML
  interactiva (`docs/interactives/`), topología SVG con columna de prod + alertas de costo (AWS
  Budgets) y cotización de prod actualizada a v2.0.0.
- **Scripts de ops desde CloudShell** — `scale-worker.sh` (túnel SSM + escalar worker) y
  `kubectl-dev.sh` (túnel SSM efímero + passthrough de `kubectl`) para operar el EKS privado sin
  bastion. `.gitattributes` fuerza LF en `*.sh` (evita que el CRLF de Windows rompa los scripts en Linux).

### Changed

- **LLM por-nodo en Bedrock (Haiku en el hot path)** — `query_analyzer` + `generator` corren en
  **Haiku 4.5** (`bedrockFastModelId`, id versionado y verificado en Bedrock); el `validator` se
  mantiene en **Sonnet 4.6** (safety-net estricto). ~3x más barato en el camino caliente
  (~US$0.006/query) sin debilitar la validación. Revertir = quitar `bedrockFastModelId`.
- **ALB sin filtro de IP** — se removió el filtro de IP del ALB; **Cognito (OIDC) es el gate** de
  acceso, habilitando el acceso distribuido de Tekiio. (WAF queda como deuda para prod.)
- **CI más estable y rápido** — `kubectl` pineado al minor del cluster (`stable-1.34.txt`, respeta la
  skew policy ±1) en `addons:preflight` y `deploy:dev`; cache de `uv` compartido (por `uv.lock`) en
  `lint:backend`/`test:backend` (evita re-bajar ~170 paquetes por corrida); `lint`/`test` corren
  siempre en `dev`/`main` (el `rules:changes` era flaky en los merge commits).

### Fixed

- **Cognito exige `sms_message` en `invite_message_template`** — aunque la entrega sea EMAIL, la API
  valida `sms_message` (len>=6, con `{username}`+`{####}`); sin él, el apply fallaba con
  `InvalidParameterException`. Agregado (no se usa en la práctica; satisface la validación).
- **`provision_cognito_users.sh`: atributos con JSON** — el shorthand `Name=X,Value={JSON}` rompía con
  el valor JSON de `custom:roles_json` (`ParamValidation`); se construyen los `--user-attributes` con `jq`.
- **Regresión de markdown en las respuestas** — la inyección de chips `[n]` había quitado
  `react-markdown` (las respuestas salían como texto plano); restaurado el render markdown
  (`react-markdown` + `remark-gfm`) manteniendo las citas inline, **sin `rehype-raw`** (XSS-safe).
- **Fake LLM adapters sin `generate_with_usage`** — los tests de integración fallaban porque los
  fakes no exponían `generate_with_usage`; agregado para alinear con el puerto real.
- **Fixtures de tests del frontend desactualizados** — emitían el claim viejo `roles` (objeto); el
  frontend (`authStore.setSession`) parsea `roles_json` (string JSON) desde el cambio de auth → 8
  tests (useCan × 7 + authStore × 1) quedaban rojos. Actualizados a `roles_json`.
- **Deuda de lint pre-existente (ruff/mypy)** — resuelta para dejar `lint:backend` verde.

## [0.9.0] - 2026-06-30

Despliegue en AWS (**Bloque 8**). El RAG completo corre en **Amazon EKS** (`dev`, cuenta 828876761290,
`us-east-1`) sobre servicios **managed** (RDS Postgres+pgvector, ElastiCache Valkey, OpenSearch, S3, Amazon
Bedrock, Cognito) y un **frontend público con HTTPS + login Cognito + filtro por IP + DNS**. El despliegue es
**CI-driven end-to-end**: imágenes a ECR con BuildKit/OIDC, `plan`/`apply` de Terraform por OIDC, y
`deploy:dev` (Helm) atravesando el endpoint **privado** del EKS por un **túnel SSM** desde el runner (sin
bastion, sin exponer el API server). El RAG en AWS deja de depender de Ollama self-hosted: los embeddings van
por **Cohere Embed Multilingual v3** en Bedrock a demanda, detrás del mismo `EmbeddingPort` (segundo adaptador
+ switch por provider — demostración del patrón hexagonal), sin tocar el dominio ni el índice `pgvector(1024)`.
Verificado con Strict TDD; **demo end-to-end OK** (login → chat citado con badge de tokens/costo → logout).

### Added

- **`BedrockEmbeddingAdapter` (B8)** — adaptador AWS-native de `EmbeddingPort` (sibling de
  `OllamaEmbeddingAdapter`): Cohere Embed Multilingual v3 en Amazon Bedrock vía `boto3` `bedrock-runtime`
  `invoke_model` envuelto en `asyncio.to_thread` (boto3 es síncrono; NO usa `AsyncAnthropicBedrock`, que es
  Claude-specific). Cliente boto3 lazy + inyectable; `input_type` inferido del método (`embed`→`search_query`,
  `embed_batch`→`search_document`); guard defensivo de **1024 dims** (= bge-m3 → no toca `pgvector(1024)`);
  errores botocore mapeados a la jerarquía `EmbeddingAdapterError` (no se filtra al dominio). Auth por la AWS
  credential chain (IRSA), sin API key. 12 tests con boto3 mockeado (no toca AWS).
- **Switch `EMBEDDING_PROVIDER` (B8)** — `get_embedding_adapter()` (query) y `_worker_startup` (ingesta,
  import lazy de boto3) branchean por `embedding_provider` (`ollama` default | `bedrock`); settings nuevas
  `embedding_provider` / `bedrock_embedding_model`. Default `ollama` → local/dev 100% backward-compatible. El
  guardrail AST de `boto3` se amplía a `infrastructure/adapters/embedding/`.
- **Tags de Kubernetes en subnets vía `aws_ec2_tag` (B8)** — `infra/terraform/network-tags.tf`:
  `kubernetes.io/role/elb=1` (públicas), `internal-elb=1` (privadas) y `cluster/<name>=shared` (todas), para
  el auto-discovery del AWS Load Balancer Controller. Usa `aws_ec2_tag` (no `aws_subnet`) porque la red es
  read-only del stack `vpcs` de Tekiio — taggea sin tomar ownership del recurso.
- **Change openspec `bloque-8-deploy-aws` (B8)** — proposal + design (ADRs, con el **supersede a B4**:
  de "swap solo por Helm values" a "segundo adaptador + switch por provider") + specs
  (`bedrock-embedding-adapter`, `embedding-provider-switch`) + tasks.
- **Build de imágenes a ECR con BuildKit (Fase B, B8)** — `build:api` (automático en push a `dev`) y
  `build:frontend` (manual) en GitLab CI con **BuildKit rootless** (`moby/buildkit:rootless`,
  `--oci-worker-no-process-sandbox`, sin Docker privilegiado; kaniko fue archivado en jun-2025) + push a
  ECR autenticado por **OIDC** (web identity, sin claves) + el ECR credential helper de AWS. `build:api`
  **validado en el CI** (imagen `mobeats-kb-dev/api` pusheada a ECR). `build:frontend` pasa los `NEXT_PUBLIC_*`
  como build-args (OIDC de Cognito ya cableado; `API_URL`/`REDIRECT_URI` esperan el dominio de dev, con un
  guard que falla claro si faltan — Next.js los embebe en build-time).
- **Add-ons del cluster por IRSA (Fase C, B8)** — **AWS Load Balancer Controller** (provisiona los ALB de los
  Ingress) y **EBS CSI driver** (volúmenes EBS), instalados por Helm con **IRSA** (roles `terraform` dedicados,
  `use_name_prefix=false` → nombre exacto para anotar el SA, sin claves estáticas). **SSM** habilitado en el
  node group de la app → acceso al endpoint **privado** del EKS sin bastion (base del túnel del CI). Jobs CI
  `addons:preflight` (valida `kubectl` contra el cluster privado) y `addons:runner-netinfo` (diagnostica la red
  del runner). Values + runbook de los 3 add-ons.
- **Migración de datos + secrets gestionados (Fase D, B8)** — **External Secrets Operator** sincroniza AWS
  Secrets Manager → K8s Secrets (postgres/valkey/app), sin secretos en el chart. **Job de migración Alembic**
  (con `alembic.ini` en la imagen del api) corre las migraciones contra RDS antes del rollout. Node group a
  **Graviton arm64** (`m7g`) — alinea la arquitectura con las imágenes buildeadas en el runner arm64.
- **Chart listo para AWS (Fase E, B8)** — `values-dev.yaml`: SA del backend con **IRSA** (Bedrock/S3/OpenSearch
  sin claves), env vars de Bedrock/OpenSearch, in-cluster deps OFF (managed services) y `frontend` toggle.
  `ExternalSecret` `app-secret` para los secretos de la app + runbook de preparación en CloudShell.
- **Auth real con Cognito (Fase F, B8)** — **Cognito** como IdP en AWS (reemplaza Keycloak): **Pre-Token-
  Generation Lambda (V2_0)** inyecta los custom claims (`org_id`, `project_ids`, `roles_json`) en el ID token;
  el backend valida el **ID token** (no el access token — el `aud` + los custom claims SOLO viven ahí) y acepta
  `at_hash` (`verify_at_hash=False`, Cognito lo incluye). Logout por el **hosted UI de Cognito** (`/logout`)
  porque Cognito no expone `end_session_endpoint` (gateado por `NEXT_PUBLIC_COGNITO_DOMAIN` → fallback a
  `signoutRedirect` en local/Keycloak). Seed Job org+project para las FK de `sources`/`chunks`.
- **Frontend público con HTTPS + DNS (Fase F, B8)** — frontend deployado en el cluster, servido por un **ALB
  compartido** (`IngressGroup` vía `alb.ingress.kubernetes.io/group.name`) con **host-based routing**:
  `rag-kb-dev.tekiio.mobeats.io` (frontend) y `api-rag-kb-dev.tekiio.mobeats.io` (api) en un único ALB. **Cert
  ACM wildcard** `*.tekiio.mobeats.io` **auto-validado por Route53** (DNS validation, bloquea hasta `ISSUED`);
  redirect 80→443 (`ssl-redirect`) y **filtro por IP** (`inbound-cidrs`). DNS por registros **ALIAS A** en
  Route53 → ALB. Terraform: `data` de la hosted zone, cert + validación, callbacks/logout HTTPS de Cognito.
- **Deploy CI-driven por túnel SSM (B8)** — `deploy:dev` (Helm, manual) corre desde el runner contra el endpoint
  **privado** del EKS abriendo un **port-forward SSM** (`AWS-StartPortForwardingSessionToRemoteHost`) a través
  de un **jump host** del cluster (descubierto por tag `eks:cluster-name` + `SSM Online`) → `localhost:6443`.
  `helm upgrade --install --atomic` con rollout de api/worker/frontend. Auth OIDC (sin claves); imágenes
  verificadas en ECR antes del deploy.
- **Tokens usados + costo de generación en el chat (B8)** — `LLMResult` (texto + modelo + `input_tokens`/
  `output_tokens`) en `LLMPort`; `generate_with_usage` en `BedrockAdapter` (lee `resp.usage`, fuente única);
  servicio `pricing.estimate_generation_cost_usd` (rates por modelo: `claude-sonnet-4-6` $3/$15 por 1M). El
  `usage` se propaga por el `RAGState` → `QueryResponse` → **badge** inline en el frontend
  (`N tokens (entrada · salida) · ~US$ · modelo`). Solo generación (no embeddings).

### Changed

- **CI de Terraform sin `-upgrade` (B8)** — los 3 `init` de `.gitlab/ci/infra.yml` (validate/plan/apply)
  usan el lock fijo en vez de re-resolver la última versión en cada corrida → builds reproducibles.
- **Docs alineados (B8)** — runbook, plan de deploy, `estado-actual.md` y los READMEs de `infra/terraform/`
  reflejan embeddings por Bedrock + node group Ollama eliminado.
- **Tracking openspec reconciliado** — `bloque-3-api-ingesta` y `bloque-4-embeddings`: tasks marcadas como
  hechas (releases `v0.4.0`/`v0.5.0`), que estaban sin marcar pese al código en `main`.
- **Despliegue CI-driven sobre EKS privado (B8)** — el endpoint del API server queda **privado** (sin acceso
  público); `plan`/`apply` (Terraform) y `deploy:dev` (Helm) corren por OIDC desde el CI, el deploy a través del
  túnel SSM. No hay `kubectl` manual contra el cluster en el flujo normal.
- **OpenSearch best-effort en AWS (B8)** — ingesta y query **degradan a semantic-only** (pgvector) si OpenSearch
  no responde, en vez de romper el pipeline. El retrieval híbrido (BM25 + SigV4) queda como deuda (ver abajo).

### Removed

- **Node group Ollama del EKS (B8)** — con embeddings por Bedrock no se necesita Ollama self-hosted en AWS;
  se elimina el node group de `eks_managed_node_groups` (el `m6i.large` se termina → ahorro de cómputo en dev).
  Reversible vía git. El intento inicial de scaled-to-zero NO apagaba el nodo: el módulo `terraform-aws-modules/eks`
  ignora `scaling_config.desired_size` (`ignore_changes`, lo gestiona el autoscaler).

### Fixed

- **Lock drift de Terraform (B8)** — `.terraform.lock.hcl` fijado a `aws 6.52.0` con hashes
  **multi-plataforma** (incluido `linux_arm64`, el runner del CI). El lock estaba en `6.51.0` pero la config
  requiere `>= 6.52.0` (módulo eks v21.24), así que `terraform init` sin `-upgrade` fallaba con
  `control_plane_egress_mode is not expected` (el CI lo tapaba con `-upgrade`).
- **`exec format error` en AWS (Fase D, B8)** — el node group estaba en `x86_64` y las imágenes se buildean
  `arm64` en el runner Graviton; se pasó el node group a **Graviton arm64**.
- **URL de Alembic con passwords URL-encoded (Fase D, B8)** — se escapa `%` en la URL (el `ConfigParser` de
  `alembic.ini` interpola `%`), evitando que passwords con caracteres especiales rompan la migración.
- **Rol de app compatible con RDS (Fase D, B8)** — re-assert del rol `mobeats_app` gateado por superuser
  condicional (RDS no otorga `SUPERUSER`).
- **Valkey auth token URL-safe (Fase E, B8)** — token generado sin caracteres especiales (`special=false`) para
  que `REDIS_URL` no se corrompa al parsearse.
- **InvokeModel cross-region para inference profiles (Fase E, B8)** — la policy IAM del backend permite
  `bedrock:InvokeModel` sobre los `foundation-model` de las 3 regiones del inference profile `us.*`
  (`us-east-1`/`us-east-2`/`us-west-2`); sin esto Claude Sonnet 4.6 (perfil regional) daba `AccessDenied`.
- **Observabilidad apagada en `dev` (Fase E, B8)** — la imagen del OTel collector
  (`otel/opentelemetry-collector-contrib`) ya no está en Docker Hub (OTel migró a GHCR) → `ErrImagePull`; con
  `observability.enabled=false` el api pone `OTEL_ENABLED=false` (sin exportar, sin ruido) y el collector no se
  despliega. Reactivar en B9 con la imagen de GHCR + backend OTLP externo.
- **Chunks dentro del límite de Cohere/Bedrock (Fase F, B8)** — el chunking respeta el tope de **2048 chars** de
  `cohere.embed-multilingual-v3` en Bedrock (la ingesta de PDF/DOCX excedía y fallaba el embedding).
- **Ingesta resiliente a cortes del port-forward (Fase F, B8)** — `ingest_aws.py` reintenta para sobrevivir
  cortes del túnel durante la ingesta batch (Cognito + S3 real).
- **`deploy:dev` endurecido tras review adversarial (B8)** — `helm repo add` de los 5 subcharts (Helm los
  requiere aunque estén con `condition:false`), jump host filtrado por tag (no el primer SSM cualquiera),
  `session-manager-plugin` por `rpm --nodeps`, guard de `IMAGE_TAG`, verificación de imágenes en ECR,
  `--atomic`, `KUBECONFIG` aislado, `trap` que cierra la sesión SSM, e instalación de `tar`/`gzip`
  (`amazon/aws-cli` es slim y Helm viene `.tar.gz`).

### Known limitations / deuda (Bloque 8)

- **Retrieval híbrido OpenSearch (SigV4) deshabilitado en AWS** — corre **semantic-only** (pgvector); la
  autenticación SigV4 contra OpenSearch managed quedó best-effort. Re-habilitar BM25 + RRF en AWS es deuda.
- **Connector de Google Drive** — la ingesta en AWS fue por script batch (S3 real); el connector automático
  queda pendiente.
- **Secret master de RDS sin rotar** — rotación del secret master de RDS pendiente.
- **OCR de PDFs escaneados** — los PDFs sin capa de texto no se parsean (sin OCR).
- **Silent renew degradado con Cognito** — `prompt=none` no refresca de forma transparente; al expirar el token
  el usuario re-loguea (aceptable para dev).
- **`qa-gate` / `deploy-prod` placeholders** — el camino a prod (`main`) no está cableado.
- **Skew de versión de `kubectl`** — `deploy:dev` no pinea la versión de `kubectl` (warning de skew); pinear.
- **2 tests pre-existentes de `ChatPanel`** — fallan desde antes del feature de tokens (no introducidos por B8).

## [0.8.0] - 2026-06-11

Observabilidad distribuida (**Bloque 7**). Trazabilidad end-to-end del pipeline RAG sobre OpenTelemetry:
collector y SigNoz desplegados vía Helm con doble toggle, backend instrumentado con auto-instrumentación
FastAPI/SQLAlchemy/Redis/httpx, spans custom en `ClaudeAdapter` y en cada nodo del grafo LangGraph
(con `opentelemetry-api` inline como concern cross-cutting), y un test de pureza AST-walk que confina el
SDK pesado (`opentelemetry.sdk`/`exporter`) fuera de las capas puras. Verificado con Strict TDD;
`test_span_nesting` valida la traza distribuida anidada de punta a punta.

Entorno local end-to-end (**local-run / Path A**). Habilita correr el RAG completo en local (data-services en
Docker Desktop K8s + backend/worker como procesos locales) con un LLM real sin cuenta de Anthropic: nuevo
proveedor **Gemini en Vertex AI** y un adaptador **Ollama** local, ambos detrás de `LLMPort` (cero cambios en
dominio/RAG — demostración del patrón hexagonal). Incluye endurecimiento de los charts locales, robustez de la
ingesta en CPU y del manejo de errores upstream, y mejoras de UX del chat (historial, markdown, selector con nombre).

### Added

- **OTel Collector + SigNoz vía Helm (B7.1, ADR-035)** — doble toggle en el chart umbrella:
  `otelCollector.enabled` activa el collector liviano (`otel/opentelemetry-collector-contrib:0.115.0`,
  ~256Mi) — entra incluso en `values-local-minimal.yaml`; `signoz.enabled` activa el subchart SigNoz
  completo (`v0.127.1`, ClickHouse + query-service + frontend) solo en `values-local.yaml` (perfil full
  ≥16GB). Ambos OFF en `values-aws.yaml` (SigNoz Cloud/CloudWatch en B8) y en defaults (fail-safe). El
  config del collector declara la extensión `health_check` (:13133) — sin ella las probes fallan y el pod
  entra en CrashLoopBackOff.
- **`configure_otel` — bootstrap idempotente del backend (B7.2)** — función en
  `api/telemetry.py`; no-op cuando `OTEL_ENABLED=false` (cero overhead); idempotente (lock + flag);
  registra `TracerProvider` global + exportador OTLP gRPC (:4317) hacia el collector.
  Auto-instrumentación: FastAPI (`FastAPIInstrumentor`), SQLAlchemy (vía `sync_engine`, NO asyncpg —
  evita doble conteo), Redis, httpx, y aiohttp-client (captura OpenSearch — `AsyncOpenSearch` usa
  aiohttp por defecto). `OTEL_SERVICE_NAME` inline por workload
  (`mobeats-kb-api`/`-worker`/`-rag`); `service.version` reconciliado a `0.8.0` (única fuente:
  `mobeats_kb.__version__`).
- **Spans custom — `ClaudeAdapter` (B7.3a)** — span `llm.generate` con atributos
  `llm.model`, `llm.input_tokens`, `llm.output_tokens`, `llm.cache_read_input_tokens`,
  `llm.latency_ms` (latency seteada también en el path de error). `anthropic` sigue confinado a
  `infrastructure/adapters/llm/` (import-linter KEPT).
- **Spans custom — nodos RAG (B7.3b, AD-B7-1)** — span inline `rag.<nodo>` en los 5 nodos del grafo
  LangGraph (`query_analyzer`, `retriever`, `reranker`, `generator`, `validator`); cada nodo importa
  `from opentelemetry import trace` **directamente** — la API de OTel es un concern cross-cutting (no-op
  sin provider). Los spans auto (DB/httpx) anidan correctamente bajo el span del nodo vía propagación de
  contexto OTel a través del `asyncio.gather`.
- **Span raíz `rag.pipeline` (B7.3c)** — span padre creado en los routers `query.py` y `validate.py`
  alrededor de la ejecución del grafo; atributos `project.id`/`org.id` (de los Claims, nunca del body),
  `rag.retrieval_latency_ms`. Traza anidada verificada por
  `tests/unit/observability/test_span_nesting.py` (`InMemorySpanExporter` + `SimpleSpanProcessor`): un
  único `trace_id` + jerarquía `rag.pipeline → rag.<nodo> → llm.generate` con `parent_id` correcto.
- **Frontera de pureza OTel (B7.3d, AD-B7-3)** — `tests/unit/test_otel_purity.py`: AST-walk sobre
  `rag/`, `application/`, `ports/` y `domain/` que falla el gate si algún módulo importa
  `opentelemetry.sdk` o `opentelemetry.exporter` (permite `opentelemetry.trace`/`context`). Enforcement
  vía test custom porque import-linter no puede forbidear subpaquetes externos; import-linter queda SIN
  CAMBIOS (3 contratos KEPT). Ver ADR-036.
- **LLM multi-proveedor (local-run)** — `VertexGeminiAdapter` (SDK `google-genai`, Gemini vía Vertex AI con
  service account) y `OllamaLLMAdapter` (chat local) implementan `LLMPort`. Switch por `LLM_PROVIDER`
  (`claude` | `ollama` | `vertex_gemini`) en `get_llm_adapter`; el `input_schema` de las tools (JSON Schema)
  va verbatim a `FunctionDeclaration.parameters_json_schema`. SDK de Google confinado a infra (import-linter KEPT).
- **`GET /projects` (local-run)** — devuelve `id`+`name` de los proyectos del token (RLS por GUC) para poblar
  el selector del frontend con el nombre legible en vez del UUID.
- **UX del chat (frontend, local-run)** — historial de preguntas/respuestas en `ChatPanel`, render de
  **markdown** en las respuestas (viñetas/negritas/párrafos), botón "nuevo chat", selector de proyecto con
  nombre (`useProjects`) y auto-selección del primero. Auto-login de demo gateado por
  `NEXT_PUBLIC_DEV_AUTOLOGIN` (OFF por default — temporal, ver deuda).
- **Tooling local** — targets de Taskfile (`worker`, `seed:tenant`, `seed:source`, `pf:keycloak`, `pf:ollama`),
  scripts `seed_tenant.py`/`seed_source.py` y `docs/architecture/estado-actual.md`.

### Fixed

- **Ingesta en CPU sin timeouts (local-run)** — `embed_batch` divide en sub-lotes y el worker usa un timeout
  de embedding desacoplado (180s) + `max_jobs=1`, evitando que documentos grandes (50+ chunks) revienten el
  timeout por contención de CPU. `source_url` cae al `filename` cuando el config no lo trae.
- **Errores de IA visibles en el browser (local-run)** — handlers dedicados mapean `LLMError` /
  `EmbeddingAdapterError` a **503 con headers CORS** (corren en el `ExceptionMiddleware`, debajo del CORS
  middleware), en vez del catch-all `Exception` → 500 que sale SIN CORS y el browser reporta como un "CORS
  error" opaco.
- **Charts locales (local-run)** — `startupProbe` en Keycloak (evita CrashLoop en el primer boot), readiness
  del init de Ollama, `postInitSQL` de Postgres (rol/DB de Keycloak + SUPERUSER del owner para migraciones) y
  recursos en `values-local`.

### Known limitations / deuda

- **Auto-login de demo (local-run)** — el bypass de la pantalla de Keycloak (`NEXT_PUBLIC_DEV_AUTOLOGIN`)
  bakea credenciales throwaway en el bundle del cliente cuando está ON. Es solo para demo/local (OFF por
  default); revisar si se mantiene gateado o se remueve antes de cualquier despliegue no-local.

### Known limitations / deuda (Bloque 7)

- **`rag.faithfulness_score` null en runtime** — RAGAS es offline-only (`eval/ragas_eval.py`,
  `--llm-mock`); el atributo no se puede poblar en el path caliente sin una segunda llamada LLM
  (viola SLA P95 2000ms). Diferido a B8 con evaluación asíncrona fuera de banda.
- **B7.4 (OTel frontend) diferido** — instrumentación del SPA Next.js con `@opentelemetry/sdk-web`
  y propagación de `traceparent` header no implementada en este bloque.
- **B7.5 (dashboards + alertas P1/P2/P3) diferido** — los dashboards SigNoz (latencia P95,
  tasa de error, token usage) y las alertas por umbral quedan para B8 junto con la
  instrumentación del frontend.
- **Verificación runtime de SigNoz no cubierta por el gate automático** — confirmar que el
  receiver OTLP está activo y que los traces aparecen en la UI de SigNoz requiere un cluster
  vivo con port-forward (`task pf:signoz`); no es reproducible en CI sin un cluster real.
- **Deuda de lint pre-existente del backend (`CI lint:backend`) independiente de B7** — los
  errores de `ruff`/`mypy` arrastrados de bloques anteriores no son introducidos por B7 y se
  atacan por separado.

## [0.7.0] - 2026-06-08

Frontend SPA (**Bloque 6**). Interfaz de usuario completa sobre la base RAG de B5: autenticación OIDC PKCE sin client_secret, chat sobre `/query` con respuestas citadas y badge de confianza, gestión de fuentes, RBAC doble defensa (backend = autoridad; UI oculta controles por rol), CORS en el backend, i18n es/en, y suite E2E Playwright. Verificado con Strict TDD adaptado; cobertura Vitest ≥ 80% en `components/`, `lib/`, `stores/`; 13 escenarios Playwright verdes (prod build, sin Keycloak real).

### Added

- **Next.js 14 App Router (ADR-031)** — scaffold completo en `apps/frontend/`: TailwindCSS + utilidades estilo shadcn (`class-variance-authority`/`clsx`/`tailwind-merge`), atoms hand-rolled sin primitivos `@radix-ui/*` en el bundle (shadcn CLI inicializado via `components.json`), Zustand (`authStore`, `projectStore`), TanStack Query v5, Vitest + RTL (unit), Playwright (E2E), next-intl v4 (es/en). TypeScript `strict`. Producción via imagen Docker multi-stage standalone. Frontera arquitectónica: `lib/api/` único HTTP, `lib/auth/` único token, componentes puros verificados por ESLint `no-restricted-imports`.
- **OIDC PKCE + token en memoria (ADR-032)** — `lib/auth/oidc.ts` con `oidc-client-ts`: Authorization Code + PKCE, `userStore` + `stateStore` en `sessionStorage` (NUNCA `localStorage` — vector XSS). `authStore` guarda el token en Zustand memory; rehidratación síncrona al cargar el bundle + fallback `useEffect`. Silent renew proactivo ~60s antes del `exp`. `setSession` valida `exp` y rechaza tokens expirados. Tests E2E verifican `localStorage` vacío post-login y post-reload.
- **Chat sobre `/query` (B6.3)** — `ChatPanel` + `ChatComposer` + `MessageBubble` + `SourceCitation` + `ConfidenceBadge`. `useQueryKnowledge` (TanStack Query mutation, POST `/query`, `top_k: 10`). `ConfidenceBadge` mapea `confidence` float|null → verde ≥ 0.7, amarillo ≥ 0.4, rojo < 0.4, gris null. `ProjectSelector` poblado desde `claims.project_ids`.
- **Gestión de fuentes (B6.4)** — `CreateSourceForm` + `SourceTypeSelector` + `SourceConfigFields`. 5 tipos de source con config discriminada (google_drive, openproject, transcript, video, manual). `useCreateSource` (POST `/projects/{id}/sources`). Oculto para viewer vía `useCan('WRITE')`. Sin polling de `/jobs` (queued status renderizado estáticamente).
- **RBAC doble defensa (ADR-033)** — `useCan(action, projectId)` espeja `rbac.py` exactamente. `data-testid="add-source-btn"` + `data-testid="create-source-form"` invisibles para viewer; `data-testid="confidence-badge"` visible para todos (READ permitido).
- **CORS en el backend (ADR-034)** — `CORSMiddleware` en `api/main.py` con `allow_origins=[settings.frontend_origin]` (default `http://localhost:3000`), `allow_credentials=True`. Aditivo; los 667 tests de B0-B5 + 5 tests de CORS nuevos = 672 tests verdes. `NEXT_PUBLIC_*` como build-args Docker (baked en el bundle estático en build time).
- **i18n es/en (next-intl v4)** — `lib/i18n/request.ts` con locale por cookie `NEXT_LOCALE`, default `es`. `messages/{es,en}.json`. Timezone configurado en `getRequestConfig` + `NextIntlClientProvider` para evitar markup mismatches en SSR.
- **Playwright E2E — 13 escenarios (B6.6)** — Suite completa sin Keycloak real ni backend real: mock OIDC via sessionStorage injection (`loginAs` helper, JWT RS256-shaped, no verificación de firma), mock backend via `page.route`. Escenarios: analyst loguea → pregunta → ve respuesta con fuentes + confidence badge verde (0.82); viewer no ve control de alta de source; unauthenticated → redirige a /login; token NEVER en localStorage (post-login + post-reload); Authorization Bearer en POST /query; `window.__authStore` para introspección en tests (expuesto vía `NEXT_PUBLIC_E2E_TEST=true`). Ejecuta contra production build (no dev — evita HMR instability).
- **ADRs**: ADR-031 (stack frontend Next.js 14), ADR-032 (OIDC PKCE token en memoria), ADR-033 (frontera arquitectónica atomic design + ESLint + useCan), ADR-034 (CORS backend + NEXT_PUBLIC_* build-time).

### Known limitations / follow-ups (Bloque 6)

- **E2E OIDC mock**: el suite E2E usa inyección de fake-JWT en `sessionStorage` + `page.route` mocks (no Keycloak real ni mock-OIDC-server con `/.well-known`/JWKS). El flujo PKCE completo y la verificación de firma RS256 tienen cobertura **UNIT** (`tests/unit/lib/auth/oidc.test.ts`); la E2E de esos paths queda diferida a B8 (prod-smoke con Keycloak real). Ver spec `frontend-e2e` §"Nota de reconciliación (B6 F4 — MVP)".
- **webServer E2E**: corre `next start` (producción standalone en proceso Node). El runtime del container real (`node server.js` en imagen Docker) se valida vía `docker build`/smoke — no via Playwright.
- **B6.5 (generación de documentos)**: diferido. El endpoint `POST /documents/generate` retorna 202 con `job_id`; la UI de generación no fue implementada en B6.

## [0.6.0] - 2026-06-07

RAG Engine (**Bloque 5**). Pipeline completo de consulta sobre la base de conocimiento: retrieval
híbrido (pgvector cosine + OpenSearch BM25) fusionado con RRF, generación con grounding estricto
vía Claude, y endpoints `/query` + `/validate/test-case` cableados bajo RLS multi-tenant.
Verificado con Strict TDD; cobertura de los módulos B5 ≥ 90%; `import-linter` 3/3 KEPT.

### Added

- **`LLMPort` extendido + `ClaudeAdapter` (ADR-026)** — `generate_tool(system, messages, tools,
  tool_choice) -> dict` agregado al ABC `LLMPort` para structured output (usado por
  `query_analyzer` y `validator`). `ClaudeAdapter` en `infrastructure/adapters/llm/`; modelo
  default `claude-sonnet-4-6` (swappable a Bedrock por config); prompt caching efímero SOLO
  en `system` (prefijo estable; el contexto de chunks varía por query → no se cachea); mapeo
  de errores (`RateLimitError`/`APITimeoutError` →
  `LLMUnavailableError`, `APIError` → `LLMResponseError`). `anthropic` confinado a
  `infrastructure/adapters/llm/` (import-linter).
- **`RetrievalPort` + `PgVectorRetrievalAdapter` cosine (ADR-027)** — puerto nuevo (ISP: no
  extiende `ChunkRepositoryPort` ni `SearchPort`); `RetrievedChunk` frozen dataclass
  (`chunk_id/text/source_url/chunk_index/score`); query cosine SQL con operador `<=>` de
  pgvector, `score = 1 - distance`; filtra `embedding IS NULL` y `deleted_at IS NOT NULL`; RLS
  via GUC seteado por el caller (router) — sin GUC → 0 filas (fail-closed).
- **Retrieval híbrido + RRF reranker + confidence (ADR-028, ADR-029)** — `retriever` node lanza
  búsqueda semántica (pgvector) y léxica (BM25 OpenSearch) en paralelo (`asyncio.gather`);
  reranker RRF puro `k=60`, rank base 1, `score = Σ 1/(k+rank)`, sin normalización de scores
  heterogéneos, función estable para swap futuro a cross-encoder; `confidence =
  min(1.0, top1_rrf / (2/(k+1)))` derivado de scores RRF (sin 2ª llamada LLM, respeta SLA P95
  2000ms); `confidence: float | None` en `QueryResponse` (aditivo). `confidence = 0.0` si no
  hay hits.
- **Grafo LangGraph 5 nodos (ADR-030)** — `build_graph(*, llm, embedding, search, retrieval)`
  en `rag/graph.py`; `RAGState` TypedDict; nodos: `query_analyzer` (intent + filtros via
  `generate_tool`), `retriever`, `reranker`, `generator` (grounding estricto PRD §5.3, citas
  `source_url`/`chunk_index`, declara falta de contexto si no hay chunks), `validator`
  (valida `test_case: dict` via `generate_tool`); `route_by_intent` + `route_after_rerank`;
  ports inyectados (nodos nunca importan `infrastructure`); composition root en
  `api/routers/query.py`. Orden de capas corregido: `api > application > rag > ports > domain`.
- **`/query` + `/validate/test-case` cableados** — reemplazan los stubs
  `not_implemented_until_b5`; `POST /query` responde `{answer, sources:[{source_url,
  chunk_index}], confidence: float, status:"ok"}`; `POST /validate/test-case` con
  `test_case: dict` responde `{is_valid, issues, suggestions}`; RLS multi-tenant (org-A no ve
  chunks de org-B por el path HTTP real); `set_tenant_guc` seteado antes del retrieval
  (patrón `sources.py`); grounding declara falta de contexto cuando no hay chunks;
  `viewer` → 403 en escritura, sin token → 401 RFC 7807.
- **RAGAS offline eval** — `eval/ragas_eval.py` (script standalone, NO pytest); dataset
  `eval/dataset/ragas_dataset.json` (3 entradas: question/ground_truth/contexts/answer);
  métricas: `faithfulness`/`answer_relevancy`/`context_precision`/`context_recall`; `--llm-mock`
  corre sin red ni API key; script existente fuera del gate principal (`uv run pytest tests/`
  no lo colecta). `ragas` en `[dependency-groups] dev`.
- **ADRs**: ADR-026 (LLMPort/ClaudeAdapter), ADR-027 (RetrievalPort/pgvector cosine),
  ADR-028 (RRF reranking), ADR-029 (confidence heurística RRF), ADR-030 (LangGraph RAG graph).

### Changed

- `pyproject.toml` — dev dep `ragas` agregado; `jiter` ajustado a 0.13.0 por compatibilidad
  transitiva con `ragas`.
- `ports/llm_port.py` — método abstracto `generate_tool` agregado al ABC `LLMPort`; jerarquía
  `LLMError`/`LLMUnavailableError`/`LLMResponseError` movida al módulo del puerto (es el
  contrato del puerto, no del adapter).
- `api/schemas/query.py` — `confidence: float | None` agregado a `QueryResponse` (aditivo);
  `suggestions: list[str] | None` agregado a `ValidateResponse`.

## [0.5.0] - 2026-06-07

Embeddings (**Bloque 4**). Vectorización de los chunks de B3 (pgvector) + indexado léxico
(OpenSearch BM25) — el sustrato del retrieval híbrido de B5. Write-only: B4 escribe, B5 lee.
Verificado con Strict TDD (537 tests; cobertura de los módulos B4 ≥ 90% — 92.67%; `import-linter`
3/3 KEPT).

### Added

- **Embeddings BGE-m3 vía Ollama (ADR-022/ADR-023)** — `OllamaEmbeddingAdapter` (`EmbeddingPort`) por
  HTTP a `POST /api/embed` (key `embeddings` plural), valida dim **1024**, jerarquía de excepciones
  tipada (`EmbeddingAdapterError`→timeout/connection/response/dimension), timeout configurable. Chart
  Helm de Ollama (`mobeats-kb-ollama:11434`, imagen pinada, warm-up de bge-m3) + settings
  `ollama_base_url`/`embedding_model`/`ollama_timeout_seconds`.
- **Columna `chunks.embedding vector(1024)` + índice HNSW (ADR-022)** — migración aditiva
  (`CREATE EXTENSION IF NOT EXISTS vector` + columna nullable + índice HNSW parcial
  `m=16/ef_construction=64/vector_cosine_ops WHERE deleted_at IS NULL`). `persist_chunks` escribe el
  vector en el INSERT (literal pgvector + `CAST`).
- **Indexado BM25 en OpenSearch (ADR-024)** — `OpenSearchSearchAdapter` (`SearchPort`) write-only:
  índice compartido `mobeats-kb-chunks` con metadata multi-tenant (`org_id`/`project_id`/`source_id`/
  `language` keyword + `text` BM25), `index`/`delete`/`delete_by_term`. **Consistencia dual-write**: en
  re-ingestión se borran los docs de la source (`delete_by_term` por `source_id`, con refresh previo)
  antes de re-indexar — los chunk ids cambian por versión, así que la idempotencia por doc_id no basta;
  sin esto OpenSearch acumularía docs huérfanos (ruido BM25 para B5).
- **`BgeTokenCounter` (ADR-025)** — tokenizer real de BGE-m3 (lib `tokenizers` standalone, en
  `infrastructure/tokenizers/`) inyectable en el `ChunkingService`; default sigue `CharTokenCounter`
  (regresión B3 intacta).
- **Pipeline integrado** — `IngestDocumentUseCase` gana `embedding_port`/`search_port` opcionales
  (default `None` = pipeline B3 **idéntico**); el worker los crea en `_worker_startup` y los inyecta.
  Orden `embed → persist → index` dentro de la txn; un fallo (embed/index) → `Source` `failed` +
  dead-letter (manejo de B3 reusado).
- **E2E (testcontainers)** — Postgres+pgvector + OpenSearch + Ollama fake (servidor HTTP real):
  ingesta → chunk con `embedding vector(1024)` en pgvector + doc en OpenSearch BM25; re-ingestión sin
  huérfanos (`indexed_ids == active_ids`); aislamiento RLS del write; regresión B3 (`ports=None`).
- **ADRs**: ADR-022 (BGE-m3/1024/HNSW), ADR-023 (Ollama adapter), ADR-024 (OpenSearch BM25 +
  dual-write consistency), ADR-025 (BgeTokenCounter en infra).

### Changed

- `pyproject.toml` — dep de runtime `tokenizers`; `tokenizers` agregado a `forbidden_modules` del
  contrato hexagonal (httpx/opensearch-py ya estaban). Roadmap corregido: BGE-m3 768 → **1024**.
- Fixtures de testcontainers Postgres migrados a `pgvector/pgvector:pg16` (la migración B4 usa el tipo
  `vector`); `test_chunks_persistence_rls` actualizado (la columna `embedding` existe tras B4).

### Known limitations / deuda (no bloqueante)

- `ollama_adapter` 87% de cobertura (ramas defensivas: cliente propio vs inyectado, fallbacks de error).
- Telemetría del worker reporta `chunks_count=0` aunque persista N (arrastre de B3).
- Consistencia OpenSearch **eventual** vía reproceso: la ventana de fallo post-index se cierra al
  reprocesar (el `delete_by_term` limpia huérfanos antes de re-indexar); no se usa 2PC (índice
  derivado — PG es la fuente de verdad, OpenSearch es reconstruible).
- Scenarios del chart de Ollama verificados con `helm template`/`helm lint` (sin tests pytest dedicados).

## [0.4.0] - 2026-06-06

API skeleton + Ingesta (**Bloque 3**). Endpoints protegidos por RBAC sobre el sustrato de
B1/B2 + el pipeline de ingesta asíncrono completo (cola → descarga de storage → parseo →
chunking → persistencia de chunks bajo RLS). Verificado end-to-end con Strict TDD (cobertura
agregada de los módulos B3 ≥ 90%; `import-linter` 3/3 contratos KEPT). Habilita B4 (embeddings
sobre los chunks) y B5 (query/generación reales).

### Added

- **API skeleton (4 endpoints, design §2)** — `POST /projects/{id}/sources` (201, encola la
  ingesta), `POST /query` y `POST /validate/test-case` (200 con contrato estable
  `status="not_implemented_until_b5"`), `POST /documents/generate` (202 con `job_id` +
  `status_url`). Todos detrás de `require(Action)` (RBAC de B2): `viewer` → 403 en escritura.
- **RFC 7807 (`application/problem+json`)** — handlers de error con cuerpo de 5 claves
  (`type`/`title`/`status`/`detail`/`instance`) y **whitelist anti-leak** (no se filtran
  excepciones internas ni el rol/acción denegado). `config` inválido → 422; no autenticado →
  401; sin permiso → 403.
- **`SourceConfig` discriminated union (ADR-003 materializado)** — Pydantic
  `Field(discriminator="type")` para `manual` / `google_drive` / `openproject` / `transcript` /
  `video`; `type` desconocido o campos faltantes → 422 antes de encolar. La entidad
  `Source.config` queda `dict` opaco (el handler hace `model_dump()`).
- **Cola Arq (ADR-019)** — `ArqQueueAdapter` (`QueuePort`), `WorkerSettings` (`max_tries=4`,
  retry con backoff, `job_timeout=300`), **dead-letter explícito** en la lista Valkey
  `arq:dead-letter`, **tenant en el payload** (`org_id`/`project_ids`/…) para aplicar
  `set_tenant_guc` en el worker. **No fail-open:** un job fallido marca la `Source` `failed` en
  una txn independiente que sobrevive al rollback de la txn de datos.
- **Tablas `sources` + `chunks` con RLS** — migración Alembic con `FORCE ROW LEVEL SECURITY`,
  políticas por `org_id`, **FKs compuestas** `(project_id, org_id)` / `(source_id, org_id)`
  (integridad cross-tenant), columnas `version` + `deleted_at`, índice parcial
  `ix_chunks_source_active`.
- **`StoragePort` adapter S3 (`aioboto3`)** — `put/get/delete_object` async; MinIO local ↔ S3
  AWS por settings (`storage_*`), credenciales por IAM/IRSA en AWS; errores de red/cliente
  traducidos a `StorageUnavailableError` (agnóstico del SDK).
- **Parsers PDF/DOCX/TXT (ADR-020)** — interfaz `Parser` (`parse(bytes) -> str`) +
  `ParserFactory` por `content_type`; PDF→`pypdf`, DOCX→`python-docx`, TXT→`charset-normalizer`.
  Formato no soportado / sin texto / corrupto → `Source` `failed`, nunca crash del worker (R5).
- **`ChunkingService` con `TokenCounter` inyectable** — `CharTokenCounter` (~4 chars/token) como
  default de B3; deja el tokenizer real de BGE-m3 enchufable en B4 sin reescribir el pipeline.
- **Pipeline de ingesta** — `IngestDocumentUseCase` (depende sólo de puertos) + worker
  `run_ingest_source`: descarga el raw de `StoragePort` por `storage_key` → parsea → chunkea →
  persiste chunks (sin embedding) bajo RLS → marca la `Source` `completed`/`failed`.
  `transcript`/`video` → `pending_transcription` (Whisper diferido, G7). El endpoint
  `POST /sources` **persiste la fila `Source`** (`status="queued"`) vía `SourceRepositoryPort`
  (adapter `SQLASourceRepository`, mismo patrón que el worker con `ChunkRepositoryPort`) en una
  txn commiteada antes de encolar, cerrando el gap de FK `chunks → sources`.
- **Re-ingesta: versioning + soft-delete (ADR-021)** — nunca `DELETE FROM chunks`; los chunks
  viejos se marcan `deleted_at = now()` y se inserta la versión nueva con `version` bumpeada,
  todo en una txn (queries concurrentes ven un set consistente). `has_active_chunks` distingue
  re-ingesta de ingesta inicial.
- **E2E HTTP → chunks (B3.12)** — 7 escenarios sobre el path real (TestClient + JWT RS256 real →
  RBAC → `QueuePort` inline → `run_ingest_source` → Postgres + MinIO testcontainers → chunks bajo
  RLS), incluyendo aislamiento cross-tenant (org-B ve 0 chunks de org-A) y consecutividad de
  `chunk_index` con fuente multi-chunk.
- **ADRs**: ADR-019 (worker Arq: retry/dead-letter/tenant), ADR-020 (parsers de documentos),
  ADR-021 (re-ingesta: versioning + soft-delete).

### Changed

- `pyproject.toml` — deps de runtime `arq`, `aioboto3`, `pypdf`, `python-docx`,
  `charset-normalizer`; `boto3`/`aioboto3`/`botocore`/`pypdf`/`docx`/`charset_normalizer`
  agregados a `forbidden_modules` del contrato hexagonal "Only adapters touch infrastructure
  SDKs".

### Known limitations / deuda (no bloqueante)

- El **upload del raw a storage está diferido a B4** (conectores `google_drive`/`openproject` y/o
  upload multipart): en B3 el pipeline asume que el raw ya está en `mobeats-kb-raw`.
- Telemetría del worker reporta `chunks_count=0` aunque persista N (ADR-019).
- Falta política de **purga/retención** de chunks soft-deleted + raw huérfano en MinIO (ADR-021).

## [0.3.0] - 2026-06-04

Auth & RBAC (**Bloque 2**). Identidad OIDC agnóstica + autorización por proyecto sobre el
sustrato de B1 (Valkey para revocación, Postgres para RLS). Todo el flujo verificado
end-to-end con Strict TDD (187 tests; cobertura de los módulos de auth ≥ 90%). Habilita
B3 (endpoints protegidos) y B6 (login del frontend).

### Added

- **RBAC service** (`application/services/rbac.py`) — autorización por membresía a proyecto
  (`project_ids`) + matriz rol×acción para los 5 roles (`org_admin`, `project_manager`,
  `analyst`, `qa`, `viewer`); `ForbiddenError` → 403 sin filtrar rol/acción. Aislamiento
  cross-project verificado (un rol en un proyecto no autoriza en otro).
- **Revocación de JWT** (AD-002) — `BlacklistPort` + `ValkeyBlacklistAdapter` con TTL =
  `exp − now`, **fail-closed**: si Valkey no responde, deniega (401), nunca fail-open.
- **Validación OIDC** (`OIDCAuthAdapter`) — firma vía JWKS con allowlist `RS256` chequeada
  ANTES de resolver la clave (rechaza `alg=none` y confusión de algoritmo), valida
  `iss`/`aud`/`exp`/`nbf` con `require_*`, consulta la blacklist en `verify_token`, JWKS
  cacheado con refresh anti-stampede ante `kid` desconocido.
- **Middleware JWT + composition root** — `get_current_claims` (Bearer → `AuthPort` →
  `Claims` en `request.state`); handlers `AuthError`→401 / `ForbiddenError`→403 con body
  genérico (sin oracle) + `WWW-Authenticate: Bearer`; `OIDCAuthAdapter` como singleton
  (`lru_cache`), `audience` desde `Settings` (`mobeats-backend`).
- **RLS multi-tenant** — migración Alembic con tablas `orgs`/`users`/`projects`/
  `project_roles`, `ENABLE` + `FORCE ROW LEVEL SECURITY`, políticas por `org_id` con
  deny-by-default, FKs compuestas `(id, org_id)` que impiden grants cross-tenant, rol de
  app sin `BYPASSRLS`; propagación de tenant vía `SET LOCAL` GUC (no global). Aislamiento
  2-orgs + no-fuga por pool verificados contra Postgres real (testcontainers).
- **Keycloak** (ADR-018) — IdP local vía imagen oficial `quay.io/keycloak/keycloak`
  (first-party template, no Bitnami) + realm declarativo (`mobeats`, 5 roles, client
  confidencial `mobeats-backend` + client público `mobeats-frontend`, mappers de claims);
  base `keycloak` dedicada en el Postgres CNPG. `keycloak.enabled` off en minimal/AWS
  (Cognito es el IdP en AWS). Realm endurecido: sin ROPC, sin implicit flow, brute-force
  protection, client público sin secret.
- **ADRs**: ADR-016 (Valkey), ADR-017 (imagen pgvector + `postInitApplicationSQL`),
  ADR-018 (imagen oficial de Keycloak).

### Changed

- `pyproject.toml` — dev-deps de testing: `fakeredis`, `pytest-httpx`; coverage en modo
  branch; `jose` agregado a `forbidden_modules` del contrato hexagonal "Domain is pure".
- Contrato import-linter "Domain is pure" extendido a `mobeats_kb.ports`.

### Fixed

- **Bypass de `aud`** — `python-jose` no rechaza el claim `aud` ausente por defecto;
  agregado `require_aud`/`require_iss`/`require_sub` a `jwt.decode`.

## [0.2.0] - 2026-06-02

Infraestructura base en Kubernetes (**Bloque 1**). Los cuatro servicios de datos
(Postgres+pgvector, Valkey, OpenSearch, MinIO) corriendo, persistentes y verificados en el cluster
local mediante el smoke test de conectividad. Sigue sin haber funcionalidad de usuario — habilita B2
(Auth), B3 (Ingesta) y B4 (Embeddings).

### Added

- **Postgres 16 + pgvector vía CloudNativePG** — recurso `Cluster` CR materializado en
  `charts/mobeats-kb/templates/postgres-cluster.yaml`. Imagen community
  `ghcr.io/cloudnative-pg/postgresql:16` con extensión `vector` activada vía
  `bootstrap.initdb.postInitApplicationSQL`. Servicios CNPG: `mobeats-kb-postgres-rw` (read-write),
  `-ro` (read-only), `-r` (any). Ver ADR-017.
- **Valkey standalone** — store de protocolo Redis (cache + cola Arq + blacklist JWT).
  Chart `valkey-io/valkey-helm` v0.9.4 (Linux Foundation, no Bitnami), modo standalone con
  persistencia `hostpath`. Service: `mobeats-kb-valkey:6379`. Ver ADR-016.
- **OpenSearch single-node estabilizado** — configuración estable en Docker Desktop: `sysctlInit`
  (`vm.max_map_count=262144`), heap `-Xmx512m` (perfil minimal) / `-Xmx1g` (full), QoS Guaranteed
  (`limit == request`), `plugins.security.disabled: true`. Service: `opensearch-cluster-master:9200`.
- **MinIO standalone + bucket bootstrap** — modo standalone (1 pod), bucket `mobeats-kb-raw`
  creado vía `buckets:` del chart con configuración anti-timeout. Service: `mobeats-kb-minio:9000/9001`.
- **Kubernetes Secrets para credenciales dev** — 4 Secrets (`mobeats-kb-postgres-secret`,
  `mobeats-kb-valkey-secret`, `mobeats-kb-minio-secret`, `mobeats-kb-opensearch-secret`) generados
  por `charts/mobeats-kb/templates/secrets.yaml` con `global.createDevSecrets: true`. Patrón listo
  para External Secrets → AWS Secrets Manager en B8 (sin cambios en consumidores).
- **ConfigMaps de endpoints** — 4 ConfigMaps (`mobeats-kb-postgres-config`, `-valkey-config`,
  `-opensearch-config`, `-minio-config`) con hosts, puertos y nombres de base/bucket no-sensibles.
- **Smoke test de conectividad B1** (`task smoke`) — Job Kubernetes como `helm test` hook que
  verifica los 4 servicios desde dentro del cluster: Postgres+pgvector (`SELECT extversion`),
  Valkey (`PING → PONG`), OpenSearch (`_cluster/health` green/yellow + índice BM25), MinIO
  (`health/live` + bucket `mobeats-kb-raw`). Sale con código != 0 si cualquier check falla.
  Script en `scripts/smoke-test.sh`.
- **Probes explícitas de OpenSearch** en `values-local.yaml` y `values-local-minimal.yaml`:
  `readinessProbe` apuntando a `/_cluster/health?wait_for_status=yellow`, `livenessProbe` a
  `/_cluster/health`, ambas con `initialDelaySeconds: 60` para el arranque de la JVM.
- **Port-forward tasks en Taskfile** — `task pf:postgres`, `task pf:valkey`,
  `task pf:opensearch`, `task pf:minio` para acceso local durante el desarrollo.
- **ADR-016** (`docs/adr/ADR-016-valkey-redis-protocol-store.md`) — decisión sobre Valkey
  como store de protocolo Redis; justificación frente a Bitnami (`bitnamilegacy`), Redis
  community y operators.
- **ADR-017** (`docs/adr/ADR-017-operand-image-pgvector-postinitsql.md`) — decisión sobre
  imagen community CNPG `:16` + `postInitApplicationSQL`; documenta el bug
  `postInitSQL`→base `postgres` encontrado y corregido en B1.
- **Documentación de acceso local** — `docs/setup/local-k8s.md` ampliado con secciones:
  Port-Forwards (comandos copy-paste para los 4 servicios), Dev Credentials (extracción desde
  Secrets vía `base64 -d`), Visualización en Lens (pods, PVCs, CRDs CNPG), Reset limpio
  (PVCs huérfanos + borrado correcto del Cluster CR).

### Changed

- **Credenciales dev** migradas de texto plano en `values-local.yaml` a Kubernetes Secrets
  (`templates/secrets.yaml`). Los sub-charts consumen los Secrets vía `existingSecret` —
  `minio.rootUser`/`rootPassword` eliminados del plano.
- **Taskfile webhook race fix** — `task up` y `task up:minimal` instalados en dos fases:
  Phase 1 deploya el operator CNPG sin el Cluster CR (`--set cloudnative-pg.cluster.enabled=false`);
  espera a que el operator Deployment esté Ready (webhook disponible); Phase 2 re-aplica con el
  Cluster CR habilitado. Fix idempotente.
- **`NOTES.txt`** del chart umbrella: sección Redis actualizada a Valkey (ADR-016).
- **`values-local-minimal.yaml`** — agregado comentario de RAM budget (suma de `limits.memory`
  de los 4 servicios: ~2 GiB, dentro del presupuesto de 8 GB Docker Desktop).

### Fixed

- **CrashLoopBackOff de OpenSearch** (160 restarts en B0) — causas: `vm.max_map_count` insuficiente
  en el kernel Docker Desktop VM, heap JVM sin acotar respecto al `resources.limits.memory`, security
  plugin en estado inconsistente. Corregido con `sysctlInit.enabled: true`, `opensearchJavaOpts`
  acotado, `plugins.security.disabled: true`.
- **pgvector instalado en la base incorrecta** — `bootstrap.initdb.postInitSQL` ejecuta en la base
  `postgres` (superuser), no en `mobeats_kb`. Corregido cambiando a `postInitApplicationSQL`, que
  ejecuta en la base de la aplicación. Ver ADR-017.

## [0.1.0] - 2026-06-01

Fundación del repositorio y tooling (**Bloque 0** del roadmap de 9 bloques). Este release **no entrega
funcionalidad de usuario**: materializa las decisiones arquitectónicas y fija las convenciones sobre las
que se construyen los bloques B1–B8. Entrega el esqueleto ejecutable y las convenciones del proyecto.

### Added

- **Topología monorepo** — estructura raíz `apps/{backend,frontend}/`, `charts/`, `infra/terraform/`,
  `docs/`, `scripts/` y tooling cross-platform (Windows 11 first).
- **Esqueleto hexagonal del backend** (`apps/backend/src/mobeats_kb/`) con capas `domain/`, `ports/`,
  `application/`, `infrastructure/adapters/`, `api/` y `rag/`, respetando la regla de dependencia
  unidireccional `api → application → domain` (dominio puro: solo stdlib + pydantic).
  - 6 puertos (interfaces ABC): `StoragePort`, `AuthPort`, `LLMPort`, `QueuePort`, `SearchPort`,
    `EmbeddingPort`.
  - Entidades de dominio: `Organization`, `Project`, `ProjectRole`, `Source`, `User`, `Chunk`.
  - Value objects: `Embedding`, `enums`, `ids`; excepciones base de dominio.
  - Casos de uso placeholder: `ingest_document`, `query_knowledge`, `generate_document`,
    `validate_test_case`; servicios `chunking` y `rbac`.
  - Endpoint `/health` y test de imports que verifica el layout hexagonal.
- **Empaquetado Python con `uv`** — `pyproject.toml` con `ruff` + `mypy` + `pytest` + `import-linter`
  configurados, `uv.lock`, `.python-version` (3.12) y `Dockerfile` del backend.
- **Scaffold Helm umbrella** (`charts/mobeats-kb/`) cloud-agnostic, con el patrón de swap
  `values-local.yaml` ↔ `values-aws.yaml` (`enabled:false` + `external*`). Dependencias declaradas a
  CloudNativePG (Postgres+pgvector) y a los charts oficiales de OpenSearch, Redis y MinIO — **sin Bitnami**.
- **Scaffold de infraestructura** — árbol `infra/terraform/{modules,environments}/` (estructura vacía;
  el provisioning AWS real es B8).
- **ADRs** (`docs/adr/`) registrando las decisiones ya tomadas: AD-001 (Python + FastAPI),
  AD-008 (cola Arq, Celery fallback), AD-011 (CloudNativePG + charts oficiales), AD-012 (package manager
  `uv`), AD-013 (task runner Taskfile), AD-015 (K8s local Docker Desktop + Lens).
- **Documentación de convenciones y setup** — `docs/conventions/` (naming `mobeats-kb-*`, namespaces,
  labels K8s, tags de imagen SemVer + branch-shortSHA), `docs/setup/` (K8s local) y `scripts/`.
- **Roadmap de implementación** — `docs/planning/implementation-roadmap-v0.1.0.md`: plan maestro de 9
  bloques (B0–B8), decisiones-gate y mapa de dependencias.
- **Artefactos SDD del Bloque 0** — `openspec/changes/bloque-0-fundacion/` con proposal, design, tasks y
  8 specs delta (repo-structure, backend-skeleton, helm-scaffold, local-k8s, dev-tooling,
  naming-conventions, ci-cd-scaffold, adrs-docs).
- **Higiene de repo** — `.editorconfig` y `.gitignore`.

### Changed

- **README** reescrito: prerrequisitos (uv, task, kubectl, helm, docker, lens), instalación, flujo de
  desarrollo local sobre Kubernetes y resumen de la arquitectura hexagonal.
- **Documento de arquitectura** actualizado al pivote cloud-agnostic + Kubernetes
  (`docs/architecture/mobeats-knowledgebase-architecture.md`).
- **Configuración SDD** (`openspec/config.yaml`) alineada al pivote.

### Removed

- `docs/architecture/overview.md` — reemplazado por
  `docs/architecture/mobeats-knowledgebase-architecture.md`.

[Unreleased]: https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase/-/compare/v0.9.0...dev
[0.9.0]: https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase/-/compare/v0.8.0...v0.9.0
[0.8.0]: https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase/-/compare/v0.7.0...v0.8.0
[0.7.0]: https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase/-/compare/v0.6.0...v0.7.0
[0.6.0]: https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase/-/compare/v0.5.0...v0.6.0
[0.5.0]: https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase/-/compare/v0.4.0...v0.5.0
[0.4.0]: https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase/-/compare/v0.3.0...v0.4.0
[0.3.0]: https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase/-/compare/v0.2.0...v0.3.0
[0.2.0]: https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase/-/compare/v0.1.0...v0.2.0
[0.1.0]: https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase/-/tags/v0.1.0
