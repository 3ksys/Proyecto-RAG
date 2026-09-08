# ADR-040 — `projects` pasa a `collections`, y `role` pasa a `level`

| Campo | Valor |
|-------|-------|
| ID | ADR-040 |
| Fecha | 2026-09-02 |
| Autores | Equipo Mobeats |
| Requerimiento | [casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md](../requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md) (MVP1 Tekiio) |
| Enmienda | Ninguno en su decisión. Renombra identificadores que ADR-032, ADR-033 y ADR-038 mencionan de paso; ninguna de esas decisiones cambia de sentido. |
| **Enmendado** | **Enmienda 1 (2026-09-02)** — la afirmación de que `project_roles` no tiene consumidores era **falsa**: tiene 4 requirements normativos y 6 tests vivos. El plan cambia. Leer la Enmienda antes de actuar sobre este ADR. |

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
   | `project_roles` (sin consumidores de produccion, pero ver Enmienda 1) | `20260603_0001:109` |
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
- **`project_roles`** no tiene consumidores de **producción**, pero sí de spec y de test. Se retira
  en el mismo ciclo, **acompañada de un delta de `rls-multitenancy`** que reapunta lo que la nombra.
  Ver **Enmienda 1**, que corrige lo que esta línea afirmaba originalmente.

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
---

## Enmienda 1 (2026-09-02) — `project_roles` sí tiene consumidores

**Este ADR afirmaba que `project_roles` es "legado sin consumidores" y que por eso se retira.
Era falso**, y la mitad falsa es la que importa. Lo encontró la fase `explore` de
`areas-niveles-proyectos-mvp1` y se verificó con `grep` directo antes de aceptarlo.

Sin consumidores en código de **producción**: cierto. Ningún repositorio, servicio, router ni
adapter la usa, y la entidad `domain/entities/project_role.py` está exportada y nunca se instancia.

Pero tiene consumidores vivos en dos capas que el ADR no contempló:

| Capa | Evidencia |
|---|---|
| **Spec normativo** | 4 requirements en `openspec/specs/rls-multitenancy/spec.md` la nombran: `:40` (MUST existir las tablas), `:67` (MUST habilitarse RLS en las tres), `:117` y `:155-161`. El scenario de `:46` exige que `SELECT tablename FROM pg_tables WHERE tablename IN ('users','projects','project_roles')` retorne **exactamente 3 filas** |
| **Tests** | 30 menciones en `apps/backend/tests/integration/test_rls_multitenancy.py`, con el caso de `:520` rotulado **CRITICAL integrity vector** |

Retirarla como decía la versión original habría sido la **séptima** instancia de MUST colgado de
este repo. A diferencia de las seis anteriores, esta se detectó antes de ejecutarla.

### Lo que cambia en el plan

1. **`project_roles` se sigue retirando**, pero **con un delta de `rls-multitenancy`** que retira o
   reescribe los 4 requirements que la nombran. Retirarla sin el delta no es una opción.
2. **Los tests no se borran, se reapuntan.** Los dos casos CRITICAL prueban una propiedad de la **FK
   compuesta**, no de `project_roles` en particular. `role_grants` tiene las mismas FKs compuestas
   (`20260824_0003:113-119`), así que reapuntarlos **preserva la cobertura** en vez de destruirla.
   Borrar un test CRITICAL porque su tabla se retira es perder la propiedad que verificaba.

### La consecuencia que ninguna de las dos versiones había visto

**El rename `projects` → `collections` rompe `rls-multitenancy` igual, independientemente de lo que
se decida sobre `project_roles`.** El scenario de `:46` asevera el nombre literal `projects`: si la
tabla pasa a llamarse `collections`, esa consulta retorna 1 fila en vez de 3 y el requirement queda
falso.

O sea que **el delta de `rls-multitenancy` no es opcional ni condicional: lo obliga el rename**. Eso
no estaba en la sección de Consecuencias original y es trabajo que hay que planificar.

### Por qué la afirmación original pasó

El dato venía de un gap analysis delegado que reportó "legacy, no consumers" mirando **solo código
de producción**, y se aceptó sin grepear `openspec/specs/` ni los tests. Es exactamente el control
que el `CLAUDE.md` de este repo ya nombra como el más barato que hay: **grepear cada nombre citado
en un spec contra el código**, y su recíproco — grepear el código que se va a borrar contra los
specs. El typecheck atrapa el import colgado; nada atrapa el MUST colgado.

## Enmienda 2 (2026-09-08) — la mitad de base de datos YA SE HIZO, y lo que queda no es carril Grande

**Este ADR describe un trabajo que en su mayor parte ya está ejecutado**, y leerlo entero hoy
lleva a clasificar mal lo que falta. La decisión nº 4 dice que los dos renames van en el mismo
ciclo *porque cada uno cuesta un carril Grande (migración + auth + RLS + permisos)*. Eso era
cierto cuando se escribió y ya no lo es.

Ejecutado dentro de `areas-niveles-proyectos-mvp1`, verificado contra el árbol el 2026-09-08:

| Punto del ADR | Estado | Evidencia |
|---|---|---|
| 1 — `projects` → `collections` en la base | **HECHO** | migración `20260903_0001_a4b5c6d7e8f9`. Las únicas 5 menciones de `projects` como tabla que quedan en `src/` están en **archivos de migración**, que por definición nombran la tabla como se llamaba entonces |
| 2 — el nombre `projects` queda libre | **HECHO** | lo ocupa el agrupador personal (`personal-projects`) |
| 3 — retiro del enum `Role` | **HECHO** | `grep -r "class Role"` sobre `src/` y sobre los tipos del frontend: **cero** |
| 4 — los dos renames en el mismo ciclo | **CUMPLIDO** | ambos entraron en `areas-niveles-proyectos-mvp1` |

### Lo que queda, y por qué NO es Grande

Sobreviven el **identificador Python** `project_id` significando *colección* (111 apariciones
solo en `api/routers/`) y el **segmento HTTP** `/projects/{project_id}`. El docstring de
`conversation_repository.py` ya lo declara con su fecha de vencimiento.

Eso **no toca migración, ni auth, ni RLS, ni permisos** — los cuatro criterios del carril
Grande. Es un rename mecánico grande con un **breaking change de API**, que es otra cosa y se
dimensiona distinto.

**Y no conviene agruparlo con el próximo Grande**, aunque la decisión nº 4 sugiera el reflejo
contrario. Tres razones, y ninguna es el tamaño:

1. Es de **escritor único**: dos worktrees renombrando el mismo símbolo colisionan en casi
   todos los archivos, y el merge cuesta más que la ejecución.
2. Su riesgo es **conflicto de merge**; el de un ciclo de auth es **corrección**. Son defensas
   distintas, así que juntarlos no comparte nada.
3. El 4R corre sobre un cambio de auth **por riesgo y sin importar el tamaño**. Sumarle cientos
   de archivos de rename no lo abarata: le hace el trabajo más difícil a los cuatro lentes.

### La lección, que es lo reutilizable

La regla de *agrupar en un ciclo lo que exige Grande* sigue siendo correcta. Lo que falló al
aplicarla fue clasificar un candidato **por lo que decía su ADR cuando se escribió** en vez de
por lo que le queda de verdad. Un ADR registra una decisión en un momento; no se actualiza solo
cuando el trabajo avanza. **Antes de abrir un Grande, verificar en el árbol qué le falta a cada
candidato** — es el mismo control que este repo ya usa para las citas de test, aplicado a los
ADR.

Esta enmienda se escribió sin ejecutar nada del trabajo pendiente: el objetivo es que el
pendiente quede **bien clasificado** para cuando se retome, no adelantarlo.
