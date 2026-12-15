# Pendientes del proyecto

Lista viva de lo que quedó abierto, consolidada el 2026-10-22 a partir de Engram, los reportes de los
cambios archivados (`openspec/changes/archive/`) y la documentación. Antes de incluir cada punto se
verificó que siguiera abierto.

## Cómo se mantiene

- **Se cierra en el mismo commit que lo resuelve.** Al cerrar un punto, marcarlo `[x]`, agregar la
  fecha y el cambio que lo cerró (`— cerrado 2026-11-03 por <change>`), y moverlo a "Cerrados".
- **Un punto nuevo entra con su fuente y su fecha**, igual que los de abajo.
- **El estado no se escribe como prosa en otros archivos**: si `CLAUDE.md` o un README necesitan
  citar un pendiente, apuntan a su ID de acá.
- Carril estimado: **Chico** (sin migración ni auth), **Medio** (capability nueva, sin migración ni
  auth), **Grande** (migración, auth, RLS o permisos). Los Grandes se agrupan en un solo ciclo.
- `(sin verificar)` = no se pudo confirmar que siga abierto; revisarlo antes de planificarlo.

## UAT (reportes de Tekiio)

## Producto y funcionalidad

- [ ] **P-01** Pantalla de settings de admin para los tunables globales (turnos de historial, flag de
  streaming; hoy detrás de `QueryTuningPort.for_org`). **Grande**. Engram #3137, 2026-10-09.
- [ ] **P-02** Export del feedback 👎 (con comentario y turnos previos). Leer feedback ajeno choca con
  la RLS por dueño de `conversation_messages`. **Grande**, agrupar con P-01. Engram #3260, 2026-10-21.
- [ ] **P-03** Largo de las respuestas. **Decisión de producto**: el generador es ~73% del tiempo
  total (P50 3,55 s). Engram #3292, 2026-10-22.
- [ ] **P-04** Generación de documentos: `POST /documents/generate` encola `generate_document_stub`, sin worker
  ni UI (`api/routers/generate.py:65`). **Grande**. Engram #1728, 2026-07-29.
- [ ] **P-05** No se puede borrar un Área con carpeta de Drive vinculada o con documentos: no existe
  la acción de desvincular ni de purgar. **Medio**. VERIFY-W3 de `areas-eliminar-y-ordenar`, 2026-09-26.
- [ ] **P-06** `RoleAreaDetail` no tiene rama 404: un link viejo a un Área borrada muestra el error
  genérico. **Chico**. VERIFY-W2 de `areas-eliminar-y-ordenar`, 2026-09-26.
- [ ] **P-07** SCOPED-001: si se corta la primera pregunta hecha desde un proyecto,
  `assignConversationToProject` corre antes de que exista la conversación. **Chico**. Engram #3159,
  2026-10-10.
- [ ] **P-08** Selección de fuentes por consulta (grounding-scope, Phase 4): nunca se construyó; puede
  estar cubierto por el alcance por área/colección **(sin verificar)**. `estado-actual.md` §9, 2026-07.
- [ ] **P-09** Textos de los estados vacíos del home (cero módulos visibles), pendientes de diseño.
  **Chico** **(sin verificar)**. Archive de `figma-shell-home-migration`, 2026-08-20.
- [ ] **P-12** Los filtros **Formato** y **Tipo** de la tabla de fuentes pierden su opción activa
  cuando desaparece la última fila con ese valor (por ejemplo, al borrar el último documento de un
  formato mientras ese formato está filtrado): las opciones del `<select>` se derivan de las filas
  crudas, así que el control pasa a mostrar «Todos» mientras la tabla sigue filtrando por el valor
  viejo y queda vacía. Es el mismo defecto que `reintentar-fuentes-fallidas` corrigió para
  **Estado** con `withActiveStatusOption` en `SourcesTableSection.tsx`; preexistente. **Chico**.
  Encontrado en el apply de `reintentar-fuentes-fallidas`, 2026-11-17.
- [ ] **P-13** Curaduría de alias de clientes: el catálogo extrae clientes y sus alias por fuente,
  pero no hay UI para fusionar, renombrar ni descartar un cliente o un alias mal atribuido; hoy solo
  se corrige re-ejecutando el backfill. **Medio**. `inventario-documentos-por-cliente`, 2026-12-12.
- [ ] **P-14** Tope de clientes en la respuesta del inventario: la respuesta lista cada cliente con
  hasta 10 documentos y «y N más», pero no limita la cantidad de clientes; con un catálogo grande la
  respuesta crece sin cota. Decidir un tope y cómo avisar el resto. **Chico**.
  `inventario-documentos-por-cliente`, 2026-12-12.
- [ ] **P-15** Confirmar con producto el copy del inventario vacío con filtro por cliente («No hay
  documentos de clientes…» con y sin filtro) y el de 404/429 de la descarga, ambos propuestos en
  voseo sin confirmación. **Chico**. `inventario-documentos-por-cliente`, 2026-12-12.
- [ ] **P-16** REL-002: el alerta de error de descarga del inventario sobrevive a un cambio de
  conversación (el estado del error vive en `ChatPanel` y no se limpia al cambiar de conversación),
  así que el aviso de un documento puede aparecer sobre otra conversación. **Chico**. `inventario-documentos-por-cliente` (review 4R), 2026-12-12.
- [ ] **P-17** REL-003: dos nombres de test de integración de la descarga prometen más de lo que
  verifican (el nombre afirma una propiedad que la aserción no ejerce). Renombrarlos o reforzar la
  aserción, y re-grepear las citas del spec. **Chico**. `inventario-documentos-por-cliente` (review 4R), 2026-12-12.
- [ ] **P-18** READ-001: dividir `source_download.py` (autorización, lectura del almacenamiento,
  cabeceras de respuesta y límite de tasa conviven en un solo módulo). Refactor sin cambio de
  comportamiento, con la suite de descarga como red. **Chico**. `inventario-documentos-por-cliente` (review 4R), 2026-12-12.
- [ ] **P-19** Vigencia de las fuentes: las citas no muestran la fecha del documento y no existe
  vigencia ni deprecación de documentos viejos, así que una respuesta puede apoyarse en una política
  reemplazada sin que nada lo indique. Crítico para RRHH y compliance. Mostrar la fecha puede ser
  **Chico** si `sources` ya la guarda **(sin verificar)**; la vigencia o deprecación lleva migración
  (**Grande**, agrupar con P-01 + P-02). Relevamiento contra lineamientos de RAG corporativo,
  2026-11-26.
- [ ] **P-20** Las citas no enlazan al documento original: el chip `[n]` abre el fragmento, pero
  `source_url` es un nombre de archivo y no una URL (`MessageBubble.tsx:8-13`), así que no se puede
  verificar la respuesta en Drive. **Chico/Medio** según si `sources` guarda el id de Drive **(sin
  verificar)**. Relevamiento contra lineamientos de RAG corporativo, 2026-11-26.
- [ ] **P-21** Integración donde la gente trabaja: bot de Slack o Teams. Aparece en los relevamientos de
  `docs/planning/use-cases/` pero nunca entró como requerimiento. Necesita identidad del usuario fuera
  de la app y autenticación máquina a máquina (comparte bloqueo con SP-4 de
  `integracion-sales-pipeline-rag.md`). **Grande** (auth). Relevamiento contra lineamientos de RAG
  corporativo, 2026-11-26.

## Calidad de respuestas

- [ ] **Q-01** Primera corrida real de `evaluate_answers` con un golden dataset del operador, fuera de
  Git (ver `docs/setup/evaluate-answers-runbook.md`). Destraba Q-02, Q-05 y R-01. Engram #3275,
  2026-10-21.
- [ ] **Q-02** Reranker cross-encoder (AD-004, ADR-028): se decide comparando hit@k y MRR entre
  corridas de eval. Archive de `evaluacion-de-respuestas`, 2026-10-21.
- [ ] **Q-03** Ranking: una consulta que no nombra su fuente trae fragmentos irrelevantes (9 de 10 en
  la validación de CSV). **Medio/Grande**. CHANGELOG y `estado-actual.md` §9, 2026-08-18.
- [ ] **Q-04** El guard de agregación no cubre preguntas de orden o extremo ("el primer registro"); los
  agregados sobre fuentes no tabulares no se retestearon en dev. **Chico/Medio** **(sin verificar)**.
  Archives de `ingest-csv-source-type` y `tabular-aggregation-guard`, 2026-08-18.
- [ ] **Q-05** Validar la calidad de Haiku en español (modelo rápido del generador en dev). Se hace
  con Q-01. CHANGELOG, 2026-07.
- [ ] **Q-06** RELI-002: `generate_tool` ahora lanza `LLMResponseError` al truncarse por `max_tokens`, y
  eso cambia dos nodos del grafo RAG que ningún delta documenta: `rag/nodes/validator.py` antes
  degradaba un `{}` truncado a `is_valid=None` y ahora propaga el error, y `query_analyzer.py` antes
  fallaba con un `KeyError` crudo en `result["intent"]` y ahora con un error tipado. Es coherente con
  la propagación fail-closed de `openspec/specs/rag-graph/spec.md:970`, pero falta el escenario en el
  spec y un test del camino de truncamiento del validator. **Chico**. `extraccion-solo-tema-principal`
  (review 1 lente), 2026-12-14.
- [ ] **Q-07** Precisión de la atribución de clientes (extractor v2) medida en dev: **0,65**, Wilson
  95% [0,55; 0,74], sobre 100 de 1865 vínculos (`client_attribution_sample --n 100 --seed 7`). No
  cumple el criterio de cierre de ≥0,90 (`client-catalog-extraction` §medicion-de-precision-antes-de-cerrar).
  Etiquetas puestas por el agente, **sin revisión humana**. De 35 errores: 25 atribuyen
  "Localizaciones Argentinas/Uruguay" (producto propio de Tekiio, cuyas plantillas dicen "Cliente:
  Localizaciones Argentinas"); 5 son plantillas genéricas de Tekiio en la carpeta de un cliente, con
  la ruta como única evidencia; 3 son la status meeting interna de Tecnología; 2 son HSBC Bank
  Argentina (banco integrado, no cliente). Sin el producto propio daría 65/75 = 0,87. Propuesta:
  sumar los productos de Tekiio al descarte del guard y no aceptar la ruta como única evidencia
  (cubre 30 de 35). En la web además: Ripio partido en dos clientes ("Ripio" y "Ripio Holding Inc."),
  "3K_PlanUAT_Cliente" como cliente y propuestas de Polaris bajo "Arcor Distribuidor del Futuro".
  **Chico**. Ticket #55909, Engram #4093 y #4094, 2026-12-15.
- [ ] **Q-08** Detección de preguntas sin respuesta: reportar las consultas que terminaron en "no hay
  información" para saber qué documentación falta. Hoy la señal existe por turno pero solo se mide
  offline (`declined()` de `evaluate_answers`). Un reporte agregado lee conversaciones ajenas y choca
  con la RLS por dueño, igual que P-02. **Grande**, agrupar con P-02. Relevamiento contra lineamientos
  de RAG corporativo, 2026-11-26.
- [ ] **Q-09** Correcciones de usuarios expertos: que alguien con autoridad sobre un Área pueda
  corregir una respuesta y que esa corrección alimente el retrieval o el dataset golden. Hoy el
  feedback es solo 👍/👎 con comentario. **Grande** (permisos sobre respuestas ajenas). Relevamiento
  contra lineamientos de RAG corporativo, 2026-11-26.
- [ ] **Q-10** Evaluación en CI: correr `evaluate_answers` cuando cambian prompts, nodos de
  `rag/nodes/`, chunking o config de modelos, más una corrida periódica contra dev, con banda de
  tolerancia (el LLM no es determinista). Bloqueos: el dataset es PII y no puede vivir en el repo, la
  corrida necesita corpus indexado y Bedrock (hoy corre por `kubectl exec` en el pod de dev, y el
  runner no está en la VPC, ver S-05), y cada turno cuesta una consulta más hasta tres llamadas al
  juez. Depende de Q-01 para tener línea base. **Medio**. Relevamiento contra lineamientos de RAG
  corporativo, 2026-11-26.

## Rendimiento

- [ ] **R-01** La reescritura de los seguimientos (~1 s en serie) es ~45% de su TTFT (~2,1 s).
  Opciones: retrieval con la pregunta literal en paralelo, o reescritura más rápida. Medir antes y
  después con `evaluate_answers`. **Chico/Medio**. Engram #3292, 2026-10-22.
- [ ] **R-02** Arranque en frío de ~2–3 s en la primera consulta después de un rato sin uso
  (establecimiento de conexión). Una sola muestra: medir más antes de actuar. Engram #3292, 2026-10-22.
- [ ] **R-03** Prueba manual 8.2 del streaming (render incremental a través del ALB, voto que
  sobrevive la recarga, turno fallido) sin tildar en el `tasks.md` archivado **(sin verificar si se
  hizo)**. Archive de `streaming-e-hilo-de-conversacion`.
- [ ] **R-04** Caché semántico de preguntas frecuentes. Hoy solo existe el prompt caching del proveedor
  sobre el system prompt (`claude_adapter.py:71`, `bedrock_adapter.py:94`). La clave del caché MUST
  incluir el conjunto de colecciones visibles del usuario: si no, una respuesta armada con fuentes
  Restringidas o Confidenciales se sirve a quien no puede verlas. **Medio**. Relevamiento contra
  lineamientos de RAG corporativo, 2026-11-26.

## Ingesta

- [ ] **I-01** OCR de PDFs escaneados: pospuesto por decisión del usuario, no cancelado. Engram
  #2013, 2026-08-18. La mitad PPTX de este punto está **implementada** por `ingesta-pptx`
  (embarcada y archivada el 2026-10-27 en `openspec/changes/archive/2026-10-27-ingesta-pptx/`): el
  punto queda abierto solo por OCR. Nota 2026-10-29: PPTX **validado en dev** (deploy de `20d0f114`,
  revisión 107): un `.pptx` con título, cuadro de texto, notas del orador y tabla, subido desde
  "Gestión de fuentes", quedó Completado y el chat respondió con datos que solo estaban en él.
- [ ] **I-02** El techo de 300 MiB de XLSX no está validado contra el límite de memoria del pod: falta
  medir un workbook cerca de los caps en Linux. Archive de `ingest-xlsx-source-type`, 2026-08-17.
- [ ] **I-03** Proyección de CSV/XLSX: una columna sin nombre se etiqueta por letra (`L: ARS`) y una
  celda vacía se omite (D-P6, tomada sin confirmación del usuario). **Chico**. 2026-08-18.
- [ ] **I-04** `ensure_index(ignore=400)` también se traga errores de mapping
  (`opensearch_adapter.py:281`). **Chico**. 2026-08-17.
- [ ] **I-05** Reconciler de fuentes huérfanas: desplegado pero apagado a propósito. Activarlo son dos
  pasos (LOGIN del rol y `RECONCILER_DATABASE_URL`). 2026-08-17.
- [ ] **I-06** Transcripción de audio/video con Whisper (`pending_transcription`, G7) **(sin verificar
  si sigue en el roadmap)**. `estado-actual.md` §9.
- [ ] **I-07** Formatos viejos de Office `.doc` y `.xls`: el backend solo parsea `.docx` y `.xlsx`.
  Hace falta un parser nuevo por formato. **Medio**. Surgió de UAT-54777, 2026-10-22; mientras tanto,
  convertir a `.docx`/`.xlsx`. Nota 2026-10-27: `.xls` es el próximo, vía `xlrd` (**Medio**); `.doc`
  queda diferido hasta que Tekiio confirme que lo necesita — no hay biblioteca pura de Python
  mantenida, y un binario externo implica `apt` + `subprocess` + 4R completo.
  Nota 2026-10-28: **`.xls` (y `.xlt`) implementado** por `ingesta-xls` (`xlrd==2.0.2`, tope de
  12 MiB, techo de memoria declarado de 256 MiB). Queda abierto solo `.doc`, por la misma razón de
  arriba. Ojo: los `.xls` de Drive que fallaron **antes** de este cambio **no se reintentan solos** —
  su fila quedó `ingested` con el hash del intento fallido, así que un re-despacho con los mismos
  bytes termina en `skipped_same_hash`. Se reingestan solo si cambian en Drive, o con un borrado
  manual y re-sync; el cambio no trae backfill.
  `.xls` — cerrado 2026-10-28 por `ingesta-xls` (commits `12150091` parser, `3f120405` registro,
  `8ebf0cef` y `913066e7` correcciones del review; archivado en
  `openspec/changes/archive/2026-10-28-ingesta-xls/`). El punto sigue abierto por `.doc`, diferido.
  Nota 2026-10-29: `.xls` **validado en dev** (deploy de `20d0f114`, revisión 107): un `.xls` subido
  desde "Gestión de fuentes" quedó Completado y el chat respondió con datos que solo estaban en él.
- [ ] **I-08** Las tablas de DOCX no se ingestan: `docx_parser.py` lee solo `document.paragraphs`,
  así que el texto de toda tabla se pierde. Afecta también a **todo Google Doc** (Drive lo exporta como
  DOCX). **Medio**. Encontrado el 2026-10-27 explorando `ingesta-pptx`.
- [ ] **I-10** Presupuesto proactivo de tokens por minuto para la ingesta: la ingesta y las consultas
  de los usuarios comparten una sola cuota de embeddings de Bedrock, y hoy la ingesta solo
  **reacciona** al throttling (backoff del adapter + reintento del job). Un presupuesto que limite la
  ingesta antes de saturar protegería a las consultas. Se dimensiona con los logs nuevos (warning por
  reintento del adapter, `ingest_source THROTTLED` del worker). En AWS `dev` (`values-dev.yaml`) el
  api y el worker los exportan directo a signoz-dev; con el collector del perfil `values-aws.yaml` el
  pipeline de logs exporta solo a `debug`, así que ahí se leen en stdout y no en SigNoz. Sin esa
  medición no se elige un número. **Medio**. `resiliencia-throttling-embeddings`,
  2026-11-13.
- [ ] **I-11** Un job con muchos sub-lotes de embeddings bajo throttling sostenido puede terminar en
  `timeout_failed` y no se reintenta: la espera acotada del adapter (~149 s en el peor caso) es **por
  llamada** a `invoke_model`, y el `job_timeout` (1800 s) acota el job entero, así que alrededor de
  12 sub-lotes de 96 fragmentos throttleados hasta el límite lo agotan. La cancelación se clasifica
  `timeout_failed`, que es final, y la copia de ese código culpa al tamaño del archivo («probá
  subirlo dividido»), no a la saturación. Inferido del código, **no observado**. **Chico/Medio**.
  `resiliencia-throttling-embeddings`, 2026-11-13.
  Nota 2026-11-17: `timeout_failed` **ya es reintentable** desde la tabla de fuentes (botón
  «Reintentar» y `POST /collections/{collection_id}/sources/{source_id}/retry`, de
  `reintentar-fuentes-fallidas`), y su copia ofrece «Reintentar» como primer intento antes de
  sugerir dividir el archivo. Eso mitiga el síntoma pero no el mecanismo: el `job_timeout` sigue
  acotando el job entero mientras la espera del adapter es por llamada, así que un reintento bajo el
  mismo throttling sostenido puede volver a terminar en `timeout_failed`. El punto sigue abierto.
- [ ] **I-12** El botón «Reintentar» de la tabla de fuentes **no está validado de punta a punta en
  dev**: el 2026-11-17, tras el deploy de `reintentar-fuentes-fallidas` (pipeline 12806, `deploy:dev`
  job 62117), las 38 fuentes fallidas de dev tenían códigos no reintentables (24 `parse_failed`,
  13 `no_text_extracted`, 1 `drive_too_large`), así que ninguna fila ofrecía el botón. Validarlo con
  la primera fuente que falle con un código reintentable —lo más probable, `embedding_throttled`
  después de una ingesta grande—: la fila debe pasar a «En cola» tras el refetch y terminar
  procesada. El botón «Actualizar fuentes» sí se vio renderizado en dev. **Chico** (solo
  validación). `reintentar-fuentes-fallidas`, 2026-11-17.
- [ ] **I-13** RES-001: una fuente cuya extracción de clientes queda `pending`/`retryable` conserva
  para siempre la aclaración «el catálogo todavía se está completando» y nada la vuelve a encolar
  (el reintento diferido de arq se agota o se pierde con un reinicio del worker). Hace falta un
  reconciler que reencole las fuentes vivas y `completed` sin extracción terminal de su versión
  vigente, con el mismo criterio que `_SELECT_PENDING_SOURCES`. **Medio**. `inventario-documentos-por-cliente` (review 4R), 2026-12-12.
- [ ] **I-14** RES-002: verificar qué errores de `anthropic`/Bedrock se mapean a
  `LLMUnavailableError` (reintentable) en `bedrock_adapter.py`: hoy todo `APIError` que no sea
  throttling ni timeout (por ejemplo 5xx o fallas de conexión transitorias) se mapea a
  `LLMResponseError` y deja la extracción en `failed` terminal sin reintento. Probar cada clase de
  error contra la SDK instalada y decidir cuáles son reintentables. **Chico**. `inventario-documentos-por-cliente` (review 4R), 2026-12-12.
- [ ] **I-15** RELI-003: `generate_tool` de `vertex_gemini_adapter.py` no tiene el chequeo de
  truncamiento que sí tienen Claude, Bedrock y Ollama (`finish_reason == MAX_TOKENS` debería lanzar
  `LLMResponseError`, ver `openspec/specs/llm-generation/spec.md`, requirement
  `generate-tool-retorna-dict-del-tool-use-input`). Hoy un `generate_tool` truncado devuelve un dict
  parcial o vacío sin error. Verificar el campo contra la SDK instalada y agregar el test. **Chico**.
  `extraccion-solo-tema-principal` (review 1 lente), 2026-12-14.
- [ ] **I-16** Chunking por secciones o encabezados: hoy es de tamaño fijo (512 tokens, 10% de solape,
  alineado a oraciones, `application/services/chunking.py`). Cambiarlo obliga a reingestar el corpus
  y se decide midiendo con Q-01 antes y después. **Medio**. Relevamiento contra lineamientos de RAG
  corporativo, 2026-11-26.
- [ ] **I-17** Las tablas de los PDF no se extraen con estructura: `pypdf` devuelve el texto lineal y
  las celdas quedan mezcladas. Mismo problema que I-08 para DOCX. **Medio**. Relevamiento contra
  lineamientos de RAG corporativo, 2026-11-26.

## Seguridad y permisos

- [ ] **S-01** Sensibilidad y acceso a la información (punto aparte que el usuario pospuso). La
  clasificación de los documentos es del admin de la KB (Tekiio); de nuestro lado queda la oferta de un
  listado de solo lectura de colección / nivel / usuarios con acceso. Engram #3132, 2026-10-08.
  **Parte A (mecanismo) verificada el 2026-10-27 por `matriz-acceso-retrieval`**: matriz exhaustiva
  Área × Nivel × sensibilidad contra pgvector y OpenSearch reales, sin fugas
  (`openspec/changes/archive/2026-10-27-matriz-acceso-retrieval/`). **Parte B (herramienta) existe
  desde el 2026-10-27 por `reporte-accesos`**: `python -m mobeats_kb.infrastructure.ops.access_report
  --org-id <uuid>` (runbook: `docs/setup/admin-content-grants-runbook.md` §Reporte de accesos;
  `openspec/changes/archive/2026-10-27-reporte-accesos/`). Ya corrió sobre dev el 2026-10-27.
  **Queda**: compartir ese reporte con Tekiio para que valide su configuración. Lo que surgió (hechos,
  no juicios): (1) Producto N2/N3 sin Público interno en las otras áreas, y Producto N2 con Talento
  Humano R sin P; (2) Talento Humano R concedido a N1/N2 de casi todas las áreas pero no a Comercial,
  SDM-Proyectos, Tecnología, ARCOR ni Customer Success N1; (3) Customer Success N1 tiene Arquitectura
  PR pero no el Talento Humano PR que tiene su N2; (4) grants cruzados sueltos: IA N1→Tecnología PR,
  IA N2→SDM-Localizaciones PR, Producto N1→Tecnología PR; (5) una colección vacía sin clasificar.
  **Evidencia de la corrida en dev (2026-10-27, solo lectura):** de 45 carpetas (15 áreas × P/R/C) solo
  5 tienen documentos, 120 indexados: Capacitaciones R 74 y P 3, Comercial & Ventas R 32, IA +
  Microproductos P 9 (1 de 10 sin indexar) y C 2. Patrón configurado: todo nivel ve el Público interno
  de todas las áreas; en la propia, N1 ve PRC, N2 PR y N3 P; Admin ve PRC en todas. Alcance por usuario:
  los 3 Admin 120 docs; Capacitaciones N1 y Talento Humano N1 86 (incluyen los 74 R de Capacitaciones);
  Comercial & Ventas N1 44; el resto 12. 8 de 13 usuarios siguen en Pendiente. Ningún usuario está
  hoy en Producto N2/N3, así que la observación (1) no afecta a nadie todavía.
  **Parte A verificada además de punta a punta en dev el 2026-10-29** (deploy de `20d0f114`, revisión
  107), con un usuario real de Capacitaciones Nivel 1 (matriz: su área P/R/C, todas las áreas P,
  Talento Humano R) y cinco documentos marcadores: vio Capacitaciones C, Talento Humano R y
  Administración y Finanzas P; **no** vio Talento Humano C ni Administración y Finanzas R. La consulta
  de control como Admin recuperó los cinco, y preguntados uno por uno, los dos prohibidos respondieron
  "no hay información". Los datos de prueba se borraron después. S-01 sigue abierto solo por compartir
  el reporte con Tekiio.
- [ ] **S-02** Drift de Terraform: `module "cognito"` (pool + Lambda Pre-Token) se sigue aplicando
  aunque el IdP ya es Google (`infra/terraform/main.tf:80`). **Chico**. `estado-actual.md` §9,
  2026-09-02.
- [ ] **S-03** El auto-login de demo (`NEXT_PUBLIC_DEV_AUTOLOGIN`) sigue en el código (login,
  `authorizedFetch`, `oidc`). Revisar o quitar. **Chico**.
- [ ] **S-04** RESIL-001: el 401 no tiene degradación elegante (decisión de producto); hoy cierra solo
  la propia pestaña **(sin verificar si alcanza)**.
- [ ] **S-05** Camino a producción (qa-gate, deploy-prod, security scan, WAF, rotar el secret de RDS,
  runner dentro de la VPC): diferido a propósito por la fase MVP. Engram #1707, 2026-07-28.
- [ ] **S-06** Integridad chunk-fuente (H2): ninguna restricción obliga a que `chunks.collection_id`
  sea igual al `sources.collection_id` de su fuente (dos FKs compuestas independientes, migración
  `20260605_0001_b3c4d5e6f7a8_create_sources_chunks.py`); la ingesta toma la colección del payload del
  job (`application/use_cases/ingest_document.py`). No es explotable hoy; un bug en ese camino daría a
  un chunk otra sensibilidad que la de su fuente. Arreglo: FK compuesta o trigger. **Grande**
  (migración), agrupar con P-01 + P-02. Archive de `matriz-acceso-retrieval`, 2026-10-27.
- [ ] **S-08** XLSX: el DOM que lxml construye para `styles.xml`, `workbook.xml`, las relaciones y el
  manifiesto no tiene tope propio de elementos ni de atributos (PPTX sí: `pptx_max_part_elements`,
  `pptx_max_part_attributes`), y no lo ve `tracemalloc`, así que el techo de 300 MiB de XLSX no lo
  cuenta. Medido el 2026-10-27 en `XLSXParser.parse`, por RSS: un `styles.xml` de 11,4 MiB con
  2.000.000 de `<ext/>` (subida de 19,8 KB) pica en 271 MiB y tarda 4,7 s; uno de 7,4 MiB con 200
  etiquetas de 4000 atributos —admitidas por los topes de forma de S-07— pica en 188 MiB y tarda
  16 s (verificación de duplicados cuadrática). El tope de 176 MiB descomprimidos permite ~15× eso:
  GB de RSS, por encima del límite de 1536 MiB del pod. Preexistente, no es forma de nombres.
  **Medio**. Vía probable: el guard ya distingue la lectura entera de un miembro (`read()`, lo que
  openpyxl pasa a lxml) de la incremental (`iterparse`); un tope de elementos y atributos para la
  entera, calibrado con libros reales. Apply de `xlsx-forma-nombres`, 2026-10-27.
- [ ] **S-09** Guard de forma XML: los mensajes de `ParseError` de `xml_shape_guard.py` interpolan
  `{part_name!r}` sin acotar, a diferencia de `xlsx_bounds._truncate_for_message`, que acota todo
  string controlado por el atacante antes de un mensaje, un log o el campo de error persistido. El
  nombre de la parte sale del zip subido. **Chico**, no bloqueante. RISK-002 del review de
  `xlsx-forma-nombres`, 2026-10-28.
- [ ] **S-10** XLS: el techo de 256 MiB de `test_xls_memory_ceiling.py` no cuenta las
  estructuras globales que xlrd carga al abrir el workbook, antes de proyectar la primera fila.
  El lente de RISK-003 del review de `ingesta-xls` estimó, por tamaño de asignación a 12 MiB de
  entrada: NAME ~450-550 MiB, runs de rich-text de la SST ~360 MiB, EXTERNSHEET ~300 MiB,
  LABELRANGES ~290 MiB y las listas de BOUNDSHEET ~100-180 MiB. Todas quedan bajo los 768 MiB
  que permite el spec y los 1536 MiB del pod, así que no bloquea. **Chico**, no bloqueante.
  RISK-003 del review de `ingesta-xls`, 2026-10-28.
- [ ] **S-11** Umbrales del rate limit de `GET /sources/{id}/download` sin medir: 30/min y 300/h
  por `(org, usuario)` (`SOURCE_DOWNLOAD_LIMIT_PER_MINUTE`/`_PER_HOUR`) son una propuesta de diseño
  (D21), no salen de uso real. Medir descargas legítimas por usuario en dev y ajustar en
  `values.yaml`; el límite acota el vaciado masivo con un token robado, no es la frontera.
  **Chico**. `inventario-documentos-por-cliente`, 2026-12-12.
- [ ] **S-12** RISK-001: envenenamiento de alias. La guarda de atribución no comprueba que un alias
  nuevo se relacione con el cliente de catálogo que el LLM eligió (`catalog_client_id`): un documento
  puede registrar un alias arbitrario bajo un cliente existente, y desde entonces la mención de ese
  alias lista a ese cliente. Exigir que la mención nueva comparta tokens con el nombre o los alias del
  cliente elegido, o tratarla como cliente nuevo. **Medio**. `inventario-documentos-por-cliente` (review 4R), 2026-12-12.
- [ ] **S-13** Auditoría de consultas para compliance: hoy la pregunta y sus fuentes solo quedan en
  `conversation_messages`, que es historial del usuario, borrable por él (hard delete) y visible solo
  para su dueño por RLS. No hay un registro inmutable de quién preguntó qué ni qué fuentes recibió.
  Hay que decidir retención y tratamiento de PII. **Grande** (migración). Relevamiento contra
  lineamientos de RAG corporativo, 2026-11-26.
- [ ] **S-14** La password del rol `mobeats_app` está commiteada y es la vigente en el RDS de dev en
  AWS. Aparece en: `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/versions/20260603_0001_a1b2c3d4e5f6_rls_multitenant.py`
  (`_APP_PASSWORD`), `infra/secrets/40-external-secret-app.yaml`, `apps/backend/src/mobeats_kb/api/settings.py`
  (DSN por defecto de `APP_DATABASE_URL`), `apps/backend/.env.example`, `charts/mobeats-kb/templates/secrets.yaml` e `infra/secrets/README.md`;
  además la citan los runbooks de `docs/setup/` y `scripts/demo-*.ps1` para el cluster local. Hay que
  rotarla en RDS **antes de dar acceso al repo** a terceros. El historial de git la conserva, así que el
  arreglo es la rotación, no reescribir el historial. Después, sacar el valor por defecto del código
  (que llegue solo por Secret). La migración necesita cuidado: las migraciones son inmutables, así que
  el literal no se edita en la que ya corrió; la rotación se hace con `ALTER ROLE` fuera de Alembic o en
  una migración nueva que no lleve el valor. **Chico** (operativo). Preparación del traspaso a Tekiio,
  2026-12-15.

## Deuda técnica y tooling

- [ ] **T-01** `bash.exe.stackdump` trackeado en la raíz del repo. **Chico**, commit aparte. Engram
  #3159, 2026-10-10.
- [ ] **T-02** 27 citas de spec sin resolver (de 2126); 12 son de `ollama-helm-deploy`, probablemente
  una capability retirada. Residuo del gate: 154 marcadores sin cita y el caso "citaba `a`; ahora" con
  el nombre vivo en la línea siguiente. Archive de `gate-de-citas-multilinea`, 2026-10-21.
- [ ] **T-03** 2 tests de `ChatPanel` en cuarentena con `it.skip` (`ChatPanel.test.tsx:776` y `:809`).
  **Chico**. CHANGELOG, 2026-07.
- [ ] **T-04** Frontend: RESIL-104 (sin chequeo de tamaño en el cliente), RESIL-107 (cancelación de
  subida, parcial), FIX-1 **(sin verificar)**. `estado-actual.md` §9.
- [ ] **T-05** Observabilidad: dashboards y alertas (B7.5) y OTel en el frontend (B7.4) diferidos;
  SigNoz local cuelga el `helm upgrade`. `estado-actual.md` §9.
- [ ] **T-06** El build corre siempre en CI y ADR-010 está desactualizado. **Chico**.
  `estado-actual.md` §9.
- [ ] **T-07** RELIABILITY-001: el caso e2e de `POST /query` en `test_access_matrix_retrieval.py`
  solo asevera las `sources` fusionadas; una rama léxica muerta pasaría. Hacer que asevere que la rama
  léxica respondió. **Chico**. Archive de `matriz-acceso-retrieval`, 2026-10-27.
- [ ] **T-08** Test de integración inestable bajo carga:
  `tests/integration/test_reingest_letter_spaced_pdfs.py::test_reingest_apply_times_out_per_source_and_keeps_enqueuing`
  (`stuck_after=0.5`) falló una vez en la suite completa y pasó 3/3 aislado; la rama que lo vio no
  toca ese archivo. **Chico**: darle margen al timeout o no depender del reloj. Gates de
  `ingesta-xls`, 2026-10-28.
- [ ] **T-09** Antes de subir RDS a pgvector 1.x, rediseñar el fallback exacto de
  `retrieval_adapter.py`. En 1.0.0 `hnsw.iterative_scan` vale `strict_order` por defecto: el índice
  devuelve `top_k` filas aproximadas y el fallback (`len(rows) < top_k`) nunca se dispara. Reproducido
  en 2 de 6 corridas de `test_narrow_scope_far_from_query_still_returns_its_top_k`; dev corre 0.8.1.
  Mientras tanto la imagen de tests y CI está fijada en `pgvector/pgvector:0.8.1-pg16`; al subir de
  versión, subirla junto con RDS. **Medio**. Ticket #55910, 2026-12-09.
- [ ] **T-10** El login no funciona en el cluster local: Keycloak acepta al usuario pero
  `POST /auth/session` responde `401 unauthorized_client`. El chart local no tiene un client de
  intercambio coherente con `mobeats-frontend` (el code se emite para el front y `mobeats-backend` no
  tiene redirectUris en el realm), ni cablea `OIDC_CLIENT_SECRET` ni las claves `SESSION_TOKEN_*`.
  Bloquea la instalación local sin asistencia. **Grande** (auth). Prueba de instalación limpia de
  `instalacion-local-reproducible`, 2026-11-25.
- [ ] **T-11** Sin credenciales de Vertex no hay generación de respuestas en local: el chart permite
  `appConfig.llmProvider: ollama`, pero no expone `OLLAMA_CHAT_MODEL`, solo descarga `bge-m3` y con el
  límite de 2 CPU de Ollama una respuesta supera el tope de 120 s. Incluye la fricción del mismo flujo:
  `demo-bootstrap.ps1` imprime "DEMO LISTA" sin esperar a Keycloak ni a Ollama, y re-correr
  `demo:ingest` omite las fuentes `failed` diciendo "quedaron en cola". **Chico**. Prueba de
  instalación limpia de `instalacion-local-reproducible`, 2026-11-25.

## Proceso

- [ ] **X-01** No hay release desde `v0.12.0` (2026-08-19): ~1350 commits en `dev` sin taggear, y
  `docs/architecture/estado-actual.md` quedó desactualizado (revisado por última vez el 2026-09-02).
  Nota 2026-10-29: `estado-actual.md` recibió una actualización **parcial** (ingesta PPTX/XLS,
  forma de nombres XLSX, matriz y reporte de accesos); el resto del trabajo posterior al 2026-09-02
  (Drive, Áreas, streaming, usuarios e invitaciones, entre otros) sigue sin reflejarse ahí ni en
  `[Unreleased]` del `CHANGELOG.md`.
  Nota 2026-10-29 (auditoría completa contra `origin/dev` en `cd11c20c`): **la parte de documentación
  quedó hecha** — `[Unreleased]` del `CHANGELOG.md` cubre todo lo posterior a `v0.12.0` (Drive, Áreas y
  Niveles, proyectos personales, streaming, usuarios e invitaciones, PPTX, XLS, migraciones) y
  `estado-actual.md` se re-auditó entero (rutas, puertos, values, jobs de CI, §9 apuntando a esta lista).
  **Queda abierto solo el release**: decidir versión, bumpear `apps/backend/pyproject.toml` y
  `apps/frontend/package.json`, mover `[Unreleased]` a su sección y taggear.
- [ ] **X-02** La nota de `CLAUDE.md` sobre "10% de citas sin resolver" quedó vieja: hoy son 27 de
  2126 (ver T-02).
- [ ] **X-03** Registrar los nuevos requerimientos de UAT. Engram #3293, 2026-10-22.
- Estructural, sin arreglo de nuestro lado: no hay receipts nativos de review (los lineages nunca
  pasan de la génesis). No se fabrican.

## Futuro (no planificado)

Capacidades de un RAG corporativo que hoy no corresponden. Se anotan con la condición que las
volvería necesarias. Relevamiento contra lineamientos de RAG corporativo, 2026-11-26.

- [ ] **F-01** Grafo de conocimiento (entidades y relaciones: cliente, proyecto, módulo, consultor)
  para preguntas que no están escritas en ningún párrafo ("¿qué clientes tienen el módulo X?",
  "¿quién implementó Y?"). Requisito previo: que las fuentes tengan autor, que hoy no existe
  (BB32 de `use-cases/06-desarrollo-it.md`). Se reconsidera con un corpus mayor o con una fuente
  estructurada conectada (CRM, OpenProject).
- [ ] **F-02** Text-to-SQL sobre datos estructurados. Hoy la guarda de agregación **rechaza** esas
  preguntas a propósito. Exige SQL de solo lectura que respete la RLS y la matriz Área × Nivel. Se
  reconsidera si aparece un caso concreto con un data warehouse o métricas de OpenProject/CRM.
- [ ] **F-03** Indexado de código por AST (tree-sitter). Los usuarios actuales no preguntan sobre
  código; aplicaría solo si se indexaran scripts de SuiteScript, caso no relevado.
- [ ] **F-04** Herencia de ACLs de Drive. Hoy el permiso sale de la carpeta P/R/C de cada Área y de
  la matriz Área × Nivel, no de lo compartido en Drive. Se vuelve **necesaria** apenas se indexe una
  fuente con permisos por persona (Drive personal, canales privados de Slack, proyectos de OpenProject
  con miembros): sin ella, el RAG mostraría lo que en el origen no se puede ver. **Grande** (permisos).

## Cerrados

<!-- Mover acá cada punto al cerrarlo: `- [x] **ID** … — cerrado AAAA-MM-DD por <change>` -->

- [x] **P-10** La pantalla de usuarios no tiene buscador general ni orden por columna (solo filtra por
  sujeto, `UsersTableSection.tsx:51`); replicar el patrón de fuentes (`lib/sourcesFilter.ts`,
  `lib/sourcesSort.ts`, `SortHeaderButton`). **Chico**. Pedido por el usuario, 2026-10-22.
  — cerrado 2026-10-22 por `usuarios-buscador-orden-y-alta-honesta`
- [x] **U-01** UAT-54777 (OpenProject work package 54777, reportado por Nahiz): el alta de fuentes
  por Área solo acepta `.csv`. Causa: `NewAreaSourceModal` hardcodea `.csv`, `text/csv` y 5 MB, y no
  consulta `GET /collections/{id}/sources/formats`; el backend ya acepta PDF, DOCX, XLSX, CSV, TXT,
  Markdown y JSON. **Chico**, solo frontend. 2026-10-22. — cerrado 2026-10-22 por
  `alta-de-fuente-formatos-del-backend`
- [x] **U-02** UAT-54779 (OpenProject work package 54779, reportado por Nahiz): "No llega el mail al
  usuario al crear usuario y enviar invitación". Causa: el sistema nunca envía mails; `POST /users`
  solo crea la fila `pending` (`api/routers/users.py:530`) y no hay integración de correo. Se parte en
  dos: **U-02a** el alta deja de prometer un mail — **cerrado 2026-10-22 por
  `usuarios-buscador-orden-y-alta-honesta`** (el botón dice "Crear usuario" y el éxito muestra el
  link de la app para pasárselo a la persona); **U-02b** (Grande) envío real de la invitación por AWS SES (ya habilitado en la cuenta de Tekiio) y botón
  de reenvío para usuarios `pending`, pedido por el usuario el 2026-10-22. Se toma en el ciclo
  Grande `usuarios-invitacion-y-borrado` junto con P-11 (decisión del usuario, 2026-10-22; P-01/P-02
  quedan para el Grande siguiente). 2026-10-22.
  — cerrado 2026-10-23 por `usuarios-invitacion-y-borrado` (U-02b: envío por SES detrás de un flag
  apagado y reenvío para `pending`; encenderlo en dev queda como U-03)
- [x] **P-11** No se pueden borrar ni desactivar usuarios: no existe `DELETE /users/{id}`, y `PATCH`
  solo cambia nivel y subárea (`users.py:230-232`); `inactive` solo se alcanza por SQL a mano.
  Un usuario cargado por error o de prueba queda para siempre. Hay que definir
  qué pasa con sus conversaciones, feedback y proyectos personales. **Grande** (agrupado con U-02b en
  `usuarios-invitacion-y-borrado`). Surgió del smoke test de UAT-54779, 2026-10-22.
  — cerrado 2026-10-23 por `usuarios-invitacion-y-borrado` (`DELETE /users/{id}` para `pending`,
  `PUT /users/{id}/deactivation` para desactivar y reactivar)
- [x] **U-03** Encender el envío de invitaciones en dev: el código de U-02b se embarcó **inerte**, así que
  no salía ningún mail. Procedimiento en `docs/setup/invitaciones-ses-runbook.md`. **Chico** (configuración,
  sin código). Surgió del cierre de U-02b, 2026-10-23.
  — cerrado 2026-10-27 por `encender-invitaciones-dev`: `plan:dev` agregó solo `SesSendInvitation`,
  `apply:dev` y `deploy:dev` (revisión 105) OK; envío real desde la UI entregado en 4 s a la bandeja de
  entrada, con SPF, DKIM y DMARC en pass, y el nombre visible NO choca con `ses:FromAddress`; el reenvío
  antes de 60 s devuelve 429
- [x] **S-07** XLSX: amplificación por la forma de los nombres XML, el mismo mecanismo que RISK-001
  de `ingesta-pptx`. `xlsx_bounds.py` (~L228, `[Content_Types].xml`) parsea con `defusedxml`
  `iterparse` acotando solo bytes y elementos, y openpyxl lee hojas y `sharedStrings` con el mismo
  `iterparse` (`xlsx_parser.py` ~L74-90). El parser conserva cada nombre expandido distinto
  `{uri}local` toda la parte y expat copia la URI en cada nombre: con la misma primitiva, URI de
  64 KiB × 200 nombres = parte de 0,06 MiB y pico de 25,5 MiB (397×); URI de 128 KiB × 400 nombres =
  0,13 MiB y 100,9 MiB (786×); un mismo nombre repetido es CPU ∝ URI × elementos. Preexistente.
  **Medio**. Si el lector gobernado de `pptx_bounds.py` (`_MarkupScanner`, URI acotada al
  declararse, nombres distintos por parte) se extrae a un helper compartido, reusarlo es barato;
  openpyxl no expone su parser, así que las hojas piden otra vía. Review de `ingesta-pptx`,
  2026-10-27. **Implementado** por `xlsx-forma-nombres` (2026-10-27): el guard
  de `pptx_bounds.py` pasó a `xml_shape_guard.py`, compartido con PPTX, y XLSX abre el libro con los
  tres pasos de `load_workbook` sobre un zip cuyo `open()`/`read()` pasan cada miembro por el guard
  (`xlsx_max_tag_bytes`, `xlsx_max_xml_name_chars`, `xlsx_max_part_distinct_names`, regla NUL).
  — cerrado 2026-10-28 por `xlsx-forma-nombres` (commits `e3d56e3b`, `75a2e4b7`, `4c0bbee5`; RISK-001
  corregido en `cb99f1d7`; archivado en `openspec/changes/archive/2026-10-28-xlsx-forma-nombres/`).
  S-08 y S-09 siguen abiertos.
- [x] **I-09** Botón «Reintentar» en la tabla de fuentes para una fuente `failed`: hoy la re-encola
  solo el equipo, con el comando de operación `infrastructure/ops/reenqueue_failed_sources.py`
  (`--org-id` obligatorio). El botón necesita un endpoint propio con chequeo de permisos sobre la
  colección (quién puede reintentar una fuente ajena), reutilizando el flip condicional
  `failed`→`queued` del comando; reemplaza al comando para los usuarios finales. La copia de
  `embedding_throttled` no promete el botón hasta que exista. **Grande** (permisos). Diferido por
  `resiliencia-throttling-embeddings`, 2026-11-13. **Reclasificado a Medio**: toda la superficie de
  fuentes ya exige el sujeto Admin (`require_admin_subject()`) y `sources` no tiene columna de autor,
  así que "fuente ajena" no es una distinción que exista y el reintento no toca permisos (ver
  `proposal.md` del cambio).
  — cerrado 2026-11-17 por `reintentar-fuentes-fallidas`
  (`POST /collections/{collection_id}/sources/{source_id}/retry` con lista cerrada de seis códigos
  reintentables, botón «Reintentar» por fila y «Actualizar fuentes» en la barra; el comando de
  operación reusa el mismo caso de uso y la misma lista)
