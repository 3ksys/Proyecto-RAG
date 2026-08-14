# Proposal: Detección de fuentes duplicadas por nombre

**Trazabilidad PRD** (`config.yaml:41`): §4.1 "Transcripts — Upload manual o API" (el tipo `manual` es el único con ingreso real de bytes por la API); §4.2 paso 2 (el raw llega a S3 antes de parsear); §4.3 *Regla de oro* (los originales se conservan en S3 con versionado; la reingesta debe ser posible sin pérdida de datos); §11.3 `POST /projects/{project_id}/sources`.

> **El PRD no especifica ningún comportamiento ante colisión de nombres.** Este cambio define esa regla de producto por primera vez; no implementa un requisito preexistente.

## Intent

### El problema de negocio

Un usuario que sube `Informe.pdf` a un proyecto donde ya existe `Informe.pdf` obtiene **dos fuentes indistinguibles en el listado**, ambas activas, ambas recuperables por el RAG. El sistema no avisa, no pregunta y no distingue.

Consecuencias concretas:

- **Respuestas del RAG con contexto duplicado**: dos tandas de chunks del mismo documento compiten en la fusión híbrida, y las citas apuntan a fuentes que el usuario no puede diferenciar por nombre.
- **No hay forma de reemplazar un documento.** La única vía para "actualizar" una fuente es borrarla y volver a crearla — y el borrado exige `Action.DELETE` (org_admin/project_manager, `sources.py:698`), mientras crear exige sólo `Action.WRITE` (analyst, `sources.py:117`, `:452`). Un analyst puede *agregar* versiones nuevas pero no puede *limpiar* las viejas.
- **Se agrava con D14**: `CreateSourceForm` autocompleta `name` desde el filename (`CreateSourceForm.tsx:321-348`), así que subir el mismo archivo dos veces produce colisión exacta por defecto, no por descuido del usuario.

### El estado actual, verificado

Nada —DB, API ni UI— reacciona a nombres repetidos. No existe constraint única sobre `name`, no existe normalización de `name` (se guarda byte-exacto), y no existe ninguna convención de sufijo en el repo.

### El hallazgo determinante: la re-ingesta es código muerto desde la API

`IngestDocumentUseCase.execute()` tiene una rama de re-ingesta **completa y testeada** (`ingest_document.py:326-336`: soft-delete de chunks activos + bump de `version`), pero **ningún caller de producción la alcanza**: los dos caminos de creación siempre generan un `source_id` nuevo (`sources.py:148`, `:581`), `CreateSourceRequest` no tiene campo `source_id`, y no hay ruta de retry/reprocess/PUT/PATCH (el router tiene exactamente 5 rutas). Se ejercita sólo desde `tests/integration/test_reingestion.py`.

**Por lo tanto "sobrescribir" es cableado nuevo sobre maquinaria probada.** El versionado de chunks no hay que construirlo ni testearlo; **todo el camino de API que llega hasta él, sí.** Esta distinción gobierna la estimación y el plan de tests.

## Reglas de negocio (decididas, cerradas)

| # | Regla | Nota |
|---|---|---|
| 1 | Duplicado = coincidencia de `name` dentro del mismo `project_id` | No filename, no hash de contenido |
| 2 | La comparación es **con trim y case-insensitive** | **Decisión nueva**: hoy no hay normalización alguna (`schemas/sources.py:36`, `sources.py:570`). `Informe.pdf` ≡ `informe.pdf` |
| 3 | Las fuentes soft-deleteadas **no** cuentan como duplicado | El lookup filtra `deleted_at IS NULL`. `soft_delete()` no toca `name`, pero el listado la oculta: avisar de una colisión invisible confunde |
| 4 | **Detección** para los 5 tipos; **sobrescritura** sólo para `manual` | Los otros 4 no tienen ingesta funcional (sin downloader; transcript/video quedan en `pending_transcription`). Ofrecerles overwrite encolaría un job inútil |
| 5 | Sufijo de versión ` (2)`, ` (3)`, … hasta encontrar libre | **Convención inventada acá**: no hay precedente en el repo. El candidato con sufijo se re-chequea contra colisión |
| 6 | La sobrescritura exige **mismo `source_type`** | La rama de re-ingesta nunca toca `source_type`/`config`; el cruce de tipos sería código enteramente nuevo sin caso de uso |
| 7 | Chequeo **sólo a nivel aplicación**; sin constraint única en DB | Ver *Limitaciones aceptadas* |

## Scope

### In Scope

- **Método nuevo en el port** (`SourceRepositoryPort` + `SQLASourceRepository`) que busca una fuente activa por `(project_id, name normalizado)`, invocado **antes de escribir un solo byte**.
- **Respuesta de conflicto** en los dos caminos de creación, con la información que la UI necesita para decidir: nombre existente, `source_type`, y si la sobrescritura está disponible.
- **Camino de sobrescritura (`manual` únicamente)**: subir los bytes nuevos y encolar `ingest_source` **reutilizando el `source_id` existente** — sin insertar fila nueva.
- **Camino de sufijo** (los 5 tipos): transformar el nombre y caer por el flujo de creación normal.
- **Resolución explícita del objeto raw anterior** cuando la sobrescritura cambia el filename (ver *Decisiones abiertas*).
- **Frontend**: molécula nueva `DuplicateNameDialog` (patrón `DeleteConfirmDialog`: molécula pura totalmente controlada, con `CreateSourceForm` dueño del estado de mutación) + pre-chequeo instantáneo **no autoritativo** usando el caché de `useSources`.

### Out of Scope

- **El fix de logging del worker** (todos los records `INFO` de `mobeats_kb.*` se descartan). Deuda real, registrada en `CHANGELOG.md` y `estado-actual.md` §9 — concern distinto, se atiende aparte.
- **Detección por hash de contenido**: requiere columna nueva y no puede chequearse antes de subir los bytes (regla 1).
- **Constraint única en DB** (regla 7).
- **Tipos de archivo nuevos** (`RISK-002`, XLSX/PPTX) — es el cambio siguiente.
- Sobrescritura cruzando `source_type` o que además edite `config`; overwrite para los 4 tipos sin ingesta; renombrado de fuentes existentes; deduplicación retroactiva de los duplicados ya creados.

## Capabilities

### New Capabilities

- `source-duplicate-detection`: la regla de match (`project_id` + `name` trim/case-insensitive, `deleted_at IS NULL`), el contrato de conflicto, el algoritmo de sufijo, y qué acciones se ofrecen por `source_type`.

### Modified Capabilities

- `api-endpoints`: `post-projects-sources` y `multipart-upload-manual-source` ganan el pre-chequeo y la respuesta de conflicto; el camino de sobrescritura reutiliza un `source_id` existente en lugar de mintear uno.
- `reingestion`: `reingesta-soft-deletes-chunks-viejos` gana su **primer disparador de producción**; hasta hoy sólo lo alcanzaban los tests.
- `sources-management`: `CreateSourceForm` deja de ser "enviar o fallar" y pasa a ser un flujo con punto de decisión.

## Approach

1. **Chequeo en el port, no en la ruta.** La query toca `sqlalchemy`, así que **debe** vivir en `infrastructure/persistence/postgres/source_repository.py` detrás de un método abstracto en `SourceRepositoryPort` — espejando el split `insert`/`soft_delete`. Lo imponen 3 contratos de import-linter (`pyproject.toml:180-260`). Beneficio secundario: la selección estrecha de columnas (`id`, `name`, `source_type`, `status`) se impone en **un solo lugar**.

2. **Ubicación del chequeo, dictada por el orden de bytes.**

   | Camino | Ubicación | Restricción |
   |---|---|---|
   | JSON (`create_source`) | Cualquier punto entre la recepción del body y la txn del INSERT | Ninguna: no escribe a S3 |
   | Multipart (`upload_source`) | **Entre `name = str(name_value)` (`:570`) y `raw_bytes = await file_value.read()` (`:579`)** | Debe preceder a todo byte hacia S3 |

3. **La sobrescritura reutiliza la re-ingesta; el router no muta nada.** Al confirmar: subir bytes (sólo `manual`) y encolar con el `source_id` existente. Las dos vallas borrado-vs-ingesta cierran **únicamente sobre `source_id`** (`ingest_document.py:166-173`, `:288-319`), así que este cableado **hereda gratis** la protección contra la carrera de borrado.

   > **Invariante**: si el router muta `sources`/`chunks` por su cuenta **antes** de las vallas, esa protección se pierde y se reintroduce el defecto real del cambio anterior.

4. **Alternativa rechazada — sobrescritura como DELETE + CREATE.** Cero lógica backend nueva y `version` vuelve a 1, pero (a) **tira la estabilidad de identidad**: un `source_id` nuevo rompe toda cita o referencia de auditoría al anterior; y (b) exigiría tier `Action.DELETE` para una operación presentada como parte de "crear", subiendo silenciosamente el permiso requerido.

5. **El conflicto es un punto de decisión, no copy de error.** Agregar una rama 409 a `submitErrorMessageFor` (`CreateSourceForm.tsx:129-153`) es **insuficiente**: el usuario necesita dos acciones, no un mensaje. `ApiError` ya expone `.status` (`client.ts:67-74`) y ambos consumidores lo leen, así que el estado de conflicto fluye sin tocar el cliente HTTP.

## Affected Areas

| Área | Impacto | Cambio |
|---|---|---|
| `ports/source_repository_port.py` | Modified | Método abstracto de lookup por nombre |
| `infrastructure/persistence/postgres/source_repository.py` | Modified | Query con selección estrecha de columnas |
| `api/routers/sources.py` | Modified | Pre-chequeo en ambos caminos; rama de sobrescritura; limpieza del raw anterior |
| `api/schemas/sources.py` | Modified | Contrato de conflicto; señal de intención (sobrescribir vs. sufijo) |
| `application/services/` | New | Normalización de nombre + generación de sufijo (lógica pura, testeable sola) |
| `molecules/DuplicateNameDialog.tsx` | New | Molécula pura controlada |
| `organisms/CreateSourceForm.tsx` | Modified | Dueño del estado de conflicto y de las dos acciones |
| `lib/api/useSources.ts`, `types/api.ts` | Modified | Pre-chequeo cliente; tipos del conflicto |

## Limitaciones aceptadas (explícitas, no omisiones)

| Limitación | Por qué se acepta | Efecto visible |
|---|---|---|
| **Carrera TOCTOU** | Una constraint en DB choca con la invariante "chequear antes de todo byte": en el camino de upload el INSERT falla **después** de haber leído el archivo y escrito a S3 — exactamente el "enterarse tarde" que el pre-chequeo existe para evitar | Dos creaciones concurrentes con el mismo nombre pueden pasar ambas. Queda **abierta y registrada**, no cerrada |
| **Dos sobrescrituras simultáneas del mismo source bloquean** | El `SELECT ... FOR UPDATE` de la Fence B **no tiene lock timeout** del lado de ingesta, a diferencia del DELETE, que lo acota y lo mapea a 409 (`el set_config('lock_timeout') de soft_delete() en source_repository.py`) | Riesgo de latencia/UX, **no de corrección**: bloquea, no falla |
| **`google_drive`/`openproject`/`transcript`/`video` reciben sólo sufijo** | Su ingesta no funciona hoy; ofrecer overwrite prometería algo que el pipeline no hace | Asimetría visible en la UI, deliberada |
| **El pre-chequeo del cliente no es autoritativo** | El caché de `useSources` tiene `staleTime` de 5 min | El servidor puede rechazar un nombre que la UI mostró como libre |

## Lo que este cambio NO hace

No introduce constraint única en DB, ni detección por contenido, ni normalización retroactiva de los nombres ya guardados, ni deduplicación de los duplicados existentes. No arregla el logging del worker. No habilita ingesta para los 4 tipos que no la tienen. No permite renombrar una fuente existente ni editar su `config`. **No elimina la posibilidad de tener dos fuentes con el mismo nombre** — la reduce a una carrera concurrente estrecha.

## Risks

| Riesgo | Prob. | Mitigación |
|---|---|---|
| Objeto raw huérfano en S3 si la sobrescritura cambia el filename: la guarda D9 (`ingest_document.py:184-204`) escribe la copia canónica nueva y **nunca borra la anterior**; el único código que purga raw es la ruta DELETE (`sources.py:822-849`) | Alta | Limpieza explícita, código nuevo. Ver *Decisiones abiertas 1* — **no cae de nada existente** |
| Fuga de columna sensible: `config` puede guardar `api_key` (`openproject`) | Media | La query selecciona sólo columnas nombradas, **nunca el blob `config`** — invariante establecida del repo (`PRD §11.3; docstring de `_LIST_SOURCES_SQL``) |
| Escalada de permisos de hecho: la sobrescritura es destructiva (soft-deletea chunks y **reindexa OpenSearch completo**, `ingest_document.py:354-355`) pero corre con `Action.WRITE`, mientras el DELETE exige `Action.DELETE` | Media | Ver *Decisiones abiertas 2* |
| El cableado de sobrescritura muta estado antes de las vallas y pierde la protección de la carrera de borrado | Media | Invariante declarada en *Approach 3*; test que cubra sobrescritura-vs-borrado concurrente |
| Regresión en los 5 tipos de creación: el pre-chequeo corre en **todos** los caminos | Media | Los tests de creación existentes deben quedar verdes **sin modificarse** |
| El sufijo genera nombres largos que exceden límites de nombre | Baja | Re-chequear el candidato; truncar según la política ya existente |

## Rollback Plan

**Sin migración**: no se agregan ni modifican columnas, así que revertir es revertir código. Frontend y backend son independientemente reversibles (el frontend viejo simplemente nunca provoca el conflicto; el backend viejo nunca lo devuelve).

Lo único **no** reversible por código es lo que la sobrescritura ya haya hecho antes del revert: los chunks viejos quedan soft-deleteados (`deleted_at` no-NULL, recuperables por SQL) y OpenSearch ya fue reindexado (**sin historia**, `ingest_document.py:354-355`). Si además se purgó el objeto raw anterior, la recuperación depende del versionado del bucket (`infra/terraform/modules/data/s3.tf:26-28`, `enabled = true`, con expiración de versiones no-actuales a 30 días — `:44-50`).

## Dependencies

Ninguna nueva. Ya presentes: la rama de re-ingesta y su suite, `bump_source_version`, `soft_delete_active_chunks`, las vallas A/B, `build_raw_storage_key`, `sanitize_filename`, `components/ui/dialog.tsx`, `ApiError.status`, el caché de `useSources`.

## Success Criteria

- [ ] Crear una fuente con un nombre ya usado en el proyecto **no** produce una segunda fuente en silencio: el usuario ve el conflicto y elige.
- [ ] La detección funciona para los 5 `source_type`; la sobrescritura se ofrece **sólo** para `manual` y **sólo** contra el mismo `source_type`.
- [ ] `Informe.pdf`, `informe.pdf` y ` Informe.pdf ` se detectan como el mismo nombre.
- [ ] Una fuente soft-deleteada con el mismo nombre **no** dispara conflicto.
- [ ] Elegir sufijo produce ` (2)`; si ` (2)` también existe, produce ` (3)`.
- [ ] Sobrescribir conserva el `source_id`, deja los chunks viejos con `deleted_at` no-NULL (**nunca** `DELETE FROM chunks`) y sube `sources.version`.
- [ ] En el camino multipart, un conflicto se detecta **sin haber escrito un byte a S3**.
- [ ] Ninguna query nueva selecciona el blob `config`.
- [ ] Una sobrescritura concurrente con un borrado commiteado aborta por las vallas, sin dejar chunks a medias.
- [ ] `task backend:test` y `npm test` verdes; `uv run lint-imports` sigue pasando 3/3 contratos.

## Decisiones resueltas por el usuario (2026-08-12, antes de `sdd-design`)

> Esta sección se llamaba *"Decisiones abiertas"* y registraba **supuestos en vigor**. El usuario
> resolvió las dos primeras y esos supuestos ya no aplican. Se reescribe acá en lugar de dejarla
> como estaba, porque un supuesto que ya fue decidido y sigue escrito como supuesto es una
> afirmación falsa: `sdd-spec` detectó justamente esa contradicción entre este archivo y los
> delta specs. La decisión que resuelve un supuesto debe una edición a la línea que lo declaraba.

**1. Destino del objeto raw anterior cuando la sobrescritura cambia el filename.** → **RESUELTO: se RETIENE. No hay purga ni código de limpieza.**

El contexto sigue siendo válido y vale conservarlo:

- `storage_key` es `{org_id}/{source_id}/{filename}` (`upload_policy.py:131-148`). Si el filename **no cambia**, la clave es idéntica: `put_object` crea una **versión nueva** y S3 retiene la anterior (versionado ON en `infra/terraform/modules/data/s3.tf:26-28`, expiración de versiones no-corrientes a 30 días) — **no hace falta limpieza alguna**. El hueco existe **sólo** cuando el filename cambia.
- **Purgar** la clave vieja sería consistente con la ruta DELETE, que ya purga raw.
- **Retenerla** es lo que pide la regla de oro del PRD §4.3 (`docs/requirements/prd-knowledge-platform-v1.0.0.md:161`): *"todos los documentos originales deben conservarse en S3 con versionado habilitado. El sistema nunca modifica las fuentes originales, solo las indexa. La reingesta debe ser posible en cualquier momento sin pérdida de datos."*

**Razón de la resolución**: el supuesto anterior (purgar) habría **violado una regla de oro del PRD** para cerrar un hueco que el PRD deja abierto a propósito. Retener además **elimina trabajo**: no se agrega camino de limpieza, o sea un modo de falla menos que testear. Consecuencia aceptada y registrada: en una sobrescritura que **sí** cambia el filename queda una clave que ninguna fila referencia — crecimiento de storage acotado, recuperable por un operador vía `sources.storage_key`.

**2. Tier de permiso de la sobrescritura.** → **RESUELTO: `Action.WRITE`, el mismo que crear y subir.**

Sobrescribir hace que el contenido anterior deje de ser alcanzable por todo camino normal de servicio — el mismo efecto observable que borrar — mientras el borrado exige `Action.DELETE` (`sources.py:698`, org_admin/project_manager) y crear/subir exigen `Action.WRITE` (`:117`, `:452`, "analyst y superior"). Es una **escalada de facto** y queda registrada como tal.

**Razón de la resolución**: exigir `Action.DELETE` dejaría a los analysts —que son justamente quienes suben documentos— con sufijo como única opción, mostrándoles un diálogo con una acción que no pueden usar. Eso vacía la feature para su usuario principal. **Mitigaciones que hacen defendible la escalada**, y que el diseño debe sostener con precisión: los chunks viejos quedan **soft-deleteados** en Postgres, nunca borrados físicamente (probado por un test que captura las sentencias SQL, `tests/integration/test_reingestion.py:731-841`), y el original en S3 se **retiene** con versionado por la decisión 1. El contenido anterior es inalcanzable para el usuario, no destruido.

**3. ¿La UI sugiere una acción por defecto?** → **Supuesto en vigor, NO escalado al usuario.**

Ofrecer "Sobrescribir" y "Guardar como versión nueva" con igual peso es neutral pero traslada toda la carga al usuario. **Supuesto**: el sufijo es la acción no destructiva y se presenta como la opción segura. Esto no se preguntó — si el diseño encuentra que la elección cambia materialmente el resultado, debe escalarlo en lugar de asumirlo.
