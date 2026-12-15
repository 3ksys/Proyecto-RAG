# 02 — Comercial, preventa y marketing

> **Documento histórico.** Los casos de uso vigentes están en
> [`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md`](../../requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md); ver [`README.md`](README.md).

> Análisis detallado del **Grupo 2 — Comercial, preventa y marketing** del relevamiento
> [casos-de-uso-rag-empresas.md](./casos-de-uso-rag-empresas.md), contrastado contra las capacidades
> reales de la plataforma. Continúa el análisis del
> [grupo 1](./01-soporte-tecnico-atencion-cliente.md) — reutiliza su línea base y sus building
> blocks BB1-BB5 sin re-derivarlos.
>
> - **Fecha de análisis**: 2026-08-04
> - **Release analizada**: v0.11.0 (rama `dev`)
> - **Método**: exploración SDD (`sdd/casos-uso-comercial/explore`) leyendo código, ADRs, PRD y
>   CHANGELOG. Los gaps de integraciones (CRM, calendario, canal de leads) se confirmaron por
>   ausencia en el código (grep sin resultados relevantes), no por documentación explícita.
> - **Advertencia heredada del grupo 1**: `docs/architecture/estado-actual.md` (2026-06-11) sigue
>   desactualizado respecto al CHANGELOG (0.11.0, 2026-07-29).

---

## 1. Línea base reutilizada del grupo 1 (spot-check, no re-derivada)

Verificado de nuevo puntualmente — sigue vigente:

| Capacidad | Estado | Evidencia |
| --- | --- | --- |
| `/query` devuelve `confidence` (heurística RRF) y `sources` por respuesta | ✅ Confirmado end-to-end | `api/schemas/query.py`, `api/routers/query.py`, `rag/nodes/generator.py`, ADR-029 |
| `/query` acepta UN solo `project_id` (no cross-project) | ✅ Confirmado — `QueryRequest.project_id: str`, `RetrievalPort.semantic_search(query_vector, project_id, top_k)` | `api/schemas/query.py`, `ports/retrieval_port.py` |
| `/documents/generate` es contrato 202 sin implementación real | ✅ Confirmado — `GenerateDocumentUseCase.execute` es literalmente `pass`; el job `generate_document_stub` solo loguea y devuelve `{"status": "stub_accepted", "deferred_to": "B5"}` | `application/use_cases/generate_document.py`, `infrastructure/adapters/queue/worker_settings.py` |
| Fuentes soportadas: `google_drive, openproject, transcript, video, manual` (sin CRM, sin ticketing) | ✅ Confirmado | `domain/value_objects/enums.py`, `api/schemas/source_config.py` |
| RBAC 100% interno (`claims.project_ids` + rol por proyecto) | ✅ Confirmado | `application/services/rbac.py` |

---

## 2. Análisis caso por caso

### Caso 1 — Responder RFPs y cuestionarios técnicos reutilizando propuestas anteriores, fichas de producto y casos de éxito

- **Audiencia**: Interno · **Referencia**: [Loopio](https://www.loopio.com) · **Complejidad estimada: L**

**Qué cubre la plataforma hoy.** El pipeline de retrieval + grounding + citas (idéntico al usado en
grupo 1 caso 1) ya resuelve "buscar en propuestas/fichas anteriores y responder con fuente citada",
siempre que esas propuestas/fichas estén ingeridas como `Source` dentro de un `Project`.

**Gaps identificados.**

1. **Generación real de documentos no existe.** `/documents/generate` es un contrato 202 vacío
   (`GenerateDocumentUseCase.execute` → `pass`); el job worker (`generate_document_stub`) es un
   stub que ni siquiera llama al LLM. El PRD §5.3/§11.2 solo define 4 tipos de documento
   (`functional_spec`, `meeting_summary`, `test_cases`, `module_overview`) — ninguno modela
   "respuesta de RFP" o "propuesta comercial". Construir esto es la pieza central (BB6).
2. **"Propuestas anteriores" en plural cruza proyectos.** Igual que el gap ya señalado en grupo 1
   caso 1: `/query` y `RetrievalPort.semantic_search` solo aceptan UN `project_id` por request.
   Responder un RFP reutilizando el historial completo de propuestas implica retrieval
   cross-project, que no existe (BB7).
3. **Cuestionario = N preguntas, no 1.** El pipeline responde una pregunta a la vez; iterar
   `/query` N veces es viable técnicamente, pero no hay ensamblado del resultado en un documento
   formateado — depende de BB6.
4. **Metadata de "caso de éxito"/"ficha de producto"** no existe como tipo estructurado; hoy solo
   hay metadata genérica de chunk (`source_type/source_url/chunk_index/language` — nota: `author`
   figura en el PRD pero NO está implementado, ver corrección en [06](./06-desarrollo-it.md)).

**Conclusión.** No es un caso "gratis" como el grupo 1 caso 1: aunque el retrieval reutiliza el
mismo motor, el ENTREGABLE (documento de respuesta a RFP) exige BB6 (pipeline de generación real,
inexistente hoy) y BB7 (cross-project).

### Caso 2 — Nivel de confianza visible en cada respuesta generada para un RFP, con la fuente citada

- **Audiencia**: Interno · **Referencia**: [Arphie](https://www.arphie.ai) · **Complejidad estimada: S**

**Qué cubre la plataforma hoy.** Prácticamente TODO ya existe. `QueryResponse.confidence`
(`float | None`, heurística RRF, ADR-029) y `QueryResponse.sources` (`[{source_url, chunk_index}]`)
se devuelven en cada respuesta de `/query` hoy mismo (`api/schemas/query.py`,
`rag/nodes/generator.py`, `rag/nodes/reranker.py`). El grounding estricto
(`_GROUNDING_SYSTEM_PROMPT` en `generator.py`) obliga a citar la fuente y a declarar
explícitamente cuando no hay contexto suficiente.

**Gaps identificados.**

1. **Es un dato de retrieval, no de faithfulness.** ADR-029 es explícito:
   `confidence = min(1.0, top1_rrf / NORM)` refleja "qué tan bien rankeó el reranker", NO una
   garantía de que la respuesta generada sea fiel al contexto (eso es RAGAS offline, fuera del hot
   path). Riesgo de expectativa de producto: si el equipo comercial espera un score de "verdad
   objetiva" en vez de "calidad del retrieval", hay que comunicarlo bien.
2. **Solo existe para preguntas sueltas vía `/query`.** Si el flujo de RFP se materializa como un
   documento generado (caso 1 / BB6), falta decidir cómo se propaga/visualiza el `confidence`
   POR RESPUESTA dentro de ese documento — hoy no hay ese mapeo.
3. No se verificó si el frontend (`MessageBubble.tsx` y afines) renderiza `confidence`
   visualmente — pendiente de confirmar en la propuesta si aplica a este caso vía chat.

**Conclusión.** Es el caso MÁS CERCANO a "ya resuelto" de todo el grupo. Si el canal es `/query`
tal cual, es prácticamente un caso de verificación + comunicación de producto, no de desarrollo.
Si depende del documento generado del caso 1, sube a M.

### Caso 3 — Asistente "Go/No-Go": resume alcance y marca riesgos comparando con proyectos similares

- **Audiencia**: Interno · **Referencia**: [Arphie](https://www.arphie.ai) · **Complejidad estimada: XL**

**Qué cubre la plataforma hoy.** Nada de forma directa. La infraestructura reusable existe en
piezas sueltas: `LLMPort.generate_tool` (salida estructurada vía tool-use, ya usado por
`query_analyzer` y `validator`) es precedente directo para extraer campos estructurados de un RFP
nuevo (alcance, tecnologías, tamaño).

**Gaps identificados.**

1. **"Resume alcance"** de un RFP nuevo (100+ páginas típicamente) es el MISMO problema que el
   caso 4: resumir el documento COMPLETO, no top-k chunks de una pregunta (BB8).
2. **"Comparar con proyectos similares"** no existe en ningún nivel: hoy la similitud es a nivel
   CHUNK (cosine similarity), no a nivel PROYECTO. No hay embedding/resumen agregado por `Project`
   ni mecanismo de "buscar proyectos parecidos a este RFP".
3. **No hay modelo de "resultado" de un proyecto pasado.** `Project` (dominio) solo tiene
   `name/description/created_at` — no hay campo de outcome, riesgos materializados, o éxito/fracaso
   que alimente una comparación de riesgo.
4. Depende de BB7 (cross-project) para poder comparar contra CUALQUIER proyecto histórico, no solo
   el actual.

**Conclusión.** Es el caso más caro del grupo junto al 6: combina BB7 + BB8 + una extracción
estructurada nueva (BB9) + un modelo de dominio que hoy no existe (outcomes de proyecto). Requiere
que los casos 1 y 4 (o sus building blocks) estén resueltos primero.

### Caso 4 — Resumen automático de RFPs largos (100+ páginas) antes de que el equipo arranque a responder

- **Audiencia**: Interno · **Referencia**: [Arphie](https://www.arphie.ai) · **Complejidad estimada: M/L**

**Qué cubre la plataforma hoy.** Más de lo esperado en la INGESTA: `PDFParser` (pypdf) no tiene
límite de páginas en código (`infrastructure/parsers/pdf_parser.py` — concatena todas las páginas
sin cap), y el `job_timeout` del worker arq es de 1800s (30 min) con headroom explícito para
ingesta de documentos grandes (`worker_settings.py`). Ingerir un PDF de 100+ páginas es plausible
hoy sin cambios. La generación LLM grounded (`generator.py`, `LLMPort.generate_with_usage`) también
existe y es barata de reusar para "resumir un texto dado".

**Gaps identificados.**

1. **El RAG actual NO tiene modo "documento completo".** `RetrievalPort.semantic_search` es
   top-k por similitud a una QUERY — nunca "todos los chunks de esta fuente en orden". Peor:
   `ChunkRepositoryPort` está deliberadamente diseñado "pure-write" (decisión D-retrieval citada en
   el docstring de `ports/retrieval_port.py`) — NO existe un método para leer todos los chunks de un
   `source_id` ordenados por `chunk_index`. Sin eso no hay map-reduce posible sobre el documento
   entero (BB8: hay que agregar el método de lectura + un nodo/use-case de resumen map-reduce).
2. **`query_analyzer` solo clasifica `{"query", "validate"}`** — no existe intent
   "summarize_document" ni la noción de "documento objetivo" distinta de "proyecto completo"
   (`rag/nodes/query_analyzer.py`).
3. **Sin OCR** (deuda ya conocida del CHANGELOG, heredada del grupo 1): un RFP escaneado sin capa
   de texto no se puede resumir en absoluto — `PDFParser.parse` devuelve `""` y el `Source` queda
   `failed`.

**Conclusión.** Es el caso más autocontenido del grupo: no depende de integraciones externas (CRM,
canal), solo de BB8 (modo documento-completo), que es una extensión acotada del grafo RAG existente.
Buen candidato de entrada al grupo.

### Caso 5 — Calificación automática de leads entrantes, con respuesta y agenda de reunión en minutos

- **Audiencia**: Interno · **Referencia**: [Digital Metrics (Argentina)](https://digitalmetrics.com.ar/inteligencia-artificial-empresas/) · **Complejidad estimada: XL**

**Qué cubre la plataforma hoy.** Prácticamente nada del núcleo RAG aplica de forma directa. Es el
caso MÁS ALEJADO del producto de todo el grupo — análogo al caso 5 del grupo 1 (riesgo de
incumplimiento de SLA): "el problema no es de RAG".

**Gaps identificados.**

1. **Sin canal de captura de leads** (formulario web, email, WhatsApp Business) — grep sin
   resultados relevantes para CRM/lead/calendar en `apps/backend/src`. Mismo tipo de gap que BB3
   del grupo 1 (conectores externos + auth de servicio), pero ahora del lado de ENTRADA de datos,
   no de consulta.
2. **No hay motor de scoring de leads** (reglas o modelo) ni entidad `Lead` en el dominio
   (`domain/entities/` solo tiene `User, Project, Organization, ProjectRole, Chunk, Source`).
3. **Sin integración de calendario/agenda** (Google Calendar, Calendly) — cero trazas en el código.
4. Depende del mismo gap transversal de autenticación de servicio headless que el grupo 1 (BB3):
   el auth actual es OIDC humano interactivo (ADR-018/032).

**Conclusión.** No es una extensión del RAG — es un producto de automatización comercial distinto
(scoring + canal + calendario) donde el RAG, si aparece, sería un componente periférico (por
ejemplo, enriquecer la respuesta automática con contenido de la base de conocimiento). Requiere una
decisión de producto explícita antes de invertir: ¿le corresponde a esta plataforma, o a una
herramienta de marketing automation dedicada?

### Caso 6 — Preparación de reuniones comerciales cruzando historial de CRM con propuestas anteriores a esa cuenta

- **Audiencia**: Interno · **Referencia**: [Glean (vertical Professional Services)](https://www.glean.com) · **Complejidad estimada: XL**

**Qué cubre la plataforma hoy.** La mitad "propuestas anteriores a esa cuenta" es RAG puro —
mismo patrón que el caso 1 — SI existiera un modelo de "cuenta de cliente" que agrupe los
`Project`/propuestas de un mismo cliente. Hoy `Organization`/`Project` representan tenants
INTERNOS de Tekiio (mismo hallazgo que BB1/caso 6 del grupo 1, no una cuenta de cliente externo).

**Gaps identificados.**

1. **Integración CRM: cero trazas.** Ningún `SourceType` de CRM, ningún `*Config` en
   `api/schemas/source_config.py` (los 5 tipos son `google_drive, openproject, transcript, video,
   manual`), ningún ADR de HubSpot/Salesforce/Pipedrive. Confirmado por ausencia total en grep.
   Requiere un `SourceType` nuevo + adapter con su propio modelo de auth (BB10).
2. **Cruzar CRM (datos estructurados: deals, contactos, notas) con propuestas (texto no
   estructurado)** es un tipo de fusión de datos que el RAG actual no maneja — hoy todo el pipeline
   opera sobre chunks de texto homogéneos.
3. **Modelo de "cuenta de cliente"** que agrupe N `Project`/propuestas — el MISMO gap que BB1 del
   grupo 1 (ahí para historial conversacional; aquí para historial comercial). Si se llega a
   diseñar, conviene resolverlo UNA vez para ambos grupos.
4. Depende de BB7 (cross-project) para "propuestas anteriores" en plural.

**Conclusión.** El caso más caro del grupo junto al 3: combina BB1 (reinterpretado como "cuenta"),
BB7 y BB10 (CRM, sin ningún precedente en código). Bloqueado por una decisión de producto previa
(¿qué CRM?) antes de que tenga sentido diseñar, igual que el caso 3 del grupo 1 con el ticketing.

---

## 3. Building blocks compartidos (continúa la numeración del grupo 1 — BB1-BB5 no se repiten)

| # | Building block | Qué implica | Lo necesitan |
| --- | --- | --- | --- |
| BB6 | Pipeline REAL de generación de documentos | Implementar `GenerateDocumentUseCase` + el job worker detrás de `/documents/generate` (hoy 100% stub); ampliar el catálogo de templates del PRD §5.3 más allá de `functional_spec/meeting_summary/test_cases/module_overview` | Casos 1, 2 (parcial); también cierra deuda del grupo 1 caso 7 (resumen de historial) — mismo contrato |
| BB7 | Retrieval cross-project | `/query` y `RetrievalPort.semantic_search` hoy aceptan UN `project_id`; "propuestas anteriores"/"proyectos similares" en plural requieren consultar N proyectos por request, con la validación RBAC correspondiente (el caller debe tener READ en TODOS los `project_id` solicitados, no solo uno) | Casos 1, 3, 6; MISMO gap ya señalado (sin resolver) en grupo 1 caso 1 |
| BB8 | Procesamiento de documento COMPLETO (no top-k) | Nuevo método de lectura en `ChunkRepositoryPort` (hoy deliberadamente pure-write) para obtener TODOS los chunks de un `source_id` ordenados por `chunk_index`, + un nodo/use-case de resumen map-reduce sobre esa secuencia completa | Casos 3, 4 |
| BB9 | Extracción estructurada reusable | Formalizar un use-case de extracción de campos (alcance, riesgos, fechas, montos) sobre `LLMPort.generate_tool` (ya existe como precedente en `query_analyzer`/`validator`, pero no como use-case genérico reusable) | Caso 3; overlap directo con el caso de "extracción de fechas/partes/montos" del grupo 5 (Legal) del relevamiento |
| BB10 | Integración CRM | Nuevo `SourceType` + adapter (HubSpot/Salesforce/Pipedrive — decisión de producto pendiente) con su propio modelo de auth; fusión de datos estructurados (deals/contactos) con datos no estructurados (chunks) | Caso 6 |
| BB11 | Canal de leads entrantes + scoring + calendario | Conector de captura (formulario/WhatsApp/email) + motor de reglas/scoring + integración de agenda (Google Calendar/Calendly); mayormente ORTOGONAL al RAG, análogo al motor de riesgo de SLA del grupo 1 caso 5 | Caso 5 |

**Building blocks del grupo 1 reutilizados sin cambios:**

- **BB1** (conversación/cuenta de cliente) — si se diseña, conviene fusionar su modelo de "cuenta"
  con el de BB10/caso 6 (misma necesidad: agrupar historial de un cliente externo, sea
  conversacional o comercial).
- **BB3** (conectores de canal + auth de servicio headless) — precondición de BB11 (caso 5).

---

## 4. Orden recomendado de avance

| Orden | Qué | Por qué |
| --- | --- | --- |
| 1 | **Caso 2** | Ya casi resuelto (S) — mayormente verificación end-to-end + decisión de cómo comunicar que `confidence` es señal de retrieval, no de faithfulness |
| 2 | **BB7 — retrieval cross-project** | Transversal: lo necesitan 3 de los 6 casos de este grupo Y sigue sin resolver del grupo 1 caso 1; conviene diseñarlo UNA vez con la validación RBAC correcta (no bolted-on) |
| 3 | **BB6 — pipeline real de generación de documentos** | Bloquea el caso 1 de este grupo Y el caso 7 del grupo 1 (mismo contrato `/documents/generate`, hoy stub en ambos); es la pieza de infraestructura de mayor apalancamiento |
| 4 | **Caso 1** | Incremental una vez resueltos BB6 + BB7 |
| 5 | **BB8 — resumen de documento completo** | Autocontenido, no depende de integraciones externas; extensión acotada del grafo RAG existente |
| 6 | **Caso 4** | Incremental una vez resuelto BB8; candidato de bajo riesgo relativo dentro del grupo |
| 7 | **BB9 — extracción estructurada reusable** | Barato (ya existe `generate_tool` como precedente); formalizarlo como use-case reusable antes del caso 3 |
| 8 | **Caso 3 (Go/No-Go)** | El más caro de los casos "RAG-adyacentes": depende de BB7+BB8+BB9 y de un modelo de dominio nuevo (outcomes de proyecto) |
| 9 | **BB10 — integración CRM** | Requiere primero una decisión de producto (¿qué CRM?), igual que la decisión de ticketing del grupo 1 caso 3 — evaluar como spike técnico dedicado antes de diseñar |
| 10 | **Caso 6** | Solo tiene sentido una vez resueltos BB10 + BB7 + el modelo de "cuenta" (fusionado con BB1 si ya existe) |
| 11 | **BB11 + Caso 5** | Evaluar PRIMERO si es responsabilidad de esta plataforma o de una herramienta de marketing automation separada — es el caso más alejado del RAG de todo el grupo |

---

## 5. Riesgos y decisiones de producto

- **`confidence` es una señal de retrieval, no de faithfulness (ADR-029).** Si el equipo comercial
  o legal interpreta "nivel de confianza visible" como una garantía de exactitud del contenido de
  la respuesta de RFP, hay una brecha de expectativas que debe comunicarse antes de exponer el
  caso 2 a usuarios de negocio.
- **BB7 (cross-project) tiene implicancia de seguridad, no solo de producto.** Hoy el RBAC valida
  membership proyecto-por-proyecto (`RbacService.authorize`); habilitar retrieval multi-proyecto
  exige decidir explícitamente si el caller debe tener READ en CADA proyecto consultado o si se
  introduce un rol/alcance agregado — no es un cambio de firma de método trivial.
- **Datos comercialmente sensibles.** A diferencia de tickets de soporte internos (grupo 1),
  "propuestas anteriores" y datos de CRM incluyen pricing negociado e información de cuentas de
  clientes — el radio de exposición de un bug de aislamiento (RLS/RBAC) es mayor en este grupo que
  en el grupo 1.
- **BB6 y el caso 7 del grupo 1 comparten el MISMO contrato `/documents/generate`.** Cualquier
  propuesta de BB6 debe coordinarse explícitamente con el roadmap del grupo 1 para no duplicar
  diseño — es la pieza de mayor apalancamiento cruzado entre ambos grupos.
- **Caso 5 (leads) y BB10/caso 6 (CRM) son decisiones de alcance de producto, no solo técnicas.**
  Mismo patrón que el caso 5 del grupo 1 (SLA): antes de invertir, decidir si scoring de leads y
  fusión con CRM son responsabilidad de esta plataforma o de herramientas de marketing/ventas
  dedicadas (HubSpot/Salesforce ya traen IA propia para esto).
- **Documentación de arquitectura desactualizada** (heredado del grupo 1): re-verificar
  `estado-actual.md` antes de diseñar cualquier propuesta de este grupo.

---

## 6. Estado del desglose

Sección de trabajo para registrar el avance del análisis fino por caso.

| Caso | Desglose detallado | Propuesta SDD | Notas |
| --- | --- | --- | --- |
| 1 — Respuesta de RFPs | Pendiente | — | Bloqueado por BB6 + BB7 |
| 2 — Confianza visible | Pendiente | — | Candidato a cierre casi inmediato (S) |
| 3 — Go/No-Go | Pendiente | — | Bloqueado por BB7 + BB8 + BB9 + modelo de outcomes |
| 4 — Resumen de RFPs largos | Pendiente | — | Bloqueado por BB8; autocontenido |
| 5 — Calificación de leads | Pendiente | — | Evaluar pertinencia de producto primero |
| 6 — Prep. reuniones con CRM | Pendiente | — | Bloqueado por BB10 + BB7 + modelo de cuenta |
