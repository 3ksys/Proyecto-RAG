# Design: Detección de fuentes duplicadas por nombre

**Insumos**: `proposal.md`, `exploration.md` (mapa de estado actual verificado; no se repite acá).
**Reglas de negocio 1-7 y decisiones 8-9**: cerradas por el usuario. Este documento decide **cómo**, no **qué**.

## Enfoque técnico

Tres piezas, en este orden de dependencia: (1) un **primitivo de lookup** en el port/repo que resuelve `(project_id, nombre normalizado)` → fila activa; (2) una **respuesta de conflicto 409** en los dos caminos de creación, con los miembros de extensión que la UI necesita para ofrecer dos acciones; (3) un **camino de overwrite exclusivo del multipart** que reencola `ingest_source` con el `source_id` existente y deja la re-ingesta probada intacta.

El sufijo no es un modo nuevo del servidor: el servidor **sugiere** un nombre libre y el cliente **re-submitea** un create normal con ese nombre. Por eso el único campo de request nuevo es la intención de overwrite.

## Decisiones arquitecturales

### D1 — La normalización vive en SQL, en ambos lados de la comparación

**Elección**: `WHERE lower(btrim(name, :trim_chars)) = lower(btrim(:name, :trim_chars))`. **No existe** normalizador Python para matching.
**Rechazado**: normalizar el needle en Python (`.strip().lower()`) contra columna normalizada en SQL → dos implementaciones que pueden divergir (`str.lower()` vs `lower()` de Postgres, dependiente de collation/ICU; `str.casefold()` diverge además en `ß`). **Rechazado**: `citext` o índice funcional → exige migración, excluida por las reglas 6/7.
**Razón**: el requisito del usuario es que lookup y re-chequeo del candidato **no puedan** divergir. Con una sola expresión SQL la divergencia es imposible por construcción, no por disciplina.
**Registrado**: el conjunto de caracteres a recortar se pasa **explícito** (`source_repository.py`'s `_TRIM_CHARS`) y cubre whitespace ASCII (` \t\r\n\v\f`) **más** los separadores Unicode de espacio (U+00A0, U+1680, U+2000..U+200A, U+2028/29, U+202F, U+205F, U+3000) — exactamente lo que recortan `String.prototype.trim()` del cliente y `str.strip()` de Python. Residual conocido y acotado: **U+FEFF** lo recorta `trim()` pero **no** `str.strip()`, así que queda deliberadamente fuera del conjunto (incluirlo alinearía el SQL con el browser pero rompería la equivalencia con `suggest_available_name`); el pre-chequeo del cliente puede por eso dar falso positivo con un nombre padded con U+FEFF. Sin índice: scan por proyecto (decenas de filas), aceptado.

> **CORRECCIÓN (FIXD-2, lineage 2 del review acotado)** — el texto original de esta decisión decía:
>
> > **Elección**: `WHERE lower(btrim(name)) = lower(btrim(:name))`.
> > **Registrado**: `btrim` sin argumentos recorta sólo espacios; tabs/newlines en `name` quedan fuera. El cliente ya envía `name.trim()` (`CreateSourceForm.tsx:283`, `:305`), así que el caso observable por UI está cubierto.
>
> Ambas frases quedaron **obsoletas** y la segunda era además **incorrecta en su conclusión**. `btrim` sin segundo argumento recorta sólo espacios ASCII, mientras el pre-chequeo del cliente usa `trim()` (tabs/CR/LF **y** separadores Unicode). El caso **no** estaba cubierto: como el pre-chequeo local retorna antes de disparar cualquier mutación, ningún round trip corregía la discrepancia y el usuario quedaba bloqueado sobre un nombre que el server sí habría aceptado. Se cerró en dos pasos — primero el tramo ASCII (`SEV-NORMALIZATION-DIVERGENCE`), después los separadores Unicode (`FIXD-2`) —, ambos con el conjunto explícito arriba. Pinneado por `test_duplicate_lookup_trims_tabs_and_newlines_not_only_ascii_spaces` y `test_duplicate_lookup_trims_unicode_whitespace_like_the_client_trim` (`tests/integration/test_source_repository.py`).

### D2 — El match es determinístico: `ORDER BY created_at ASC, id ASC LIMIT 1`

**Razón**: no hay dedup retroactivo (fuera de scope), así que el lookup **puede** matchear varias filas hoy mismo. Sin orden total, la fila devuelta podría cambiar entre el request que detecta y el que confirma, y el `existing_source_id` que el usuario confirmó apuntaría a otra fila. Este riesgo no estaba en el proposal.

### D3 — El conflicto es una excepción dedicada + handler, no un `HTTPException(409)`

**Elección**: `DuplicateSourceNameError` (application) + handler registrado en `api/error_handlers.py`, que emite `409 application/problem+json` con `type` estable y miembros de extensión.
**Por qué NO `HTTPException(409)`**: `_http_exception_handler` **reemplaza** `exc.detail` por el string genérico de la whitelist de seguridad (la whitelist `_SAFE_DETAIL` de `error_handlers.py` → `"Conflict."`) y fija `type="about:blank"` (en `_http_exception_handler`). Un `HTTPException` no puede transportar payload alguno.
**Rechazado**: devolver `JSONResponse` desde el router (saltea el único módulo que serializa problems y rompe la disciplina de la whitelist). **Rechazado**: 6ª ruta de pre-chequeo autoritativo (round trip en todo create; el caché de `useSources` ya cubre el pre-chequeo instantáneo, decisión del usuario).
**Discriminante para el cliente**: `type` (URI estable), que **ya** viaja en `ApiError.type` (`client.ts:250-255`). El cliente distingue el conflicto del error ordinario por `type`, no por el status 409 (que DELETE ya usa para lock timeout, `sources.py:770-774`).
**Fuga**: los miembros de extensión son un conjunto enumerado y no sensible — `existing_source_id`/`existing_source_type` ya son visibles para el mismo caller vía `GET .../sources` (`SourceSummary.id`, `schemas/sources.py:98`), que exige el mismo tier. No hay oráculo nuevo.

### D4 — Extender `ApiError` con el body parseado (corrección al proposal)

`client.ts` copia hoy sólo `status/detail/type/title` y **descarta el resto del body** (`:247-258`). La afirmación del proposal ("el estado de conflicto fluye sin tocar el cliente HTTP") vale **sólo para `.status`**; el payload de decisión no llega.
**Elección**: 5º parámetro opcional `problem?: Record<string, unknown>` en `ApiError`, poblado en la rama `problem+json` existente. Aditivo, no rompe consumidores. Los componentes lo leen con el **mismo cast estructural** que ya usan para `.status`, porque no pueden importar `client.ts` ni como tipo (`CreateSourceForm.tsx:187-192`).

### D5 — Sufijo: el servidor sugiere, el cliente re-submitea

`suggested_name` se calcula con un loop **acotado** (`2..100`) que llama al **mismo** `find_active_by_name`, dentro de la misma transacción. El candidato queda re-chequeado por la detección del request siguiente: es literalmente el mismo SQL, así que no hay segundo algoritmo que mantener. Si los 99 candidatos están tomados → `suggested_name: null` y la UI no ofrece esa acción (misma regla que `overwrite_available`: cada acción se renderiza si y sólo si el servidor la habilitó).

### D6 — Overwrite sólo en el camino multipart

**Razón**: overwrite exige bytes nuevos y sólo multipart los trae. Un overwrite por el camino JSON con `type: manual` (sin bytes) haría fallar al worker en `get_object` (`ingest_document.py:182`) y marcaría `failed` una fuente sana. Los chunks viejos **sobrevivirían** —el soft-delete está en `:328`, después de la descarga— pero el estado quedaría degradado sin ganancia. Por eso `overwrite_available` es `false` para **todo** el camino JSON, incluido `manual`.

### D7 — El `overwrite_source_id` del cliente nunca se cree

1. `uuid.UUID(value)` para parsear/canonicalizar → **409 *stale conflict*, igual que los tres chequeos de abajo** (ver corrección).
2. Se acepta **sólo** si el lookup autoritativo por nombre (D1/D2) devuelve una fila cuyo `id::text` coincide con el canonicalizado, con `source_type = 'manual'` y `deleted_at IS NULL`.
3. Cualquier discrepancia → 409 *stale conflict* (fail-closed), nunca "seguí como create normal": el usuario pidió reemplazar **esa** fila, y si el nombre ahora lo posee otra fila, sobrescribirla destruiría contenido que nunca vio.
4. Todo aguas abajo (storage key, payload de la cola) usa el id de **la fila**, jamás el string del cliente — lección RISK-001 (`source_repository.py:35-43`).

> **CORREGIDO 2026-08-13 — el punto 1 decía 422 y estaba mal.** La versión anterior pedía `422 si no
> parsea`, justificándolo como *"mismo patrón defensivo que `sources.py:759-762`"*. Ese precedente se
> verificó y **no hace 422: hace 404**. Es el fix de `RISK-001` en la ruta DELETE: un UUID malformado
> en el path se trata como *"no existe"* a propósito, para no confirmarle al cliente que su string era
> sintácticamente válido. O sea que la cita se contradecía sola — pedía un código que el precedente
> invocado no usa.
>
> **La implementación (`bf1e006`) ya hacía lo correcto**: los cuatro chequeos de D7 levantan el mismo
> `StaleOverwriteConflictError` → 409, sin `existing_source_id` ni `suggested_name`. Se corrige el
> design, no el código.
>
> **Por qué uniforme es lo correcto acá, y más que en el DELETE.** El DELETE tenía un solo chequeo,
> así que su 404 sólo ocultaba "parseó o no". El overwrite tiene cuatro, y tres son **oráculos de
> estado del servidor**: si la fila ya no existe, si es de otro `source_type`, o si el id no coincide
> con la que ahora posee el nombre. Distinguirlos por código de respuesta le contaría al cliente
> cosas del estado que no pidió y no debería poder inferir. Un solo código para los cuatro cierra eso.
> El caso del parse, además, es enteramente determinable del lado del cliente —quien manda el string
> puede parsearlo él mismo—, así que unificarlo no esconde nada que el cliente no sepa ya.
>
> **Lección de proceso**: la justificación citaba un `file:line` que decía otra cosa. Una cita a
> código es verificable; conviene verificarla antes de construir una decisión encima, sobre todo
> cuando las líneas se corren (este mismo `sources.py:759-762` ya se movió a `:913-915` al crecer el
> router con D1b).

### D8 — Repunte guardado de la fila (sólo overwrite)

```sql
UPDATE sources SET storage_key = :key, config = CAST(:config AS jsonb), status = 'queued'
WHERE id = :id AND project_id = :pid AND deleted_at IS NULL AND source_type = 'manual'
RETURNING id::text
```
**Razón**: DELETE purga S3 por `sources.storage_key` (`sources.py:785`, `:825-827`). Sin repunte, un overwrite que cambia el filename hace que un DELETE posterior purgue el objeto **viejo** y huérfane el que sirve el contenido. `RETURNING` vacío = la fila murió en el medio → 409 stale, **sin encolar**: es la segunda validación autoritativa, en tiempo de commit.
**Rechazado**: no escribir nada en el router (deja `storage_key`/`config` mintiendo). **Rechazado**: reusar el filename viejo para la key (evita UPDATE y huérfano, pero deja un objeto S3 cuya extensión no corresponde a sus bytes). **Rechazado**: mover el repunte al use case bajo Fence B (mete lógica nueva en la maquinaria probada y cambia su contrato).
`config` se **reemplaza** por el `ManualConfig` nuevo, lo que limpia `config->>'error'` de un intento anterior — deseable. `status='queued'` da feedback honesto; el worker lo lleva a `processing` (`chunk_repository.py:160`) y luego `completed`.

### D9 — El objeto raw anterior se RETIENE (decisión 9 del usuario)

Sin purga ni código de limpieza. PRD §4.3 (`docs/requirements/prd-knowledge-platform-v1.0.0.md:161`). Caso común sin huérfano: filename igual → key idéntica → S3 guarda versión previa (`infra/terraform/modules/data/s3.tf:26-28`).

### D10 — RBAC sin cambios: `Action.WRITE` en ambos caminos (decisión 8)

## Invariantes nombradas

| ID | Invariante |
|---|---|
| **I-DUP-1** (herencia de vallas) | **En el path de sobrescritura**, el router nunca escribe `chunks`, `sources.version` ni `sources.deleted_at`. El scope es parte del invariante, no una aclaración: en la ruta DELETE el router SÍ escribe `deleted_at` (vía `soft_delete()`) y sí soft-deletea `chunks`, que es su trabajo. Los docstrings de producción ya lo scopean bien; era este artefacto el que lo enunciaba de más. El soft-delete de chunks y el bump de versión siguen siendo exclusivos de `IngestDocumentUseCase`, **debajo de Fence B** (`ingest_document.py:318-329`). La única escritura del router es el repunte D8: guardado con `deleted_at IS NULL`, no destructivo, previo al encolado. Interleavings: DELETE commitea **antes** → 0 filas → 409 sin encolar (queda objeto S3 huérfano: modo de falla ya declarado del endpoint, `sources.py:466-469`); DELETE commitea **después** → Fence A/B abortan sin tocar chunks |
| **I-DUP-2** (cero bytes antes de detectar) | En multipart el chequeo va entre `name = str(name_value)` (`sources.py:570`) y `raw_bytes = await file_value.read()` (`:579`) |
| **I-DUP-3** (columna sensible) | El lookup selecciona `id, name, source_type, status`. **Nunca** el blob `config` |
| **I-DUP-4** (identidad canónica) | Todo downstream usa el id leído de la fila, nunca el string del cliente |
| **I-DUP-5** (una sola normalización) | Sólo la expresión SQL de D1. Ningún normalizador Python de matching en el backend |

## Flujo de datos

```
JSON (create_source) — 1 transacción
  body → sm() → begin() → set_tenant_guc → find_active_by_name
                            ├─ hit  → suggest_available_name (loop acotado) → raise 409
                            └─ miss → insert() → commit → enqueue

Multipart (upload_source) — 2 transacciones
  drain acotado → parse → name/content_type
  ── txn 1 (ANTES de leer el archivo, I-DUP-2) ─────────────────
     find_active_by_name → hit sin overwrite_source_id → 409 (+suggested_name)
                         → hit con overwrite_source_id  → validar D7 → seguir
                         → miss                          → seguir (create normal)
  file.read() → put_object
  ── txn 2 ─────────────────────────────────────────────────────
     overwrite: repoint_manual_payload (D8) → 0 filas → 409 stale
     create:    insert()
  enqueue("ingest_source", source_id = id de la fila)
                             │
                             └→ worker: Fence A → get_object → parse
                                → Fence B (FOR UPDATE) → has_active_chunks
                                → soft_delete_active_chunks + bump_version
                                → persist_chunks → OpenSearch purge+reindex
```

**Round trips**: detectar = 1 request rechazado; resolver = 1 request nuevo. En multipart la resolución **re-sube el archivo** (el servidor descartó los bytes). Mitigación: el pre-chequeo no autoritativo del caché de `useSources` evita el primer viaje en el caso común.

**TOCTOU (aceptado, regla 7)**: en JSON el chequeo va **dentro** de la txn del INSERT → ventana angosta, no cerrada (READ COMMITTED no ve un commit posterior a nuestro SELECT). En multipart la ventana abarca toda la subida, consecuencia directa de I-DUP-2. Sin constraint en DB, dos creaciones concurrentes con el mismo nombre pueden pasar las dos.

**Latencia (aceptado)**: dos overwrites simultáneos del mismo source **bloquean** en el `SELECT ... FOR UPDATE` de Fence B, que no tiene lock timeout del lado ingesta (a diferencia de DELETE, `el set_config('lock_timeout') de soft_delete() en source_repository.py`). Bloquea, no falla.

## Contratos

```python
# ports/source_repository_port.py
@dataclass(frozen=True)
class ActiveSourceRef:
    id: str          # id::text canónico, leído de la fila (I-DUP-4)
    name: str        # nombre almacenado byte-exacto, para mostrar en el diálogo
    source_type: str
    status: str

async def find_active_by_name(self, project_id: str, name: str) -> ActiveSourceRef | None: ...
async def repoint_manual_payload(                      # sólo overwrite (D8)
    self, source_id: str, project_id: str, storage_key: str, config: dict[str, object]
) -> str | None: ...
```

```json
// 409 application/problem+json
{ "type": "https://mobeats.io/problems/duplicate-source-name",
  "title": "Duplicate source name", "status": 409,
  "detail": "Ya existe una fuente activa con ese nombre en el proyecto.",
  "instance": "/projects/{pid}/sources/upload",
  "existing_source_id": "…", "existing_source_type": "manual",
  "overwrite_available": true, "suggested_name": "Informe (2)" }
```
El *stale conflict* de D7/D8 usa `type: ".../duplicate-source-conflict-stale"`, `overwrite_available: false`.

**Request de overwrite**: parte multipart opcional `overwrite_source_id`, leída con `form.get(...)` — el handler **no** puede declarar `Form(...)`/`File(...)` (D7/SEV-001, `sources.py:460-464`). El camino de sufijo **no** manda flag: es un create normal con otro `name`.

**Frontend** — `molecules/DuplicateNameDialog.tsx`, misma forma que `DeleteConfirmDialog` (molécula pura totalmente controlada; el organismo es dueño de la mutación): `open, attemptedName, existingSourceType, suggestedName, canOverwrite, onOverwrite, onSaveAsNewVersion, onOpenChange, isPending, hasError, errorStatus, isTimeout`. Cada acción se renderiza sólo si el servidor la habilitó; "Guardar como versión nueva" es la opción segura y va primero.

## Multi-tenancy y RBAC

`org_id` siempre de claims; `project_id` del path; toda query nueva corre bajo el GUC de tenant ya seteado por el composition root y lleva `project_id` en el WHERE (defensa en profundidad además de RLS). Overwrite corre con `Action.WRITE` (decisión 8): **un analyst puede volver inalcanzable, por todo camino normal de servicio, contenido que no está autorizado a borrar**. Mitigaciones que lo hacen aceptable, con precisión: los chunks de Postgres se **soft-deletean** (`UPDATE deleted_at=now()`, nunca `DELETE FROM chunks` — probado por el test que captura SQL, `tests/integration/test_reingestion.py:731-841`), así que las filas persisten físicamente y son recuperables por SQL; el original en S3 se **retiene** con versionado (D9). Lo que **no** es recuperable: el índice de OpenSearch, que se purga y reindexa completo sin historia (`ingest_document.py:354-355`).

## Cambios por archivo

| Archivo | Acción | Qué |
|---|---|---|
| `ports/source_repository_port.py` | Modify | `ActiveSourceRef`, `find_active_by_name`, `repoint_manual_payload` |
| `infrastructure/persistence/postgres/source_repository.py` | Modify | SQL de D1/D2 y D8 (única capa que toca `sqlalchemy`, 3 contratos import-linter, `pyproject.toml:180-260`) |
| `application/services/source_naming.py` | New | `suggest_available_name(repo, project_id, base)` (loop acotado) + `DuplicateSourceNameError` |
| `api/schemas/sources.py` | Modify | `DuplicateSourceNameProblem(ProblemDetail)` con los 4 miembros de extensión |
| `api/error_handlers.py` | Modify | Handler dedicado + registro (D3) |
| `api/routers/sources.py` | Modify | Chequeo en ambos caminos; rama de overwrite; `responses={409: …}` |
| `apps/frontend/lib/api/client.ts` | Modify | `ApiError.problem` (D4) |
| `apps/frontend/types/api.ts` | Modify | Tipos del conflicto |
| `apps/frontend/lib/api/useUploadSource.ts` | Modify | `overwrite_source_id` opcional en `UploadSourceVariables` |
| `apps/frontend/components/molecules/DuplicateNameDialog.tsx` | New | Molécula pura controlada |
| `apps/frontend/components/organisms/CreateSourceForm.tsx` | Modify | Dueño del estado de conflicto y de las dos acciones; pre-chequeo con caché |

## Estrategia de testing (Strict TDD — RED primero)

| Capa | Qué | Cómo |
|---|---|---|
| Unit | `suggest_available_name`: primer libre, ` (2)`→` (3)`, agotamiento → `null` | Fake port, sin I/O |
| Unit | Handler 409: `type`, status, miembros de extensión, `config` ausente | Cliente ASGI |
| Integration | `find_active_by_name`: case/trim, `deleted_at IS NULL` excluido, orden determinístico con duplicados preexistentes, aislamiento por proyecto/org | testcontainers |
| Integration | Multipart: 409 **sin un solo byte en S3** (spy de `put_object` con 0 llamadas) | testcontainers + fake storage |
| Integration | Overwrite: conserva `source_id`, chunks viejos con `deleted_at` no-NULL (**nunca** `DELETE FROM chunks`), `version` sube, `storage_key` repuntado | Reusar el captor de SQL de `test_reingestion.py` |
| Integration | Fail-closed de D7: id inexistente / de otro proyecto / no-`manual` / no-canónico → 409 stale, sin encolar | testcontainers |
| Integration | Overwrite vs DELETE commiteado: aborta por las vallas, sin chunks a medias | Patrón existente de carrera |
| Regression | Los tests de creación de los 5 tipos quedan **verdes sin modificarse** | Suite existente |
| Unit (FE) | Diálogo: renderiza cada acción sólo si está habilitada; conflicto ≠ copy de error | RTL |

## Threat matrix

`N/A` — el cambio no toca routing de VCS, comandos de shell, subprocesos, automatización de PR ni clasificación de archivos ejecutables. Las filas de `references/threat-matrix.md` (rutas doc-like, selección de repo git, estado de commit/push, comandos de PR) no aplican. Los bordes de seguridad reales de este cambio están cubiertos por I-DUP-3 (columna sensible), D7 (id del cliente → operación destructiva), D3 (fuga por miembros de extensión) y el `sanitize_filename` existente (path traversal, `upload_policy.py:98-128`), cada uno con su test arriba.

## Migración / rollout

**Sin migración**: ninguna columna, constraint ni índice nuevos. Revertir es revertir código; frontend y backend son independientemente reversibles. Irreversible por revert: lo que un overwrite ya hizo (chunks viejos soft-deleteados, OpenSearch reindexado sin historia).

## Slices recomendados (ver `sdd-tasks`)

`400-line budget risk: High` para el cambio completo (~1.900 líneas autoradas incluyendo tests, ±30%). Cinco slices encadenados, cada uno con verificación y rollback propios:

| # | Slice | Contenido | Est. (src + tests) |
|---|---|---|---|
| A | Primitivo de lookup | port + repo (D1/D2) + `suggest_available_name`; **sin cambio de comportamiento HTTP** | ~120 + ~170 = **290** |
| B | Conflicto 409 backend | problem schema + excepción + handler + ambos call sites + 1 rama 409 en `submitErrorMessageFor` | ~155 + ~200 = **355** |
| C | Punto de decisión frontend | `ApiError.problem` + tipos + `DuplicateNameDialog` + wiring + pre-chequeo con caché. Entrega el sufijo end-to-end (`overwrite_available` sigue `false`) | ~180 + ~200 = **380** |
| D1 | Overwrite backend | `repoint_manual_payload` + rama del router + validación D7 + `overwrite_available` | ~160 + ~280 = **440** ⚠ |
| D2 | Overwrite frontend | `overwrite_source_id` + botón + wiring | ~50 + ~90 = **140** |

**Seam clave**: `overwrite_available` es un booleano calculado por el servidor que nace siempre `false` (B) y se vuelve condicional en D1. La UI de C ya renderiza por él, así que D1 no necesita tocar frontend salvo el disparo de la acción (D2).
**D1 es el único borderline**: si al implementar supera 400, partir en D1a (`repoint_manual_payload` + validación de id como primitivo testeado) y D1b (rama del router).

## Preguntas abiertas

- [ ] **D8 angosta la formulación literal del usuario** ("el router no muta `sources`/`chunks`"): el repunte SÍ escribe `sources` (`storage_key`, `config`, `status`), aunque preserva íntegro el propósito de la invariante (ningún write de chunks ni de `version` fuera de las vallas). La alternativa "cero writes en el router" deja que un DELETE posterior purgue el objeto raw equivocado. Confirmar D8 o aceptar esa consecuencia.
- [ ] Copy del caso `suggested_name: null` (99 candidatos tomados) — el diálogo queda con una sola acción o ninguna.
