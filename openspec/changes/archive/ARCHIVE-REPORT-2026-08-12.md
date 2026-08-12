# Reporte de archivado — 2026-08-12

**Primera ejecución de la fase archive en este proyecto.** Hasta hoy `openspec/specs/` y
`openspec/changes/archive/` contenían únicamente `.gitkeep`, sin cambios desde el commit
inicial `68b1be8`. Los 11 cambios acumulados se archivan de una sola vez.

## Qué se hizo

- **11 cambios** archivados, con sus **65 archivos de delta spec** intactos bajo `archive/`.
- **57 capabilities** mergeadas a `openspec/specs/<capability>/spec.md`.
- 51 capabilities provienen de un único cambio (`ADDED` solamente, copia directa).
- 6 capabilities son cadenas multi-cambio y requirieron lógica de merge:
  `api-endpoints`, `ingestion-pipeline`, `text-parsers`, `chunking-bge-tokenizer`,
  `sources-management`, `frontend-auth`.

### Orden de merge aplicado

```
bloque-0 … bloque-8   (bases; entre sí son intercambiables: capabilities disjuntas, sin colisiones)
        ↓
web-source-upload-and-delete
        ↓
sources-debt-paydown
```

Los dos últimos pasos son **estrictamente ordenados**. Invertirlos regresa el mandato de la
opción vacía siempre presente en el select de `content_type` y el escenario de MIME no
reconocido a un texto anterior más débil. Confirmado por dos vías independientes: los
timestamps de primer add en git, y los punteros `| Base spec |` declarados en los deltas de
agosto.

### Convención de encabezado

En los specs mergeados el encabezado de operación es `## Requirements`, no
`## ADDED Requirements`. Un spec principal no es un delta: una vez mergeado, todo requisito
que sobrevive es simplemente un requisito. No se conserva `## MODIFIED Requirements` como
encabezado; la procedencia de un requisito que vino de un bloque `MODIFIED` queda registrada
en la sección de restauración del archivo, no en el título.

## Decisión explícita: se restauró lo que los deltas condensados habían perdido

Tres de los cinco bloques `MODIFIED` del corpus **no eran copias completas**. La convención
copy-then-edit existe precisamente para que archivar no pierda escenarios, y estos tres la
incumplían: eran reescrituras condensadas. Aplicarlos literal habría borrado criterios de
aceptación, referencias a tests y cláusulas normativas.

Nada en los cambios de agosto contradecía el material perdido — se cayó por redacción
condensada, no por decisión de producto. Por eso **se restauró**, y el spec mergeado es
deliberadamente **más completo que la suma literal de los deltas**.

Dos reglas del propio `openspec/config.yaml` respaldan la decisión:

- `config.yaml:46` — `Usar keywords RFC 2119 (MUST, SHALL, SHOULD, MAY)`
- `config.yaml:47` — `Cada spec debe mapear a al menos un caso de prueba futuro`
- `config.yaml:66` — `Advertir antes de mergear deltas destructivos`

Los `MODIFIED` que arrancaban las líneas `_Verificación_` violaban `:47`. Y `:66` establece
que un merge destructivo no es el comportamiento por defecto: exige advertencia previa.

### Restaurado, con origen

| Capability | Qué se restauró | Origen |
|---|---|---|
| `sources-management` | 4 escenarios por tipo de fuente (`google_drive`, `openproject`, `transcript`, `video`) + sus 4 tests vitest | `bloque-6-frontend/specs/sources-management/spec.md:98-128` |
| `sources-management` | Cláusula normativa: los nombres de campo deben coincidir con `source_config.py`; prohibición de inventar `api_key`/`project_url`/`text` | `bloque-6-frontend/specs/sources-management/spec.md:94-96` |
| `sources-management` | **Los 4 escenarios** de validación cliente (el delta había dejado caer los 4, no 2) | `bloque-6-frontend/specs/sources-management/spec.md:156,165,174,185` |
| `sources-management` | Cláusula de frontera arquitectónica: prohibición de `fetch` directo desde el organismo | `bloque-6-frontend/specs/sources-management/spec.md:149-151` |
| `sources-management` | Cláusula de contrato de tipos: `CreateSourceRequest` espeja el schema Pydantic | `bloque-6-frontend/specs/sources-management/spec.md:153-154` |
| `sources-management` | Párrafo de `name` requerido + botón de submit + naturaleza defensiva de la validación | `bloque-6-frontend/specs/sources-management/spec.md:142-147` |
| `ingestion-pipeline` | 2 escenarios de fixture real (PDF y DOCX) + sus tests | `bloque-3-api-ingesta/specs/ingestion-pipeline/spec.md:58-64,66-71` |
| `ingestion-pipeline` | Template concreto de clave de storage `mobeats-kb-raw/{org_id}/{source_id}/{filename}`, conservado **junto** a la referencia a `storage_key` del delta | `bloque-3-api-ingesta/specs/ingestion-pipeline/spec.md:41` |
| `frontend-auth` | 4 líneas `_Verificacion vitest:_` arrancadas por el delta | `bloque-6-frontend/specs/frontend-auth/spec.md:313,323,333,341` |
| `frontend-auth` | Mitad positiva de una cláusula amputada (`los componentes usan hooks de lib/api/hooks.ts`) | `bloque-6-frontend/specs/frontend-auth/spec.md:303-304` |

### Dos referencias rotas que la restauración arregló

Los deltas condensados dejaron **dos frases auto-referenciales que se vuelven irresolubles**
en el momento en que sobreescriben el texto al que apuntan:

1. `renderizan exactamente los mismos campos que antes` — apunta a las listas de campos por
   tipo que el propio delta eliminaba.
2. `la misma forma de payload que antes` — apunta al escenario con la forma literal del
   payload, que el delta también eliminaba.

Ambos escenarios fueron reescritos para enunciar el invariante real, ahora que el material
restaurado carga los detalles explícitamente.

### No se restauró (deliberadamente, con razón escrita en el archivo)

- `test_manual_fields_shows_filename_and_content_type` — el campo de texto libre `filename`
  fue eliminado a propósito; su reemplazo es legítimo.
- `test_manual_source_ingestion_produces_chunks_with_metadata` y
  `test_raw_saved_to_minio_before_chunks_persisted` — escenarios base legítimamente
  superados por el delta.

## CAVEATS — lo que este archivado NO afirma

Archivar un cambio afirma que sus requisitos son la línea base entregada. Estas salvedades se
registran aquí en lugar de lavarse, porque la afirmación no es igual de fuerte en todos los
casos.

1. **`bloque-3-api-ingesta` y `bloque-4-embeddings` — marcas `[x]` retroactivas.** El propio
   `tasks.md:19` de ambos declara que las marcas se aplicaron por inferencia desde la entrega
   posterior y que **"NO se re-verificó cada ítem uno por uno"**. Sus releases (v0.4.0/v0.5.0)
   y todo el stack aguas abajo son reales, pero la afirmación descansa en inferencia
   transitiva, no en evidencia por requisito.

2. **`bloque-6-frontend` — contabilidad contradictoria.** Se archivó con 3 de 19 tareas
   tildadas. La auditoría previa al archivado verificó **artefacto por artefacto** que todo lo
   que las 16 tareas sin tildar nombran existe en disco y está testeado. El código está; lo
   que faltaba era el registro. Queda constancia acá de que la verificación se hizo al
   archivar.

3. **`bloque-8-deploy-aws` — alcance parcial.** Sus dos deltas (`bedrock-embedding-adapter`,
   `embedding-provider-switch`) están completos. El resto de B8 (ECR, add-ons, secrets,
   Helm/EKS, DNS) está declarado fuera de alcance en su propio `proposal.md`. Ese trabajo se
   entregó después como v0.9.0, pero **no está cubierto por ningún delta de este cambio**.
   Este archivado NO debe leerse como "B8 completo".

4. **Nueve de once cambios no tienen ningún artefacto de verificación.** Ni `reviews/`, ni
   `delivery.md`, ni reporte de verify. Solo `web-source-upload-and-delete` (3 linajes de
   review) y `sources-debt-paydown` (ledger + receipt + verify) los tienen. No se fabricaron
   receipts inexistentes.

5. **`bloque-7-observabilidad` — divergencia viva spec vs repo, PENDIENTE DE DECISIÓN.** Ver
   la nota `DESVIACIÓN CONOCIDA` en `openspec/specs/signoz-helm-deploy/spec.md`. Resumen: el
   requisito `doble-toggle-por-perfil-correcto` manda el perfil completo, y
   `charts/mobeats-kb/values-local.yaml:326,333` tienen `observability.enabled: false` y
   `otelCollector.enabled: false`. El `false` **no fue descuido**: el comentario del propio
   archivo explica que con `observability.enabled: true` y sin Service del collector, el
   exporter OTLP de la api reintenta y degrada a CrashLoop. Los otros dos perfiles
   (`values-local-minimal.yaml`, `values-aws.yaml`) sí satisfacen la tabla. Decisión pendiente:
   enmendar el requisito para registrar la excepción del perfil demo, o restaurar el values.
   Adyacente y también anotado: el tag pineado del collector (`values.yaml:240`, `0.115.0`,
   Docker Hub) ya no resuelve — la imagen migró a GHCR (`ErrImagePull`), lo que cae bajo el
   requisito `imagenes-siempre-pineadas-never-latest`. Confirmado desde evidencia del repo,
   **no validado por red**.

## Huecos del corpus de specs — registrados, NO inventados

Dos requisitos se apoyan en cosas que ningún spec define. No se fabricaron los requisitos
faltantes; se dejó constancia en los archivos afectados.

1. **`GET /projects/{project_id}/sources` está restringido pero nunca especificado.** Dos
   cambios agregan requisitos sobre los ítems de su respuesta, y `bloque-3-api-ingesta` nunca
   especifica el endpoint de listado. El spec mergeado restringe un endpoint que no define.

2. **`storage_key` se usa normativamente y no está definido en ningún `### Requirement:`.** Su
   única otra aparición en el árbol es una nota de reconciliación en prosa. Por eso el template
   concreto de clave se conservó junto a la referencia a `storage_key`: para que el requisito no
   dependa de un campo que ningún spec establece.

## Divergencia retenida a sabiendas — no reconciliar

`source-config-schema` congela `ManualConfig` como `{filename, content_type}` mientras el
frontend eliminó el `filename` de texto libre. Esto está **explícitamente reconciliado, no es
un descuido**: el delta de `api-endpoints` de `web-source-upload-and-delete` declara que una
fuente `manual` por JSON `still predictably ends failed (knowingly retained, not addressed by
this change)`. La frase se preservó byte a byte. No arreglar.

## Inconsistencia de keywords RFC 2119 — conocida, no corregida

`config.yaml:46` nombra los keywords en inglés. El corpus los usa así en **756 líneas** contra
**57** que usan `DEBE`/`NO DEBE` en castellano. Las castellanas están concentradas en los
specs escritos en agosto, que establecieron ese registro por su cuenta: el delta de
`ingestion-pipeline` de `web-source-upload-and-delete` tiene **cero** ocurrencias de `MUST`.

Al restaurar pasajes de `bloque-6` (que usaban `MUST`) dentro de requisitos de agosto (que usan
`DEBE`), se armonizó al registro local del requisito. Mezclar ambos dentro de un mismo requisito
habría sido peor. Consecuencia práctica a tener en cuenta: **una auditoría por `grep MUST` no
ve esas 57 líneas normativas.** Unificar el corpus es trabajo aparte.

## Evidencia de verificación

Ejecutada por el orquestador sobre el estado final en disco, no tomada de los reportes de los
agentes:

- **57** directorios de capability, **57** `spec.md`, ninguno vacío ni truncado.
- **340** requisitos (`### Requirement:`) = 287 de las 51 simples + 53 de las 6 cadenas.
- **811** escenarios (`#### Scenario:`).
- **779** líneas `_Verifica…` en el merge contra **749** en los 65 deltas fuente. El excedente
  son las líneas citadas dentro de las notas de restauración.
- **0** encabezados de delta sueltos (`## ADDED`/`## MODIFIED`/`## REMOVED`) en `specs/`.
- **0** capabilities sin al menos un mapeo a test — `config.yaml:47` se cumple en las 57.
- Conteos de las 6 cadenas exactos contra lo planificado: 12 / 3 / 5 / 6 / 17 / 10.
- Restauraciones presentes, verificadas por búsqueda de cadena exacta: mandato del select de
  `content_type` con la opción vacía siempre presente; cláusula de prohibición de `fetch`
  directo; template `mobeats-kb-raw/...`; las 8 referencias a tests re-adjuntadas.
- Los **65** archivos de delta siguen intactos bajo `archive/` — el merge no consumió las
  fuentes.

### Nota sobre la verificación de las líneas `_Verificación_`

El corpus usa **dos ortografías**: `_Verificación_` (462 líneas) y `_Verificacion_` sin acento
(317). Buscar solo la acentuada devuelve **cero** en los bloques 4, 5, 7 y 8, lo que se lee
como "no hay mapeo a tests" cuando están todos. Cualquier auditoría futura debe usar un patrón
que cubra ambas — el prefijo ASCII `_Verifica` es el más seguro, ya que una clase de caracteres
con acentos falla según el locale de `grep`.

### Incidente de concurrencia durante el merge

Los 51 capabilities simples y las 6 cadenas se generaron en paralelo. El proceso del bulk
limpió `openspec/specs/` antes de escribir, destruyendo dos archivos de cadena ya escritos
(`api-endpoints`, `text-parsers`), que fueron reescritos y re-verificados. El estado final se
validó de forma independiente: 57 capabilities presentes, conteos exactos, ningún archivo
vacío. **Lección para el próximo archivado: no paralelizar escrituras sobre el mismo directorio
de salida, o hacer que cada proceso escriba solo lo suyo sin limpiar el destino.**
