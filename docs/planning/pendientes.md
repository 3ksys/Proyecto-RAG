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
- [ ] **P-04** Generación de documentos: `POST /generate` encola `generate_document_stub`, sin worker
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

## Rendimiento

- [ ] **R-01** La reescritura de los seguimientos (~1 s en serie) es ~45% de su TTFT (~2,1 s).
  Opciones: retrieval con la pregunta literal en paralelo, o reescritura más rápida. Medir antes y
  después con `evaluate_answers`. **Chico/Medio**. Engram #3292, 2026-10-22.
- [ ] **R-02** Arranque en frío de ~2–3 s en la primera consulta después de un rato sin uso
  (establecimiento de conexión). Una sola muestra: medir más antes de actuar. Engram #3292, 2026-10-22.
- [ ] **R-03** Prueba manual 8.2 del streaming (render incremental a través del ALB, voto que
  sobrevive la recarga, turno fallido) sin tildar en el `tasks.md` archivado **(sin verificar si se
  hizo)**. Archive de `streaming-e-hilo-de-conversacion`.

## Ingesta

- [ ] **I-01** PPTX y OCR: pospuestos por decisión del usuario, no cancelados; PPTX reconfirmado como
  pendiente el 2026-10-22 al revisar UAT-54777. Engram #2013, 2026-08-18.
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
  convertir a `.docx`/`.xlsx`.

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

## Proceso

- [ ] **X-01** No hay release desde `v0.12.0` (2026-08-19): ~1350 commits en `dev` sin taggear, y
  `docs/architecture/estado-actual.md` quedó desactualizado (revisado por última vez el 2026-09-02).
- [ ] **X-02** La nota de `CLAUDE.md` sobre "10% de citas sin resolver" quedó vieja: hoy son 27 de
  2126 (ver T-02).
- [ ] **X-03** Registrar los nuevos requerimientos de UAT. Engram #3293, 2026-10-22.
- Estructural, sin arreglo de nuestro lado: no hay receipts nativos de review (los lineages nunca
  pasan de la génesis). No se fabrican.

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
