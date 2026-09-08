# Propuesta: areas-niveles-proyectos-mvp1

**Carril**: Grande (migración + auth + RLS + permisos + multitenancy).
**Trazabilidad**: `docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md` §1–§4
(modelo), §6.5.6 (resoluciones 1–7), §7.1–§7.4 (consecuencias). Decisión de arquitectura:
`docs/adr/ADR-040` + **Enmienda 1**. Decisiones de producto: Engram
`sdd/areas-niveles-proyectos-mvp1/decisiones-producto`.

## Intención

El MVP1 de Tekiio introduce **Área + Nivel + sensibilidad (P/R/C)** como eje de acceso, y
**Proyecto** como agrupador personal. Los dos nombres ya están tomados en el código por conceptos
distintos, y el eje de sensibilidad **no existe en ninguna capa**: `retrieval_adapter.py:44-53`
filtra solo `project_id` y `retriever.py:7,81-82` declara que el filtro léxico contiene
*"EXACTLY {org_id, project_id}"*. Hoy cualquier usuario con acceso a una colección lee **todos** sus
chunks, sin importar la clasificación. Ese hueco es el motivo por el que el ciclo existe; el resto
es la estructura que lo hace configurable.

## Alcance

### Dentro

| # | Entregable | Referencia |
|---|---|---|
| 1 | Rename `projects` → `collections` (5 FKs compuestas, policies RLS, `claims.project_ids`, `MeResponse`) | ADR-040 dec. 1 |
| 2 | Rename `role` → `level` + **retiro explícito** del enum `Role` de 5 valores y de `project_roles` | ADR-040 dec. 3 |
| 3 | **Delta de `openspec/specs/rls-multitenancy/spec.md`** — obligatorio, lo fuerza el rename solo | ADR-040 Enm. 1 |
| 4 | Áreas: sub-áreas informativas + 3 carpetas fijas P/R/C creadas **sin vincular** | §1, UC-A1/A3 |
| 5 | 3 Niveles fijos por área, config independiente, nombre fijo + alias editable | §3, §6.3.4 |
| 6 | Grants P/R/C como booleanos **independientes**, almacenamiento **disperso** (85/729 celdas) | §5.2, §6.3.1 |
| 7 | **Eje de sensibilidad en el retrieval** (semántico + léxico) | §1, riesgo R1 |
| 8 | Modo **General** como scope persistido de conversación | UC-A5, §6.5.3 |
| 9 | Proyecto personal (no compartible, cruza áreas) + "fijar" | §2, §6.5.6 res. 4 |
| 10 | Compartir por Área+Nivel **exacto**, server-side | UC-R3/R4 |
| 11 | Permisos de Admin con **mínimo no destildable** | UC-R2b, §5.7 |
| 12 | 4 pantallas net-new | §6.1 |

### Fuera

| Ítem | Por qué |
|---|---|
| **Integración real con Google Drive** (adapter, validación de link §5.5, detección de cambios, ruta relativa §7.1, y el bug `google_drive` alcanzable-y-roto) | §1 declara que una carpeta **sin vincular no es estado de error ni bloquea nada**: entregar con las 3 carpetas creadas y sin vincular es un estado **válido**, no deuda. Saca ~40% de incertidumbre y 4 de 5 preguntas de producto bloqueantes. Ciclo propio. |
| Revocación retroactiva de conversaciones compartidas | Compartir es **snapshot** (decisión 2). Exigiría procedencia por cita evaluada en cada lectura. |
| Búsqueda/paginación de "Acceso a otras áreas" a escala 100 | **No está diseñado en el Figma V2.** Es trabajo de **diseño pendiente**, no de implementación asumida (decisión 4). |
| Reglas del pin (máximo, orden, si es permiso) — §7.4 | Sin requirement. Se implementa el pin observado; las reglas se definen aparte. |
| §5.3 (usuario sin ninguna carpeta) y §5.4 (fuentes propias) | Abiertos; el conjunto vacío degrada a 0 chunks sin error. |

## Capabilities

### Nuevas
- `areas-folders-levels`: sub-áreas informativas, 3 carpetas fijas P/R/C, 3 niveles fijos + alias.
- `level-access-grants`: matriz dispersa `(sujeto, área, sensibilidad)` + 5 permisos de plataforma + permisos de Admin. El sujeto debe poder ser Área+Nivel **o** el rol Admin (§7.2).
- `general-query-scope`: General como scope persistido, no derivado.
- `personal-projects`: agrupador personal + pin.
- `conversation-sharing-area-level`: compartir server-side por coincidencia exacta.

### Modificadas
- `rls-multitenancy` — **verificado**: `:40`, `:46` (el scenario exige que `pg_tables` con `('users','projects','project_roles')` retorne **exactamente 3 filas**; con el rename retorna 1), `:56-61`, `:67`, `:117`, `:155-161`.
- **Candidatas, la fase spec debe grepearlas antes de asumirlas**: `rbac-authorization`, `semantic-retrieval`, `hybrid-search-fusion`, `rag-graph`, `conversation-persistence`, `conversation-endpoints`, `chunks-persistence-rls`, `identity-provisioning`, `api-endpoints`, `frontend-auth`, `frontend-app-shell`.

## Enfoque — orden de fases y su dependencia

**Hipótesis del orquestador: confirmada en su conclusión, corregida en dos puntos.**

**F1 — Rename, escritor único.** No por los 229 archivos: `ADR-040:64-68` dice explícitamente que
esas cifras **no** son "archivos a cambiar" e incluyen falsos positivos (`project-assistant`,
`collections.abc`). Lo que obliga al escritor único es el **acoplamiento**: 5 FKs compuestas, las
policies RLS, `claims.project_ids` y `MeResponse` son el mismo objeto atravesado por casi todo el
backend. Un schema renombrado y el código que lo nombra **no pueden ir en commits separados** sin
romper la app. Incluye el delta de `rls-multitenancy` y los 6 tests **reapuntados a `role_grants`**
(los dos CRITICAL prueban la FK compuesta, no la tabla).

**Corrección 1 — F1 no es un rename puro.** `conversations.project_id` es `NOT NULL`
(`20260820_0001:126`) y el índice de actividad lo lleva adentro
(`ON conversations (org_id, owner_sub, project_id, updated_at DESC)`, `:179`). Si el
`project_id` nullable del Proyecto personal llega en una fase posterior, **ese índice se recrea dos
veces**. Recomendación: F1 hace las tres operaciones de schema en una migración (renombrar a
`collection_id`, agregar `project_id` nullable, recrear el índice una vez) y deja el
**comportamiento** del proyecto personal para F3.

**Corrección 2 — las features NO son todas disjuntas.** El eje de sensibilidad y el modo General
convergen en las mismas dos líneas de filtro (`retrieval_adapter.py:49`, `retriever.py:81-82`), en
el mismo `rbac.py:248-261` y en la misma tabla de grants. Son **un** escritor, no dos.

**F2 — Modelo de acceso + retrieval (escritor único).** Áreas/carpetas/niveles, grants dispersos,
permisos de Admin, eje de sensibilidad en los dos filtros, y General como scope. `rbac.py:249-261`
es fail-closed **incondicional** sin `project_id`, con guardrail de test; el propio comentario
(`:260`) dice que *"an endpoint with no project in scope belongs on `require_org()`"* — así que
General necesita un `require_scope()` hermano, no un parche a `require()`. El filtro pasa de
`project_id = :pid` a un conjunto.

**F3 — Paralelizable** (dependen del contrato de F2, no entre sí): proyectos personales + pin;
compartir por Área+Nivel; las 4 pantallas.

## Áreas afectadas

| Área | Impacto | Qué cambia |
|---|---|---|
| `.../postgres/versions/` | Nueva | Migración de rename + áreas/carpetas/niveles/grants |
| `.../persistence/postgres/retrieval_adapter.py:44-53` | Modificada | Filtro con eje de sensibilidad y conjunto de colecciones |
| `.../rag/nodes/retriever.py:7,68,81-82` | Modificada | El invariante "EXACTLY {org_id, project_id}" deja de valer |
| `.../api/dependencies/rbac.py:248-261` | Modificada | `require_scope()` para General |
| `.../application/services/permission_resolution.py` | Modificada | Resuelve `(área × sensibilidad)`, no solo `(colección → rol)` |
| `.../api/routers/identity.py` | Modificada | `MeResponse`: colecciones + accesos por área/sensibilidad |
| `apps/frontend/stores/authStore.ts` + consumidores | Modificada | Única fuente de permisos del front |
| `openspec/specs/rls-multitenancy/spec.md` | Modificada | Delta obligatorio |
| `domain/entities/project_role.py`, enum `Role` | Removida | Retiro explícito |

## Riesgos

| # | Riesgo | Prob. | Mitigación |
|---|---|---|---|
| R1 | **Checkbox que no llega al filtro SQL.** El repo ya pagó por estructura inerte: `app.current_project_ids` se setea en cada request y **ninguna policy la lee** (`tenant_guc.py:38`, comentario *"it is decorative"*) | Alta | Ningún checkbox de sensibilidad se dibuja sin test de integración que pruebe que **cambia el conjunto de chunks devuelto**. Mutación obligatoria sobre el filtro. |
| R2 | Admin implementado como `if es_admin: ver_todo` → los 27–300 checkboxes de su pantalla quedan decorativos | Alta | §7.2: el Admin es un **sujeto** de la misma tabla de grants, sembrado con todo en `true`. |
| R3 | Retirar `project_roles`/`Role` deja MUSTs colgados (sería la **7ª** instancia del repo) | Alta | El delta de `rls-multitenancy` es bloqueante de F1. Grepear cada nombre citado contra el código. |
| R4 | **Snapshot al compartir**: material Confidencial que el receptor ya no podría consultar sigue en su historial | Media | **Riesgo aceptado** (decisión 2). Documentar en el spec de compartir, no ocultarlo. |
| R5 | General rompe `require()` y el guardrail `test_no_protected_endpoint_allows_optional_project_id` | Alta | Decisión de diseño en F2, no parche en apply. `require_scope()` explícito. |
| R6 | La UI de 300 checkboxes no existe en el Figma | Media | Fuera de alcance declarado; se pide diseño. |
| R7 | 3 tests de integración RLS reapuntados podrían perder su propiedad | Media | Reapuntar a `role_grants` (mismas FKs compuestas, `20260824_0003:113-119`), nunca borrar. |

## Advertencia de tamaño — esto NO cabe en un PR

Excede el presupuesto de 400 líneas por más de un orden de magnitud. **Recomendación: PRs
encadenados**, cortando por intención revisable:

| PR | Contenido | Nota |
|---|---|---|
| 1 | Rename completo (schema + backend + frontend) + delta `rls-multitenancy` + tests reapuntados | **Indivisible**: schema y código deben ir juntos. Mecánico, sin cambio de comportamiento → 1 lente basta si el diff es realmente mecánico. |
| 2 | Áreas + sub-áreas + carpetas + niveles + grants dispersos + Admin (solo backend) | |
| 3 | **Eje de sensibilidad en retrieval + General** | El PR de mayor riesgo. 4R. |
| 4 | Proyectos personales + pin | |
| 5 | Compartir por Área+Nivel | |
| 6+ | Las 4 pantallas | Paralelizables entre sí |

**Observación que reduce el costo de PR1**: `openspec/config.yaml:14` dice que `values-dev.yaml` es
el **único** que CI despliega y que `values-aws.yaml` no lo usa nada. Si eso implica que no hay
datos productivos, el rename puede ir en una migración **de un solo paso**, sin expand-contract ni
vistas de compatibilidad. **No verificado por ejecución** — confirmar antes de asumirlo.

## Plan de rollback

- **F1**: `alembic downgrade` del rename. El downgrade de `20260824_0003:158-160` ya establece el
  precedente de que **destruye** grants de tipo `area`; el downgrade del rename hereda la misma
  clase de pérdida y debe declararlo. Rollback real en producción = restore, no downgrade.
- **F2/F3**: revert del PR. Los grants dispersos son aditivos (ausencia de fila = sin acceso), así
  que revertir la tabla degrada a "nadie ve nada", que es fail-closed.

## Dependencias

- Diseño de la pantalla "Acceso a otras áreas" a escala (bloquea la UI de F3, no el backend).
- Confirmación de que no hay datos productivos (afecta la estrategia de migración de F1).
- Definición del pin (§7.4) y de §5.3/§5.4 antes del spec de las capabilities respectivas.

## Criterios de éxito

- [ ] Un test de integración prueba que **destildar una sensibilidad cambia el conjunto de chunks devuelto**, no solo el payload de `/me`.
- [ ] Mutar el filtro de sensibilidad en `retrieval_adapter.py` mata al menos un test.
- [ ] `grep -r "project_roles\|ProjectRole\|enums.Role" openspec/specs/ apps/` no devuelve MUSTs vivos.
- [ ] Los 6 tests RLS reapuntados a `role_grants` pasan, incluidos los 2 CRITICAL cross-tenant.
- [ ] General con conjunto vacío devuelve 0 chunks sin error 500.
- [ ] Compartir con un usuario de otro Nivel devuelve error explícito vía API directa (UC-R4).
- [ ] El permiso mínimo de Admin no se puede destildar ni por API.
