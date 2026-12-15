# 06 — Desarrollo e IT

> **Documento histórico.** Los casos de uso vigentes están en
> [`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md`](../../requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md); ver [`README.md`](README.md).

> Análisis detallado del **Grupo 6 — Desarrollo e IT** (grupo FINAL) del relevamiento
> [casos-de-uso-rag-empresas.md](./casos-de-uso-rag-empresas.md), contrastado contra las capacidades
> reales de la plataforma. Continúa el análisis de los grupos
> [1](./01-soporte-tecnico-atencion-cliente.md), [2](./02-comercial-preventa-marketing.md),
> [3](./03-onboarding-rrhh.md), [4](./04-onboarding-cliente-implementacion.md) y
> [5](./05-legal-compliance.md) — reutiliza su línea base y sus building blocks BB1-BB30 sin
> re-derivarlos. Este documento CIERRA el relevamiento: incluye también el mapeo de las 4
> "funcionalidades transversales de plataforma" del documento fuente y una síntesis cross-grupo.
>
> - **Fecha de análisis**: 2026-08-04
> - **Release analizada**: v0.11.0 (rama `dev`)
> - **Método**: exploración SDD (`sdd/casos-uso-desarrollo-it/explore`) leyendo código
>   (`domain/entities/{chunk,source}.py`, `domain/value_objects/enums.py`,
>   `api/schemas/source_config.py`, `infrastructure/workers/ingest.py`,
>   `application/use_cases/ingest_document.py`, `application/services/chunking.py`,
>   `rag/nodes/{generator,retriever,query_analyzer}.py`, `rag/graph.py`, `api/schemas/query.py`),
>   ADRs (003, 020, 022), el PRD, el CHANGELOG y `apps/backend/eval/ragas_eval.py`. Los gaps de
>   conector OpenProject, metadata de autor y pipeline de evaluación se confirmaron por lectura
>   directa del código (no por documentación explícita de un gap).
> - **Advertencia heredada de los grupos 1-5**: `docs/architecture/estado-actual.md` (2026-06-11)
>   sigue desactualizado respecto al CHANGELOG (0.11.0, 2026-07-29).
> - **Corrección a los grupos 1-5 (hallazgo nuevo, verificado por lectura directa)**: los cinco
>   documentos anteriores citan repetidamente la metadata de chunk como
>   "`source_type/source_url/author/chunk_index/language`", tratando `author` como un campo
>   genérico YA EXISTENTE. Verificado contra el código real (`domain/entities/chunk.py`,
>   `domain/entities/source.py`, la migración `20260605_..._create_sources_chunks.py`, y el payload
>   indexado en OpenSearch en `ingest_document.py`): **`author` NO existe en ningún nivel** — ni en
>   la entidad de dominio, ni en la tabla `chunks`, ni en el índice léxico. El campo SÍ aparece en
>   el PRD (línea 157: *"`author` | Autor del documento o participante de la reunión"*) como parte
>   del diseño de metadata objetivo, pero nunca se implementó. Los campos reales de `Chunk` son
>   exactamente: `id, source_id, project_id, org_id, text, embedding, source_type, source_url,
>   chunk_index, language, created_at`. Este hallazgo es central para el Caso 4 de este grupo (§2).
> - **Corrección de encuadre (matiz, no contradicción tajante)**: los grupos 1, 3 y 5 describen el
>   PRD como acotado "EXCLUSIVAMENTE" a implementaciones NetSuite consultadas por PM/Analista/QA.
>   Verificado por lectura directa: el término "NetSuite" NO aparece en ningún punto del PRD (grep
>   sin resultados) — solo aparece en el propio documento de relevamiento de mercado
>   (`casos-de-uso-rag-empresas.md`, caso 1 del grupo 1). El PRD real (§1.1) describe a Mobeats como
>   "una software factory con múltiples proyectos... documentación legacy dispersa entre Google
>   Drive, **tickets de OpenProject**, transcripts de videollamadas y grabaciones de reuniones" — y
>   su roadmap (§10, Fase 1 — MVP) planifica explícitamente "Conectores Drive + OpenProject" como
>   entregable temprano, con un tipo de documento generado "Especificación técnica a partir de
>   tickets de OpenProject" (§5). Es decir: el PRD original SÍ contempla contenido de
>   ingeniería/tickets de proyecto como parte del corazón del producto — no es una extensión de
>   alcance tan ajena como en RRHH (grupo 3) o Legal (grupo 5). La distinción real no es "dentro vs.
>   fuera del PRD", sino "tickets de un PROYECTO CLIENTE (lo que el PRD sí cubre) vs. conocimiento de
>   ingeniería INTERNA de Tekiio sobre sí misma (runbooks propios, ADRs de su propia plataforma)" — el
>   relevamiento no distingue cuál de las dos aplica, y probablemente aplican ambas.

---

## 1. Línea base reutilizada de los grupos 1-5 (spot-check) + verificaciones nuevas de este grupo

| Capacidad | Estado | Evidencia |
| --- | --- | --- |
| `SourceType.OPENPROJECT` existe en el enum de dominio y tiene un schema Pydantic dedicado (`OpenProjectConfig{type, project_identifier, api_url}`), validado y encolable desde `POST /projects/{id}/sources` | ✅ Confirmado | `domain/value_objects/enums.py`, `api/schemas/source_config.py`, ADR-003 |
| El conector REAL de OpenProject (fetch vía REST API, polling) NO existe en ningún punto del código — cero llamadas HTTP a una API de OpenProject en todo `apps/backend/src` | ✅ Confirmado por ausencia | grep en `apps/backend/src`; `infrastructure/workers/ingest.py` (docstring: *"SCOPE: B3 only — no real google_drive/openproject download"*) |
| El PRD SÍ diseñó el conector real: "OpenProject REST API, polling cada 15 min... Chunks por ticket con metadata de proyecto, sprint, status", planificado para la Fase 1 (MVP) del roadmap | ✅ Confirmado por lectura directa — nunca construido | PRD §4 (tabla), §10 (roadmap Fase 1) |
| `IngestDocumentUseCase.execute` no tiene ninguna rama especial para `source_type="openproject"` — sigue el MISMO camino genérico que `manual`/`google_drive` | ✅ Confirmado | `application/use_cases/ingest_document.py` |
| `transcript`/`video`: el schema existe y el worker los enruta a `status="pending_transcription"`, pero NINGÚN proceso posterior (Whisper u otro) los saca de ese estado — 0% funcional end-to-end | ✅ Confirmado por ausencia total de "whisper" en el código | `application/use_cases/ingest_document.py`, `api/schemas/source_config.py` (comentario "Whisper... is B4+") |
| El campo `author` NO existe en `Chunk` ni en `Source` ni en las tablas ni en el payload indexado en OpenSearch — solo existe en el PRD como diseño objetivo | ✅ Confirmado (ver nota de corrección arriba) | `domain/entities/chunk.py`, `domain/entities/source.py`, migración `20260605_...`, `ingest_document.py` |
| `language` SÍ existe como campo real (`language text NOT NULL DEFAULT 'en'`) y se indexa en OpenSearch, pero NO se autodetecta — es un valor de `config` pasado por el llamante, pese a que el PRD lo describe como "código ISO detectado automáticamente" | ✅ Confirmado | `application/services/chunking.py` (docstring: *"B3 does NOT detect language"*), `infrastructure/workers/ingest.py` |
| BGE-m3 (ADR-022) es "multilingüe" en el alcance EXPLÍCITO que fija el ADR: **ES + EN** — no hay reclamo de soporte para otros idiomas en ningún ADR | ✅ Confirmado por lectura directa | ADR-022, PRD |
| `QueryRequest` (`/query`) no tiene ningún campo de idioma ni de filtro de idioma | ✅ Confirmado | `api/schemas/query.py` |
| `query_analyzer` extrae `filters` (dict libre) vía tool-use, pero NINGÚN nodo posterior del grafo lo consume — es un dato calculado y nunca leído | ✅ Confirmado — corrige la incertidumbre del grupo 1 ("no está confirmado que estén expuestos end-to-end") | `rag/nodes/query_analyzer.py`, `rag/nodes/retriever.py` (`filters={org_id, project_id}` hardcodeado), `rag/graph.py` |
| El prompt de sistema de generación (`_GROUNDING_SYSTEM_PROMPT`) es una única constante en español, sin instrucción explícita de "responder en el idioma de la pregunta" ni variación por rol/persona | ✅ Confirmado | `rag/nodes/generator.py` |
| Citas de `/query`: `{source_url, chunk_index}` por chunk — ya apunta a la fuente exacta (documento + posición) | ✅ Confirmado (heredado grupos 1-5) | `rag/nodes/generator.py`, `api/schemas/query.py` |
| RAGAS existe SOLO como script offline standalone (`eval/ragas_eval.py`), fuera del gate de pytest, con un dataset estático de 3 entradas; `rag.faithfulness_score` es `null` en runtime | ✅ Confirmado | `apps/backend/eval/ragas_eval.py`, CHANGELOG.md |
| No existe historial de interacciones consultable, notificaciones, scheduler de negocio, ni checklist — heredado sin cambios de los grupos 1-5 | ✅ Confirmado (heredado) | Ver docs 01-05 |

---

## 2. Análisis caso por caso

### Caso 1 — Runbooks, decisiones de arquitectura, postmortems e historial de incidencias consultable en lenguaje natural

- **Audiencia**: Interno · **Referencia**: [Rootly](https://rootly.com) · **Complejidad estimada: S/M para runbooks/ADRs/postmortems como documentos; M/L si el historial de incidencias debe salir de OpenProject**

**Qué cubre la plataforma hoy.** Es, junto al Caso 3 de este mismo grupo, el caso MÁS CERCANO al
producto actual de todo el relevamiento — el mismo patrón ya validado en el grupo 1 (Caso 1), grupo 3
(Caso 1, RRHH) y grupo 5 (Caso 2, ISO 27001): ingesta de documentos (`manual`/`google_drive`) dentro
de un `Project` "IT/Engineering" (workaround BB12), retrieval híbrido y respuesta grounded con cita.
Runbooks, ADRs y postmortems son texto — el propio repositorio (`docs/adr/*.md`) es un ejemplo vivo de
qué tipo de contenido se ingeriría. Sin building blocks nuevos para esta parte.

**Gaps identificados.**

1. **Historial de INCIDENCIAS específicamente vive, en la práctica, en un sistema de tickets
   (OpenProject work packages)** — y ahí el conector NO es real. Existe el `SourceType.OPENPROJECT`
   y su schema validado (ADR-003), y el propio PRD diseñó el conector ("OpenProject REST API, polling
   cada 15 min", planificado para la Fase 1/MVP) — pero el código de fetch nunca se construyó
   (`infrastructure/workers/ingest.py`: *"no real google_drive/openproject download"*). A diferencia
   del BB4 del grupo 1 (integración de ticketing, decisión de producto abierta sobre QUÉ sistema
   usar), acá la decisión de producto YA ESTÁ TOMADA (OpenProject) y el schema YA EXISTE — el trabajo
   restante es cerrar el conector, no diseñarlo desde cero (ver BB31, §4).
2. **Mismo workaround de modelado que RRHH (BB12, grupo 3) e ISO 27001 (grupo 5, Caso 2)**: no existe
   ámbito "org-wide" para contenido corporativo transversal — "IT/Engineering" como `Project` es un
   workaround de corto plazo, no un fit de dominio.
3. Sin OCR (deuda heredada): postmortems o diagramas de arquitectura escaneados como imagen no se
   procesan.
4. Sin chunking consciente de estructura (BB24, grupo 5): un runbook o ADR con secciones tituladas
   ("Contexto"/"Decisión"/"Consecuencias") se corta por conteo de palabras, no por sección — mejora de
   calidad, no bloqueante, mismo patrón que en legal.

**Conclusión.** La lectura "documentos ya redactados" (runbooks/ADRs/postmortems como texto) es
prácticamente gratis (S/M) con el mismo workaround BB12 ya usado dos veces. La lectura "historial de
incidencias" en el sentido de datos operativos de un sistema de tickets requiere BB31 (cerrar el
conector OpenProject) — más barato que el BB4 del grupo 1 porque la decisión de QUÉ sistema y el
contrato de datos YA están definidos en el PRD/ADR-003, solo falta el código de ingesta real.

### Caso 2 — Antes de investigar un bloqueo nuevo, el agente revisa si ya pasó algo similar antes en el historial

- **Audiencia**: Interno · **Referencia**: [Rootly / incident.io](https://rootly.com) · **Complejidad estimada: S sobre el motor RAG; M/L si se exige el canal de trabajo natural del desarrollador**

**Qué cubre la plataforma hoy.** Técnicamente, NADA distinto del Caso 1: es el MISMO `/query` con una
pregunta del tipo "¿pasó algo parecido a X antes?" contra el corpus ya ingerido de incidentes/
runbooks/postmortems. El retrieval híbrido + grounding + citas no necesita ningún cambio de código
para responder esta pregunta — es, en rigor, un caso de uso (una forma de FRASEAR la pregunta), no una
capacidad nueva.

**Gaps identificados.**

1. **El 100% del gap es de DATO, no de motor.** Sin el historial de incidentes ingerido (Caso 1 + BB31,
   o el workaround manual de exportar y subir como `manual`), no hay nada contra qué comparar — la
   pregunta es válida pero el corpus está vacío.
2. **El gap de SUPERFICIE de trabajo.** "Antes de investigar" implica que el desarrollador consulta
   esto DESDE donde ya trabaja (Slack, CLI, IDE), no abriendo una pestaña nueva de la SPA de chat —
   mismo gap ya identificado como BB3 en el grupo 1 (conectores de canal + autenticación de servicio
   headless). Un MVP que solo use la UI de chat web existente evita este gap por completo, al costo de
   no integrarse al flujo real de trabajo.

**Conclusión.** Es el caso más barato de construir DE TODO EL RELEVAMIENTO en términos de capacidad
RAG nueva (cero) — el costo real, si se quiere el patrón "revisa antes de investigar" tal como lo
describe el caso, es 100% de datos (BB31) y de canal (BB3), ninguno de los cuales es un problema de
RAG.

### Caso 3 — Asistente que responde "¿por qué se tomó esta decisión?" señalando el documento o discusión original

- **Audiencia**: Interno · **Referencia**: [Glean](https://www.glean.com) · **Complejidad estimada: S sobre documentos ya ingeridos (ADRs/decisiones); M/L si se exige la "discusión original" (transcript/Slack)**

**Qué cubre la plataforma hoy.** Es, con el Caso 2 del grupo 2 (nivel de confianza visible), uno de
los DOS casos de todo el relevamiento donde la respuesta es "prácticamente ya existe". El contrato de
grounding (PRD §5.3, `_GROUNDING_SYSTEM_PROMPT` en `generator.py`) YA obliga a citar la fuente de cada
afirmación y `QueryResponse.sources` YA devuelve `{source_url, chunk_index}` por respuesta. Un ADR
(documento de decisión estructurado por diseño: Contexto → Decisión → Consecuencias) ingerido como
`Source` dentro de un `Project` responde HOY "¿por qué se tomó esta decisión?" señalando el documento
exacto — sin ningún cambio de código. Los propios ADRs de este repositorio (`docs/adr/`) son el
ejemplo perfecto de qué se ingeriría.

**Gaps identificados.**

1. **"Discusión original" (la reunión o el hilo detrás de la decisión, no el ADR pulido) es un gap de
   DATO real, más profundo de lo que sugiere la existencia del `SourceType.TRANSCRIPT`.** Verificado
   por lectura directa: el pipeline de transcripción (Whisper u otro) NUNCA se implementó — el worker
   marca `pending_transcription` y ningún proceso posterior lo saca de ese estado (grep sin resultados
   de "whisper" en todo el backend). No es "diferido a B4" como fecha simbólica pendiente: en v0.11.0
   sigue siendo 0% funcional end-to-end (BB35, nuevo).
2. **"Discusión original" en Slack/email** (el caso más común en la práctica — decisiones que se
   discuten en un canal, no en una reunión grabada) es el MISMO gap ya identificado como BB28 en el
   grupo 5 (conector/tipo de fuente de correspondencia): no existe ningún `SourceType` de mensajería;
   el workaround sin código (exportar el hilo a texto/PDF y subirlo como `manual`) pierde estructura
   de remitente/fecha/hilo.
3. **"Cita exacta" a nivel de sección del ADR** (señalar el párrafo de "Decisión" específicamente, no
   solo el documento) depende de BB24 (grupo 5, chunking consciente de estructura) — mejora de
   calidad, no bloqueante para la promesa básica del caso.

**Conclusión.** Sobre contenido YA ingerido como documento (ADR, decisión de diseño, spec), este caso
es, junto al Caso 2 del grupo 2, el más resuelto de todo el relevamiento — casi un caso de
verificación/comunicación de producto, no de desarrollo. El costo real aparece únicamente cuando se
exige la "discusión" detrás del documento: ahí depende de BB35 (transcripción real, inexistente pese
al schema) o de BB28 (correspondencia, inexistente).

### Caso 4 — Identificación de expertise interna: "¿quién resolvió algo parecido a esto antes?"

- **Audiencia**: Interno · **Referencia**: [Glean](https://www.glean.com) · **Complejidad estimada: L/XL**

**Qué cubre la plataforma hoy.** Muy poco, y menos de lo que sugería la línea base heredada de los
grupos 1-5. El precedente que citaban esos documentos ("metadata genérica que incluye `author`") NO
es código real — es un campo del PRD nunca implementado (ver corrección de cabecera). Hoy no hay
NINGÚN atributo de autoría, participante o "quién resolvió" en ningún nivel: ni en `Chunk`, ni en
`Source`, ni en el índice léxico de OpenSearch.

**Gaps identificados.**

1. **Captura de autoría/participante en la ingesta — greenfield total, no una extensión de un campo ya
   poblado.** Cada `SourceType` tendría una fuente de dato distinta para esto: Google Drive expone
   autor/editor vía su API; un work package de OpenProject expone asignado/resolutor (si BB31 se
   construye); un transcript expone hablante solo si hay diarización (si BB35 se construye). Ninguna
   de estas rutas de captura existe hoy (BB32, nuevo).
2. **"Quién resolvió algo parecido" es una pregunta PERSONA-CÉNTRICA, no documento-céntrica — un tipo
   de agregación que no existe en NINGÚN otro caso de todo el relevamiento.** Toda la arquitectura
   actual (retrieval, reranking, generación) opera sobre CHUNKS de texto y los agrega, como máximo, a
   nivel de documento/proyecto. Convertir "atribución por chunk" en "¿qué persona aparece más veces
   asociada a este tipo de problema?" exige una capa de agregación nueva sobre METADATA de identidad,
   no sobre similitud semántica de texto — no es una extensión de BB15 (grupo 3, rol de trabajo:
   ese building block modela un ATRIBUTO ESTABLE de la persona, no un ÍNDICE derivado de su historial
   de actividad).
3. **Riesgo de privacidad de primer orden, no una nota al pie.** Construir "quién resolvió qué" es, en
   los hechos, un perfil de actividad/desempeño por empleado consultable por CUALQUIER otra persona
   con acceso al `Project` — más sensible que el gap de privacidad ya señalado en el grupo 3 (progreso
   de onboarding), porque acá el dato es HISTÓRICO Y ACUMULATIVO sobre TODO lo que una persona resolvió,
   no un estado puntual de checklist. Es una decisión de producto/legal previa, análoga en peso a BB2
   del grupo 4 (no es "un building block más de la lista").

**Conclusión.** Es el caso con el gap más profundo y menos precedented de este grupo — combina un dato
que no existe en ningún nivel (BB32) con un tipo de agregación (persona-céntrica) sin antecedente
arquitectónico en el resto del relevamiento, más una decisión de privacidad que debe resolverse ANTES
de invertir, no en paralelo.

---

## 3. Funcionalidades transversales de plataforma (T1-T4)

Estos 4 ítems no son casos de uso puntuales — son capacidades que habilitarían varios casos de uso a
la vez. Se mapean brevemente contra building blocks existentes/nuevos, con una afirmación VERIFICADA
de qué funciona hoy y qué falta.

### T1 — Adaptar el mismo contenido documental a distintos idiomas sin duplicar la base de conocimiento

- **Referencia**: [Glean (soporte multiidioma)](https://www.glean.com)

**Verificado — funciona parcialmente hoy, no es un gap total.** BGE-m3 (ADR-022) embebe ES y EN en el
MISMO espacio vectorial — una pregunta en español puede recuperar semánticamente chunks en inglés (y
viceversa) SIN duplicar contenido. Es la única de las 4 funcionalidades transversales donde la
plataforma YA tiene, hoy, una capacidad real de base — aunque sin verificación de calidad (no hay
benchmark cross-lingual ES↔EN en el repo).

**Qué falta (verificado, no supuesto).**

1. El campo `language` es real (`chunks.language`) pero NO se autodetecta — es un valor de `config`
   que el llamante pasa (o el default `"en"`), contradiciendo el diseño del PRD ("código ISO detectado
   automáticamente"). Esto es dato de mala calidad silencioso: un documento en español sin `language`
   explícito queda etiquetado `"en"` por defecto.
2. El lado LÉXICO (BM25/OpenSearch) NO comparte la propiedad multilingüe del embedding — es
   coincidencia de términos; una pregunta en español no encuentra léxicamente términos en inglés. En
   RRF, la pata semántica es la única que aporta recall cross-lingual.
3. `/query` no tiene ningún filtro de idioma expuesto — y aunque existiera, `filters` (el dict que sí
   extrae `query_analyzer`) está confirmado como CÓDIGO MUERTO: ningún nodo del grafo lo lee (§1).
4. El prompt de generación no tiene ninguna instrucción explícita de "responder en el idioma de la
   pregunta" — el comportamiento de hecho depende del modelo subyacente, no de un contrato verificado.

**Mapeo**: nueva pieza acotada — **BB33** (detección real de idioma en ingesta + instrucción explícita
de idioma de respuesta en el prompt de grounding + benchmark cross-lingual ES/EN). No requiere
reconstruir el motor de retrieval — es afinamiento sobre una capacidad que ya existe en su núcleo.

### T2 — Chats o hilos de consulta compartidos entre roles o áreas, para no repetir la misma pregunta dos veces

- **Referencia**: [Pylon (contexto de cuenta compartido)](https://www.usepylon.com)

**Verificado — no existe en ningún nivel.** `/query` sigue siendo stateless por diseño — mismo
hallazgo de línea base de los 5 grupos anteriores, sin cambios.

**Mapeo**: combinación directa de **BB1** (grupo 1, cuenta/conversación) + **BB14** (grupo 3,
estado/historial por usuario interno) — sin building block nuevo. Con un matiz: "compartido ENTRE
roles/áreas" agrega un requisito que BB1/BB14 no cubrían tal como se diseñaron (historial 1:1) — un
hilo con MÚLTIPLES participantes y control de acceso sobre quién puede leer/escribir en él. Si se
materializa BB1/BB14, ese control de acceso multi-participante debe diseñarse explícitamente, no
asumirse gratis.

### T3 — Preguntas introductorias distintas según el rol de quien entra al chat (consultor, comercial, cliente)

- **Referencia**: [Onyx (agentes/personas custom)](https://onyx.app)

**Verificado — cero superficie de personalización hoy, pero el puerto ya lo acomodaría.**
`_GROUNDING_SYSTEM_PROMPT` es UNA constante hardcodeada en español en `generator.py` — no hay ninguna
tabla, config ni parámetro que varíe el prompt por usuario/rol/persona. Al mismo tiempo,
`LLMPort.generate()`/`generate_with_usage()` reciben un `system: str` arbitrario — la frontera
hexagonal YA acomodaría un prompt distinto por invocación sin romper nada; hoy simplemente nadie
selecciona ese prompt según quién pregunta.

**Mapeo**: **BB15** (grupo 3, rol de trabajo/persona ≠ `Role` de RBAC) + una capa nueva de selección/
plantilla de prompt por persona (extensión menor sobre `generator.py`). Si la audiencia "cliente" de
este ítem se refiere a un cliente EXTERNO, depende además de **BB2** (grupos 1/4) como precondición
de audiencia, no solo de contenido del prompt.

### T4 — Evaluación de las consultas hechas y ajuste de la base documental por área, con métricas y KPIs de calidad

- **Referencia**: [Guru](https://www.getguru.com)

**Verificado — la única pieza de tooling de calidad que existe es un script offline, no un sistema.**
`apps/backend/eval/ragas_eval.py` calcula `faithfulness`/`answer_relevancy`/`context_precision`/
`context_recall` sobre un dataset ESTÁTICO de 3 entradas, ejecutado manualmente, fuera del gate de
`pytest` por diseño explícito. El CHANGELOG confirma que `rag.faithfulness_score` es `null` en
runtime — RAGAS nunca corre sobre tráfico real ni se persiste por consulta, proyecto o área.

**Qué falta (greenfield, no una extensión de RAGAS).**

1. Historial de consultas/interacciones persistido (mismo gap que BB17, grupo 3 — acá como INSUMO
   para evaluar calidad sobre tráfico real).
2. Un pipeline de evaluación que corra continuamente/muestreado sobre tráfico real y persista el
   resultado por consulta/proyecto/área.
3. Un tablero/KPI consultable por área para que alguien decida "esta base documental necesita
   curación" — capa de UI + agregación que no existe en ningún nivel.

**Mapeo**: nueva pieza — **BB34** (pipeline de evaluación continua + persistencia de métricas de
calidad por área/proyecto + tablero de KPIs). Es de la misma FAMILIA arquitectónica que BB17/BB18
(grupo 3) y BB26/BB30 (grupo 5) — "evento de negocio nuevo que hay que diseñar y persistir; la
observabilidad OTel no sirve para esto" — pero sobre un dominio de datos distinto.

---

## 4. Building blocks compartidos (continúa la numeración de los grupos 1-5 — BB1-BB30 no se repiten)

| # | Building block | Qué implica | Lo necesitan |
| --- | --- | --- | --- |
| BB31 | Conector real de OpenProject (cierre de un tipo de fuente ya diseñado) | El `SourceType.OPENPROJECT` y su schema (ADR-003) ya existen y están validados/encolables; falta el CLIENTE HTTP real (REST API, polling, mapeo de work packages a chunks) que el propio PRD diseñó (§4, §10 Fase 1) pero nunca se construyó — más barato que un BB de integración nueva porque la decisión de producto y el contrato de datos ya están tomados | Casos 1, 2 (dato) |
| BB32 | Atribución de autor/participante a nivel de chunk/fuente + índice de expertise persona-céntrico | Greenfield total: no existe NINGÚN atributo de autoría hoy (corrige la línea base heredada de los grupos 1-5); requiere captura por tipo de fuente + una capa de agregación PERSONA-céntrica sin precedente arquitectónico — decisión de privacidad previa, no solo técnica | Caso 4 |
| BB33 | Idioma real: detección automática en ingesta + instrucción explícita de idioma de respuesta + benchmark cross-lingual | `language` existe pero es passthrough/default (`"en"`), no detectado; el prompt de grounding no instruye en qué idioma responder; no hay filtro de idioma expuesto en `/query`; falta un benchmark que verifique la calidad real del retrieval cross-lingual ES/EN de BGE-m3 más allá de la afirmación del ADR | T1 |
| BB34 | Pipeline de evaluación continua + métricas de calidad persistidas por área/proyecto + tablero de KPIs | RAGAS hoy es un script offline manual sobre 3 ejemplos estáticos, fuera del gate de CI, sin persistencia por consulta; construir esto exige historial de interacciones (mismo patrón que BB17, distinto dominio de datos) + muestreo sobre tráfico real + UI de KPIs | T4 |
| BB35 | Pipeline real de transcripción (Whisper u otro STT) para `transcript`/`video` | El `SourceType` existe y el worker lo enruta a `pending_transcription`, pero NINGÚN proceso posterior lo completa — 0% funcional end-to-end en v0.11.0, no solo "diferido a B4" como fecha simbólica pendiente | Caso 3 (variante "discusión original" vía grabación) |

**Building blocks de los grupos 1-5 reutilizados o relacionados (sin cambios de diseño):**

- **BB3** (grupo 1, conectores de canal + auth de servicio headless) — necesario si el Caso 2 debe
  vivir en el flujo real de trabajo del desarrollador (Slack/CLI), no solo en la SPA de chat.
- **BB12** (grupo 3, ámbito de contenido a nivel de organización) — TERCERA reutilización del mismo
  workaround "Project como contenedor de contenido corporativo" (RRHH → ISO 27001 → ahora
  IT/Engineering), reforzando que es el patrón de modelado más repetido del relevamiento.
- **BB13** (grupo 3, acceso interno por defecto) — relevante si se quiere que CUALQUIER desarrollador
  tenga acceso al `Project` de IT/Engineering sin edición manual del claim por persona en el IdP.
- **BB15** (grupo 3, rol de trabajo/persona ≠ `Role` de RBAC) — necesario para T3; TERCERA
  reutilización (grupo 3 Caso 3, grupo 5 Caso 3(b), ahora T3).
- **BB24** (grupo 5, chunking/citación consciente de estructura) — mejora de calidad no bloqueante
  para los Casos 1 y 3; el nombre del BB en el grupo 5 lo encuadra como "legal", pero la capacidad es
  genérica de documentos estructurados.
- **BB28** (grupo 5, conector/tipo de fuente de correspondencia) — mismo gap para la "discusión
  original" en Slack/email del Caso 3.
- **BB1 / BB14** (grupos 1 y 3, conversación/cuenta) — combinación directa para T2, con el matiz de
  multi-participante señalado en §3.
- **BB2** (grupos 1/4, identidad de cliente externo) — precondición de T3 solo si esa funcionalidad
  debe alcanzar audiencia de cliente final.
- **BB17/BB18/BB26/BB30** (grupos 3 y 5, familia "evento de negocio persistido, no OTel") — precedente
  directo de BB34; es la CUARTA/QUINTA vez que el relevamiento necesita esta misma familia de pieza de
  infraestructura sobre un dominio de datos distinto cada vez.

---

## 5. Orden recomendado de avance

| Orden | Qué | Por qué |
| --- | --- | --- |
| 1 | **Caso 3 (documentos ya ingeridos)** | Prácticamente ya resuelto (S) — verificación + comunicación de producto sobre una capacidad que ya existe; mejor punto de entrada del grupo |
| 2 | **Caso 1 (runbooks/ADRs/postmortems como documentos)** | Mismo workaround BB12 ya validado dos veces; sin building blocks nuevos para la variante documental |
| 3 | **BB31 — cerrar el conector OpenProject** | Más barato que un BB de integración nueva (decisión de producto y contrato de datos ya definidos en el PRD/ADR-003); desbloquea la variante "historial de incidencias" del Caso 1 y el dato del Caso 2 |
| 4 | **Caso 2 (revisar antes de investigar)** | Cero capacidad RAG nueva una vez resuelto BB31; decidir aparte si se justifica BB3 (canal nativo) o si un MVP vía chat web alcanza |
| 5 | **BB33 — idioma real** | Afinamiento acotado sobre una capacidad (retrieval cross-lingual) que ya funciona parcialmente |
| 6 | **BB35 — pipeline real de transcripción** | Cierra una deuda de 0% funcional que antecede a este grupo; desbloquea la variante "discusión original" (grabación) del Caso 3 |
| 7 | **BB28 (reutilizado) — correspondencia Slack/email** | Alternativa/complemento a BB35 para la "discusión original" del Caso 3 cuando es texto, no audio |
| 8 | **BB34 — evaluación continua + KPIs por área** | Depende conceptualmente de un historial de interacciones (mismo patrón que BB17); evaluar junto con cualquier BB17-equivalente en curso para no duplicar diseño |
| 9 | **T2 (hilos compartidos) vía BB1+BB14** | Solo tiene sentido si ya se está invirtiendo en BB1/BB14 desde otro grupo |
| 10 | **T3 (personas por rol) vía BB15 + capa de prompt** | Barato en infraestructura (el puerto ya lo permite) pero requiere BB15, aún pendiente desde el grupo 3 |
| 11 | **BB32 + Caso 4 (expertise interna)** | El más caro y menos precedented del grupo; requiere resolver primero la decisión de privacidad — evaluar pertinencia antes de invertir |

---

## 6. Riesgos y decisiones de producto

- **La corrección de `author` cambia el punto de partida del Caso 4, no solo un detalle de metadata.**
  Los grupos 1-5 asumían este campo como "genérico ya existente"; verificado que no existe en ningún
  nivel. Cualquier propuesta del Caso 4 debe partir de este hallazgo.
- **Identificación de expertise = perfil de actividad por empleado — decisión de privacidad de primer
  orden.** Igual peso que BB2 en el grupo 4: debe resolverse ANTES de diseñar BB32, con el agravante
  de que el dato es acumulativo sobre TODA la actividad histórica de una persona.
- **BB31 (OpenProject) es distinto en naturaleza a los BB de integración anteriores (BB4, BB10).**
  Ahí la pregunta abierta era "¿con qué sistema externo integrar?"; acá el sistema y el contrato de
  datos YA están decididos (PRD + ADR-003) — el riesgo real es sobrestimar cuánto queda por diseñar y
  subestimar que sigue siendo un conector completo por construir en código.
- **BB35 (transcripción) es una deuda más profunda de lo que sugiere la existencia del `SourceType`.**
  Cualquier propuesta que asuma "`transcript` ya funciona porque el schema lo valida" debe partir de
  que, en v0.11.0, el pipeline real nunca se completó — 0% funcional, no una feature parcial.
- **El PRD SÍ contempla contenido de ingeniería/tickets de proyecto (OpenProject) como parte del
  producto original — pero no distingue "proyecto cliente" de "ingeniería interna de Tekiio sobre sí
  misma".** Antes de proponer los Casos 1/2 hay que decidir explícitamente cuál de las dos aplica (o
  ambas): el modelo `Project` ya sirve bien para runbooks/incidentes de un PROYECTO CLIENTE
  específico; para conocimiento de ingeniería transversal de Tekiio sobre su PROPIA plataforma, sigue
  aplicando el workaround BB12.
- **T4 (evaluación de calidad) no es "prender RAGAS" — es construir un sistema nuevo.** Mismo tipo de
  confusión ya señalado para BB17 en el grupo 3 ("no es prender OTel"): el script offline existente
  resuelve una necesidad de desarrollo, no una necesidad de producto (KPIs de calidad por área).
- **Documentación de arquitectura desactualizada** (heredado de los grupos 1-5): re-verificar
  `estado-actual.md` antes de diseñar cualquier propuesta de este grupo.

---

## 7. Cierre del relevamiento: síntesis cross-grupo

Este documento cierra el relevamiento de los 6 grupos + las 4 funcionalidades transversales. Dos
síntesis finales:

### 7.1 Qué es lo más cercano a "ya resuelto" en TODO el relevamiento

El patrón "ingesta de documentos ya redactados dentro de un `Project` (real o workaround) + retrieval
híbrido + respuesta grounded con cita" es, por lejos, el caso más repetido y más barato de todo el
relevamiento. Ordenando por el `#1` de la sección "Orden recomendado" de cada uno de los 6 documentos:

| Grupo | Caso `#1` recomendado | Complejidad | Building blocks nuevos requeridos |
| --- | --- | --- | --- |
| 1 — Soporte técnico | Caso 1 (docs de implementaciones) | S/M | Ninguno |
| 2 — Comercial | Caso 2 (confianza visible) | S | Ninguno (ya casi resuelto) |
| 3 — RRHH | Caso 1 (FAQ RRHH) | S/M | Ninguno (workaround BB12) |
| 4 — Onboarding cliente | BB2 (decisión de identidad externa) | — (bloqueante) | BB2 es precondición de los 4 casos |
| 5 — Legal | Caso 3(a) (legal como miembro de proyecto) | S | Ninguno |
| 6 — Desarrollo e IT | Caso 3 (por qué esta decisión) | S | Ninguno |

Cinco de seis grupos (todos salvo el grupo 4, que está estructuralmente bloqueado por una decisión de
identidad externa) tienen como caso `#1` una variante CASI GRATIS del mismo patrón central del
producto. Esto confirma, con la vuelta completa del relevamiento, que el motor RAG actual (retrieval
híbrido + grounding + citas + RBAC por proyecto) es sólido y reusable — el trabajo pendiente en casi
todos los grupos está en los building blocks de PRODUCTO (estado, conversación, integraciones,
identidad externa, agregación estructurada), no en el núcleo de retrieval/generación.

### 7.2 Building blocks de mayor apalancamiento cruzado (ranking verificado)

Contando cuántas veces cada building block (o familia) aparece citado como "lo necesitan" a través de
los 6 documentos:

| Building block / familia | Grupos que lo reclaman | Casos/ítems que lo necesitan (conteo) |
| --- | --- | --- |
| **BB1 / BB14** (conversación/estado — cliente externo o usuario interno) | 1, 3, 4, 6 (4 de 6 grupos) | Grupo 1: Casos 2, 6, 7 · Grupo 3: Caso 2 (+ parcial Caso 4) · Grupo 4: Caso 4 · Grupo 6: T2 — **≥7 referencias**, la familia más transversal de todo el relevamiento |
| **BB2** (identidad de cliente externo) | 1, 4 (2 de 6 grupos, pero la mayor concentración en uno solo) | Grupo 1: Casos 2, 4 (parcial), 6 · Grupo 4: Casos 1, 2, 3, 4 (los 4 de 4) — **7 referencias**, bloquea el 100% de un grupo entero |
| **BB7** (retrieval cross-project) | 1, 2, 5 (3 de 6 grupos) | Grupo 1: Caso 1 (implícito, sin resolver) · Grupo 2: Casos 1, 3, 6 · Grupo 5: Caso 1 (variante exhaustiva), Caso 3(b) — **≥6 referencias** |
| **BB9** (extracción estructurada reusable vía `generate_tool`) | 2, 5 (2 de 6 grupos) | Grupo 2: Caso 3 · Grupo 5: Caso 4 (directo) y, de forma derivada, Casos 1, 6, 7 — **5 referencias**; el propio grupo 5 la señala como "la mayor deuda cruzada" |
| **BB12** (ámbito org-wide / workaround "Project") | 3, 5, 6 (3 de 6 grupos) | Grupo 3: Caso 1 (RRHH) · Grupo 5: Caso 2 (ISO 27001) · Grupo 6: Caso 1 (IT/Engineering) — **3 referencias**, el workaround de modelado más repetido literalmente sin variación de diseño |
| **BB15** (rol de trabajo/persona ≠ Role RBAC) | 3, 5, 6 (3 de 6 grupos) | Grupo 3: Caso 3 · Grupo 5: Caso 3(b) · Grupo 6: T3 — **3 referencias** |
| **BB17/BB18/BB26/BB30/BB34** (familia "evento de negocio persistido, no OTel") | 3, 5, 6 (3 de 6 grupos) | Grupo 3: Caso 4 · Grupo 5: Casos 5 y 7 · Grupo 6: T4 — **5 instancias de la misma familia arquitectónica**, cada vez sobre un dominio de datos distinto |

**Lectura del ranking**: la familia BB1/BB14 (falta de estado/conversación) es el gap ARQUITECTÓNICO
más transversal — toca 4 de los 6 grupos. BB2 (identidad externa) tiene menos grupos pero la mayor
concentración (bloquea el 100% de un grupo entero). BB12 es el workaround de modelado más repetido
sin ninguna variación de diseño entre sus 3 usos — candidato claro a resolverse UNA vez como decisión
de arquitectura (ámbito org-wide real) en lugar de perpetuar el workaround una cuarta vez. La familia
BB17/BB18/BB26/BB30/BB34 confirma un patrón consistente: cada vez que un caso de uso necesita
"recordar algo que pasó" a nivel de negocio (no de infraestructura), hay que construirlo desde cero —
la plataforma no tiene, hoy, ninguna primitiva genérica de "evento de negocio persistido" reusable
entre dominios.

---

## 8. Estado del desglose

Sección de trabajo para registrar el avance del análisis fino por caso.

| Caso | Desglose detallado | Propuesta SDD | Notas |
| --- | --- | --- | --- |
| 1 — Runbooks/ADRs/postmortems/incidencias | Pendiente | — | Variante documental ≈ gratis (BB12); variante "incidencias" depende de BB31 |
| 2 — Revisar antes de investigar | Pendiente | — | Cero capacidad RAG nueva; depende de BB31 (dato) y opcionalmente BB3 (canal) |
| 3 — Por qué esta decisión | Pendiente | — | Sobre documentos ya ingeridos, casi resuelto; "discusión original" depende de BB35 o BB28 |
| 4 — Expertise interna | Pendiente | — | El más caro; evaluar decisión de privacidad ANTES de invertir en BB32 |
