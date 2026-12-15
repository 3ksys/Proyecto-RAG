# Estado actual del proyecto — Mobeats Knowledge Base

| Campo | Valor |
|-------|-------|
| Versión | **0.12.0** — liberada como `v0.12.0` (canónica: `apps/backend/pyproject.toml`, espejada en `apps/frontend/package.json`) |
| Fecha | 2026-08-18 (release) · **doc auditado completo el 2026-10-29 contra `origin/dev` en `cd11c20c`** (rutas, migraciones, puertos, values de Helm, jobs de CI y pendientes contra el código; las cifras de tests de §7 se actualizaron con su fecha y su fuente) |
| Rama | `dev` **ya NO coincide** con el release: sobre `v0.12.0` entraron la cadena de identidad (Google Workspace + token propio), el modelo de **Áreas, Niveles y Proyectos personales**, la **sincronización de Google Drive**, streaming e hilo de conversación, usuarios e invitaciones e ingesta **PPTX/XLS**, todo sin tag (`[Unreleased]` en el CHANGELOG). Último commit del release: `e4dab62` |
| Bloques entregados | **B0 → B8** (releases `v0.1.0`–`v0.12.0`) |
| Último release | **`v0.12.0`** — ingesta tabular y respuesta honesta: entran **Markdown, JSON, XLSX y CSV** (de 3 a 7 tipos de archivo), las preguntas de agregación sobre una fuente tabular se **rechazan** en vez de contestarse con un total calculado sobre una muestra, y el badge del chat pasa a decir lo que realmente mide (`retrieval_agreement`) |
| Trabajo posterior al tag | **Sí, y es sustancial** (ver §1.2). Todo está mergeado en `dev` y **desplegado en AWS `dev`** (último deploy: merge `20d0f114`, revisión 107, 2026-10-29; `cd11c20c` es solo documentación), **sin tag**: la versión canónica sigue en `0.12.0` |
| Entornos vivos | **AWS `dev`** (EKS privado, servicios managed, frontend público con **Google Workspace** como IdP) ✅ · **local** (Docker Desktop K8s — Path A y Path B) ✅ |
| Próximo | Lo abierto vive en [`docs/planning/pendientes.md`](../planning/pendientes.md), que es la fuente de verdad del backlog; este documento no lo duplica. Lo grueso: camino a **producción** (`main`: `qa-gate`/`deploy-prod` sin cablear, security scan, WAF, runner in-VPC — S-05), un **release** que taggee lo de `[Unreleased]` (X-01), **OCR** pospuesto por decisión explícita (I-01), `.doc` diferido (I-07), compartir el reporte de accesos con Tekiio (S-01) y la **calidad del ranking** del retrieval (Q-03). Próxima prioridad declarada: **el rediseño de la UI de la plataforma web** |

> Este documento describe **lo que existe y corre HOY**. La arquitectura objetivo (destino
> final cloud-agnostic) vive en [`mobeats-knowledgebase-architecture.md`](mobeats-knowledgebase-architecture.md).
> El detalle profundo del Bloque 3 (capas de defensa de un request) está en
> [`estado-actual-b3.md`](estado-actual-b3.md), que es un **snapshot histórico al 2026-06-05**
> (rama `3_api_ingesta`, API 0.3.1) y **ya no describe la capa vigente**: sus capas de defensa
> incluyen la blacklist de `jti` en Valkey, **retirada** al archivar `identity-authz-and-areas`.
> Leerlo como estado actual lleva a conclusiones equivocadas sobre auth.
> El detalle de la infra AWS está en [`aws-architecture-dev.md`](aws-architecture-dev.md)
> (+ vista interactiva en [`docs/interactives/`](../interactives/)) y el diseño de red en
> [`b8-network-design.md`](b8-network-design.md).
>
> **Leyenda de estado:** ✅ real y funcionando · 🟡 en progreso / parcial · ⏳ no iniciado.

---

## 1. Resumen por bloque

| Bloque | Release | Estado | Qué entrega |
|--------|---------|--------|-------------|
| **B0 — Fundación** | `v0.1.0` | ✅ | Monorepo, esqueleto hexagonal, `uv` + `ruff` + `mypy` + `import-linter`, scaffold Helm umbrella, ADRs, roadmap |
| **B1 — Infra K8s** | `v0.2.0` | ✅ | Postgres 16 + pgvector (CloudNativePG), Valkey, OpenSearch single-node, MinIO + smoke test de conectividad |
| **B2 — Auth & RBAC** | `v0.3.0` | ✅ | Keycloak (OIDC), validación JWT/JWKS, RBAC por proyecto (5 roles), ~~revocación JWT (Valkey, fail-closed)~~ — **retirada**, ver §1.2, RLS multi-tenant |
| **B3 — API + Ingesta** | `v0.4.0` | ✅ | Endpoints REST con RFC 7807, cola **Arq** real, parsers PDF/DOCX/TXT, chunking, `StoragePort` (S3/MinIO), tablas `sources`/`chunks` con RLS, re-ingesta versionada |
| **B4 — Embeddings** | `v0.5.0` | ✅ | Embeddings **BGE-m3** vía Ollama (1024 dims) — provider **swappable** vía `EMBEDDING_PROVIDER` (Ollama local · Bedrock Cohere Embed Multilingual v3 en AWS, ambos 1024 dims), columna `vector(1024)` + índice HNSW, indexado **BM25** en OpenSearch (dual-write), `BgeTokenCounter` |
| **B5 — RAG Engine** | `v0.6.0` | ✅ | Grafo **LangGraph** de 5 nodos, retrieval híbrido (pgvector cosine + BM25) fusionado con **RRF**, generación con grounding, `/query` + `/validate` reales, eval RAGAS offline |
| **B6 — Frontend** | `v0.7.0` | ✅ | SPA **Next.js 14**, OIDC PKCE (token en memoria), chat sobre `/query` con citas + confidence badge, gestión de fuentes, RBAC doble defensa, i18n es/en, E2E Playwright |
| **B7 — Observabilidad** | `v0.8.0` | 🟡 | OTel Collector + **SigNoz** vía Helm, auto-instrumentación FastAPI/SQLAlchemy/Redis/httpx, spans custom en adapters LLM y nodos RAG, gate de pureza OTel. **Encendido solo en dev**, que exporta directo a signoz-dev sin collector; apagado en local y en el default del chart (ver §9) |
| **Local-run / LLM multi-proveedor** | `v0.8.0` | ✅ | 3er adapter LLM (Gemini en Vertex AI) + adapter Ollama local detrás de `LLMPort`, `GET /projects`, UX de chat, robustez de ingesta CPU y errores upstream (503+CORS) |
| **B8 — AWS / dev** | `v0.9.0` | ✅ | RAG completo corriendo en **EKS privado** (Graviton arm64) sobre managed: RDS Postgres+pgvector, ElastiCache Valkey, OpenSearch Service, S3, **Bedrock** (LLM + embeddings), **Cognito** (reemplazó a Keycloak en AWS; a su vez **superseded por Google Workspace**, ver §1.2). Frontend público HTTPS + DNS. Deploy **CI-driven** por túnel SSM. `BedrockAdapter` + `BedrockEmbeddingAdapter`, External Secrets, Job Alembic, badge de tokens/costo |
| **Restyle Tekiio + LLM por-nodo** | `v0.10.0` | ✅ | Branding Tekiio sources-first, citas `[n]` inline, panel de Documentos + `GET /projects/{id}/sources`, indicador de usuario + logout, invitación Cognito branded, script de provisioning, **Haiku 4.5 en el hot path** / Sonnet 4.6 en el validator, frontend en el CI |
| **Confiabilidad** | `v0.11.0` | ✅ | **Integración real en CI** (4 services + gate `KB_REQUIRE_INTEGRATION`), **retrieval híbrido destrabado en AWS** (fix de firma SigV4), ~~**`POST /auth/logout`** con revocación de JTI~~ (**retirado** después, ver §1.2), fixtures dual-mode, **backfill del índice BM25** (nuevo puerto + use case), fix del login en bucle |
| **Ingesta tabular + respuesta honesta** | `v0.12.0` | ✅ | **Cuatro formatos nuevos** (Markdown, JSON, **XLSX**, **CSV** — de 3 a 7 tipos), **guard de agregación** sobre fuentes tabulares (rechaza en vez de inventar totales), `retrieval_agreement` aditivo con `confidence` **deprecado pero siempre emitido**, cierre de `RISK-002-CAP` (zip bomb vivo vía DOCX), reconciliador de fuentes huérfanas, y el lote de performance del worker (`Embedding` float32, `_bulk`, chunking O(n log k)) |
| **Producción (`main`)** | — | ⏳ | `qa-gate` y `deploy-prod` son placeholders; `build` no corre en `main` (no hay imágenes prod) |

> **Nota (2026-10-21):** la "eval RAGAS offline" de la fila B5 describe lo que se entregó en ese bloque y nunca llegó a correr donde están los datos. La reemplazó la herramienta de operador `python -m mobeats_kb.infrastructure.ops.evaluate_answers` (`evaluacion-de-respuestas`; runbook en `docs/setup/evaluate-answers-runbook.md`, contrato en `openspec/specs/rag-evaluation/spec.md`); `ragas` y `eval/` ya no existen en el repo.

### 1.1 Trabajo liberado en `v0.12.0` (posterior a `v0.11.0`)

**Todo lo que esta sección listaba como pendiente ya está mergeado en `dev`, desplegado en AWS
`dev` y liberado en `v0.12.0`.** Ya no queda nada "sin commitear": los dos cambios que esta tabla
marcaba así (`ingest-markdown-json-and-decompression-bound` e `ingest-csv-source-type`) se
commitearon, mergearon y desplegaron.

> **Corregido 2026-08-18.** Las filas de abajo decían *código completo, sin commitear* para
> `ingest-markdown-json-and-decompression-bound`, y la cabecera de esta sección decía "seis
> cambios, el sexto sin commitear". Ambas afirmaciones **eran falsas al momento de leerlas**:
> el cambio entró en `09abe4a` y JSON en `53af5ae`, los dos anteriores al trabajo de hoy. Es la
> **segunda vez** que esta sección se vence por dentro exactamente igual (ver la nota del
> 2026-08-12 más abajo). El patrón no es descuido puntual: la fila se escribe cuando el estado
> es verdadero y no se revisita cuando cambia horas después.

| Cambio | Estado | Qué entrega | Artefactos |
|--------|--------|-------------|------------|
| **`web-source-upload-and-delete`** | ✅ **mergeado y desplegado** — merge `50b0dbfd` en `dev`, migración aplicada, desplegado en AWS `dev` y verificado en vivo (una subida que llegó a S3 y a OpenSearch; borrados que los limpiaron de ambos) | Subida multipart desde la UI, borrado con confirmación y purga, campo `id` en el listado, vallas borrado-vs-ingesta (ver §6.1) | [`openspec/changes/archive/web-source-upload-and-delete/`](../../openspec/changes/archive/web-source-upload-and-delete/) |
| **`sources-debt-paydown`** | ✅ **mergeado y desplegado** — merge `c7024e22` en `dev`, pipeline #8220 verde, desplegado en AWS `dev` (Helm revisión 24, api+worker+frontend rolados) | Timeouts por tramo en el `apiClient`, campo `failure_code` en el listado, `content_type` y nombre derivados del archivo, tokenizer BGE horneado en la imagen (ver §9) | [`openspec/changes/archive/sources-debt-paydown/`](../../openspec/changes/archive/sources-debt-paydown/) · review: [`receipt.json`](../../openspec/changes/archive/sources-debt-paydown/reviews/receipt.json) (**`approved`**) + [`ledger.json`](../../openspec/changes/archive/sources-debt-paydown/reviews/ledger.json) + [`verify.md`](../../openspec/changes/archive/sources-debt-paydown/reviews/verify.md) |
| **`source-duplicate-detection`** | ✅ **mergeado y desplegado** — merges `edf2afa` + `5e26412` en `dev`, desplegado en AWS `dev` (Helm revisión 25) y probado en vivo (diálogo de duplicado, cancelar y sobrescribir) | Detección de nombre duplicado al subir, con diálogo de decisión (cancelar / sobrescribir / renombrar) y `suggest_available_name`. **Corrección post-despliegue** (`18490f0`): el pre-chequeo contra el cache del cliente bloqueaba el submit al servidor — para un duplicado correctamente cacheado el bloqueo era permanente, no degradación temporal | [`openspec/changes/archive/source-duplicate-detection/`](../../openspec/changes/archive/source-duplicate-detection/) · review: [`receipt.json`](../../openspec/changes/archive/source-duplicate-detection/reviews/receipt.json) (**`approved`** — 2 lineages; el validador de la 2ª escaló por `FIXD-1`, corregido directo) |
| **`ingest-nul-sanitization-and-worker-logging`** | ✅ **mergeado y desplegado** — desplegado en AWS `dev` y verificado en el log del worker | Saneamiento de bytes `NUL` antes de persistir (`I-NUL-1`) y **bootstrap de logging estándar en API y worker** (`I-LOG-1`, `83bc7cb`): hasta acá todo `INFO` de `mobeats_kb.*` se descartaba porque no había handler en la cadena. Corrige además `RELI-001` (`persistence_failed` mal atribuido a fallos de storage previos al parseo) | [`openspec/changes/archive/ingest-nul-sanitization-and-worker-logging/`](../../openspec/changes/archive/ingest-nul-sanitization-and-worker-logging/) · review: [`receipt.json`](../../openspec/changes/archive/ingest-nul-sanitization-and-worker-logging/reviews/receipt.json) (**`approved`**) |
| **Redacción de credenciales + rotación del token de Valkey** | ✅ **desplegado y ejecutado** — rotación corrida y verificada en AWS `dev` el 2026-08-14 | Consecuencia directa de `I-LOG-1`: al hacer que los `INFO` se emitieran, una línea de arranque **anterior pero inerte** empezó a imprimir el password de Valkey en claro en cada boot del worker. `redact_dsn()` ([`api/logging_config.py`](../../apps/backend/src/mobeats_kb/api/logging_config.py)) + guard repo-wide que barre todo `logger.*` que toque un `settings.*url\|dsn`. El token expuesto **se rotó** (`auth_token_update_strategy` + `scripts/rotate-valkey-token.sh` + job `rotate:valkey-dev`) | Commits `be56e5a`, `b35a279`, `4e27aba` · runbook: [`b8-deploy-runbook.md`](../setup/b8-deploy-runbook.md) § *Rotar el auth token de Valkey* |
| **`ingest-markdown-json-and-decompression-bound`** | ✅ **commiteado, mergeado y desplegado** — commit `09abe4a`. **Esta fila decía "sin commitear" y era falso** | Cierra `RISK-002-CAP` (bound de descompresión OOXML acumulado + límite de miembros — el vector de zip bomb estaba **vivo en producción vía DOCX**) y agrega el parser de Markdown (alias de `TXTParser`). JSON salió del alcance acá y volvió por su propio cambio (fila siguiente) | [`openspec/changes/archive/ingest-markdown-json-and-decompression-bound/`](../../openspec/changes/archive/ingest-markdown-json-and-decompression-bound/) |
| **`ingest-json-source-type`** | ✅ **commiteado, mergeado y desplegado** — commit `53af5ae` | Ingesta de `application/json` con aplanado por key-path y un bound de memoria de **cuatro** sitios de asignación. El intento anterior escaló en review: sus caps de hojas y de bytes de salida eran ciegos a la amplificación `(D+1)/2` del propio prefijo — medido, 24,89 MiB con **una sola hoja** daban **1331 MiB** de pico | [`openspec/changes/archive/ingest-json-source-type/`](../../openspec/changes/archive/ingest-json-source-type/) |
| **Performance y robustez del worker** (directo sobre `dev`, sin cambio SDD propio) | ✅ **mergeado y desplegado** | `Embedding` empaquetado como float32 (**266,2 → 34,5 MiB** por ingesta, medido sobre 8.485 chunks), indexado por `_bulk` en vez de 8.485 `PUT` secuenciales, chunking de O(n²) a O(n log k), límite de memoria del worker a 1536Mi contra un pico medido de 851,3 MiB, `processing` escrito también en la primera ingesta, `timeout_failed` para el job cancelado por `job_timeout`, **reconciliador de fuentes huérfanas** (cron de `arq`; desplegado pero **inerte por diseño** mientras `RECONCILER_DATABASE_URL` esté vacío — pendiente I-05) y Job de Helm para la migración con el rol owner | Commits `690bd20`, `6fdc641`, `d6bb1bb`, `a79457e`, `73f99f5`, `64583f2`, `626d879`, `77de471` |
| **`ingest-xlsx-source-type`** | ✅ **mergeado y desplegado** — merge `747bdf3`, imagen `dev-747bdf34`, validado en `dev` con datos reales | Ingesta de **XLSX** con `openpyxl` read-only, bound de memoria de **tres capas**, siete caps derivados de mediciones y la **proyección C1** por fila (cabecera repetida, puntuación terminal). Validado: una consulta puntual eligió bien el `Saldo` entre cuatro columnas numéricas hermanas | [`openspec/changes/archive/ingest-xlsx-source-type/`](../../openspec/changes/archive/ingest-xlsx-source-type/) · review: 4R, 3 BLOCKER + 4 CRITICAL cerrados, **sin `receipt.json`** (orquestado directo, no por tooling nativo) |
| **`tabular-aggregation-guard`** | ✅ **mergeado y desplegado** — merge `001ded2`, validado en `dev` contra la reproducción original | Rechazo explícito de preguntas de agregación sobre fuentes tabulares, campo aditivo `retrieval_agreement` (con `confidence` **deprecado pero siempre emitido**) y badge que dice lo que mide. Validado en ambas direcciones: el total inventado ahora se rechaza, y **no hay sobre-rechazo** (el lookup puntual sigue respondiendo `-1039568088,52` a `0,98`) | [`openspec/changes/archive/tabular-aggregation-guard/`](../../openspec/changes/archive/tabular-aggregation-guard/) · review: 4R, 1 CRITICAL + 13 no-bloqueantes cerrados, **sin `receipt.json`** |
| **`ingest-csv-source-type`** | ✅ **mergeado y desplegado** — merge `66671ed`, validado en `dev` (77 chunks, lookup exacto) | Ingesta de **CSV** sobre la stdlib + `charset-normalizer` ya presente (**cero dependencias nuevas**), detección de cabecera por inferencia de tipos y de delimitador **O(n)** consciente de comillas sobre un conjunto cerrado. **`csv.Sniffer` fue removido como vector de agotamiento de recursos** (13,7-15,3 s de worker síncrono desde 64 KiB crafteados) | [`openspec/changes/archive/ingest-csv-source-type/`](../../openspec/changes/archive/ingest-csv-source-type/) · review: **UNA sola lente (`review-risk`)** bajo excepción de tier registrada — fiabilidad, resiliencia y legibilidad **nunca se barrieron**; **sin `receipt.json`** |

> **Corregido 2026-08-12.** La versión anterior de esta tabla marcaba `sources-debt-paydown` como
> 🟡 *pendiente de commit y despliegue*, con la nota de que **ninguna imagen desplegada lo contenía**.
> Eso era cierto cuando se escribió y dejó de serlo el mismo día, unas horas después, al mergearlo y
> desplegarlo — sin que la fila se actualizara. Queda anotado porque el propósito declarado de esta
> sección era justamente no tratar como equivalente lo desplegado y lo no desplegado, y la distinción
> se venció por dentro.
>
> **La convención sigue vigente para el resto del documento**: cada vez que acá se marca algo
> *pendiente de despliegue* significa código que existe y pasa sus gates, **no** comportamiento
> observable en ningún entorno.
>
> Ambos cambios fueron **archivados** el mismo día (ver
> [`openspec/changes/archive/ARCHIVE-REPORT-2026-08-12.md`](../../openspec/changes/archive/ARCHIVE-REPORT-2026-08-12.md)),
> por eso los enlaces apuntan a `changes/archive/` y no a `changes/`. Sus specs ya viven mergeados en
> [`openspec/specs/`](../../openspec/specs/).

> **Corregido 2026-10-29: los dos ya están archivados** (en `openspec/changes/archive/`, archivados el
> 2026-08-21 en `3263c073`); el párrafo que sigue describe el estado previo.
>
> **Dos cambios entregados quedaron sin archivar.** `ingest-markdown-json-and-decompression-bound`
> e `ingest-json-source-type` siguen en `openspec/changes/`, no en `changes/archive/`, pese a estar
> commiteados, mergeados y desplegados. No es un problema de comportamiento — el código corre en
> `dev` — pero sí una inconsistencia del expediente SDD: sus deltas **no** están consolidados en
> [`openspec/specs/`](../../openspec/specs/) como sí lo están los de los otros cambios. Queda
> anotado como pendiente, no como resuelto.

> **Ninguno de los tres cambios de `v0.12.0` tiene `receipt.json`.** Sus reviews fueron orquestados
> directo con los agentes de lente, no por el tooling nativo de review, así que **no hay recibo
> ligado a contenido que validar** y ningún archive de este release puede reclamar reuso de recibo.
> La evidencia que sí existe son los ledgers, los verify reports y la validación en `dev`.
>
> El `receipt.json` cierra en `approved`, pero trae su propia advertencia y no hay que contradecirla:
> **no se escribió cadena CAS content-addressed** (esa herramienta no estaba disponible en la
> sesión), así que es un **espejo OpenSpec** y **no habilita reuso durable de receipt** en ningún
> gate de ciclo de vida.
>
> El *mecanismo* de cada cambio vive en su `design.md`. Acá está el mapa, no el plano.

---

### 1.2 Trabajo posterior a `v0.12.0` — mergeado y desplegado, **sin tag**

> **Esta sección existe porque la anterior se venció dos veces por dentro** (ver sus dos notas de
> corrección). La convención es la misma y conviene respetarla: acá va lo que está **mergeado en
> `dev` y desplegado en AWS `dev`**, con la advertencia de que la versión canónica sigue en
> `0.12.0` — nada de esto está liberado bajo un tag. El detalle vive en `[Unreleased]` del
> [`CHANGELOG.md`](../../CHANGELOG.md).

**El cambio de fondo: el IdP de la nube pasó de Cognito a Google Workspace, y el backend dejó de
confiar en los claims del IdP para autorizar.**

| Cambio | Estado | Qué entrega |
|--------|--------|-------------|
| **IdP Google Workspace** | ✅ desplegado en `dev` | `auth.issuer` es `https://accounts.google.com` (clave `auth.issuer` de `values-dev.yaml`). Cognito quedó **retirado del path de auth** y se conserva **comentado como rollback** (bloque `COGNITO, RETIRADO` del mismo archivo) |
| **Token de sesión propio (RS256)** | ✅ desplegado — `openspec/specs/backend-session-tokens/` (9 requirements) | `POST /auth/session` canjea el code, valida el ID token de Google, resuelve la persona contra Postgres y **recién entonces** emite un token propio de 8 h con claims **solo** `iss/aud/sub/jti/iat/exp`, `sub` = `users.id`, verificado por `kid` sin clave de fallback. El token prueba **quién**, no **qué puede** |
| **Autorización leída de la base, no del token** | ✅ desplegado — `openspec/specs/identity-provisioning/` (13 requirements) | Los `custom:org_id`/`custom:project_ids`/`custom:roles_json` de Cognito **ya no los lee nadie**. Cada request resuelve la persona por `IdentityResolverPort` y setea el GUC de tenant. Desde MVP1 el acceso sale del **sujeto** de `users` (Área + Nivel, o Admin) contra `level_area_access`; `role_grants` se dropeó (`c6d7e8f9a0b1`) |
| **Revocación por estado** | ✅ desplegado — reemplaza la blacklist | `users.status` + `users.tokens_valid_from`, leídos en la resolución de identidad. La propiedad fail-closed **se conserva y cambia de sujeto**: antes "si Valkey no responde, 401"; ahora "si Postgres no responde, 401" |
| **Aprovisionamiento self-service** | ✅ desplegado, y **ejecutado por primera vez el 2026-09-02** | Cualquier cuenta verificada de Workspace en un dominio configurado se auto-crea su fila en `users` en el primer login (gate: `self_service_org_id` no vacío). **Desde MVP1 la fila nace sin sujeto y sin ningún acceso** (el grant `viewer` org-scoped original se retiró): un usuario recién aprovisionado consulta sobre un conjunto vacío hasta que un Admin le asigna Área y Nivel. El marcador `granted_via='self_service'` vivía en `role_grants`, que ya no existe |
| **Multi-dominio `hd`** | ✅ desplegado — `"tekiio.com.ar,tekiio.com,tekiio.com.uy"` | `GOOGLE_WORKSPACE_HD` pasa a **lista separada por comas** con pertenencia **exacta, nunca por sufijo** (el match por sufijo en dominios es un bypass clásico, y está prohibido por requirement). Más una **línea de log al arrancar** que emite el conjunto efectivo: con la lista, la frontera efectiva es un resultado de parseo, y un typo en una de dos entradas deja afuera a toda una población mientras la otra mitad sigue andando |
| **Esquema de identidad en Postgres** | ✅ migrado | `orgs`, `users`, `areas` (+ subáreas, niveles y `level_area_access` desde MVP1; `role_grants` dropeada en `c6d7e8f9a0b1`), con `FORCE ROW LEVEL SECURITY` y políticas por el GUC `app.current_org_id`. Más un **segundo rol** `mobeats_identity`, `NOBYPASSRLS`, con grants **acotados por columna** sobre `users` |
| **Conversaciones** | ✅ desplegado | Migración `f7a8b9c0d1e2`: `conversations` + `conversation_messages` bajo **RLS de dos ejes** (org + persona), FK compuesta de tres columnas. `POST /query` acepta `conversation_id` y persiste el turno en la **misma transacción**. Desde MVP1 el historial es **por persona** y las rutas viven bajo `/conversations` (ver §6) |
| **Ingesta PPTX** (`ingesta-pptx`) | ✅ desplegado en `dev` (merge `20d0f114`, revisión 107) y probado el 2026-10-29 | `.pptx` con extractor propio (`zipfile` + `defusedxml`, sin dependencias nuevas): texto de las diapositivas, tablas y notas del orador, con los topes `pptx_max_*` de `Settings`. Sin tope de subida propio (rige el global de 25 MiB). Clasificado **no tabular**. `.pptm`, `.ppsx` y `.potx` no se registran. Prueba en `dev`: un `.pptx` con título, cuadro de texto, notas y una tabla, subido desde "Gestión de fuentes", quedó **Completado** y el chat respondió con datos que solo estaban en él |
| **Ingesta XLS** (`ingesta-xls`) | ✅ desplegado en `dev` (merge `20d0f114`, revisión 107) y probado el 2026-10-29 | `.xls` y `.xlt` (Excel 97-2003) con `xlrd==2.0.2`, compuerta de firma OLE2 y apertura endurecida; tope de subida de 12 MiB y caps `xls_max_*` iguales a los de XLSX; proyección C1 idéntica a XLSX y clasificado **tabular** (le aplica el guard de agregación). Prueba en `dev`: un `.xls` subido desde "Gestión de fuentes" quedó **Completado** y el chat respondió con datos que solo estaban en él. Los `.xls` de Drive que fallaron antes no se reintentan solos (pendiente I-07) |
| **Forma de nombres XML en XLSX** (`xlsx-forma-nombres`) | ✅ desplegado en `dev` (merge `20d0f114`) | El guard de forma de PPTX pasó a `xml_shape_guard.py`, compartido con XLSX: `xlsx_max_tag_bytes`, `xlsx_max_xml_name_chars`, `xlsx_max_part_distinct_names` y la regla NUL acotan la amplificación por nombres XML (cierra S-07; S-08 y S-09 siguen abiertos) |
| **Matriz de accesos en el retrieval** (`matriz-acceso-retrieval`) | ✅ mergeado (`5a9c9880`); verificado en `dev` el 2026-10-29 | Test de integración exhaustivo Área × Nivel × sensibilidad contra pgvector y OpenSearch reales, sin fugas. **Prueba de punta a punta en `dev` con un usuario real** (Capacitaciones, Nivel 1): de cinco documentos marcadores vio los de Capacitaciones C, Talento Humano R y Administración y Finanzas P, y **no** vio Talento Humano C ni Administración y Finanzas R; la consulta de control como Admin recuperó los cinco, y las dos preguntas puntuales por los prohibidos respondieron que no hay información. Los datos de prueba se borraron después |
| **Reporte de accesos** (`reporte-accesos`) | ✅ mergeado (`5a9c9880`) y corrido sobre `dev` el 2026-10-27 | Herramienta de operador de solo lectura `python -m mobeats_kb.infrastructure.ops.access_report --org-id <uuid>`: quién alcanza qué colección por Área, Nivel y sensibilidad, sin emails. Runbook: [`docs/setup/admin-content-grants-runbook.md`](../setup/admin-content-grants-runbook.md) §Reporte de accesos. Falta compartirlo con Tekiio (pendiente S-01) |
| **Áreas, Niveles y Proyectos personales (MVP1)** (`areas-niveles-proyectos-mvp1`, `adr-040-rename-restante`; ADR-040) | ✅ desplegado en `dev` | Rename `projects → collections` y `role → level` (migraciones `a4b5c6d7e8f9` … `f9a0b1c2d3e4`). Acceso por **sujeto** contra la matriz dispersa `level_area_access` (área destino × sensibilidad P/R/C). Pantallas de Admin: Áreas y Subáreas, Roles y permisos por Nivel, Usuarios (asignar sujeto, promover/degradar Admin con auditoría `admin_role_changed`), borrado de Áreas con motivos 409. **Proyectos personales** (`/personal-projects`) para agrupar conversaciones |
| **Sincronización de Google Drive** (`drive-shared-drive-sync`, `drive-sync-event-log` y sus fixes) | ✅ desplegado y **encendido solo en `dev`** (`driveSyncEnabled: true` en `values-dev.yaml`; `false` en `values.yaml`) | Una carpeta de unidad compartida por Área y sensibilidad (`PUT /areas/{area_id}/folders/{sensitivity}/link`, validada con una lectura real), sincronizada por cursor vía Workload Identity Federation desde el cron de `arq` `run_drive_sync` (minutos 5/20/35/50, `sync_drive_corpus.py`) y al vincular. Exporta Docs → DOCX, Sheets → XLSX y **Slides → PDF** (`NATIVE_EXPORT_MIMES`); nunca borra fuentes. Bitácora **"Sincronización de documentos"** (`/drive-sync-log`, `GET /drive-sync-events`) con alerta de corridas fallidas seguidas. Requiere `DRIVE_SYNC_DATABASE_URL` (rol `mobeats_drive_sync`) |
| **Alcance de la consulta** (`consulta-multi-area-coleccion`) | ✅ desplegado | Modo **General** o selección de varias Áreas y carpetas, persistida en la conversación (`a6b7c8d9e0f1`); la revocación aplica retroactivamente |
| **Streaming e hilo de conversación** (`streaming-e-hilo-de-conversacion`) | ✅ desplegado (`streamingEnabled: true`, `historyTurns: 3` en `dev`) | `POST /query/stream` (SSE; 503 `streaming-disabled` si el switch está apagado, y el cliente cae a `POST /query`), repreguntas con los últimos turnos y reescritura previa al retrieval, voto persistido (`PUT /conversations/{conversation_id}/messages/{message_id}/feedback`, migración `b7c8d9e0f1a2`) |
| **Latencia y citas** (`query-latency-baseline`, `paralelo-retrieval-y-conteo-fuentes`, `fragmentos-en-panel-de-fuentes`, `citas-*`) | ✅ desplegado | `query_analyzer` en paralelo con el nodo compuesto `retrieval`; trazas de `dev` a signoz-dev; el panel de Fuentes muestra el **fragmento exacto** citado; fixes de citas con paréntesis y antes del markdown |
| **Sesión multipestaña y logout que revoca** (`sesion-multipestana-y-proyectos-admin`) | ✅ desplegado | Sesión compartida por `BroadcastChannel` (token fuera de `localStorage`); `DELETE /auth/session` sube `tokens_valid_from` |
| **Usuarios e invitaciones** (`usuarios-invitacion-y-borrado`, `encender-invitaciones-dev`, `texto-invitacion`, `usuarios-buscador-orden-y-alta-honesta`) | ✅ desplegado; **envío encendido en `dev`** (`invitationEmailEnabled: true`, apagado en `values.yaml`) | Invitación por **AWS SES** (`SesInvitationMailer`; `NullInvitationMailer` con el flag apagado), reenvío, borrado de pendientes, desactivar/reactivar (corta sesiones; migración `c8d9e0f1a2b3`), buscador y orden en la tabla |
| **UI Tekiio** (`rebrand-tekiio-ui`, `chat-shell-unificado`, `admin-acceso-completo-y-shell`, …) | ✅ desplegado | Rebrand, un único sidebar, administración solo para Admin, selector de varias colecciones en Fuentes, alta de fuente con los formatos del backend (UAT-54777) |
| **Herramientas de operador** | ✅ en la imagen | `evaluate_answers` (runbook `docs/setup/evaluate-answers-runbook.md`; primera corrida real pendiente, Q-01), `reingest_letter_spaced_pdfs`, `access_report` (fila de arriba) y `reset_dev` (jobs `reset:dev-wipe`/`reset:dev-seed`). La imagen del api lleva `GIT_SHA` |

> **Lo que esto le hace a §1 y §2:** la fila **B2** del cuadro de bloques sigue nombrando la
> revocación por Valkey, que ya no existe; y la fila **B8** sigue nombrando Cognito como el IdP de
> AWS. Las dos quedaron anotadas en lugar de reescritas, porque describen **qué entregó ese
> release**, que es un hecho histórico. Lo vigente es esta sección.

---

## 2. Entorno AWS `dev` — el entorno real de demo ✅

El RAG completo corre en **Amazon EKS** (cuenta `828876761290`, `us-east-1`, env `dev`) sobre
servicios **managed**. El acceso es público por HTTPS y el gate es **Google Workspace** (OIDC), con
los dominios aceptados por lista de pertenencia exacta.

| Cosa | Valor |
|------|-------|
| Frontend | `https://rag-kb-dev.tekiio.mobeats.io` |
| API | `https://api-rag-kb-dev.tekiio.mobeats.io` |
| Gate de acceso | **Google Workspace (OIDC)** — dominios aceptados por lista de pertenencia exacta (`GOOGLE_WORKSPACE_HD`, hoy `"tekiio.com.ar,tekiio.com,tekiio.com.uy"`); el ALB **no** filtra por IP (`inbound-cidrs: 0.0.0.0/0`) |
| Endpoint del API server de EKS | **privado** (sin acceso público) — se opera por túnel SSM |

### 2.1 Diagrama de runtime — AWS `dev`

```mermaid
graph TB
    U["👤 Usuario Tekiio<br/>(browser)"]

    subgraph aws["AWS · cuenta 828876761290 · us-east-1 · env dev"]
        R53["Route53<br/>ALIAS A → ALB<br/>*.tekiio.mobeats.io"]
        ALB["ALB compartido (IngressGroup)<br/>HTTPS · cert ACM wildcard<br/>host-based routing · 80→443"]
        COG["Google Workspace<br/>accounts.google.com<br/>OIDC · check de hd por lista exacta"]
        GDR["Google Drive API<br/>unidad compartida · WIF"]
        SES["SES<br/>invitaciones"]

        subgraph eks["EKS privado · node group Graviton arm64"]
            FE["frontend<br/>Next.js standalone"]
            API["api<br/>FastAPI"]
            WK["worker<br/>Arq (ingesta)"]
            ESO["External Secrets Operator"]
            MIG["Job Alembic<br/>(pre-rollout)"]
        end

        RDS[("RDS Postgres 16<br/>+ pgvector")]
        EC[("ElastiCache<br/>Valkey")]
        OSS[("OpenSearch Service<br/>HTTPS + SigV4")]
        S3[("S3<br/>mobeats-kb-raw")]
        BR["Bedrock<br/>Haiku 4.5 · Sonnet 4.6<br/>Cohere Embed Multilingual v3"]
        SM["Secrets Manager"]
        ECR["ECR<br/>api · frontend"]
    end

    U --> R53 --> ALB
    ALB -->|"rag-kb-dev.*"| FE
    ALB -->|"api-rag-kb-dev.*"| API
    U -.->|"login (Auth Code + PKCE)"| COG
    FE -->|"HTTPS + Bearer token de sesión (RS256, propio)"| ALB
    API -.->|"JWKS + code exchange"| COG
    API --> RDS & EC & OSS & S3
    API -->|"IRSA · InvokeModel"| BR
    WK --> RDS & OSS & S3
    WK -->|"IRSA · embeddings"| BR
    WK -->|"cron run_drive_sync · WIF"| GDR
    API -->|"IRSA · SendEmail"| SES
    SM -.->|sync| ESO -.->|K8s Secrets| API & WK
    MIG -.-> RDS
    ECR -.->|"pull imagen"| FE & API & WK

    classDef proc fill:#cfe2ff,stroke:#0d6efd,color:#000
    classDef store fill:#d4edda,stroke:#28a745,color:#000
    classDef ext fill:#fff3cd,stroke:#ffc107,color:#000
    class FE,API,WK,ESO,MIG proc
    class RDS,EC,OSS,S3,SM,ECR store
    class BR,COG,GDR,SES,ALB,R53 ext
```

### 2.2 Diferencias clave respecto de local

| Concern | Local | AWS `dev` |
|---------|-------|-----------|
| IdP | Keycloak (in-cluster) — **sigue vivo y es el IdP local correcto** | **Google Workspace**. El backend valida el ID token de Google, **resuelve la identidad contra Postgres** y emite **su propio token de sesión RS256** (claims `iss/aud/sub/jti/iat/exp`, `sub` = `users.id`, verificación por `kid`); ese token es el que viaja en el resto de las requests |
| LLM | `vertex_gemini` \| `claude` \| `ollama` | **`bedrock`** — `us.anthropic.claude-sonnet-4-6` (validator) + `us.anthropic.claude-haiku-4-5-20251001-v1:0` (query_analyzer + generator) |
| Embeddings | Ollama `bge-m3` | **Bedrock** `cohere.embed-multilingual-v3` (1024 dims, mismo `pgvector(1024)`) |
| OpenSearch | HTTP sin auth (`OPENSEARCH_AUTH_MODE=none`) | HTTPS + **SigV4** (`OPENSEARCH_AUTH_MODE=sigv4`) por IRSA |
| Secretos | `.env` / Secrets del chart | **Secrets Manager** → External Secrets Operator → K8s Secrets |
| Credenciales de AWS | — | **IRSA**, cero claves estáticas |
| Deploy | `helm upgrade` local | **CI-driven**: `deploy:dev` (manual) por **túnel SSM** contra el endpoint privado |
| Sync de Drive | apagado (`driveSyncEnabled: false`, default del chart) | **encendido** (`driveSyncEnabled: true`, `driveWif.*`) |
| Invitaciones por mail | apagado (`invitationEmailEnabled: false`) | **encendido** por SES (`invitationEmailEnabled: true`, `ses_*` en `infra/terraform/envs/dev.tfvars`) |
| Streaming / historial | `streamingEnabled`, `historyTurns` del chart | `streamingEnabled: true`, `historyTurns: 3` |

> **`values-dev.yaml` apaga todas las deps in-cluster** (`cloudnative-pg`, `valkey`, `opensearch`,
> `minio`, `keycloak`, `ollama`) y activa los cuatro bloques `external*` (Postgres, Redis,
> OpenSearch, S3). El swap local↔AWS es un cambio de archivo de values: los nombres de Secret y
> los puertos son idénticos, los workloads no cambian.

### 2.3 Operación (sin bastion)

- `apps/backend/scripts/kubectl-dev.sh` — túnel SSM efímero + passthrough de `kubectl`.
- `apps/backend/scripts/scale-worker.sh` — escala el worker (apagarlo es prerequisito del backfill).
- `apps/backend/scripts/ingest_aws.py` — ingesta batch contra S3 y el IdP real, con retry para
  sobrevivir cortes del túnel.
- ~~`scripts/provision_cognito_users.sh`~~ — **vestigial**. Sigue siendo ejecutable y sigue hablando
  con el user pool de Cognito, pero los `custom:org_id`/`custom:project_ids`/`custom:roles_json` que
  escribe **ya no los lee nadie**, y una persona que dé de alta ahí **no puede loguearse** al
  frontend desplegado (el IdP es Google). Lo reemplaza el **alta self-service** en el primer login
  (sin acceso hasta que un Admin asigne el sujeto) más `POST /users` para el alta por admin. No está
  referenciado por ningún Taskfile ni job de CI. El runbook
  [`docs/setup/auth-access.md`](../setup/auth-access.md) **todavía documenta el modelo Cognito** y
  está pendiente de actualizar (fuera del alcance de esta auditoría).
- `scripts/eks-ssm-tunnel.sh` — el túnel SSM extraído para reusarlo (jump host = un nodo del
  cluster con `PingStatus=Online`; `kubectl` apuntado a `localhost` con `--tls-server-name`
  para no perder la validación del certificado). Se **sourcea**, no se ejecuta.
- `scripts/rotate-valkey-token.sh` — rotación del `auth_token` de ElastiCache, con gates que
  **abortan** (no avisan): plan fuera de alcance, plan destructivo, propagación del secret
  no confirmada, y credencial visible en los logs. Runbook: [`docs/setup/b8-deploy-runbook.md`](../setup/b8-deploy-runbook.md).

> **CloudShell NO llega al API server** (verificado 2026-08-13). Está **fuera de la VPC** por
> defecto, así que `kubectl` da el mismo `i/o timeout` contra las IPs privadas del endpoint que
> una laptop. Que otras llamadas de `aws` funcionen desde CloudShell no prueba lo contrario:
> ésas salen por internet a las APIs públicas de AWS. El único acceso que funciona hoy es el
> túnel SSM, sea desde un job de CI (`deploy:dev`, `rotate:valkey-dev`) o sourceando
> `eks-ssm-tunnel.sh` donde haya credenciales y `session-manager-plugin`.
>
> **Reloader no está instalado.** Figura como pendiente en la Fase F del runbook de deploy y en
> `infra/secrets/README.md:270`, pero el chart no tiene ninguna anotación suya. Consecuencia: al
> rotar un secret **nada reinicia los pods**, y el `rollout restart` es obligatorio. Aplica
> también a la rotación de password de RDS cada 7 días que esos docs le atribuyen (ver §9).

---

## 3. Qué corre hoy en local

Hay **dos caminos**, los dos funcionando:

- **Path A** — data-services en Kubernetes (Docker Desktop) y **backend con `uvicorn` en local**
  contra ellos vía `port-forward`. Es el camino de desarrollo.
  Guía: [`docs/setup/local-run-backend.md`](../setup/local-run-backend.md).
- **Path B** — **app-pods `api`/`worker`/`frontend` DENTRO del cluster**, con imagen buildeada
  localmente (`pullPolicy: Never`). Ciclo `up`/`down` vía `scripts/pathb.ps1`. Sobre este camino
  está armada la **demo local** (`task demo:*`), que rebuildea el frontend con los `NEXT_PUBLIC_*`
  apuntando a `localhost` (se hornean en build-time) y accede todo por port-forward.
  Guías: [`local-demo-runbook.md`](../setup/local-demo-runbook.md) ·
  [`local-k8s-demo-frontend.md`](../setup/local-k8s-demo-frontend.md).

> **Corrección respecto de versiones anteriores de este documento:** el `ImagePullBackOff` de las
> app-pods **ya no aplica**. Path B buildea la imagen local y el chart la consume con
> `pullPolicy: Never`. El deployment `rag` sigue existiendo en el chart pero está **desactivado en
> todos los values** (`rag.enabled: false`) — nunca se despliega, así que la falta de
> `mobeats_kb/rag/__main__.py` no bloquea nada (sigue sin existir; es deuda solo si algún día se
> quiere ese pod).

### 3.1 Diagrama de runtime — Path A

```mermaid
graph TB
    Dev["👤 Dev (Windows 11)"]

    subgraph local["Procesos locales (uvicorn / node)"]
        API["FastAPI<br/>uvicorn :8000<br/>(task backend:dev)"]
        Worker["Arq worker<br/>(ingesta async)"]
        FE["Next.js dev :3000<br/>(opcional)"]
    end

    subgraph cluster["Docker Desktop K8s — ns mobeats-kb-local"]
        direction TB
        PG[("Postgres 16 + pgvector<br/>:5432 · CloudNativePG")]
        VK[("Valkey<br/>:6379 · cola Arq")]
        OS[("OpenSearch<br/>:9200 · BM25")]
        MIN[("MinIO<br/>:9000/:9001 · S3 raw")]
        KC["Keycloak<br/>:8080 · OIDC IdP"]
        OL["Ollama<br/>:11434 · bge-m3 (embeddings)<br/>+ chat LLM (si LLM_PROVIDER=ollama)"]
    end

    Dev --> API
    Dev --> FE
    FE --> API
    API -.->|"port-forward 5432"| PG
    API -.->|"6379"| VK
    API -.->|"9200"| OS
    API -.->|"9000"| MIN
    API -.->|"8080 (JWKS)"| KC
    API -.->|"11434 (embed)"| OL
    Worker -.-> PG & VK & OS & MIN & OL
    API -->|"LLM HTTPS<br/>(según LLM_PROVIDER)"| LLMP["LLM provider externo<br/>Gemini en Vertex AI (default demo)<br/>· Anthropic Claude"]

    classDef proc fill:#cfe2ff,stroke:#0d6efd,color:#000
    classDef store fill:#d4edda,stroke:#28a745,color:#000
    classDef ext fill:#fff3cd,stroke:#ffc107,color:#000
    class API,Worker,FE proc
    class PG,VK,OS,MIN,KC,OL store
    class LLMP ext
```

- **Servicio externo a la red local:** el **proveedor LLM**, seleccionable por `LLM_PROVIDER`:
  - `claude` → **Anthropic Claude** (default del código; requiere `ANTHROPIC_API_KEY`).
  - `vertex_gemini` → **Gemini en Vertex AI** (`gemini-2.5-flash`; billing por GCP, sin cuenta Anthropic).
  - `ollama` → **Ollama in-cluster** (`qwen2.5`; cero servicios externos, lento en CPU, solo dev).
  - `bedrock` → **Claude en Amazon Bedrock** (AWS; auth por cadena IAM/IRSA, sin API key). No se usa en local.
- **El worker NO llama al LLM** — la ingesta solo usa embeddings. El LLM se invoca exclusivamente
  en el path de `/query` y `/validate`.
- **`task up`** levanta el perfil **full** (incluye Keycloak + Ollama + SigNoz). `task up:minimal`
  es el perfil RAM-restringido (sin Keycloak, sin Ollama, sin SigNoz) → no sirve para el flujo RAG.
- **Observabilidad OFF en local**: `values-local.yaml` trae `observability.enabled: false` y
  `otelCollector.enabled: false`. `signoz.enabled` está en `true` en ese archivo, pero `task demo:up`
  lo fuerza a `false` con `--set` porque su migrator de ClickHouse cuelga el `helm upgrade`.

### 3.2 Componentes del cluster local (perfil `full` — `values-local.yaml`)

| Servicio | Chart / imagen | Service in-cluster | Estado | Bloque |
|----------|----------------|--------------------|--------|--------|
| Postgres 16 + pgvector | CloudNativePG `ghcr.io/cloudnative-pg/postgresql:16` | `mobeats-kb-postgres-rw:5432` | ✅ | B1 |
| Valkey (Redis-protocol) | `valkey-io/valkey-helm` | `mobeats-kb-valkey:6379` | ✅ | B1 |
| OpenSearch (single-node) | chart oficial OpenSearch | `opensearch-cluster-master:9200` | ✅ | B1 |
| MinIO (standalone) | chart oficial MinIO | `mobeats-kb-minio:9000/9001` | ✅ | B1 |
| Keycloak (IdP) | imagen oficial `quay.io/keycloak/keycloak` | `mobeats-kb-keycloak:8080` | ✅ | B2 |
| Ollama (embeddings) | `ollama/ollama` (bge-m3) | `mobeats-kb-ollama:11434` | ✅ | B4 |
| **app-pods** `api`/`worker`/`frontend` | **imagen local** (`pullPolicy: Never`) | `:8000` / `:3000` vía port-forward | ✅ Path B | B8 |
| app-pod `rag` | — | — | ⏳ `rag.enabled: false` en todos los values | — |
| OTel Collector | `otel/opentelemetry-collector-contrib` | `mobeats-kb-otel-collector:4317` | ⏳ OFF (imagen migró a GHCR) | B7 |
| SigNoz (APM) | subchart SigNoz (ClickHouse) | UI vía port-forward | ⏳ OFF (cuelga el upgrade) | B7 |

---

## 4. Arquitectura hexagonal — capas reales

```mermaid
flowchart LR
    subgraph driving["Driving (entrada)"]
        API["api/<br/>FastAPI · routers · middleware"]
        FE2["apps/frontend/<br/>Next.js 14 SPA"]
        WKR["infrastructure/workers/<br/>arq worker · cron Drive · backfill BM25<br/>+ infrastructure/ops/ (CLIs de operador)"]
    end

    subgraph core["Núcleo (puro — sin SDKs externos)"]
        APP["application/<br/>use_cases · services (rbac, chunking, pricing)"]
        RAG["rag/<br/>grafo LangGraph · 7 nodos"]
        PORTS["ports/<br/>21 interfaces ABC"]
        DOM["domain/<br/>entities · value_objects"]
    end

    subgraph driven["Driven (salida) — infrastructure/"]
        AUTH["OIDCAuthAdapter · RS256SessionTokenAdapter<br/>HttpCodeExchangeAdapter · PostgresIdentityAdapter"]
        DRV["HttpDriveAdapter (WIF)<br/>SesInvitationMailer"]
        QUEUE["ArqQueueAdapter"]
        STORE["S3Adapter (MinIO/S3)"]
        EMB["EmbeddingPort: OllamaEmbeddingAdapter ·<br/>BedrockEmbeddingAdapter"]
        SRCH["OpenSearchSearchAdapter (BM25 · SigV4)"]
        LLM["LLMPort: ClaudeAdapter · OllamaLLMAdapter ·<br/>VertexGeminiAdapter · BedrockAdapter"]
        PERS["persistence/postgres · RLS · GUC<br/>(chunk · source · retrieval · chunk_index_reader)"]
    end

    FE2 -->|HTTPS + CORS| API
    API --> APP
    API --> RAG
    WKR --> APP
    APP --> PORTS
    RAG --> PORTS
    APP --> DOM
    AUTH & QUEUE & STORE & EMB & SRCH & LLM & PERS & DRV -->|implementan| PORTS

    classDef hot fill:#cfe2ff,stroke:#0d6efd,color:#000
    classDef pure fill:#e2e3e5,stroke:#6c757d,color:#000
    class API,FE2,WKR,AUTH,QUEUE,STORE,EMB,SRCH,LLM,PERS,DRV hot
    class APP,RAG,PORTS,DOM pure
```

Flecha clave: **`adapters --|implementan|--> ports`**. La infraestructura apunta HACIA ADENTRO.
Es la **D** de SOLID (Inversión de Dependencias): el núcleo no sabe en qué nube corre, por eso
`MinIO ↔ S3`, `Valkey ↔ ElastiCache`, `Keycloak ↔ Google Workspace`, `Ollama ↔ Bedrock` son un cambio de
adapter/config, no una reescritura.

**Dos casos de prueba reales del patrón:**

1. **`v0.8.0`** — agregar Gemini en Vertex como 3er proveedor LLM fue *un adapter nuevo*
   (`VertexGeminiAdapter`) detrás de `LLMPort`: **cero líneas** en `domain/`, `application/` ni `rag/`.
2. **`v0.9.0` (B8)** — mover el RAG entero a AWS fue **un adapter LLM** (`BedrockAdapter`) + **un
   adapter de embeddings** (`BedrockEmbeddingAdapter`) + switches por env. El índice
   `pgvector(1024)` no se tocó porque Cohere Embed Multilingual v3 devuelve las mismas 1024 dims
   que bge-m3 (hay un guard defensivo que lo verifica). Esto **supersede** la promesa original de
   B4 ("swap solo por Helm values"): la realidad es *segundo adaptador + switch por provider*.

Tres contratos `import-linter` (KEPT) y un test AST de pureza OTel custodian esta frontera.

### 4.1 Puertos y adapters (21 puertos)

| Puerto | Adapter(s) real(es) | SDK confinado | Bloque |
|--------|---------------------|---------------|--------|
| `AuthPort` | `OIDCAuthAdapter` (JWKS, allowlist RS256, check de `hd`) · `RS256SessionTokenAdapter` (verifica el token propio, resolución por `kid`, sin clave de fallback) | `python-jose` | B2 · identidad |
| ~~`BlacklistPort`~~ | **RETIRADO** — `ValkeyBlacklistAdapter` eliminado junto con `AuthPort.revoke()`. Google no emite un `jti` estable, así que no había clave que blacklistear; la revocación se mudó a `users.status`/`users.tokens_valid_from`, leídos en cada request | — | retirado |
| `CodeExchangePort` | `HttpCodeExchangeAdapter` — canjea el authorization code por el ID token (el ÚNICO lugar donde se usa el client secret) | `httpx` | identidad |
| `IdentityResolverPort` | `PostgresIdentityAdapter` — resuelve persona → `users` (sujeto) + perfil de acceso desde `level_area_access`, aplica el piso de revocación y setea el GUC de tenant | SQLAlchemy | identidad |
| `SessionTokenIssuerPort` | `RS256SessionTokenAdapter` — emite el token de sesión propio (8 h) | `python-jose` | identidad |
| `ConversationRepositoryPort` | `PostgresConversationRepository` — conversaciones y turnos bajo RLS de dos ejes (org + persona) | SQLAlchemy | conversaciones |
| `SourceFormatReaderPort` | `PostgresSourceFormatReader` — lee el tipo de fuente para el guard de agregación | SQLAlchemy | `v0.12.0` |
| `QueuePort` | `ArqQueueAdapter` (retry, dead-letter, tenant en payload) | `arq` | B3 |
| `StoragePort` | `S3Adapter` (`put/get/delete`) | `aioboto3` | B3 |
| `EmbeddingPort` | `OllamaEmbeddingAdapter` (bge-m3) · `BedrockEmbeddingAdapter` (Cohere v3) — switch `EMBEDDING_PROVIDER` | `httpx` · `boto3` | B4 · B8 |
| `SearchPort` | `OpenSearchSearchAdapter` (BM25, dual-write, SigV4 opcional) | `opensearch-py` | B4 |
| `RetrievalPort` | `PgVectorRetrievalAdapter` (cosine `<=>`) | SQLAlchemy | B5 |
| `LLMPort` | `ClaudeAdapter` · `OllamaLLMAdapter` · `VertexGeminiAdapter` · `BedrockAdapter` — switch `LLM_PROVIDER` | `anthropic` · `httpx` · `google-genai` · `boto3` | B5 · v0.8.0 · B8 |
| `ChunkRepositoryPort` / `SourceRepositoryPort` | adapters SQLAlchemy (RLS vía GUC) | SQLAlchemy | B3 |
| `ChunkIndexReaderPort` | `PostgresChunkIndexReader` — lee chunks ya embebidos para reindexarlos en BM25 | SQLAlchemy | v0.11.0 |
| `DrivePort` | `HttpDriveAdapter` — Drive API v3 por Workload Identity Federation | `httpx` | Drive |
| `DriveSyncRepositoryPort` · `DriveSourceWriterPort` · `DriveSyncEventLogPort` | `PostgresDriveSyncRepository` · `PostgresDriveSourceWriter` · `PostgresDriveSyncEventLogRepository` — cursor, alta de fuentes y bitácora (rol `mobeats_drive_sync`) | SQLAlchemy | Drive |
| `InvitationMailerPort` | `SesInvitationMailer` (AWS SES) · `NullInvitationMailer` (flag apagado) | `aioboto3` | usuarios |
| `QueryTuningPort` | `EnvQueryTuningProvider` — `streaming_enabled`, `history_turns` (hoy por env; pantalla de Admin pendiente, P-01) | — | streaming |

**Superficie de `LLMPort`** (4 métodos): `generate`, `generate_tool` y `stream` son abstractos;
`generate_with_usage` es **concreto por default** en el puerto (devuelve `LLMResult` con modelo +
`input_tokens`/`output_tokens`). Desde `v0.11.0` los **5 fakes del suite heredan del puerto** en vez
de duck-typearlo: cuando el puerto ganó `generate_with_usage`, los fakes driftearon en silencio y
rompieron 7 tests de integración que nadie veía porque la integración no corría en CI. Heredando,
Python exige los abstractos al instanciar y los concretos llegan gratis — el bug deja de ser posible.

---

## 5. Flujo RAG end-to-end — `POST /query` ✅

```mermaid
sequenceDiagram
    autonumber
    participant C as Cliente (FE / curl)
    participant API as FastAPI router /query
    participant Auth as OIDC + RBAC (B2)
    participant Graph as Grafo LangGraph (rag/)
    participant Emb as Embeddings (bge-m3 / Cohere)
    participant PG as pgvector (cosine)
    participant OS as OpenSearch (BM25)
    participant LLM as LLM (Bedrock/Vertex/Claude/Ollama)

    C->>API: POST /query (o /query/stream, SSE) {question, alcance, conversation_id?} + Bearer
    API->>Auth: verify_token (token propio, por kid) + resolve identidad (Postgres) + require_scope (sujeto → colecciones alcanzables)
    Note over Auth: 401 sin token o revocado (`users.status`/`tokens_valid_from`) · 403 fuera de alcance · set_tenant_guc(org_id)
    API->>Graph: build_graph(...).ainvoke(state)
    par Fan-out desde START (en una repregunta, semantic_retrieval espera la reescritura del analyzer)
        Graph->>Graph: query_analyzer (intent + filtros + reescritura + términos de búsqueda, generate_tool) — modelo FAST
    and
        Graph->>Emb: semantic_retrieval (nodo compuesto): embed(question) → vector(1024)
        Graph->>PG: cosine top_k (RLS por GUC)
    end
    Graph->>OS: lexical_retrieval, SIEMPRE después del analyzer: BM25 top_k sobre lexical_query (best-effort)
    Note over Graph: reranker RRF (k=60) + retrieval_agreement — barrera sobre las dos ramas
    Graph->>Graph: aggregate_guard (¿intent agregado sobre fuente tabular?)
    alt Agregación sobre fuente tabular (XLSX/JSON/CSV)
        Graph-->>API: aggregate_decline — rechazo explícito, sin fuentes, agreement=null
    else Camino normal
        Graph->>LLM: generator (grounding estricto, citas) — modelo FAST
        LLM-->>Graph: answer + sources[] + usage
        Graph-->>API: {answer, sources, retrieval_agreement, confidence (deprecado), usage, status:"ok"}
    end
    API-->>C: 200 OK
```

- **LLM por-nodo** (`v0.10.0`): `build_graph` acepta `query_analyzer_llm` / `generator_llm` /
  `validator_llm`; el que no se pasa cae al `llm` general. Con `BEDROCK_FAST_MODEL_ID` seteado, el
  `query_analyzer` y el `generator` corren en **Haiku 4.5** (~3x más barato en el camino caliente)
  y el `validator` se queda en **Sonnet 4.6** como safety-net. Sin esa variable, todos los nodos
  usan el mismo modelo (cero cambio de costo/comportamiento).
- **La búsqueda léxica es best-effort**: si OpenSearch falla, el nodo `lexical_retriever` marca su
  span `rag.lexical_search` con `rag.lexical_degraded=true`, loguea un warning y el pipeline sigue **semantic-only** en vez de
  romper. Esto se diseñó en B8 y **sigue vigente como red de seguridad** — pero ya no es el modo
  normal en AWS: el bug que lo disparaba está corregido (abajo).
- **Fix del híbrido en AWS (`v0.11.0`)**: el dominio OpenSearch managed devolvía
  `403 signature does not match` y el RAG perdía BM25 **sin síntoma visible**. Cadena de causa:
  `opensearch-py` hace `headers.setdefault("connection", "keep-alive")`, botocore **no** excluye
  `connection` al firmar (su blacklist es solo `expect`/`transfer-encoding`/`user-agent`/
  `x-amzn-trace-id`), y aiohttp manda `Connection: close` en el cable — se firmaba un valor y se
  enviaba otro. El adapter ahora envuelve el signer para **excluir los headers hop-by-hop**
  (RFC 9110 §7.6.1), que por definición no deben firmarse.
- **Structured output (`generate_tool`)** es agnóstico del proveedor: Claude/Bedrock usan *tool use*;
  Vertex Gemini mapea el `input_schema` (JSON Schema) a
  `FunctionDeclaration.parameters_json_schema` con *function calling* forzado; Ollama usa
  `format=<schema>`. El puerto devuelve el mismo `dict` en los cuatro casos.
- **`confidence`** es el score del reranker **RRF** (no del LLM): `0.0` sin hits, `~0.5` cuando el
  top-1 aparece en una sola vía (semántica *o* léxica), `1.0` cuando aparece rank 1 en ambas. El
  frontend lo mapea a un badge de concordancia de búsqueda (umbrales 0.7 / 0.4).
  **`confidence` está deprecado** (`tabular-aggregation-guard`) a favor de `retrieval_agreement`
  (mismo valor, campo aditivo — `confidence` nunca deja de emitirse). Ambos son `null` cuando el
  grafo resuelve por el camino de **rechazo de agregación** (ver ítem de abajo), a diferencia del
  `0.0` del caso sin-contexto — son estados distintos y no deben colapsarse.
- El `org_id` para RLS sale de la identidad resuelta, nunca del body; las colecciones consultables salen
  del **sujeto** (Área + Nivel o Admin) contra `level_area_access`, intersectadas con el alcance pedido.
- **Badge de tokens/costo**: el `usage` de la generación se propaga por el `RAGState` →
  `QueryResponse` → badge inline en el chat (`N tokens (entrada · salida) · ~US$ · modelo`), con
  rates por modelo en `application/services/pricing`. Solo generación, no embeddings.

### 5.1 Backfill del índice BM25 (`v0.11.0`)

Nuevo camino de entrada, fuera del path HTTP: `python -m mobeats_kb.infrastructure.workers.backfill_search_index`
relee los chunks ya embebidos de Postgres (`ChunkIndexReaderPort`) y los reindexa en OpenSearch.
Sirve para poblar BM25 en un corpus que se ingestó mientras el híbrido estaba degradado.

Decisiones que están documentadas **en el propio entrypoint** y conviene no romper:

- **Corre como Job de K8s, no con `kubectl exec`** — `kubectl-dev.sh` va por un túnel SSM contra un
  nodo que rota; una corrida larga se corta a la mitad y el índice queda incompleto sin rastro.
- **No corre dentro del pod del API** — ese contenedor comparte 1Gi con uvicorn; un backfill grande
  puede provocar un OOMKill del contenedor productivo.
- **Apagar el worker antes** (`scale-worker.sh 0`): si entra una re-ingesta en paralelo, el worker
  soft-deletea los chunks viejos y el backfill resucitaría documentos ya borrados.
- **Exit 0 solo si lo indexado coincide con lo esperado por org** — un backfill que "termina bien"
  sin escribir nada es peor que uno que falla.

⚠️ **Deuda detectada**: el manifiesto del Job (`infra/secrets/60-backfill-search-index.yaml`) fue
**borrado en el commit de release `0.11.0`** (`37cfe99`), mientras el entrypoint sigue diciendo que
se corre como Job. Hoy el código está pero el manifiesto para lanzarlo no. Ver §9.

---

## 6. Endpoints disponibles

| Endpoint | Método | OK | Autorización | Estado |
|----------|--------|----|--------------|--------|
| `/health` | GET | 200 | público | ✅ |
| `/auth/session` | POST | 200 | **público por necesidad** | ✅ **el login**. Canjea el authorization code por el ID token, lo valida, resuelve la persona contra Postgres y **recién entonces** emite el token de sesión. El orden es una propiedad de seguridad, no de estilo: resolver antes de validar buscaría por un `email` que el llamador eligió |
| `/auth/session` | DELETE | 204 | autenticado (`get_current_claims`), solo la fila propia | ✅ **el logout** (`sesion-multipestana-y-proyectos-admin`, D3). Sube `tokens_valid_from` del propio usuario con `GREATEST(tokens_valid_from, revocation_floor())` y `WHERE id = :sub`: invalida todas sus sesiones, en todos sus dispositivos. Sin cuerpo; sin token válido, 401 de la dependencia. Audita `session_revoked` en `mobeats_kb.audit` después del commit |
| ~~`/auth/logout`~~ | POST | — | — | ⛔ **RETIRADO**. Google no publica `end_session_endpoint` y sus ID tokens no traen `jti`, así que no existe logout server-side por blacklist. El logout revoca por `tokens_valid_from` (`DELETE /auth/session`, fila de arriba); este nombre no se revive |
| `/me` | GET | 200 | autenticado | ✅ identidad efectiva de la persona (org, sujeto, display name) resuelta desde Postgres |
| `/collections` | GET | 200 | autenticado | ✅ colecciones alcanzables por el perfil de acceso (reemplaza a `GET /projects`, ADR-040) |
| `/collections/{collection_id}/sources` | POST | 201 | Admin sobre la colección (`require_admin_subject()`) | ✅ persiste `Source` + encola ingesta Arq real |
| `/collections/{collection_id}/sources` | GET | 200 | Admin sobre la colección | ✅ lista fuentes con `chunk_count` (ver nota de campos abajo) |
| `/collections/{collection_id}/sources/upload` | POST | 201 | Admin sobre la colección | ✅ multipart — lectura **acotada** del stream ASGI (nunca confía en el `Content-Length` declarado), cap global de **25 MiB** (`upload_max_bytes`) y caps propios de XLSX/XLS (12 MiB) y CSV (6 MiB) → 413 · `content_type` fuera del registry → 415 · parte faltante o inválida → 422 · multipart malformado → 400 |
| `/collections/{collection_id}/sources/formats` | GET | 200 | Admin sobre la colección | ✅ derivado del **registry de parsers** (`infrastructure/parsers/parser_factory.py`'s `_REGISTRY`), nunca hardcodeado, + `max_bytes`. Hoy son 9 tipos de contenido: PDF, DOCX, TXT, Markdown, JSON, XLSX, CSV, PPTX y XLS (`.xls`/`.xlt`) |
| `/collections/{collection_id}/sources/{source_id}` | DELETE | 204 | Admin sobre la colección | ✅ 204 **idempotente** · 404 si no existe o el id no parsea · 409 si expira la espera del row lock. Mecánica en §6.1 |
| `/query` | POST | 200 | sujeto con alcance (`require_scope()`) | ✅ grafo RAG completo, respuesta JSON. Acepta `conversation_id` opcional y el alcance (General o selección de Áreas/carpetas). Las escrituras (crear conversación, insertar turno, `UPDATE updated_at` del padre) van en la **misma transacción**. Es el fallback del streaming |
| `/query/stream` | POST | 200 (SSE) | sujeto con alcance | ✅ misma consulta por **Server-Sent Events**. 503 `streaming-disabled` si `streamingEnabled` está apagado; los errores después del 200 viajan como evento |
| `/conversations` | GET | 200 | sujeto con alcance | ✅ historial **por persona**, por actividad — RLS de dos ejes (org + dueño) |
| `/conversations/{conversation_id}` | GET | 200 | sujeto con alcance | ✅ detalle con ventana de turnos. **404, no 403**, si es de otra persona: indistinguible de inexistente, sin oráculo de existencia |
| `/conversations/{conversation_id}` | PATCH | 200 | sujeto con alcance | ✅ renombrado; RLS cierra por dueño |
| `/conversations/{conversation_id}` | DELETE | 204 | sujeto con alcance | ✅ borrado **duro**, aislado por persona |
| `/conversations/{conversation_id}/messages/{message_id}/feedback` | PUT | 200 | sujeto con alcance | ✅ voto 👍/👎 persistido (`b7c8d9e0f1a2`) |
| `/conversations/{conversation_id}/share` | POST | 201 | `require_scope("compartir_conversaciones")` | ✅ compartir, acotado a coincidencia exacta de Área y Nivel |
| `/personal-projects` | GET · POST | 200 · 201 | sujeto con alcance | ✅ proyectos personales |
| `/personal-projects/{project_id}` | GET · PATCH · DELETE | 200 · 200 · 204 | sujeto con alcance | ✅ borrar un proyecto no borra sus conversaciones |
| `/personal-projects/{project_id}/conversations/{conversation_id}` | PUT · DELETE | 204 | sujeto con alcance | ✅ adjuntar / desadjuntar una conversación |
| `/users` | GET · POST | 200 · 201 | `crear_editar_desactivar_usuarios` | ✅ listado y alta por Admin (con invitación por SES si `invitationEmailEnabled`); coexiste con el alta **self-service** del primer login |
| `/users/{user_id}` | PATCH | 200 | `asignar_area_subarea_nivel` | ✅ asigna el sujeto (Área, Subárea, Nivel) |
| `/users/{user_id}` | DELETE | 204 | `crear_editar_desactivar_usuarios` | ✅ solo usuarios **pendientes**; si no, 409 `user_not_pending` |
| `/users/{user_id}/deactivation` | PUT | 200 | `crear_editar_desactivar_usuarios` | ✅ desactivar / reactivar; desactivar corta las sesiones |
| `/users/{user_id}/display-name` | PUT | 200 | `crear_editar_desactivar_usuarios` | ✅ renombra (solo `display_name`, 1..200 tras recortar); mismo valor = no-op sin auditoría; no toca sesión ni acceso |
| `/users/{user_id}/invitation` | POST | 200 | `crear_editar_desactivar_usuarios` | ✅ reenvío de invitación a un pendiente |
| `/users/{user_id}/admin` | PUT | 200 | Admin (chequeo inline, 403 antes de abrir sesión) | ✅ promover / degradar; auditoría `admin_role_changed`; protege al último Admin |
| `/users/directory` | GET | 200 | autenticado | ✅ directorio acotado para la UI |
| `/areas` | GET · POST | 200 · 201 | `asignar_area_subarea_nivel` · `crear_editar_eliminar_areas` | ✅ `POST` crea también los accesos del Admin |
| `/areas/{area_id}` | GET · PATCH · DELETE | 200 · 200 · 204 | `crear_editar_eliminar_areas` | ✅ `DELETE` responde 409 con un `code` de "en uso" de un conjunto cerrado |
| `/areas/{area_id}/levels/{level_number}` | PATCH | 200 | `crear_editar_eliminar_areas` | ✅ alias del Nivel |
| `/areas/{area_id}/subareas` · `/subareas/{subarea_id}` | POST · PATCH · DELETE | 201 · 200 · 204 | `crear_editar_subareas` | ✅ |
| `/areas/{area_id}/folders/{sensitivity}/link` | PUT | 200 | `vincular_carpetas_drive` | ✅ vincula una carpeta de Drive (validada con lectura real; 409 `drive-folder-already-linked`) y encola una sincronización |
| `/areas/{area_id}/levels/{level_number}` | GET | 200 | `configurar_roles_y_permisos` | ✅ configuración del Nivel |
| `/areas/{area_id}/levels/{level_number}/content-access/{target_area_id}/{sensitivity}` | PUT | 200 | `configurar_roles_y_permisos` | ✅ una celda de la matriz de acceso |
| `/areas/{area_id}/levels/{level_number}/platform-permissions` | PUT | 200 | `configurar_roles_y_permisos` | ✅ permisos de plataforma del Nivel |
| `/admin/content-access/{target_area_id}/{sensitivity}` | PUT | 200 | `configurar_roles_y_permisos` | ✅ accesos de contenido del Admin |
| `/admin/permissions` | GET · PUT | 200 | Admin (GET, chequeo inline) · `configurar_roles_y_permisos` (PUT) | ✅ |
| `/drive-sync-events` | GET | 200 | Admin sobre **todas** las colecciones pedidas (`require_admin_subject_many()`) | ✅ bitácora de sincronización con paginado por keyset entre colecciones, `run_health` y si el sync está encendido |
| `/validate/test-case` | POST | 200 | Admin sobre la colección | ✅ validación vía LLM |
| `/documents/generate` | POST | 202 | Admin sobre la colección | 🟡 contrato OK (202 + `job_id`); generación diferida (P-04) |

Todos los errores en formato **RFC 7807** (`application/problem+json`) con whitelist anti-leak.
Los errores de IA (`LLMError`/`EmbeddingAdapterError`) se mapean a **503 con headers CORS** —
corren en el `ExceptionMiddleware`, debajo del CORS middleware, para que el browser no reporte un
"CORS error" opaco.

> **Sobre el logout**: `POST /auth/logout` fue **retirado** al pasar a Google y no se revive. Desde
> `sesion-multipestana-y-proyectos-admin` (D3, addendum de ADR-038) el logout **sí** revoca en el
> servidor, con el mismo mecanismo que la revocación de admin: `DELETE /auth/session` sube
> `users.tokens_valid_from` del propio llamante, que la resolución de identidad lee en cada
> request. El cliente inicia el revoke **sin esperarlo**, limpia el token local y avisa a las otras
> pestañas por `BroadcastChannel`; si el revoke no llega (red caída, backend viejo con 405), la
> sesión local se limpia igual y el token sigue valiendo hasta su vencimiento de 8 h, que es la
> ventana de antes. Revocar a **otra** persona sigue siendo una acción de admin sobre
> `users.status` / `users.tokens_valid_from`.

> **Campos del listado (`GET /collections/{collection_id}/sources`)** — además de `name`/`type`/`status`/`chunk_count`:
> - `id` — ✅ **desplegado**. Es lo que permite apuntar el DELETE a una fila concreta.
> - `failure_code` — ✅ **desplegado** (`sources-debt-paydown`, ver §1.1). El conjunto cerrado creció
>   después con `storage_failed` (`RELI-001`): un fallo de storage **previo al parseo** se reportaba
>   como `persistence_failed`, y la copia le pedía al usuario reintentar con «Sobrescribir» — una
>   instrucción falsa y además fútil, porque el archivo nunca se había llegado a leer.
>   Clasificación de conjunto cerrado: `parse_failed | no_text_extracted | enqueue_failed |
>   invalid_job_payload | unknown | null`, derivada **en el server** desde `config->>'error'`. El
>   string crudo de diagnóstico **nunca** cruza el borde de la API, y la query selecciona sólo esa
>   clave del JSONB (no el blob `config`, que también guarda credenciales de algunos tipos de fuente).

### 6.1 Almacenamiento, borrado y vallas de ingesta

Todo lo de esta sección es de `web-source-upload-and-delete` — ✅ **desplegado y verificado en vivo**.
El *por qué* de cada decisión está en su
[`design.md`](../../openspec/changes/archive/web-source-upload-and-delete/design.md); acá sólo qué existe hoy.

- **`sources.storage_key`** (`text`, nullable) — migración **`d5e6f7a8b9c0`**, ya aplicada.
  Puramente aditiva, sin backfill: las filas previas quedan en `NULL` y el borrado deriva la key
  legacy desde `config->>'filename'`. **Rollback: primero la imagen de la app, después la base** —
  el `insert()` del repositorio nombra la columna para los 5 tipos de fuente, así que "base vieja +
  app nueva" rompe el alta de todos ellos, no sólo la subida.
- **Invariante de identidad de key (I-2)** — `storage_key` es byte-a-byte igual a la key que deriva
  el worker (`{org_id}/{source_id}/{filename saneado}`). Sin esa igualdad, subida e ingesta pueden
  dejar **dos** objetos en S3 y la purga limpiar uno solo.
- **Vallas borrado-vs-ingesta (D8)** — Valla A: chequeo sin lock antes de bajar el objeto crudo.
  Valla B: re-chequeo con `SELECT … FOR UPDATE`. La **enmienda AM-1** movió la Valla B **por encima**
  de la rama de re-ingesta (el `design.md` la ubicaba justo antes de `persist_chunks`): más abajo,
  una re-ingesta que perdiera la carrera contra un borrado ya commiteado abortaba y **commiteaba
  igual** sus dos escrituras. El comentario extenso en
  [`ingest_document.py`](../../apps/backend/src/mobeats_kb/application/use_cases/ingest_document.py)
  explica por qué no hay que bajarla de nuevo.
- **Orden de purga, no negociable** — transacción en la DB (soft-delete de la fuente y sus chunks) →
  purga de OpenSearch → purga de S3. La DB primero deja ambas purgas detrás de RLS y del
  `collection_id`; y las dos se anclan al id **canónico** que devuelve el `RETURNING`, nunca al path
  param crudo.
- **Semántica de la purga** — es **irreversible** (el objeto crudo se borra de S3 y los documentos
  salen del índice BM25) pero **no es borrado de cumplimiento**: los chunks son *soft-delete*, así
  que **el texto sobrevive en Postgres** bajo `deleted_at`. Ver §9.

---

## 7. Calidad y testing

- **Strict TDD** en todos los bloques, **con una excepción registrada**: `ingest-csv-source-type`
  corrió TDD estándar en vez del `strict_tdd: true` del proyecto, por directiva explícita de
  velocidad (una sola tarea recibió un RED observado antes del GREEN). Cobertura de módulos por
  bloque ≥ 90% (frontend Vitest ≥ 80%).
- **Dónde está el número vigente.** Las cifras de tests de este documento son una foto fechada,
  no un contador: la de `v0.12.0` (1467 backend / 489 frontend) quedó vencida porque cada cambio
  posterior registró su corrida en su propio ledger y nadie la copió acá. **El número vigente se
  consulta en la última fila de `gates` de `openspec/metrics/sdd-cycle-times.jsonl`, o en el
  pipeline de CI**, que es el gate autoritativo.
- **Backend al 2026-10-29 (`origin/dev` `cd11c20c`): 4229 tests colectados** — 3025 unit + 1200
  integración + 4 en otras carpetas (`pytest --collect-only`, **colectados, no ejecutados**). La
  última corrida completa ejecutada es la de los gates de `ingesta-xls` (2026-10-28): **4110
  colectados, 1 fallo y 1 skip**; el fallo es el test inestable bajo carga **T-08**
  (`pendientes.md`), que pasa 3/3 aislado. Los 119 de diferencia son los tests de
  `matriz-acceso-retrieval`, `reporte-accesos` y del escape de invitaciones, que pasaron en sus
  propios gates pero todavía no corrieron todos juntos en local; los corre CI. **Cobertura del
  backend: sin medición local reciente** — en local se corre con `--no-cov` porque la cobertura
  cuesta 2,4× el tiempo; el número lo produce CI.
  <br>Tiempos medidos (2026-08-31, en `CLAUDE.md`): suite completa **37,2 min sin cobertura** y
  **89,1 min con cobertura**; los dos archivos `*_memory_ceiling.py` dominan el tiempo de unit y
  se corren aparte. Por eso **CI es el gate autoritativo** (`test:backend` con servicios
  pre-calentados, `test:backend:memory`, `test:frontend`).
- **La integración se ejercita de verdad en CI, y no puede volver a saltarse en silencio**
  (`v0.11.0`): `test:backend` levanta Postgres (pgvector), Valkey, MinIO y OpenSearch como
  `services:` del job, y `KB_REQUIRE_INTEGRATION=1` hace que un skip por falta de infraestructura
  **falle el job**. Antes las ~23 suites de integración se colectaban, se skipeaban una por una y
  `pytest` salía 0: el pipeline daba verde sin haber ejercitado RLS multi-tenant, pgvector, la cola
  Arq ni la blacklist de JWT.
- **Gate de cobertura de integración**: `tests/support/integration_gate.py` + hooks en `conftest.py`
  imprimen **siempre** un resumen cuando hay integración skipeada. Dos exenciones explícitas:
  `requires_docker_cluster` (tests que necesitan un *cluster* Postgres dedicado, no solo una base) y
  los skips declarados por el autor.
- **Fixtures de infra dual-mode**: `tests/support/{postgres,valkey,s3,opensearch}_endpoint.py`
  unifican fixtures que estaban duplicadas en 14 módulos. En local usan **testcontainers**; con
  `KB_TEST_*_HOST` se conectan a servicios provistos (los `services:` del CI). Cada uno trae un
  guard **fail-closed** para que una variable mal apuntada a una instancia real se detenga en vez de
  destruir datos: Valkey se niega a `FLUSHDB` una base con keys, MinIO a usar un bucket con objetos,
  y OpenSearch a tocar un cluster que ya tenga índices bajo `mobeats-kb-chunks*` (el nombre de
  índice de **producción**).
- **E2E backend**: flujo HTTP real → RBAC → cola → worker → chunks bajo RLS, con aislamiento cross-tenant.
- **E2E frontend**: 13 escenarios Playwright en 4 specs (prod build, OIDC mock).
- **Frontend al 2026-10-28 (gates de `ingesta-xls`): 213 archivos, 2332 passed, cobertura 94,57%
  de statements** (gate: 80%). Vale para `origin/dev` al 2026-10-29: desde esa corrida no cambió
  ningún archivo de `apps/frontend`. Siguen los 2 tests en cuarentena con `it.skip`, **pre-existentes**
  (T-03 en `pendientes.md`). Con cobertura la suite tarda ~15-34 min, así que va en background y
  nunca en paralelo con la del backend (ver `CLAUDE.md`).
- **Gates de arquitectura**: `import-linter` (**3 contratos KEPT** — capas hexagonales, pureza de
  `domain`/`application`/`ports`/`rag`, y "solo los adapters tocan SDKs de infra") +
  `test_otel_purity.py` (AST-walk que confina el SDK de OTel fuera de las capas puras) + guardrail
  AST de `boto3` sobre `infrastructure/adapters/embedding/` + `test_fake_llm_contract.py` (deriva la
  superficie de `LLMPort` con `inspect` para que el próximo método del puerto falle en un unit test
  rápido en vez de romper en silencio un test de integración).
- **`scripts/validate-ci-yaml.py`** (+ `task ci:validate`) — valida el contrato de GitLab CI antes
  del push. Corre **local por necesidad**: cuando un archivo de pipeline es inválido GitLab no
  ejecuta NINGÚN job, así que un job de CI que lo validara nunca llegaría a correr. Las dos clases
  de error que cubre ya rompieron el pipeline una vez cada una.
- **35 ADRs** documentando cada decisión ([`docs/adr/`](../adr/)) — hasta ADR-040 (ADR-038 IdP Google y revocación por estado, ADR-039 Bedrock, ADR-040 rename a colecciones y niveles).

---

## 8. CI/CD (GitLab)

| Job | Archivo | Trigger | Qué hace |
|-----|---------|---------|----------|
| `lint:backend` | `lint.yml` | auto | ruff + mypy + import-linter (cache de `uv` por `uv.lock`) |
| `lint:frontend` | `lint.yml` | auto | ESLint + `tsc --noEmit` |
| `test:backend` | `test.yml` | auto | pytest con 4 `services:` reales + `KB_REQUIRE_INTEGRATION=1` |
| `test:backend:memory` | `test.yml` | auto | tests de techo de memoria de los parsers, aparte |
| `test:frontend` | `test.yml` | auto | vitest |
| `lint:spec-citations` | `lint.yml` | auto | gate de citas de spec (`scripts/check-spec-citations.py`) |
| `probe:runner` / `probe:services` | `probe.yml` | manual | diagnóstico del runner y de los services |
| `infra:validate` · `plan:dev` · `apply:dev` · `plan:prod` · `apply:prod` | `infra.yml` | plan auto / apply manual | Terraform por OIDC (init con lock fijo, sin `-upgrade` → builds reproducibles) |
| `build:api` | `build.yml` | auto en `dev` | imagen a ECR con **BuildKit rootless** + push por OIDC; hornea `GIT_SHA` |
| `build:frontend` | `build.yml` | auto en `dev` | idem, con los `NEXT_PUBLIC_*` como build-args (Next.js los hornea en build-time) |
| `addons:preflight` · `addons:runner-netinfo` | `addons.yml` | manual | valida `kubectl` contra el cluster privado / diagnostica la red del runner |
| `deploy:dev` | `deploy.yml` | manual | `helm upgrade --install --atomic` a través de un **túnel SSM** al endpoint privado del EKS. Al final imprime el arranque del worker (`worker startup`, tokenizer, `redis_url`): con el API server privado, este job es el único lugar desde donde se ven esos logs sin acceso a la VPC |
| `rotate:valkey-dev` | `deploy.yml` | manual | rota el `auth_token` de ElastiCache: túnel SSM + [`scripts/rotate-valkey-token.sh`](../../scripts/rotate-valkey-token.sh). `needs: []` para no heredar los gates manuales de stages previos; el `when: manual` **es** la confirmación (el script corre con `--yes`) |
| `reset:dev-wipe` · `reset:dev-seed` | `deploy.yml` | manual | vaciado irreversible y resiembra idempotente de `dev`, como Jobs dentro del cluster. Runbook: [`reset-dev-runbook.md`](../setup/reset-dev-runbook.md) |
| `logs:worker-dev` | `deploy.yml` | manual | tail del log del worker por el túnel SSM (solo lectura, `allow_failure`) |
| `qa-gate` · `deploy-prod` | `deploy.yml` | — | ⏳ **placeholders** |

`kubectl` está pineado al minor del cluster (`stable-1.35.txt`, respeta la skew policy ±1).
El deploy no usa bastion: descubre un jump host del cluster por tag `eks:cluster-name` + `SSM Online`
y abre `AWS-StartPortForwardingSessionToRemoteHost` → `localhost:6443`.

> **Nota sobre el runner** (medida con un job probe): es **docker+machine PRIVILEGIADO con
> `network_mode = "host"`**, no Kubernetes executor como dice **ADR-010** — ese ADR quedó
> desactualizado. O sea que `docker:dind` era técnicamente viable; se eligió igual el camino de
> servicios externos porque no depende de privilegios (revocables), evita Docker anidado y evita la
> fricción de testcontainers+Ryuk dentro de dind.

---

## 9. Qué NO funciona / pendiente

> **La lista viva de pendientes es [`docs/planning/pendientes.md`](../planning/pendientes.md)**: ahí se
> abren y se cierran, con ID, fuente y fecha. Esta sección conserva el **contexto técnico** de cada
> ítem; cuando un ítem tiene ID en esa lista se cita entre paréntesis. Si las dos difieren sobre si
> algo sigue abierto, manda `pendientes.md`.

### Bloqueantes del camino a producción

| Ítem | Estado | Detalle |
|------|--------|---------|
| `qa-gate` / `deploy-prod` | ⏳ placeholders | El camino a `main` no está cableado; `build` no corre en `main` → no hay imágenes prod |
| Security scan | ⏳ | Falta trivy sobre las imágenes ECR + `pip-audit` / `npm audit` antes de prod |
| WAF | ⏳ | Se sacó el filtro de IP del ALB (el **IdP** es el gate: `inbound-cidrs: 0.0.0.0/0`); sumar WAF como control de red flexible |
| MFA | ⏳ | Ya **no** es una decisión de este repo: con Google Workspace como IdP, el MFA lo gobierna el admin de Workspace de Tekiio, no el pool de Cognito. Queda como pedido al cliente, no como tarea de infra |
| Rotar el secret master de RDS | ⏳ | Pendiente desde B8. **Agravante descubierto el 2026-08-13**: la rotación automática cada 7 días que los docs le atribuyen a **Reloader** no reinicia nada, porque **Reloader no está instalado** (el chart no tiene ninguna anotación suya; ver §2.3). Sin reinicio, los pods siguen con el password viejo hasta que algo los rote por otro motivo. **Atenuante**: ya existe tooling reusable de la rotación de Valkey — `scripts/rotate-valkey-token.sh` y el job `rotate:valkey-dev` — que resuelve exactamente esta secuencia (rotar → force-sync del ExternalSecret → confirmar propagación → `rollout restart`) |

### Observabilidad (B7 encendido solo en dev)

| Ítem | Estado | Detalle |
|------|--------|---------|
| OTel: dev exporta directo a signoz-dev; local sigue apagado | ⏳ | `values-dev`: `observability.enabled: true` hacia `signoz-dev.mobeats.io:4317`, sin collector in-cluster (query-latency-baseline). `values-local`: sigue `false`; la imagen del collector migró a **GHCR** (`ErrImagePull` en Docker Hub) |
| SigNoz local | ⏳ | Su migrator de ClickHouse cuelga el `helm upgrade` (pre-upgrade hook timeout) → la demo lo fuerza a `false` |
| Dashboards + alertas | ⏳ | B7.5 diferido |
| OTel en el frontend | ⏳ | B7.4 diferido |
| `rag.faithfulness_score` en runtime | 🟡 null | La faithfulness es offline-only (`faithfulness_judged` de `evaluate_answers`); poblarlo en el hot path exige una 2ª llamada LLM (viola el SLA P95 2000ms) |

### RAG / datos

| Ítem | Estado | Detalle |
|------|--------|---------|
| **Manifiesto del Job de backfill BM25 borrado** | ⚠️ inconsistencia | `infra/secrets/60-backfill-search-index.yaml` se eliminó en el commit de release `0.11.0` (`37cfe99`), pero el entrypoint sigue documentando que se corre **como Job**. El código del backfill (puerto, use case, reader, entrypoint) está completo. **Ojo al recrearlo: el slot `60-` ya se reusó** por `60-bootstrap-admin.yaml` (y hay un `61-reset-idp-subject.yaml`), así que volver a ese nombre colisiona — hay que elegir otro prefijo |
| Connector de Google Drive | ✅ desplegado y encendido **solo en `dev`** | Ya existe: `sync_drive_corpus.py` + cron `run_drive_sync` (ver §1.2). La ingesta batch por `ingest_aws.py` sigue disponible. Abierto: los `.xls` de Drive que fallaron antes de `ingesta-xls` no se reintentan solos (I-07), y las tablas de los Google Docs se pierden porque `docx_parser.py` lee solo párrafos (I-08) |
| OCR de PDFs escaneados | ⏳ pospuesto | Los PDFs sin capa de texto no se parsean. MD, JSON, XLSX y CSV están entregados; PPTX y XLS están desplegados en `dev` y probados el 2026-10-29 (sin tag). **PPTX está implementado** por `ingesta-pptx` (2026-10-27, extractor propio con `zipfile` + `defusedxml`, sin dependencias nuevas). **XLS está implementado** por `ingesta-xls` (2026-10-28, `xlrd==2.0.2` con compuerta de firma OLE2, modo de apertura endurecido y una hoja residente a la vez; proyección C1 idéntica byte a byte a XLSX y clasificado tabular). `.doc` sigue diferido (pendiente I-07). **OCR queda pospuesto por decisión explícita**, no abandonado (pendiente I-01). Cuando se retome hereda trabajo hecho: el patrón de corpus de ataque, la derivación de techo y la proyección C1 |
| Transcripción `transcript`/`video` (Whisper) | ⏳ `pending_transcription` | G7 |
| Validar calidad de Haiku en español | 🟡 | El `generator` corre en Haiku 4.5; validar con más queries del corpus (Q-05, se hace con la primera corrida de `evaluate_answers`, Q-01). Revertir = quitar `bedrockFastModelId` |
| **Guard de agregación sobre fuentes tabulares** (`tabular-aggregation-guard`) | ✅ | Preguntas de intent `"aggregate"` (total/promedio/conteo) sobre una fuente tabular (**XLSX, JSON y CSV**, y XLS desde `ingesta-xls`) se **rechazan explícitamente** en vez de sumar solo el top-k recuperado como si fuera el total — nodos `aggregate_guard`/`aggregate_decline` post-rerank, kill switch `AGGREGATE_GUARD_ENABLED` (default `true`), fail-open ante fallo de lookup (`rag.guard_degraded`). Agregados no-tabulares (transcripciones, `.docx`) quedan **sin guardia**, expuestos deliberadamente (volumen real `NOT MEASURED`, y **no retesteado en `dev`**) |
| **El guard NO cubre preguntas de orden ni de extremo** | ⚠️ hueco conocido | "El primer registro", "el más grande", "el último movimiento" necesitan **todas** las filas (o específicamente una) exactamente igual que un total, pero no son sumas, conteos ni promedios: el clasificador las marca `query`, no `aggregate`, y el guard **no las rechaza**. Observado en `dev`: "el primer registro" devolvió "no hay información suficiente" a `0,50` — el dato estaba, el mecanismo no llegaba. El arreglo es plausiblemente chico (ampliar la definición de intent agregado) pero **tensiona con el desempate query-biased** que el guard usa a propósito para no sobre-rechazar; hay que medirlo contra la suite de near-miss antes de tocarlo |
| **Calidad del ranking — la capa más débil de la plataforma** (Q-03) | ⚠️ prioridad de backlog | Una consulta que **no nombra su fuente** trae documentos que no vienen al caso. Medido en la validación de CSV en `dev`: **9 de 10 fragmentos recuperados eran de fuentes irrelevantes**, con concordancia `0,50`. La respuesta salió bien igual, pero porque **un** fragmento se bastaba a sí mismo, no porque la búsqueda funcionara. La colisión es genuina, no espuria: la fuente XLSX hermana contiene filas `Liquidación` y detalles `303 FACTURA` superpuestos. El relabel a `retrieval_agreement` hace esto **más visible**, no menor — es un problema pre-existente, no una regresión de `v0.12.0` |
| **El techo de 300 MiB de XLSX no está validado contra el límite del pod** | 🟡 ancla de política | Es un techo medido con **`tracemalloc`**, no un `VmHWM` de Linux al tope de los caps. La medición real en `dev` (baseline 410,5 MiB, `peak_process` 481,2 MiB, 70,7 MiB sobre baseline, cero OOMKills) viene de un workbook **chico** — 216 chunks en 10,71 s. Un workbook cerca de los caps (~200.000 filas × 12 columnas) **nunca se midió en Linux**: los 70,7 MiB **no** son evidencia de que el techo se sostenga. En CSV el techo es directamente **analítico** — no hubo ningún test de presión de memoria |
| Generación de documentos (`/documents/generate` real + UI) | 🟡 solo contrato | B6.5 diferido |

### Auth / seguridad

| Ítem | Estado | Detalle |
|------|--------|---------|
| Modelo de acceso por Área × Nivel × sensibilidad | ✅ desplegado (MVP1) | Reemplazó a los 5 roles y a `role_grants`. Verificado por `matriz-acceso-retrieval` (integración) y de punta a punta en `dev` el 2026-10-29. Queda compartir el reporte de accesos con Tekiio para que valide su configuración (S-01) |
| **`silentRenew` RETIRADO — y el 401 no tiene degradación elegante** (`RESIL-001`, S-04) | ⚠️ **CRITICAL, decisión de producto pendiente** | `silentRenew` se eliminó (design D8): Google responde su endpoint de authorize con `X-Frame-Options: DENY`, así que el refresh transparente en iframe es imposible. Un 401 **termina la sesión** en vez de intentar recuperarla (requirement `un-401-termina-la-sesion-en-vez-de-intentar-recuperarla`). El problema es que el 401 pasó a ser **rutinario** — el token de sesión vence a las 8 h — y hay tres superficies sin resolver: la copy `sessionExpired` **no tiene ninguna referencia en código**, así que nadie la ve nunca; `ChatPanel` suprime su único banner de error en 401; y por lo tanto **una generación larga que cruce el vencimiento desaparece en silencio**, sin decirle a la persona que su sesión terminó ni que su pregunta se perdió. Requiere decidir qué ve el usuario, no un fix técnico |
| **El modelo de sensibilidad tiene que aterrizar ANTES de ingestar contenido restringido** | ✅ RESUELTO por MVP1 | El riesgo era el grant por default del self-service (`viewer` org-scoped, expandido a toda colección de la org). MVP1 lo **retiró**: la fila de `users` nace sin sujeto y sin acceso, y el acceso de contenido sale de `level_area_access` por sensibilidad P/R/C (ver §1.2) |
| **`openspec/specs/frontend-auth/spec.md` se contradice a sí mismo** | ✅ RESUELTO 2026-09-02 | Tres referencias siguen exigiendo `silentRenew()` (en `api-client-adjunta-bearer-y-maneja-errores-http` y `token-en-memoria-nunca-localStorage`) contra el requirement nuevo que lo retira. Ningún delta autorizaba editarlas al archivar, así que quedaron. **Un spec que se contradice no sirve como línea base, y la próxima feature se va a escribir contra él**. Necesita su propio cambio |
| **`openspec/specs/jwt-revocation/spec.md` quedó VACÍO** | ✅ RESUELTO 2026-09-07 | Sus cuatro requirements se habían retirado con `REMOVED` + `Reason` + `Migration`. **El usuario decidió borrar el archivo** al archivar `areas-niveles-proyectos-mvp1`: una capability sin requirements no es una capability. El razonamiento sobrevive en [ADR-038](../adr/ADR-038-google-idp-and-revocation-by-user-status.md) y en los bloques `REMOVED` de los deltas archivados. Las 4 referencias que apuntaban al archivo se reapuntaron en el mismo commit |
| **El user pool de Cognito y su Lambda Pre-Token siguen aplicándose por Terraform** | ⚠️ drift real (no es un problema de docs) | `infra/terraform/main.tf:80` sigue invocando `module "cognito"` completo: user pool, `aws_lambda_function.pretoken` (`modules/cognito/lambda.tf:37`), su rol IAM y el permiso de invocación, con `lambda_version = "V2_0"` (`modules/cognito/main.tf:105`). Nada valida contra ese pool ni consume sus claims, pero **cualquier `terraform apply` lo recrea**. Retirarlo es una decisión de infra con un plan de rollback atado: los valores de Cognito se conservan comentados en `values-dev.yaml` (bloque `COGNITO, RETIRADO`) justamente como rollback. Pendiente S-02 |
| **Auto-login de demo** (`NEXT_PUBLIC_DEV_AUTOLOGIN`) (S-03) | 🟡 deuda | Bypass temporal; bakea credenciales throwaway en el bundle cuando está ON (OFF por default). Revisar/remover |
| **`RISK-002-CAP`** — el cap de subida acotaba **bytes comprimidos** | ✅ **resuelto y desplegado** (`09abe4a`) | Los 25 MiB se validaban sobre el stream que llegaba, pero un archivo con forma de zip (OOXML) podía expandirse **sin límite** aguas abajo, ya en el parser — el vector estaba **vivo en producción vía DOCX**. Cerrado por `archive_bounds.py`: lectura gobernada (`.open(entry)` + chunks de 64 KiB, nunca confía en `ZipInfo.file_size`) con un cap acumulado de 100 MiB (`Settings.ooxml_max_decompressed_bytes`) y un límite de 1024 miembros (`Settings.ooxml_max_members`), invocada por `DOCXParser` antes de `docx.Document(...)`. El helper es agnóstico de formato — **XLSX y PPTX lo reutilizan sin cambios** |
| **Ingesta de `application/json`** — descopeada en su momento por un hallazgo de seguridad | ✅ **entregada y desplegada** (`53af5ae`) | El flattener por key-path construía `child_prefix = f"{prefix}.{key}"` **fuera de todo presupuesto**, y cada prefijo vivo quedaba en el stack de recursión: con claves de `L` bytes y profundidad `D`, los prefijos vivos suman `L·D(D+1)/2` contra un input de `L·D` → amplificación `(D+1)/2`. Con `json_max_depth=100` eso era **50,5x**. Medido: 24,89 MiB con **una sola hoja** → **1331 MiB** de pico (peor que los 994 MiB del ataque original con millones de hojas). Ni `json_max_leaves` ni `json_max_output_bytes` lo detectaban — eran ciegos por aritmética, no por un bug puntual. **El bound final cobra en cuatro sitios de asignación**, incluidos los bytes del prefijo al construirlos. Lección que quedó: acotar los costos **visibles** no es acotar el costo |
| La purga de fuentes **no es borrado de cumplimiento** | 🟡 por diseño | `DELETE …/sources/{id}` borra el objeto crudo de S3 y saca los documentos de OpenSearch (irreversible), pero los chunks son *soft-delete*: **el texto sigue en Postgres** bajo `deleted_at` (ver §6.1). Si alguna vez hace falta erasure real (GDPR/DPA), es un cambio aparte |

### Frontend / UX

| Ítem | Estado | Detalle |
|------|--------|---------|
| **Grounding-scope (Phase 4)** | ⏳ **no empezado** | Ojo con redacciones anteriores que sugerían "UI existente sin cablear": **la afordancia nunca se construyó**. `DocumentsSidebar` es read-only y lo declara en su docstring, hay un test que asserta que NO se renderizan checkboxes, y `lib/citations.ts` deriva los títulos del basename de la URL sin leer `excerpt`/`page`. Construirlo es un feature de punta a punta: (a) selección en el panel de Fuentes; (b) filtro por documento en el retrieval — el retrieval acota por colección (alcance por Área y carpeta, `consulta-multi-area-coleccion`) pero no acepta filtro por fuente, así que cambia el puerto, el adapter pgvector y el schema de `POST /query`; (c) servir el excerpt real del chunk para el hover — **esta parte ya existe**: el panel de Fuentes muestra el fragmento exacto (`fragmentos-en-panel-de-fuentes`). Pendiente P-08 |
| **`RESIL-104`** — sin pre-chequeo de tamaño en el cliente | ⏳ | El form ya conoce `max_bytes` (lo usa sólo para redactar el mensaje del 413), pero no corta antes: un archivo sobre el cap **se sube completo** y recién ahí el server lo rechaza. Es mejora de UX, no defecto — el 413 se surfacea correctamente |
| **`RESIL-107`** — cancelación de subida | 🟡 **parcialmente cerrado** | El tramo del **timeout** sí se cerró en `sources-debt-paydown` (`UPLOAD_TIMEOUT_MS = 180_000` vía el único chokepoint de `fetch`, con `AbortController`) — ✅ desplegado, ver §1.1. Lo que **sigue faltando** es la cancelación iniciada por el usuario: no hay botón de cancelar |
| **`FIX-1`** — clasificación del timeout durante la lectura del body | ⚠️ **NO VERIFICADO** | `apps/frontend/lib/api/client.ts:295` exige que el rechazo sea un `AbortError` (helper `isAbortError`, `:133`) para clasificarlo como timeout. Si el timer dispara mientras se lee el **body de la respuesta**, algunos runtimes emiten `TypeError: terminated` con el `AbortError` en `.cause`; en esa ventana el usuario vería copy genérico en vez del copy no-comprometido de timeout. **Razonado desde el control flow, nunca reproducido** — no tratarlo como bug confirmado ni "arreglarlo" sobre inferencia. Viene del review de `sources-debt-paydown` como follow-up no bloqueante |

### Infra / CI

| Ítem | Estado | Detalle |
|------|--------|---------|
| Build siempre-on | 🟡 | `build:api`/`build:frontend` rebuildean en cada push a `dev`, incluso commits de solo-docs. El filtro por `changes` quedó diferido: `rules:changes` es inconsistente en los merge commits de `dev` → riesgo de deploy stale silencioso |
| Runner dedicado dentro de la VPC del EKS | ⏳ | `deploy:dev` usa un túnel SSM best-effort (el jump host rota). Un runner in-VPC elimina el túnel y habilita cache de registry + build selectivo seguro |
| ADR-010 desactualizado | 🟡 | Describe un Kubernetes executor que nunca se implementó (ver §8) |
| App-pod `rag` | ⏳ | `rag.enabled: false` en todos los values; falta `mobeats_kb/rag/__main__.py` si algún día se quiere ese pod |
| **Tokenizer BGE-m3 horneado en la imagen** | ✅ **desplegado y verificado** | El `Dockerfile` baja `tokenizer.json` en build-time con `ADD --checksum=sha256:…` desde una **revisión pineada** de `BAAI/bge-m3` (URL inmutable + verificación de los bytes que llegan), lo copia al stage runtime y setea `KB_BGE_TOKENIZER_PATH`; el worker resuelve esa variable en el composition root y rutea a `Tokenizer.from_file`, así que la ingesta **no** sale a Hugging Face en runtime. Esto movió **[ADR-025](../adr/ADR-025-bge-token-counter-infra.md)** de aspiración a comportamiento desplegado. El runner de CI soporta `ADD --checksum=` (BuildKit) y tiene salida a `huggingface.co`: `build:api` pasó en el primer intento |
| **Tarea 4.5 de `sources-debt-paydown`** | ✅ **verificada en producción 2026-08-12** (por otro método que el planeado) | La verificación planeada era manual y local: construir la imagen, correr el worker con la red de salida bloqueada, confirmar que **no** aparece el warning de Hugging Face. Nunca se ejecutó así. Se cerró probando **la propiedad en lugar de su observabilidad**: un `kubectl exec` en el worker desplegado muestra `KB_BGE_TOKENIZER_PATH=/opt/tokenizers/bge-m3/tokenizer.json` apuntando a un archivo regular de **17098108 bytes**, exactamente el tamaño fijado en la tarea 4.1 junto al sha256 de la revisión pineada. Como `bge_token_counter.py:109` rutea con `Path(...).is_file()`, la rama `from_file` queda determinada por el código — cero requests salientes, sin depender de ningún log. Es **mejor** que la verificación original: valida la imagen realmente desplegada, no un build local |
| **El logging `INFO` de `mobeats_kb.*` se descartaba en silencio (API y worker)** | ✅ **resuelto** — `I-LOG-1`, commit `83bc7cb`, desplegado y verificado en AWS `dev` | **El problema**: ni el proceso de la API ni el worker configuraban un handler. Un `logger.info(...)` de `mobeats_kb.*` no tenía handler propio, propagaba al raíz, el raíz tampoco tenía, y caía en `logging.lastResort` — **que solo emite WARNING o superior**. Consecuencias concretas: el log de rama del tokenizer (`RESIL-005`, agregado justamente para hacer observable un fallback silencioso a la red) nunca se imprimía, y el `put_object` de un overwrite que fallaba después de tocar S3 era invisible en producción. **El arreglo**: [`api/logging_config.py`](../../apps/backend/src/mobeats_kb/api/logging_config.py) agrega un `StreamHandler` al logger **raíz** (no a `mobeats_kb`, porque la causa era la ausencia de handler en toda la cadena de ancestros), invocado desde los dos composition roots — `api/main.py:136` y `adapters/queue/worker_settings.py:357`. Nunca llama `dictConfig`, para no pisar los handlers de namespace de `arq`/`uvicorn`. **Efecto colateral aceptado**: `arq` y `uvicorn` no setean `propagate=False`, así que sus records ahora se emiten dos veces; está documentado en el módulo y **no es un bug**. Verificado en producción: el arranque del worker imprime la línea del tokenizer (`from_file (zero outbound network)`) que antes se perdía. **Lección transferible: un test con `caplog` prueba que la llamada ocurre, nunca que el registro se emite** — `caplog` engancha su propio handler y puentea la configuración real del proceso |
| **Hacer visible el logging activó una fuga de credenciales latente** | ✅ **resuelto y rotado** — commits `be56e5a` / `b35a279`, rotación ejecutada el 2026-08-14 | Consecuencia directa de la fila de arriba, y el motivo por el que merece una fila propia: la línea de arranque del worker que imprime el `redis_url` **es anterior** al fix de logging, pero estaba **inerte** mientras todo `INFO` se descartaba. Al hacer que los records se emitieran, empezó a imprimir el password de Valkey **en claro en cada boot**. Se agregó `redact_dsn()` (conserva esquema, usuario, host, puerto y path; reemplaza solo la contraseña) y un guard repo-wide que barre todo `logger.*` que toque un `settings.*url\|dsn` — **fue el guard el que encontró un segundo sitio** (`backfill_search_index.py`) que la inspección manual no había visto. El token expuesto se rotó (ver §1.1 y §2.3). **Lección transferible: habilitar logging es un cambio con implicancias de seguridad** — puede activar fugas escritas mucho antes, así que todo bootstrap de logging debe ir acompañado de un barrido de lo que los loggers recién audibles realmente imprimen |

### Tests / calidad

| Ítem | Estado | Detalle |
|------|--------|---------|
| 2 tests de `ChatPanel` en cuarentena (`it.skip`) | 🟡 | El mock da `isSuccess`+`data` pero el panel renderiza la respuesta desde el historial de mensajes (al enviar), no del data; reescribir simulando el submit. El componente funciona en prod. Siguen skipeados: `test_no_context_case_renders_backend_answer_and_zero_confidence_badge` y `test_null_confidence_renders_sin_dato_badge` en [`ChatPanel.test.tsx`](../../apps/frontend/tests/unit/ChatPanel.test.tsx) (T-03) |
| **CSV se entregó con UNA sola lente de review** | ⚠️ excepción de tier registrada | Las reglas del repo escalan a 4R cualquier cambio de más de 400 líneas de producción, y CSV terminó en ~851. Corrió **sólo `review-risk`**: **fiabilidad, resiliencia y legibilidad nunca se barrieron**. Esa única lente encontró **dos CRITICAL**, ambos confirmados por ejecución directa — `charge_output` cobraba bytes UTF-8 mientras CPython retiene `str` en UCS-4 ante cualquier carácter astral (4,00x medido: un cap de 36 MiB permitía ~144 MiB residentes), y el vector DoS de `csv.Sniffer`. Que una sola lente rindiera eso es el argumento para correr las otras tres, no contra |
| **La corrida local completa del backend tarda 37,2 min sin cobertura y 89,1 con cobertura** (medido 2026-08-31) | 🟡 | Los dos `*_memory_ceiling.py` dominan el tiempo de unit y se corren aparte; el resto de unit son ~6,5 min y la integración usa contenedores. En local la suite se parte en tramos y se corre con `--no-cov`; CI es el gate autoritativo. Cifras vigentes en §7 |
| Flake de vitest en Windows | ✅ **descartado** (2026-07-28) | **No se pudo reproducir**: 11 corridas verdes seguidas con el pool default (294 passed / 2 skipped en todas). vitest nunca se actualizó (4.1.8 desde el scaffold), y los 2 tests en cuarentena lo están por otro motivo. Tampoco se cambió el pool a `threads`: medido, no es materialmente más rápido (35.0s vs 33.3s, con varianza intra-pool de hasta 10.4s). CI corre con el pool **default**, siempre en verde. Si reaparece: capturar el log del timeout ANTES de tocar config |

---

## 10. Cómo levantarlo (resumen)

### Local — Path A (backend en `uvicorn`)

```bash
task context          # contexto docker-desktop
task up               # perfil full: data-services + Keycloak + Ollama
task pf:postgres      # + pf:valkey pf:opensearch pf:minio pf:keycloak pf:ollama
kubectl exec -it deploy/mobeats-kb-ollama -n mobeats-kb-local -- ollama pull bge-m3
# crear apps/backend/.env (ver docs/setup/local-run-backend.md §5)
#   LLM_PROVIDER=vertex_gemini + GCP_PROJECT_ID / GCP_REGION / GCP_MODEL_ID / GCP_KEY_BASE64
#   (o LLM_PROVIDER=claude + ANTHROPIC_API_KEY · o LLM_PROVIDER=ollama)
task backend:migrate         # alembic upgrade head
task backend:seed:tenant     # siembra org + project — debe matchear el realm de Keycloak
task backend:dev             # uvicorn :8000 — OpenAPI en /docs
task backend:worker          # arq worker (ingesta async) — en otra terminal
task backend:seed:source -- <archivo...>   # alta + upload de documentos a ingestar
```

### Local — Path B / demo (todo dentro del cluster, con frontend)

```bash
task demo:bootstrap   # instalación FRESCA de una sola vez: build + deploy two-phase
                      # + migraciones + seed + port-forwards
task demo:ingest -- ./apps/backend/sample-docs/*.docx   # worker OFF → upload → worker ON
task demo:resume      # re-levantar tras prender Docker Desktop (NO re-ingesta)
task demo:down        # port-forwards abajo + app-pods a 0 (datos intactos)

task pathb:deploy | pathb:up | pathb:down | pathb:pf | pathb:status   # ciclo crudo de Path B
```

### AWS `dev`

El deploy es **CI-driven**: `plan:dev`/`apply:dev` (Terraform) y `deploy:dev` (Helm por túnel SSM)
desde GitLab CI, por OIDC. No hay `kubectl` manual contra el cluster en el flujo normal. Para
operar puntualmente:

```bash
apps/backend/scripts/kubectl-dev.sh get pods -n mobeats-kb   # túnel SSM efímero + kubectl
apps/backend/scripts/scale-worker.sh 0                       # apagar el worker (p.ej. antes de un backfill)
# scripts/provision_cognito_users.sh  ← VESTIGIAL: el IdP es Google; el alta es self-service o POST /users
task ci:validate                                             # validar el YAML del pipeline ANTES del push
```

Guías: [`local-run-backend.md`](../setup/local-run-backend.md) ·
[`local-k8s.md`](../setup/local-k8s.md) ·
[`local-demo-runbook.md`](../setup/local-demo-runbook.md) ·
[`b8-deploy-runbook.md`](../setup/b8-deploy-runbook.md) ·
[`auth-access.md`](../setup/auth-access.md).
