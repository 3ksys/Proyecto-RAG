# 05 — Legal y compliance

> **Documento histórico.** Los casos de uso vigentes están en
> [`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md`](../../requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md); ver [`README.md`](README.md).

> Análisis detallado del **Grupo 5 — Legal y compliance** del relevamiento
> [casos-de-uso-rag-empresas.md](./casos-de-uso-rag-empresas.md), contrastado contra las capacidades
> reales de la plataforma. Continúa el análisis de los grupos
> [1](./01-soporte-tecnico-atencion-cliente.md), [2](./02-comercial-preventa-marketing.md),
> [3](./03-onboarding-rrhh.md) y [4](./04-onboarding-cliente-implementacion.md) — reutiliza su línea
> base y sus building blocks BB1-BB22 sin re-derivarlos. Los 7 casos de este grupo son de audiencia
> **Interno** (a diferencia del grupo 4, que era 100% Cliente final).
>
> - **Fecha de análisis**: 2026-08-04
> - **Release analizada**: v0.11.0 (rama `dev`)
> - **Método**: exploración SDD (`sdd/casos-uso-legal-compliance/explore`) leyendo código
>   (`domain/entities/{source,chunk}.py`, `ports/{retrieval_port,chunk_repository_port,search_port}.py`,
>   `infrastructure/adapters/search/opensearch_adapter.py`, `application/use_cases/ingest_document.py`,
>   `application/services/{rbac,chunking}.py`, `rag/nodes/{query_analyzer,generator,validator}.py`,
>   `api/schemas/query.py`), ADRs (003, 020, 021), el PRD y el CHANGELOG. Los gaps de workflow de
>   aprobación, auditoría de negocio, scheduler y conector de correspondencia/email se confirmaron por
>   ausencia en el código (grep sin resultados), no por documentación explícita.
> - **Advertencia heredada de los grupos 1-4**: `docs/architecture/estado-actual.md` (2026-06-11) sigue
>   desactualizado respecto al CHANGELOG (0.11.0, 2026-07-29).
> - **Hallazgo nuevo de alcance**: el PRD (`docs/requirements/prd-knowledge-platform-v1.0.0.md`) no
>   menciona "legal", "compliance", "contrato", "auditoría" ni "ISO 27001" en ningún lugar (grep sin
>   resultados). Igual que RRHH (grupo 3), adoptar este grupo es una decisión de ALCANCE DE PRODUCTO,
>   no una extensión incremental de algo ya contemplado — con el agravante de que varios casos (4, 5, 6,
>   7) requieren dominio de negocio (contratos, aprobaciones, negociaciones) que hoy no existe en
>   absoluto en `mobeats-kb`, más cercano a un CLM (Contract Lifecycle Management, ej. Ironclad) que a
>   un knowledge platform de proyectos de implementación de clientes.
> - **Hallazgo nuevo transversal (el más importante del grupo, cruza los casos 1 y 6)**: el historial de
>   versiones NO es tan recuperable como sugiere ADR-021. A nivel Postgres, el soft-delete nunca borra
>   filas (`chunks.deleted_at`, `sources.version`), pero **`RetrievalPort.semantic_search` EXCLUYE
>   explícitamente los chunks soft-deleted** (docstring: *"Chunks with deleted_at IS NOT NULL are
>   excluded (soft-deleted)"*, `ports/retrieval_port.py`) y **ningún puerto expone un método de lectura
>   de versiones anteriores** — el historial existe en la fila pero es inalcanzable vía la aplicación
>   hoy. Peor aún para el documento RAW: `IngestDocumentUseCase.execute` sube el archivo a MinIO con una
>   clave DETERMINÍSTICA `f"{org_id}/{source_id}/{filename}"` (`application/use_cases/ingest_document.py`)
>   — sin versionado de bucket configurado en ningún punto del código (grep sin resultados de
>   "versioning") — así que una re-ingesta **SOBRESCRIBE el archivo original** en storage. Y en
>   OpenSearch, `delete_by_term(source_id)` **borra físicamente** los docs de la versión anterior del
>   índice léxico antes de reindexar (mismo use case, step 6d) — ahí no hay ni soft-delete. Conclusión:
>   preservar y consultar versiones lado a lado (necesario para el caso 6) es trabajo nuevo real, no
>   solo "exponer lo que ya está guardado".

---

## 1. Línea base reutilizada de los grupos 1-4 (spot-check, no re-derivada) + verificaciones nuevas de este grupo

| Capacidad | Estado | Evidencia |
| --- | --- | --- |
| Citación de `/query`: `{source_url, chunk_index}` por chunk — NO hay página, párrafo ni número de cláusula | ✅ Confirmado por lectura directa | `rag/nodes/generator.py` (`sources = [{"source_url": ..., "chunk_index": ...}]`), `api/schemas/query.py` |
| Chunking fijo de 512 tokens con 10% de overlap, por conteo de palabras — agnóstico a estructura de documento (títulos, cláusulas numeradas, secciones) | ✅ Confirmado | `application/services/chunking.py` |
| `RetrievalPort.semantic_search(query_vector, project_id, top_k)` — UN proyecto, top-k, excluye chunks con `embedding IS NULL` y con `deleted_at IS NOT NULL` | ✅ Confirmado | `ports/retrieval_port.py` |
| `SearchPort` (interfaz consumida por el pipeline) solo expone `index/lexical_search/delete/delete_by_term`; `lexical_search` está acotado por `size` (top-k léxico) | ✅ Confirmado | `ports/search_port.py` |
| El adapter concreto de OpenSearch SÍ tiene un método `count(index_name, filters)`, pero (a) vive solo en el adapter, NO en el `SearchPort`; (b) exige `filters` de término EXACTO y los rechaza vacíos (índice multi-tenant); (c) su único consumidor real es la verificación de backfill | ✅ Confirmado por lectura directa | `infrastructure/adapters/search/opensearch_adapter.py` |
| ADR-021: soft-delete nunca `DELETE`, versión monotónica por `Source`/`Chunk`; el historial queda en la FILA de Postgres pero ningún puerto expone su lectura | ✅ Confirmado (ver hallazgo transversal arriba) | ADR-021, `ports/retrieval_port.py`, `ports/chunk_repository_port.py` |
| El objeto RAW en MinIO se sube con clave determinística `{org_id}/{source_id}/{filename}`, sin versionado de bucket — una re-ingesta sobrescribe el archivo original | ✅ Confirmado por lectura directa + ausencia de "versioning" en todo el código | `application/use_cases/ingest_document.py` |
| En re-ingesta, OpenSearch borra físicamente los docs de la versión anterior antes de reindexar — sin soft-delete en el índice léxico | ✅ Confirmado | `application/use_cases/ingest_document.py` (step 6d), `opensearch_adapter.py` (`delete_by_term`) |
| `RbacService.authorize` exige `project_id ∈ claims.project_ids` SIEMPRE — no existe ningún rol que salte el chequeo de membership por proyecto (ni "org-wide read") | ✅ Confirmado | `application/services/rbac.py` |
| `query_analyzer` clasifica intent SOLO en `{"query", "validate"}` — sin intent de agregación/listado estructurado | ✅ Confirmado (heredado grupo 4 caso 3) | `rag/nodes/query_analyzer.py` |
| `LLMPort.generate_tool` (salida estructurada vía tool-use) tiene DOS usos reales hoy: `query_analyzer` y `validator` — precedente sólido, sin formalizar como use-case reusable (BB9, grupo 2, aún pendiente) | ✅ Confirmado | `rag/nodes/query_analyzer.py`, `rag/nodes/validator.py` |
| `SourceType` = `google_drive, openproject, transcript, video, manual` — sin tipo de email/correspondencia/CRM/ticketing | ✅ Confirmado (heredado) | `domain/value_objects/enums.py` |
| `ParserFactory`: DOCX no extrae tablas, sin OCR — deuda relevante para contratos con tablas de montos/plazos o PDFs escaneados | ✅ Confirmado | ADR-020, CHANGELOG "Deuda técnica" |
| `GenerateDocumentUseCase` 100% stub; sin scheduler de negocio (arq sin cron); sin `NotificationPort`; sin ningún concepto de checklist/workflow/aprobación/auditoría de negocio en el dominio | ✅ Confirmado (heredado grupos 2-3; grep sin resultados de `approve/audit_log/workflow/scheduler/cron`) | Ver docs 02/03; grep dedicado de este grupo |
| El PRD no contempla legal/compliance/contratos/auditoría en ningún punto | ✅ Confirmado por ausencia (grep sin resultados) | `docs/requirements/prd-knowledge-platform-v1.0.0.md` |

---

## 2. Análisis caso por caso

### Caso 1 — Búsqueda semántica sobre contratos y políticas con cita exacta (ej. "¿qué clientes tienen cláusula de penalización por SLA?")

- **Audiencia**: Interno · **Referencia**: [Ironclad](https://ironcladapp.com) · **Complejidad estimada: S/M para la variante simple; XL para la pregunta de ejemplo (enumeración exhaustiva)**

**Qué cubre la plataforma hoy.** Hay que separar dos problemas que el enunciado mezcla. (a) "Búsqueda
semántica sobre contratos" para UNA pregunta puntual dentro de UN proyecto/cliente es exactamente el
caso 1 del grupo 1 — el pipeline de retrieval híbrido + grounding + citas ya lo resuelve, sin cambios,
si los contratos están ingeridos como `Source` de un `Project`. (b) La pregunta de ejemplo del propio
caso ("¿QUÉ CLIENTES tienen cláusula de penalización por SLA?") NO es (a): exige enumerar, de forma
EXHAUSTIVA, TODOS los clientes cuyo contrato contiene esa cláusula — no "los k contratos más
parecidos a esta pregunta". `RetrievalPort.semantic_search` y `SearchPort.lexical_search` son ambos
top-k por diseño (`ports/retrieval_port.py`, `ports/search_port.py`); ninguno garantiza cobertura
completa del corpus, y ambos operan sobre UN `project_id` a la vez. Responder (b) con el motor actual
es, en el mejor caso, una aproximación con recall incierto.

**Gaps identificados.**

1. **Retrieval cross-project (BB7, grupo 2) es condición NECESARIA pero NO suficiente.** Aunque se
   resuelva BB7, seguiría siendo top-k: "traer los N chunks más parecidos de M proyectos" no es lo
   mismo que "confirmar, para cada uno de los M proyectos, si tiene o no la cláusula". El primero es
   recall probabilístico; el segundo es una decisión binaria por documento que debe evaluarse en TODOS
   los documentos, no solo en los que rankean alto para una query semántica.
2. **Se necesita un escaneo/clasificación batch a escala de corpus completo (BB23, nuevo).** El patrón
   correcto es: para cada contrato del universo relevante, ejecutar una extracción/clasificación
   estructurada ("¿tiene cláusula de penalización por SLA? sí/no + cita") vía `generate_tool` (mismo
   precedente que `query_analyzer`/`validator`), aplicado documento por documento (reutiliza el modo
   documento-completo de BB8, grupo 2, que hoy tampoco existe como método de lectura en
   `ChunkRepositoryPort` — es "pure-write" por diseño), persistir el resultado en una tabla
   consultable, y solo ENTONCES responder "estos clientes: X, Y, Z". Es fundamentalmente distinto de
   una consulta RAG de un solo turno.
3. **"Cita exacta" no es lo mismo que la citación actual.** `{source_url, chunk_index}` identifica un
   chunk de ~512 tokens delimitado por conteo de palabras, sin conciencia de estructura legal
   (cláusula, artículo, párrafo numerado). Un chunk puede contener varias cláusulas o partir una
   cláusula en dos (mitigado parcialmente por el 10% de overlap, pero no garantizado). Para un uso
   legal, "cita exacta" razonablemente implica anclar la respuesta a un número de cláusula o rango de
   página/párrafo — requiere chunking o indexado consciente de estructura (BB24, nuevo).
4. Sin OCR (deuda heredada): contratos escaneados sin capa de texto no se procesan; sin extracción de
   tablas en DOCX (ADR-020): tablas de penalizaciones/montos en formato tabular se pierden.

**Conclusión.** La lectura literal del caso (variante Q&A simple sobre UN contrato/proyecto) es
prácticamente gratis con el motor actual. La pregunta de ejemplo que el propio relevamiento eligió
como ilustración es, en cambio, uno de los casos más caros de todo el relevamiento: exige BB7 + un
mecanismo de escaneo exhaustivo (BB23) que el RAG top-k no provee por construcción, más precisión de
cita a nivel de cláusula (BB24). Es importante comunicar esta distinción como decisión de producto
antes de prometer la capacidad "tal cual" el ejemplo la plantea.

### Caso 2 — Base normativa consultable para acelerar auditorías (ISO 27001 u otras certificaciones)

- **Audiencia**: Interno · **Referencia**: [Intway (caso de uso descripto en su guía de RAG)](https://intway.com.ar/insights/inteligencia-artificial/ia-para-empresas-como-aplicar-inteligencia-artificial-sobre-datos-propios-con-rag) · **Complejidad estimada: S/M**

**Qué cubre la plataforma hoy.** Es el caso MÁS BARATO del grupo, análogo en estructura al caso 1 del
grupo 3 (RRHH como `Project`): la norma ISO 27001 (u otra certificación) es contenido de referencia a
nivel de ORGANIZACIÓN, no de un cliente puntual — mismo desajuste de modelado que BB12 (grupo 3),
resoluble con el mismo workaround de corto plazo (modelar "Normativa/Compliance" como un `Project`
más, ingerir los documentos normativos como `Source`, dar acceso `viewer` al equipo que audita).

**Gaps identificados.**

1. **Mismo gap de modelado que BB12 (grupo 3).** `Source.project_id` es no-nulo siempre
   (`domain/entities/source.py`) — no existe un ámbito "org-wide" real; el workaround funciona pero es
   deuda de modelado documentada si el contenido corporativo transversal crece (norma ISO, más
   certificaciones, políticas internas de seguridad).
2. **Los estándares normativos son documentos LARGOS y ESTRUCTURADOS** (secciones, controles
   numerados tipo "A.5.1", anexos) — el chunking fijo de 512 tokens/10% overlap no respeta esos límites
   de estructura. Para "acelerar auditorías" con precisión (citar el control exacto que responde una
   pregunta del auditor), conviene la misma mejora de BB24 que el caso 1, aunque acá es una mejora de
   CALIDAD, no un bloqueo — el MVP con chunking genérico ya es funcional.
3. Sin OCR (deuda heredada): normas entregadas como PDF escaneado no se procesan.

**Conclusión.** Candidato de entrada natural al grupo: sin building blocks nuevos, mismo patrón ya
validado por el grupo 3 caso 1. BB24 (chunking/citación consciente de estructura) es una mejora de
calidad compartida con el caso 1, no una precondición.

### Caso 3 — Consulta de contratos e información de la carpeta de un cliente puntual (con control de acceso por permisos)

- **Audiencia**: Interno · **Referencia**: [Ironclad](https://ironcladapp.com) · **Complejidad estimada: S para la variante de membership por proyecto; M/L para un rol legal con acceso org-wide**

**Qué cubre la plataforma hoy.** Es la variante INTERNA del caso 2 del grupo 4 (acceso restringido a
la carpeta de un cliente): la mecánica de aislamiento por proyecto YA fue verificada de punta a punta
en ese análisis (RBAC de aplicación + filtro `WHERE project_id` explícito en ambos adapters de
retrieval + RLS que solo protege por `org_id`). Acá no hay bloqueo de BB2 (identidad de cliente
externo) porque el usuario SIGUE SIENDO interno de Tekiio — es literalmente el mismo mecanismo de
membership por proyecto que ya usa cualquier consultor hoy, aplicado a un abogado/analista legal
agregado como miembro de la carpeta (`Project`) del cliente que le corresponde auditar.

**Gaps identificados.**

1. **Variante (a) — el abogado se agrega como miembro de CADA proyecto que necesita consultar.** Cero
   gap: es el flujo de alta manual vía IdP que ya existe (heredado de BB13, grupo 3) — funciona hoy,
   aunque escala mal si "legal" necesita ver TODOS los clientes.
2. **Variante (b) — un rol "legal" con lectura org-wide sobre TODAS las carpetas de cliente sin
   enumerarlas una por una.** `RbacService.authorize` exige `project_id ∈ claims.project_ids` sin
   excepción — no hay ningún mecanismo de rol que salte esa comprobación de membership. Esto es
   EXACTAMENTE la pregunta de RBAC que el grupo 2 dejó abierta al proponer BB7 (cross-project): "¿el
   caller necesita READ en CADA proyecto, o se introduce un alcance/rol agregado?" — este caso es la
   primera vez que el relevamiento pide esa segunda opción de forma explícita para una audiencia
   interna, no solo para retrieval multi-proyecto de bajo riesgo.
3. **"Legal" como atributo estable de la persona es, otra vez, BB15 (grupo 3): rol de trabajo ≠ Role de
   RBAC.** El RBAC actual son niveles de PERMISO por proyecto, no una persona "soy del equipo legal"
   que deba tener un alcance especial de forma transversal a todos los proyectos.

**Conclusión.** La variante (a) es prácticamente gratis y debería ser el punto de entrada. La
variante (b) — la que da más valor real a un equipo legal que audita contratos de MÚLTIPLES clientes
— es una extensión directa de la decisión de RBAC agregado que BB7 ya dejó pendiente, ahora con un
caso de uso concreto (auditoría legal) que la justifica, más BB15 para modelar "legal" como persona.

### Caso 4 — Extracción automática de fechas clave, partes, contrapartes, montos, monedas y tipo de contrato, con reportes en tiempo real

- **Audiencia**: Interno · **Referencia**: [Ironclad](https://ironcladapp.com) · **Complejidad estimada: L**

**Qué cubre la plataforma hoy.** La parte de EXTRACCIÓN reutiliza directamente BB9 (grupo 2):
`LLMPort.generate_tool` ya es el mecanismo de salida estructurada usado por `query_analyzer` y
`validator` — pedirle al LLM que devuelva `{fecha_inicio, fecha_fin, partes, contraparte, monto,
moneda, tipo_contrato}` en vez de `{intent, filters}` es el MISMO patrón de tool-use, no una capacidad
nueva. Como precedente de dominio, el propio análisis del grupo 2 (BB9) ya señaló el overlap directo
con este caso.

**Gaps identificados.**

1. **BB9 sigue sin formalizarse como use-case reusable** (pendiente desde el grupo 2) — hoy son dos
   usos puntuales dentro de nodos del grafo, no un servicio de extracción invocable de forma genérica
   sobre cualquier documento.
2. **"Reportes en tiempo real" exige PERSISTIR los campos extraídos como datos estructurados
   consultables, no solo devolverlos en una respuesta de chat.** Ninguna tabla actual del dominio
   modela "metadata de contrato" — hace falta una entidad nueva (`contract_metadata` o similar) con
   columnas tipadas (fecha, monto, moneda, partes) y su propio endpoint/adapter de persistencia
   (BB25, nuevo).
3. **La capa de "reporte" es un problema de consulta ESTRUCTURADA, no de RAG.** "Reportes en tiempo
   real" (ej. "todos los contratos que vencen este trimestre", "monto total comprometido con el
   cliente X") son queries SQL agregadas sobre BB25, no preguntas semánticas sobre chunks — mismo
   patrón de "tercer intent"/consulta estructurada ya señalado en el caso 3 del grupo 4 y relevante
   también para el caso 7 de este mismo grupo.
4. Sin extracción de tablas en DOCX (ADR-020): si el monto/plazo vive en una tabla, la extracción parte
   de texto ya degradado.

**Conclusión.** Es el consumidor directo de BB9 (barato) combinado con una pieza de infraestructura
nueva y no trivial: persistencia estructurada + capa de reporting (BB25). Es la base de la que dependen
los casos 5 y, parcialmente, 1.

### Caso 5 — Alerta automática de contratos próximos a vencer o renovarse

- **Audiencia**: Interno · **Referencia**: [Ironclad](https://ironcladapp.com) · **Complejidad estimada: M/L**

**Qué cubre la plataforma hoy.** Nada de forma directa, pero el patrón de gaps es MUY similar al caso
4 del grupo 3 (detección de bloqueos + alerta a RRHH): ahí se estableció que no existe scheduler de
negocio ni `NotificationPort` (BB18). Acá la "señal" a detectar es mucho más simple que la heurística de
BB18 (no hace falta un motor de patrones: es una comparación de fecha contra "hoy + N días"), pero
sigue dependiendo de datos que hoy no existen en ningún lugar del dominio.

**Gaps identificados.**

1. **Depende 100% de BB25 (caso 4).** Sin fechas de vencimiento extraídas y PERSISTIDAS como dato
   estructurado, no hay nada contra qué comparar "hoy + N días" — no es un problema de RAG en absoluto
   una vez que el dato existe, es una query SQL simple (`WHERE fecha_vencimiento BETWEEN ...`).
2. **Falta un scheduler de negocio (BB26, nuevo) — DISTINTO de BB18 (grupo 3).** BB18 reacciona a
   PATRONES detectados en interacciones (heurística sobre eventos); este caso necesita una ejecución
   PERIÓDICA basada en tiempo (ej. "todos los días a las 8am, revisar contratos que vencen en 30
   días") — el worker `arq` actual no tiene ningún mecanismo de cron/tarea periódica (grep sin
   resultados de `cron_job`/`scheduler`). Es infraestructura de ejecución nueva, no la misma pieza que
   BB18.
3. **El canal de notificación SÍ es reutilizable en diseño de BB18** (ningún `NotificationPort` existe
   hoy; construirlo UNA vez sirve para este caso y para el caso 4 del grupo 3) — pero sigue siendo
   trabajo pendiente, no algo ya resuelto.

**Conclusión.** Combina una dependencia de datos (BB25, caso 4) con una pieza de infraestructura de
ejecución genuinamente nueva (BB26, scheduler) y reutiliza el hueco de notificación ya señalado en
BB18. Es más barato que el caso 4 del grupo 3 porque la SEÑAL es trivial (comparación de fechas, no
detección de patrones), pero no puede empezar antes que el caso 4 de este grupo.

### Caso 6 — Trazabilidad de por qué se aceptó o rechazó una cláusula en negociaciones anteriores con ese cliente

- **Audiencia**: Interno · **Referencia**: [GC AI](https://gc.ai) · **Complejidad estimada: XL**

**Qué cubre la plataforma hoy.** Muy poco, y lo poco que existe (ADR-021, soft-delete + versión
monotónica) NO alcanza tal como está expuesto hoy — ver el hallazgo transversal de la cabecera de este
documento. El "por qué" de una decisión de negociación normalmente NO vive en el texto final del
contrato, sino en la CORRESPONDENCIA de negociación (redlines, comentarios, emails, notas de reunión)
que rodea a cada versión — ese es el dato central que falta, no solo el historial de versiones del
documento.

**Gaps identificados.**

1. **El historial de versiones existe en la fila de Postgres pero es inalcanzable vía la aplicación
   hoy.** `RetrievalPort.semantic_search` excluye explícitamente `deleted_at IS NOT NULL`; ningún
   puerto expone "dame la versión N de este documento" ni "compará la versión N con la N-1". Construir
   esa lectura (BB27, nuevo) es trabajo real: un método de lectura por versión en
   `ChunkRepositoryPort` (hoy pure-write por diseño) + un endpoint/use-case de diff.
2. **El RAW del documento se sobreescribe en cada re-ingesta.** `IngestDocumentUseCase` sube a MinIO
   con clave determinística por `source_id` (no por versión), y no hay versionado de bucket
   configurado — el archivo original de una versión vieja puede perderse físicamente, no solo quedar
   "oculto". Resolverlo exige o (a) versionar la clave de MinIO (`{org_id}/{source_id}/v{N}/{filename}`)
   o (b) activar versionado nativo del bucket — decisión de infraestructura, parte de BB27.
3. **En OpenSearch, la versión anterior se borra FÍSICAMENTE** (`delete_by_term` en cada re-ingesta) —
   no hay ni soft-delete en el índice léxico. El diseño actual (D8, mantener el índice léxico
   consistente con la fuente de verdad) es correcto para el caso de uso que resuelve (evitar ruido de
   BM25 con docs viejos), pero es exactamente lo opuesto de lo que necesita este caso.
4. **Falta la CORRESPONDENCIA de negociación como fuente de datos.** No existe ningún `SourceType` de
   email/mensajería — un workaround viable sin cambios de código es exportar los hilos de negociación a
   PDF/texto y subirlos como `Source` tipo `manual`, pero eso pierde estructura (remitente, fecha,
   hilo) y requiere disciplina operativa, no es una integración real (BB28, nuevo, si se decide
   construir un tipo de fuente propio).
5. **Sin un concepto de "negociación" en el dominio que agrupe versiones + correspondencia + la
   decisión final por cláusula**, ni siquiera con BB27+BB28 resueltos habría un lugar donde escribir
   "esta cláusula se rechazó por este motivo" de forma estructurada y consultable — es una extracción
   nueva sobre contenido nuevo (reusa el patrón `generate_tool` de BB9, pero aplicado a comparar
   pares de versiones + su correspondencia, no a un solo documento).

**Conclusión.** Es el caso más caro de todo el grupo junto al 7. No es una limitación de RAG resoluble
con más chunks o mejor retrieval — es un modelo de dominio completo (negociación, versión, decisión
por cláusula) que hoy no existe, sumado a una fuente de datos (correspondencia) que la plataforma no
ingiere. Evaluar seriamente si corresponde a esta plataforma o a un CLM dedicado (el propio Ironclad,
la referencia del caso 1/3/4/5, ya resuelve esto de fábrica).

### Caso 7 — Registro de auditoría consultable en lenguaje natural: quién aprobó qué y cuándo

- **Audiencia**: Interno · **Referencia**: [InvGate (módulo de auditorías y compliance)](https://invgate.com/es) · **Complejidad estimada: XL**

**Qué cubre la plataforma hoy.** Nada, y por dos motivos independientes que hay que separar con
cuidado. (a) "Quién aprobó QUÉ" presupone que existe un WORKFLOW DE APROBACIÓN — una entidad con
estados (`pendiente/aprobado/rechazado`), un actor que aprueba y un objeto sobre el que se aprueba.
Ese workflow NO EXISTE en absoluto en el dominio actual. (b) Aun si existiera, "consultable en
lenguaje natural" sobre datos ESTRUCTURADOS (quién/qué/cuándo) es el mismo patrón de "tercer intent"
ya señalado en el caso 3 del grupo 4 y en el caso 4 de este grupo: una consulta NL que se traduce a
una query SQL/filtro, no una búsqueda semántica sobre chunks.

**Gaps identificados.**

1. **Falta el workflow de aprobación en sí (BB29, nuevo, el gap más grande del caso).** No hay ninguna
   entidad de dominio, tabla ni endpoint de aprobación/decisión sobre ningún recurso — construirlo es
   una pieza de producto completa (¿aprobación de qué? ¿cláusulas del caso 6? ¿contratos del caso 4?
   ¿accesos? Decisión de alcance previa).
2. **La observabilidad (OTel) NO es esto, otra vez** (mismo hallazgo que BB17 del grupo 3): las trazas
   de infraestructura están apagadas en dev y son efímeras, pensadas para diagnóstico de
   latencia/errores, no un registro de negocio por aprobación con retención auditable. Un registro de
   auditoría real es un dato NUEVO que hay que diseñar y persistir (BB30, nuevo) — emparentado con
   BB17 en el PATRÓN de infraestructura (evento de negocio persistido y consultable), pero sobre un
   dominio de datos completamente distinto (aprobaciones, no interacciones de onboarding).
3. **El componente de lenguaje natural es la parte barata.** Una vez que BB29+BB30 existen como tablas
   consultables, el "tercer intent" de `query_analyzer` (extender de `{"query", "validate"}` a algo
   como `{"query", "validate", "structured_lookup"}`) que traduzca la pregunta a un filtro SQL es una
   extensión acotada, análoga en espíritu a BB19 (grupo 3) pero mucho más barata porque no relaja el
   grounding — solo cambia la fuente de datos de chunks a una tabla.
4. **Riesgo de alcance de producto, igual que el riesgo de SLA (grupo 1) y el lead-scoring (grupo 2).**
   "Quién aprobó qué y cuándo" es, en la práctica, la responsabilidad de un sistema de gestión de
   aprobaciones/compliance dedicado (el propio InvGate, referencia del caso) — evaluar si construir un
   workflow de aprobación desde cero en `mobeats-kb` es la decisión correcta antes de invertir.

**Conclusión.** El costo real NO está en "lenguaje natural sobre datos estructurados" (barato, patrón
ya conocido) sino en que el DATO NI SIQUIERA EXISTE: hay que construir un workflow de aprobación de
negocio completo antes de poder auditarlo. Es, junto al caso 6, el caso más alejado del núcleo RAG de
todo el relevamiento hasta ahora.

---

## 3. Building blocks compartidos (continúa la numeración de los grupos 1-4 — BB1-BB22 no se repiten)

| # | Building block | Qué implica | Lo necesitan |
| --- | --- | --- | --- |
| BB23 | Escaneo/clasificación batch a escala de corpus completo | Aplicar una extracción/clasificación estructurada (`generate_tool`) DOCUMENTO POR DOCUMENTO sobre TODO el corpus relevante (no top-k), persistiendo el resultado en una tabla consultable — combina BB7 (cross-project) + el modo documento-completo de BB8 (grupo 2, aún inexistente) aplicado N veces, pero es una capacidad DISTINTA de ambas: ninguna resuelve "cobertura exhaustiva" por sí sola | Caso 1 (la pregunta de ejemplo, variante exhaustiva) |
| BB24 | Chunking/citación consciente de estructura legal | El chunking actual (512 tokens/10% overlap por conteo de palabras) no respeta cláusulas/artículos/secciones numeradas; "cita exacta" en sentido legal exige anclar la respuesta a una unidad estructural, no a un chunk arbitrario | Caso 1 (bloqueante para la promesa de "cita exacta"); Caso 2 (mejora de calidad, no bloqueante) |
| BB25 | Entidad de metadata de contrato persistida + capa de reporting | Tabla nueva (`contract_metadata` o similar) con campos tipados (fechas, partes, contraparte, monto, moneda, tipo) poblada por BB9 + un endpoint/query de agregación — "reportes en tiempo real" es una consulta SQL estructurada, no una respuesta de chat | Caso 4; precondición del Caso 5 |
| BB26 | Scheduler de negocio (ejecución periódica) | El worker `arq` actual no tiene cron/tarea periódica; se necesita una ejecución basada en TIEMPO (ej. diaria) que compare fechas de BB25 contra "hoy + N días" — DISTINTO de BB18 (grupo 3), que reacciona a patrones en interacciones, no al calendario | Caso 5 |
| BB27 | Historial de versiones de documento consultable lado a lado | Hoy el soft-delete de ADR-021 preserva la FILA en Postgres pero ningún puerto la expone, el RAW en MinIO se sobreescribe (sin versionado de bucket) y OpenSearch borra físicamente la versión anterior — construir esto exige: método de lectura por versión en `ChunkRepositoryPort`, decisión de versionado de la clave/bucket en MinIO, y un use-case de diff entre versiones | Caso 6 |
| BB28 | Conector/tipo de fuente de correspondencia de negociación | Sin `SourceType` de email/mensajería; la "razón" de una decisión de cláusula vive típicamente en correspondencia (redlines, emails, notas), no en el contrato final — workaround sin código (exportar a PDF/texto como `Source` tipo `manual`) pierde estructura de remitente/fecha/hilo | Caso 6 |
| BB29 | Workflow de aprobación (entidad + estados + actor) | No existe NINGUNA entidad de aprobación/decisión en el dominio actual — es dominio de negocio greenfield total, con una decisión de alcance previa (¿aprobación de qué recurso?) | Caso 7 |
| BB30 | Log de auditoría de negocio persistido y consultable en NL | Emparentado en PATRÓN con BB17 (grupo 3: evento de negocio nuevo, no OTel) pero sobre un dominio de datos distinto (aprobaciones); la parte de lenguaje natural reutiliza el patrón de "tercer intent" ya señalado en el caso 3 del grupo 4 | Caso 7 |

**Building blocks de los grupos 1-4 reutilizados o extendidos (sin re-derivar su diseño):**

- **BB7** (grupo 2, retrieval cross-project) — precondición de la variante exhaustiva del Caso 1 y del
  Caso 3(b); este grupo es el primero en pedir explícitamente la segunda mitad de la pregunta de RBAC
  que BB7 dejó abierta ("¿READ en cada proyecto o un alcance/rol agregado?") para una audiencia
  INTERNA (legal), no solo para retrieval de bajo riesgo.
- **BB8** (grupo 2, procesamiento de documento completo) — insumo de BB23; sigue bloqueado por el
  mismo gap ya señalado (`ChunkRepositoryPort` pure-write, sin método de lectura completa por fuente).
- **BB9** (grupo 2, extracción estructurada reusable) — consumidor directo: Caso 4 (y, de forma
  derivada, Casos 1, 6 y 7). Sigue sin formalizarse como use-case genérico; este grupo es el tercero
  que lo necesita (grupo 2 caso 3, este grupo casos 4/6/7) — refuerza que conviene resolverlo una vez.
- **BB12** (grupo 3, ámbito de contenido a nivel de organización) — mismo workaround ("Normativa como
  Project") para el Caso 2 que RRHH usó para su caso 1.
- **BB15** (grupo 3, rol de trabajo/persona) — necesario para modelar "legal" como atributo estable de
  la persona en el Caso 3(b), distinto del `Role` de RBAC.
- **BB17/BB18** (grupo 3, historial de interacciones + motor de detección/notificación) — BB18 aporta
  el precedente conceptual de "falta canal de notificación" para el Caso 5, pero su motor de detección
  por PATRONES no es reutilizable tal cual (Caso 5 necesita comparación de fechas, no heurística);
  BB17 es el precedente de PATRÓN de infraestructura para BB30 (evento de negocio persistido), no el
  mismo dato.
- **BB20** (grupo 4, RLS de defensa en profundidad por `project_id`) — relevante como refuerzo si se
  materializa el Caso 3(b) (rol legal org-wide): ampliar el radio de acceso de un rol aumenta el costo
  de un bug de aplicación, mismo cálculo de riesgo que motivó BB20 en el grupo 4.

---

## 4. Orden recomendado de avance

| Orden | Qué | Por qué |
| --- | --- | --- |
| 1 | **Caso 3, variante (a) — legal como miembro de proyecto** | Cero building blocks nuevos; es literalmente el flujo de membership existente aplicado a una persona del equipo legal — mejor punto de entrada del grupo |
| 2 | **Caso 2 — base normativa ISO 27001** | Mismo workaround ya validado (BB12, grupo 3); sin bloqueos, S/M |
| 3 | **BB9 — formalizar extracción estructurada reusable** | Pendiente desde el grupo 2, ahora reclamado por TRES casos de este grupo (4, 6, 7) — el mayor apalancamiento cruzado de todo el relevamiento hasta ahora para esta pieza |
| 4 | **BB25 — metadata de contrato + reporting** | Consumidor directo de BB9; desbloquea el Caso 4 |
| 5 | **Caso 4 — extracción de fechas/partes/montos con reportes** | Incremental sobre BB9 + BB25 |
| 6 | **BB26 — scheduler de negocio + reuso de canal de notificación (BB18)** | Desbloquea el Caso 5; evaluar junto con el caso 4 del grupo 3 si conviene construir el `NotificationPort` UNA vez para ambos |
| 7 | **Caso 5 — alertas de vencimiento** | Incremental sobre BB25 + BB26 |
| 8 | **BB24 — chunking/citación consciente de estructura legal** | Mejora transversal de calidad para los casos 1 y 2; no bloqueante, pero recomendable antes de prometer "cita exacta" en producción |
| 9 | **BB23 + BB7 — escaneo batch de corpus completo** | Desbloquea la variante exhaustiva del Caso 1 (la pregunta de ejemplo); depende de resolver primero la decisión de RBAC agregado que BB7 dejó abierta |
| 10 | **Caso 3, variante (b) — rol legal org-wide** | Depende de BB7 (decisión de RBAC agregado) + BB15; evaluar como decisión de producto/seguridad explícita, no solo técnica |
| 11 | **BB27 + BB28 — historial de versiones + fuente de correspondencia** | Precondición del Caso 6; evaluar PRIMERO si corresponde a esta plataforma o a un CLM dedicado antes de invertir en versionado de MinIO/OpenSearch |
| 12 | **Caso 6 — trazabilidad de negociación** | El más caro del grupo; requiere BB27 + BB28 + un modelo de dominio de negociación que hoy no existe en ningún nivel |
| 13 | **BB29 + BB30 — workflow de aprobación + audit log de negocio** | Precondición del Caso 7; evaluar PRIMERO si "aprobaciones" es responsabilidad de esta plataforma o de un sistema de compliance dedicado (InvGate, la propia referencia del caso) |
| 14 | **Caso 7 — registro de auditoría en lenguaje natural** | El componente NL es barato una vez que BB29+BB30 existen — pero esos dos building blocks son dominio de negocio completo, no una extensión de RAG |

---

## 5. Riesgos y decisiones de producto

- **Este grupo es el primero del relevamiento donde el gap dominante NO es "falta un conector" sino
  "falta un modelo de dominio de negocio completo".** Los casos 6 y 7 no se resuelven con mejor
  retrieval, más chunks ni un conector nuevo — necesitan una entidad de negociación (caso 6) y un
  workflow de aprobación (caso 7) que hoy no existen en NINGÚN nivel del dominio actual. Evaluar
  seriamente, antes de invertir, si estos dos casos corresponden a `mobeats-kb` o a un CLM dedicado
  (el propio Ironclad, referencia de 4 de los 7 casos de este grupo, ya resuelve esto de fábrica) —
  mismo patrón de "pregunta de pertinencia de plataforma" que el riesgo de SLA (grupo 1) y el
  lead-scoring (grupo 2), pero acá con dos casos de siete, no uno.
- **El historial de versiones es más frágil de lo que sugiere ADR-021.** El hallazgo transversal de la
  cabecera (Postgres preserva la fila pero ningún puerto la lee; MinIO sobreescribe el RAW sin
  versionado de bucket; OpenSearch borra físicamente la versión anterior) es un riesgo de producto
  concreto si alguien asume — por la existencia de ADR-021 — que "el historial ya está resuelto".
  Cualquier propuesta del Caso 6 debe partir de este hallazgo, no de la lectura superficial del ADR.
- **La distinción "top-k vs. exhaustivo" (Caso 1) es una decisión de expectativas de producto, no un
  detalle técnico.** El propio relevamiento eligió como ejemplo ilustrativo una pregunta ("¿qué
  clientes tienen cláusula de X?") que el motor RAG actual NO puede responder con garantías, por más
  que se resuelva BB7. Comunicar esta brecha antes de prometer el caso "tal cual" está redactado es
  crítico — mismo tipo de riesgo de expectativa ya señalado para `confidence` en el grupo 2 (caso 2),
  pero acá sobre la capacidad de RECALL, no de faithfulness.
- **"Cita exacta" tiene una interpretación legal más estricta que la citación actual del producto.**
  `{source_url, chunk_index}` es suficiente para trazabilidad general, pero un equipo legal
  razonablemente espera un ancla a nivel de cláusula/párrafo — sobrepromocionar la citación actual
  como "exacta" ante un uso legal es un riesgo de credibilidad del producto frente a esa audiencia
  específica, más exigente que las audiencias de los grupos 1-4.
- **Datos más sensibles que en cualquier grupo anterior.** Los contratos contienen pricing, cláusulas
  de penalización y términos legales — de exposición similar o mayor a los datos comerciales del
  grupo 2 (pricing negociado) y a los datos de implementación del grupo 4 (carpeta de cliente). El
  Caso 3(b) (rol legal org-wide) amplifica el radio de exposición de un bug de RBAC porque, por
  definición, ese rol vería contratos de MÚLTIPLES clientes a la vez — el mismo cálculo de riesgo que
  motivó BB20 en el grupo 4, pero acá aplicado a una audiencia interna con alcance ampliado en vez de
  una audiencia externa nueva.
- **BB9 (extracción estructurada reusable) acumula la mayor deuda cruzada de todo el relevamiento.**
  Pendiente desde el grupo 2 (caso 3, Go/No-Go), reclamado ahora por tres casos de este grupo (4, 6,
  7). Es la pieza de mayor apalancamiento para priorizar antes de diseñar cualquier propuesta de este
  grupo que dependa de extracción.
- **Documentación de arquitectura desactualizada** (heredado de los grupos 1-4): re-verificar
  `estado-actual.md` antes de diseñar cualquier propuesta de este grupo.

---

## 6. Estado del desglose

Sección de trabajo para registrar el avance del análisis fino por caso.

| Caso | Desglose detallado | Propuesta SDD | Notas |
| --- | --- | --- | --- |
| 1 — Búsqueda con cita exacta | Pendiente | — | Variante simple ≈ gratis; variante exhaustiva del ejemplo bloqueada por BB7+BB23+BB24 |
| 2 — Base normativa ISO 27001 | Pendiente | — | Candidato de entrada; mismo workaround que RRHH (BB12) |
| 3 — Carpeta de cliente (interno) | Pendiente | — | Variante (a) casi gratis; variante (b) org-wide bloqueada por BB7 (RBAC agregado) + BB15 |
| 4 — Extracción estructurada + reportes | Pendiente | — | BB9 (extracción) + BB25 (persistencia/reporting) nuevo |
| 5 — Alertas de vencimiento | Pendiente | — | Depende de BB25; requiere BB26 (scheduler, distinto de BB18) |
| 6 — Trazabilidad de negociación | Pendiente | — | El más caro; evaluar pertinencia de plataforma (¿CLM dedicado?) antes de invertir |
| 7 — Auditoría en lenguaje natural | Pendiente | — | El dato (workflow de aprobación, BB29) no existe; evaluar pertinencia de plataforma primero |
