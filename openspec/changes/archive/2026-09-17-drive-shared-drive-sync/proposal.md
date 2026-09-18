# Propuesta: drive-shared-drive-sync

**Carril**: Grande (migración + superficie de credenciales + reclasificación de contenido sensible).
**Entrega**: `single-pr` con `size:exception` aceptado por el usuario.
**Trazabilidad**:
`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md` — UC-A2 (`:63-70`,
validación del link), gap 5.5 (`:306-311`, qué cuenta como "accesible"), resoluciones 5 y 6
(`:583`, `:626`) y §7.1 (`:638-655`, recorte de la ruta relativa).
Deuda declarada que este ciclo paga: `openspec/specs/areas-folders-levels/spec.md:6-8` —
*"adapter de Drive, validación del link de UC-A2, detección de cambios, ruta relativa §7.1"*.
Decisión de credencial y evidencia: `docs/setup/service-account-drive-unidad-compartida.md`,
`apps/backend/scripts/drive_read_probe.py`, Engram `drive-sync/fase-4-read-probe`,
`drive-sync/scope-anchor`, `drive-sync/update-and-delete-semantics`,
`drive-sync/retention-decisions`.

## Intención

Las 3 carpetas de sensibilidad de cada Área ya se pueden vincular a Drive, pero **el vínculo no
hace nada**: `PUT /areas/{area_id}/folders/{sensitivity}/link` persiste un string sin verificarlo
(`api/routers/areas.py:736`), `SourceType.GOOGLE_DRIVE` se encola pero nunca se descarga
(`infrastructure/workers/ingest.py:20`: *"no real google_drive download"*), y la columna
`Sincronización` de `/sources` renderiza un Switch permanentemente `disabled` porque no hay
endpoint detrás (`SourceTableRow.tsx:114-138`). El contenido de Tekiio sigue entrando a mano.

Lo que desbloquea el ciclo ahora: **la credencial dejó de ser una incógnita**. El 2026-09-16 corrió
en dev la cadena completa IRSA → Workload Identity Federation → impersonación de
`kb-drive-reader@account-unidad-compartida.iam.gserviceaccount.com` → Drive API listando 3 archivos
de la unidad `0AF-PV7h2uHOtUk9PVA`, **sin ninguna clave almacenada**. Ya no hay que diseñar contra
una hipótesis de autenticación.

## Alcance

### Dentro

| # | Entregable | Referencia |
|---|---|---|
| 1 | **Adapter de Drive** (`DrivePort` + adapter): credencial por WIF sin claves, `files.list/get/export`, `changes.getStartPageToken/list` con `supportsAllDrives` | deferral 1 |
| 2 | **Validación del link en UC-A2**: lectura efectiva con la service account; si falla, **no guarda** | UC-A2 `:68`, gap 5.5 `:306-311` |
| 3 | **Motor de sync incremental** por cursor de unidad compartida, detrás de una abstracción de corpus | deferral 3 |
| 4 | **Migración**: tabla de cursores por unidad, tabla de estado por archivo, mapa `folder_id → collection_id`, `driveId`/`folderId` derivados del link | — |
| 5 | **Export de nativos de Google** (Docs/Sheets/Slides) a un MIME que los parsers ya soportan | riesgo R3 |
| 6 | **Dedupe por hash del contenido exportado**, no por `modifiedTime` | `source-duplicate-detection` |
| 7 | **Ruta relativa**: se almacena completa, se muestra **sin su primer segmento** | §7.1 `:654` |
| 8 | **Políticas R2 y M3** (ver D8/D9) y desambiguación 404/403 antes de actuar | Engram `retention-decisions` |
| 9 | **Backing del Switch de Sincronización** + estado de sync visible en `/sources` | `sources-management/spec.md:946-948` |
| 10 | **Cron arq de sync**, con el precedente de `reconcile_orphaned_sources` (`worker_settings.py:626`) | — |

### Fuera

| Ítem | Por qué |
|---|---|
| **Webhooks push de Drive** (`changes.watch`) | El cron por cursor cubre el requisito; el push agrega endpoint público, renovación de canales y verificación de firma. Evolución, no MVP. |
| **R3 (purga temporizada) y M2 (reclasificación automática al más restrictivo)** | Tekiio todavía no decidió. Se implementan los defaults que no preemptan su decisión (D8, D9). |
| **Borrado destructivo disparado por el sync** | El `DELETE /collections/{id}/sources/{id}` purga S3 de forma irreversible (`sources.py:1271`). El sync NUNCA lo invoca. |
| **PPTX y OCR** | Fuera del set de parsers vigente; postergados con el rediseño de UI. |
| **DWD / OAuth por usuario** | Cerrado por D7 (prohibido guardar refresh tokens) y superado por la Opción A confirmada. |
| **Fase 5 de Tekiio** (unidades reales por Área, IDs definitivos) | Dependencia externa. El ciclo se diseña credential-independent y se cablea con la unidad de prueba. |
| **§5.4 "fuentes propias"** | Sigue sin definición en el requerimiento. |
| **Mapeo de permisos de Drive a RBAC** | La sensibilidad la fija la carpeta vinculada, no el ACL de Drive. |

## Capabilities

### Nuevas

- `drive-connector`: puerto y adapter de Drive — credencial por WIF sin claves, listado, descarga,
  `files.export` de nativos, y la **verificación de accesibilidad** que UC-A2 exige.
- `drive-sync`: motor incremental — cursor por unidad compartida, estado por archivo, resolución de
  ancestros `folder_id → collection_id`, políticas de retención y de movimiento, y el cron.

### Modificadas

- `api-endpoints` — **verificado**: `:1491-1526` declara textualmente `MUST NOT validar que el link
  sea accesible` y el scenario *"no valida accesibilidad de Drive — declarado, no un bug"*. Este
  ciclo **invierte ese MUST NOT** y retira/invierte el test que lo fija
  (`tests/integration/test_areas_write_surface.py:845`). Suma los endpoints de sync.
- `areas-folders-levels` — el encabezado `:6-8` declara los cuatro deferrals; dejan de estar fuera
  de alcance.
- `sources-management` — `:946-948` obliga al Switch a renderizarse siempre `disabled`
  *"no existe ningún endpoint de sync/resync"*. Ese MUST cae. Suma la ruta relativa recortada.
- `ingestion-pipeline` — rama real de descarga para `google_drive` (`ingest.py:20`).
- `source-config-schema` — `GoogleDriveConfig` hoy es `{folder_id}` (`source_config.py:45`); el sync
  necesita identidad de **archivo**, no solo de carpeta.
- `queue-arq` — nuevo cron y su política de reintentos.
- **Candidatas, la fase spec MUST grepearlas antes de asumirlas**: `rls-multitenancy` (las tablas
  nuevas necesitan policy), `reingestion`, `source-duplicate-detection`, `secrets-config`,
  `frontend-app-shell`.

## Decisiones cerradas

| # | Decisión | Justificación |
|---|---|---|
| D1 | Credencial: **SA de Tekiio impersonada por WIF desde IRSA**, cero claves almacenadas | Verificado end-to-end el 2026-09-16. Requiere `drive.googleapis.com` **y** `iamcredentials.googleapis.com`. |
| D2 | Detección de cambios por **`changes.list` con un cursor por unidad compartida** | La API no permite acotar un feed de cambios a una carpeta: solo por unidad o por corpus de cuenta. |
| D3 | El motor se escribe contra una **abstracción de corpus** ("dame los file ids que cambiaron desde este cursor") | Evita ramificar el pipeline si aparece un escenario mixto (unidad compartida + carpeta compartida). |
| D4 | Mapa cacheado **`folder_id → collection_id`** + resolución de ancestros solo para padres desconocidos | La unidad de vinculación del producto es la carpeta; la del feed es la unidad. |
| D5 | **UC-A2 se cumple en su versión fuerte**: "accesible" = la service account tiene **lectura efectiva** | Gap 5.5: las otras dos lecturas (URL bien formada / carpeta existe) dejan que la ingesta falle después. |
| D6 | Ruta relativa **almacenada completa, mostrada sin el primer segmento** | Ese segmento ES la carpeta de sensibilidad; mostrarlo filtra la clasificación (§7.1). El recorte va en presentación y lleva test propio. |
| D7 | Dedupe por **hash del contenido exportado**, nunca por `modifiedTime` | Abrir y volver a guardar un Google Doc mueve `modifiedTime` con cero cambio de contenido, y reingestar re-embeddea todos los chunks. Los nativos no tienen `md5Checksum`. |
| D8 | **Retención = R2**: soft-delete de chunks inmediato, **nunca purgar la copia cruda** | Tekiio no decidió. R2 corta el retrieval igual que R1/R3 y no destruye nada; pasar a R3 es agregar un temporizador, no rehacer. |
| D9 | **Movimiento = M3 con suspensión**: ningún movimiento entre sensibilidades reclasifica solo; el documento queda **suspendido** (fuera del retrieval) esperando acción humana | Pasar a M2 es relajar una guarda. **Ojo**: M3 "no hacer nada" sería inseguro en la dirección restrictiva (un doc movido a Confidencial seguiría respondiendo como Público interno); por eso la suspensión es parte de la decisión, no un adorno. |
| D10 | Ante `removed` del feed, **desambiguar con `files.get`**: 404 = desapareció, 403 = perdimos acceso | `includeRemoved=true` informa las dos con la misma señal. Tratar una pérdida de acceso como borrado destruiría la única copia. |

## Las tres preguntas previas a delegar

1. **¿Qué pierde el usuario que hoy tiene?** Las fuentes `manual` preexistentes en una collection
   que después se vincula a Drive **no aparecen en el feed de Drive**. Un reconciliador ingenuo las
   leería como huérfanas y las borraría. **Requisito**: el sync MUST operar solo sobre filas cuyo
   origen es Drive, y la subida manual MUST seguir funcionando en una collection vinculada.
2. **¿Qué pasa si la operación async resuelve cuando el componente ya no está?** El sync es
   inherentemente diferido: el usuario dispara y navega. Un `onSuccess` de nivel hook de TanStack
   sobrevive al desmontaje (ya costó un CRITICAL en este repo). **Requisito**: el estado de sync se
   lee del servidor, no de un callback de mutación; ningún toast ni invalidación depende de que la
   fila siga montada.
3. **¿Qué controles navegan a la URL que este cambio congela?** El detalle de Área y `/sources` son
   las dos vistas que pasan a tener estado que cambia solo. Un `<Link>` a la URL actual no produce
   cambio de estado (bug de "Nueva consulta", reportado dos veces). **Requisito**: refresco por
   invalidación de query o polling, nunca por navegación a la misma ruta.

## Módulos y servicios afectados

| Área | Impacto | Qué cambia |
|---|---|---|
| `.../infrastructure/adapters/drive/` | Nueva | Adapter de Drive + credencial WIF |
| `.../application/ports/` | Nueva | `DrivePort` |
| `.../infrastructure/persistence/postgres/versions/` | Nueva | Cursores por unidad, estado por archivo, `driveId`/`folderId` de la collection |
| `.../api/routers/areas.py:704-743` | Modificada | `put_folder_link` valida antes de persistir |
| `.../infrastructure/workers/ingest.py:20` | Modificada | Rama real de descarga `google_drive` |
| `.../infrastructure/workers/` | Nueva | Worker y cron de sync |
| `.../infrastructure/adapters/queue/worker_settings.py:620-640` | Modificada | Registro del cron |
| `.../api/routers/sources.py` | Modificada | Endpoints de estado/disparo de sync (sin tocar el DELETE destructivo) |
| `.../api/schemas/source_config.py:37-45` | Modificada | Identidad de archivo de Drive |
| `apps/frontend/components/molecules/SourceTableRow.tsx:114-138` | Modificada | Switch con backing real |
| `apps/backend/tests/integration/test_areas_write_surface.py:845` | Removida/Invertida | El test que fija "no valida el link" |
| `infra/` + Helm | Modificada | Variables de WIF y APIs habilitadas |

## Riesgos

| # | Riesgo | Sev. | Prob. | Mitigación |
|---|---|---|---|---|
| R1 | **Pérdida de acceso tratada como borrado** destruye la única copia cruda | Crítica | Media | D10 obligatorio + D8 (el sync nunca llama al DELETE destructivo). Test que prueba que un 403 NO purga. |
| R2 | **Reclasificación silenciosa** de Confidencial a Público interno por un arrastre en Drive | Crítica | Media | D9: suspensión en ambas direcciones. Test por dirección. |
| R3 | **`files.export` sin evidencia**: la unidad de prueba no tenía nativos de Google | Alta | Alta | Pedir a Tekiio un Google Doc en la unidad de prueba **antes** de apply. Si no llega, el export se entrega detrás de un test de contrato con doble y se declara no ejercitado. |
| R4 | **Tormenta de reingesta**: `modifiedTime` ruidoso re-embeddea todo el corpus | Alta | Alta | D7 (hash del contenido exportado) + techo de ítems por corrida. |
| R5 | El sync encola cientos de fuentes y el janitor `reconcile_orphaned_sources` las marca `failed` al superar el umbral de staleness | Media | Media | **A verificar en design, no es una afirmación**: medir el umbral contra el throughput real y acotar el batch por corrida. |
| R6 | **MUSTs colgados** al invertir tres requirements vivos (`api-endpoints:1495`, `sources-management:946`, `areas-folders-levels:6`) | Alta | Alta | Deltas explícitos de los tres, y grep de cada nombre de test citado. Sería la enésima instancia del repo. |
| R7 | **El link es una URL, no un `folder_id`**: `collections.drive_link` es texto libre y no hay `driveId` almacenado | Media | Alta | Parseo del link + resolución a `driveId` en la validación de D5, persistido en la migración. |
| R8 | **Semántica del Switch por fila**: la unidad de sync es la **carpeta vinculada**, no la fuente | Media | Alta | Definir en spec si el control es indicador de solo lectura o un opt-out por fuente. Hoy el requerimiento no lo dice. |
| R9 | R2 (retención indefinida) es **incompatible con una obligación de eliminación a pedido** si Tekiio confirma que la tiene | Alta | Baja | Declarado: si Tekiio responde que existe la obligación, R2 deja de ser válido y se pasa a R1/R3 antes de producción. |

## Plan de rollback

- **Migración**: `alembic downgrade` elimina cursores y estado por archivo. Es **aditiva** — no
  toca `sources`, `chunks` ni `collections` salvo las columnas nuevas de Drive — así que el
  downgrade no destruye contenido ingerido. La pérdida es el cursor: el sync siguiente vuelve a
  tomar `getStartPageToken` y arranca desde "ahora", sin re-procesar histórico.
- **Feature flag**: el cron de sync se registra apagado por configuración. Apagarlo devuelve el
  sistema al comportamiento actual (ingesta manual) sin revertir código.
- **Validación de link**: si la verificación contra Drive resulta inestable en producción, se
  degrada a advertencia sin bloquear el guardado, mediante configuración, sin revertir el PR.
- **Datos**: como D8 prohíbe purgar la copia cruda y todo borrado es soft-delete, cualquier
  reversión es recuperable. Rollback real en producción = restore, no downgrade.

## Dependencias

- **Tekiio**: Fase 5 (unidades reales por Área con las 3 carpetas de sensibilidad como primer
  nivel, SA como Lector, IDs), decisiones R1/R2/R3 y M1/M2/M3, respuesta sobre obligaciones de
  eliminación a pedido (R9), y **un Google Doc nativo en la unidad de prueba** (R3).
- `iamcredentials.googleapis.com` habilitada además de `drive.googleapis.com`.

## Criterios de éxito

- [ ] `PUT .../folders/{sensitivity}/link` con un link inaccesible para la SA responde error y
      **la fila no queda vinculada** (UC-A2).
- [ ] Un archivo agregado a la carpeta vinculada aparece ingerido tras una corrida del cron, sin
      intervención manual.
- [ ] Un `removed` con `files.get` → 403 deja la copia cruda **intacta** en S3; con 404 hace
      soft-delete de chunks y tampoco purga (D8).
- [ ] Abrir y guardar un Google Doc sin cambiar contenido **no** dispara reingesta (D7).
- [ ] La ruta relativa mostrada **no** contiene `Público interno` / `Restringido` / `Confidencial`
      como primer segmento, y la almacenada **sí** (§7.1).
- [ ] Mover un archivo entre carpetas de distinta sensibilidad **suspende** el documento en ambas
      direcciones y no reclasifica (D9).
- [ ] Una fuente `manual` en una collection vinculada a Drive sobrevive a una corrida completa
      de sync.
- [ ] `grep` de los tres requirements invertidos no deja ningún MUST vivo que diga que el link no
      se valida ni que el Switch no tiene backing.
