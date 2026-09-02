# ADR-040 — `projects` pasa a `collections`, y `role` pasa a `level`

| Campo | Valor |
|-------|-------|
| ID | ADR-040 |
| Fecha | 2026-09-02 |
| Autores | Equipo Mobeats |
| Requerimiento | [casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md](../requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md) (MVP1 Tekiio) |
| Enmienda | Ninguno en su decisión. Renombra identificadores que ADR-032, ADR-033 y ADR-038 mencionan de paso; ninguna de esas decisiones cambia de sentido. |

## Estado: Decidido

## Contexto

El requerimiento MVP1 de Tekiio introduce dos conceptos, y **los dos nombres ya están tomados en el
código por conceptos distintos**. No es un problema de estilo: los nombres colisionados son el eje de
autorización del sistema.

### La colisión de `projects`

La tabla `projects` hoy conflaciona **dos** cosas, y ninguna de las dos es el "Proyecto" nuevo:

1. **Es el concepto de colección / sub-área.** `domain/entities/project.py:1` la describe como
   *"knowledge base scoped to an org"*, y `20260824_0003` le agregó `area_id` nullable con FK
   compuesta a `areas(id, org_id)`.
2. **Es EL eje de autorización.** `RbacService.authorize` verifica
   `project_id in claims.project_ids` (`application/services/rbac.py:66-79`), y **cinco** FKs
   compuestas apuntan a `projects(id, org_id)`:

   | Tabla | Migración |
   |---|---|
   | `project_roles` (legado, sin consumidores) | `20260603_0001:109` |
   | `sources` | `20260605_0001:69` |
   | `chunks` | `20260605_0001:96` |
   | `conversations` | `20260820_0001:132` |
   | `role_grants.collection_id` | `20260824_0002:231` |

El **Proyecto** del requerimiento nuevo es un tercer concepto sin contraparte en el código:
agrupador **estrictamente personal** de conversaciones, no compartible bajo ningún criterio, que
puede cruzar áreas, y cuya eliminación no borra conversaciones.

### La colisión de `role`

El requerimiento define el eje de acceso como **Área + Nivel** (1/2/3, configuración independiente
por área), y el cliente confirmó que **"Rol" y "Nivel" son el mismo concepto** con dos nombres
(§6.5.6 del requerimiento, resolución 7).

En el código, `Role` es un enum de cinco valores —`org_admin`, `project_manager`, `analyst`, `qa`,
`viewer`— documentado en `domain/value_objects/enums.py:21-31` como *"RBAC role within a project.
Roles are scoped to a project, not global"*. Nada de eso es un Nivel: no hay números, no hay
independencia por área, no hay sensibilidad. Es lo que persiste la tabla `role_grants`.

Con la resolución 7, "rol" pasa a significar **Nivel** en el producto mientras en el código sigue
significando el enum viejo.

### Radio de impacto medido

| Término | Alcance medido | Archivos |
|---|---|---|
| `project` | backend + frontend, combinado | **229** |
| `role` | backend (`apps/backend/src/mobeats_kb`) | **47** |
| `role` | frontend (`app`, `components`, `lib`, `stores`, `types`) | **56** |

Ninguna de las tres cifras es "archivos a cambiar": son archivos que **mencionan** el término, e
incluyen coincidencias no relacionadas (`project-assistant` de UI, `collections.abc` de stdlib).
Sirven como orden de magnitud, no como estimación de tareas.

## Decisión

**1. `projects` se renombra a `collections`.**

El nombre no se inventa: **la capa de autorización ya lo usa**. `role_grants.scope_type` tiene los
valores `('org' | 'area' | 'collection')` y la columna se llama `collection_id`
(`20260824_0002:44-48`). Hoy la tabla se llama `projects` pero los permisos la nombran `collection`.
El rename hace que el schema coincida con el vocabulario que ya existe desde agosto, en vez de
agregar un tercero.

**2. El nombre `projects` queda libre para el agrupador personal del requerimiento nuevo.**

**3. El eje nuevo se llama `level` en el código, y el enum `Role` viejo se retira explícitamente.**

No conviven: un identificador que ya significa otra cosa es exactamente la deuda que este ADR
existe para cerrar. El retiro es explícito —se borra el enum y sus consumidores— no por
deprecación silenciosa.

**4. Los dos renames van en el MISMO ciclo.**

Son la misma clase de deuda y tocan los mismos archivos. Separarlos cuesta dos ciclos de carril
Grande (migración + auth + RLS + permisos), y el segundo tendría que volver a pasar por los mismos
archivos que el primero ya tocó.

## Consecuencias

### Verificadas contra el árbol

- **Cinco FKs compuestas** cambian de tabla destino (tabla de arriba). Son compuestas
  `(id, org_id)`, así que el rename no puede hacerse con un `ALTER TABLE ... RENAME` suelto: hay que
  recrear las constraints.
- **Las policies RLS** de `projects` (`tenant_isolation_projects`, `20260824_0003:105`) y de las
  tablas hijas se reescriben. Ninguna cambia de predicado: siguen aisladas por
  `org_id = current_setting('app.current_org_id')`.
- **`claims.project_ids` y `MeResponse.project_ids`** cambian de nombre. `MeResponse` es hoy la
  **única** fuente de permisos del frontend (`api/routers/identity.py:29-64`), así que el cambio
  atraviesa `stores/authStore.ts` y todos sus consumidores.
- **`conversations.project_id` es `NOT NULL`** (`20260820_0001:126`) y el índice de actividad está
  keyeado ahí (`ON conversations (org_id, owner_sub, project_id, updated_at DESC)`,
  `20260820_0001:179`). Esto **no es solo un rename**: hoy una conversación no puede existir sin
  pertenecer a una colección, y el Proyecto nuevo es un agrupador **opcional**. Son dos cambios de
  schema distintos —renombrar la columna a `collection_id`, y agregar un `project_id` nullable
  nuevo— y el índice se recrea para el orden que la UI necesita.
- **`project_roles`** es legado sin consumidores. Se retira en el mismo ciclo en vez de renombrarse:
  renombrar código muerto es pagar el costo dos veces.

### De proceso

- **Carril Grande, no negociable**: migración + auth + RLS + permisos. Agrupar los dos renames en un
  ciclo es la aplicación directa de la regla 5 de `CLAUDE.md`.
- **Borrar o reemplazar exige revisar si algún requirement nombra lo borrado normativamente.** El
  typecheck atrapa el import colgado; nada atrapa el MUST colgado, y este repo ya acumula seis
  instancias de esa clase. El retiro del enum `Role` y de `project_roles` obliga a grepear
  `openspec/specs/` antes de borrar.

### Riesgo que este ADR quiere prevenir

El requerimiento decide que el Admin accede a todas las áreas × sensibilidades **por default**, y
que eso es configurable (§7.2 del requerimiento). Si el acceso total se implementara como atajo en
código (`if es_admin: ver_todo`), los checkboxes de la pantalla de Admin quedarían decorativos.

Este repo ya pagó una vez por estructura inerte: `app.current_project_ids` es una variable de sesión
que se setea en cada request y que **ninguna policy lee** (`tenant_guc.py:38`, con el comentario
*"NO policy anywhere reads it — it is decorative"*). Cualquier columna, GUC o checkbox que este
ciclo introduzca debe tener consumidor real desde el día uno, o no se dibuja.

## Alternativas descartadas

**Renombrar `projects` a `subareas`.** Sería incorrecto y codificaría una mentira. La Sub-área del
requerimiento es **informativa y no filtra nada** (§1), mientras que esta tabla es la unidad de
autorización que filtra todo. El nombre haría creer que borrar una sub-área no tiene consecuencias
de acceso.

**Dejar `projects` como está y darle otro nombre al concepto nuevo** (por ejemplo `workspaces`).
Es más barato en archivos tocados, y fue considerado seriamente. Se descartó por dos razones: deja
sin nombrar la conflación de sub-área + eje de autorización, que es el defecto de fondo; y la
palabra que el cliente usa en su documento y en su UI es **Proyecto**, así que el código quedaría
hablando un idioma distinto al del requerimiento y al de la pantalla — que es la situación que este
ADR cierra, no una que convenga reproducir.

**Hacer los dos renames en ciclos separados.** Descartado por costo: dos ciclos Grande completos
sobre los mismos archivos. Ver decisión 4.

**Deprecar el enum `Role` en vez de retirarlo.** Descartado: un identificador deprecado que ya
significa otra cosa en el producto es peor que uno borrado, porque el lector no tiene forma de saber
cuál de los dos sentidos aplica en el archivo que está leyendo.
