# Proposal: admin-acceso-completo-y-shell

> Carril **Grande**: toca acceso de contenido del Admin, datos de grants en producción y el alcance
> de dos pantallas. Artefactos en español neutro, como el resto de `openspec/specs/`.
>
> **Trazabilidad al PRD** (`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md`):
>
> | Parte del cambio | Sección | Cobertura |
> |---|---|---|
> | El Admin accede a todas las áreas × P/R/C por default | §6.5.6, resolución 1; §7.2 | **Cubierta.** El cambio cumple lo que ya manda |
> | Un único conjunto de accesos para todos los Admin, como filas | §7.2; §5.7 | **Cubierta** |
> | Áreas, Usuarios, Roles y permisos solo para el Admin | §6.4 (Administración general exclusiva del Administrador) | **Cubierta** |
> | Gestión de fuentes y Sincronización solo para el Admin | — | **No cubierta.** Es una decisión del usuario que extiende el PRD. Se declara así y no se fuerza una sección que no aplica |
> | Barra de scroll, margen duplicado y selector | — | **No cubierta.** Son defectos de interfaz; no hay sección de PRD que aplique |

## Intent

En dev, un Admin vinculó la carpeta de Drive del área "IA + Microproductos" y la pantalla de
Sincronización respondió *"ninguna de tus colecciones tiene una carpeta de Drive vinculada"*, lo cual
es falso.

**La causa es un defecto preexistente que viola un requirement normativo.** El ciclo anterior no lo
introdujo, solo lo hizo visible:

- `POST /areas` (`api/routers/areas.py:256-277`) crea el área, sus niveles, sus tres carpetas y los
  permisos de plataforma de sus niveles, pero **no crea ninguna fila `level_area_access` con
  `subject_kind='admin'`**.
- Esas filas las siembra solamente la carga inicial (`application/services/access_matrix.py:242-258`),
  y solo para las áreas que existían en ese momento.
- `level-access-grants/spec.md:98` manda: *"Por default el Admin MUST tener acceso a todas las áreas
  en las 3 sensibilidades"*, y `:92-96` exige que sean **filas de grant**, nunca un atajo en código.
- "IA + Microproductos" no figura en el backend. Se creó desde la UI, quedó sin grants del Admin y,
  por lo tanto, fuera del conjunto resuelto (`identity_adapter.py:139-144`), de `GET /collections`, de
  la bitácora **y del chat**.

Además, el mismo ciclo arregla tres defectos de interfaz. Hacerlos aparte costaría otro ciclo.

## Decisiones del usuario (cerradas, no se reabren)

1. **Se cumple el spec vigente.** `POST /areas` siembra los grants del Admin en las tres
   sensibilidades, y **se completan para las áreas existentes** que no los tienen. No se construye
   ninguna vía de lectura separada para administración.
2. **Las cinco pantallas de administración las ve únicamente el Admin**: Áreas, Usuarios, Roles y
   permisos, Gestión de fuentes y Sincronización de documentos. Hoy las dos últimas no tienen gate
   (`UserMenuClient.tsx:273-291` y `:293-328`, con la justificación en `:299-305`). **Un Miembro de
   área deja de verlas, y eso es deliberado.**
3. **Gestión de fuentes muestra al Admin todas las colecciones**, no solo las vinculadas. Ver la
   aclaración C1 más abajo.

## Scope

### In Scope

1. **Grants del Admin al crear un área**: `POST /areas` inserta las tres filas `admin` en la misma
   transacción, con la misma forma que la semilla.
2. **Completado de las áreas existentes**: es una operación de datos idempotente. La política sobre
   qué cuenta como "faltante" es la decisión abierta D1.
3. **Gestión de fuentes y Sincronización solo para el Admin**: la entrada de menú, la ruta y la
   autorización del servidor. El mecanismo es la decisión D2.
4. **A — Barra de scroll**: el `px-6` pasa del contenedor (`app/(app)/layout.tsx:51`) al `<main>`
   scroller. Así la barra queda pegada al borde de la ventana y el encabezado recibe su propio margen
   de 24px. El margen de 24px del contenido (`frontend-app-shell/spec.md:161`) se sigue cumpliendo.
5. **B — Margen duplicado en componentes que hacen de raíz de página**: se quita el `p-8` de
   `HomeClient.tsx:66`, `AreasList.tsx:72`, `AreaDetail.tsx:95,111,122,139`, `RolesList.tsx:33`,
   `RoleAdminDetail.tsx:108` y `RoleAreaDetail.tsx:159`. Además, **el guard se amplía** para ver
   componentes que hacen de raíz de página, porque hoy solo escanea `app/(app)/`.
6. **C — Selector de colección**: `CollectionSelector.tsx:58` usa `value={activeCollectionId ?? ""}`
   y no tiene ninguna opción vacía. Un `<select>` nativo cuyo valor no coincide con ninguna opción
   **muestra la primera**, y elegir esa primera **no dispara `onChange`**. Se corrige en el
   componente, así que el arreglo alcanza a sus **cuatro** consumidores: `/sources`, `/drive-sync-log`
   y las dos rutas de chat.

### Out of Scope (no-goals explícitos)

| No-goal | Razón |
|---|---|
| Vía de lectura separada para administración (`if es_admin: ver_todo`) | Decisión 1. Contradice `level-access-grants:92-96` y `rbac-authorization:119-120` |
| UI para que el Admin restrinja su propio acceso de contenido | Es la decisión abierta D4. El PRD §6.5.6 res. 1 la difiere ("queda para más adelante") |
| Ver colecciones sin clasificar (`sensitivity IS NULL`) o proyectos personales ajenos | Siguen siendo fail-closed (`identity_adapter.py:153-159`). "Todas" significa todas las **clasificadas** de la org |
| Cambiar el filtro de "solo vinculadas" de Sincronización | Es exclusivo de esa pantalla por diseño (`drive-sync-log/page.tsx:126-145`) |
| Cambiar el modelo de scroll | El `<main>` sigue siendo el único scroller. Sin `h-screen`/`100vh` en páginas |
| Rediseñar el flujo de "Nueva fuente" | Se decide en D3; este ciclo no lo rediseña |

## Aclaraciones contra el árbol (contradicciones con el brief)

- **C1 — La decisión 3 ya se cumple en la UI.** `/sources` ofrece hoy el conjunto resuelto
  **completo**, con colecciones vinculadas y no vinculadas (`sources-page.test.tsx:446-472`). El filtro
  de "solo vinculadas" vive en **Sincronización** (`drive-sync-log/page.tsx:143-145`). Por eso, lo
  único que le impide al Admin ver todo en Gestión de fuentes son los grants faltantes: el completado
  resuelve la decisión 3 sin tocar la UI. **Si el usuario se refería a Sincronización, hay que
  confirmarlo**, porque ahí sí cambiaría un filtro deliberado.
- **C2 — "Tres de las cinco pantallas" son dos.** Los seis componentes cubren **Áreas** (`AreasList`,
  `AreaDetail`) y **Roles y permisos** (`RolesList`, `RoleAdminDetail`, `RoleAreaDetail`). A eso se
  suma `HomeClient`, que es Inicio y no una pantalla de administración. Usuarios no tiene `p-8` en
  ningún componente.
- **C3 — El modelo NO distingue "destildado" de "nunca sembrado".** Destildar es un `DELETE` de la
  fila (`roles_permissions.py:131-135`) y la **ausencia** es la única representación posible. Además,
  `PUT /admin/content-access/{area}/{sensitivity}` **existe en el backend** (`:297`); lo que falta es
  un llamador en el frontend. Por eso, "no pisar un acceso destildado" no se puede garantizar solo
  mirando las filas. Es la decisión D1.
- **C4 — La decisión 2 rompe una invariante normativa**, no solo una justificación en un comentario:
  `frontend-app-shell/spec.md:247-257` (invariante 4R C2: *"cualquier rol"* ve "Gestión de fuentes")
  y el escenario `:719-724` (un usuario sin permisos ve `/sources` y `/drive-sync-log`). También hay
  dos e2e que recorren `/sources` sin ser Admin: `viewer-flow.spec.ts:70` y
  `analyst-flow.spec.ts:172`.
- El predicado de `/collections` vive en `api/routers/projects.py:94-97`.

## Decisiones abiertas (se resuelven en `design`, no acá)

> **Estado (2026-09-23): las seis están RESUELTAS.** D1, D2, D3 y D6 las cerró el usuario; D4 y D5
> quedan diferidas por decisión del usuario. El mecanismo de cada una está en `design.md`
> (D1..D6), junto con las decisiones que `design` agregó (D7..D12). La tabla de abajo conserva las
> opciones tal como se plantearon.

| # | Decisión | Opciones | Resolución |
|---|---|---|---|
| **D1** | **Qué completa el completado** (C3) | (a) insertar toda fila `admin` faltante: simple, pero re-tilda un destildado hecho por API directa; (b) completar solo las áreas **sin ninguna** fila `admin`: preserva destildados parciales, pero un área destildada entera es indistinguible; (c) agregar al modelo una marca explícita de destildado: requiere migración de schema, pero es la única opción exacta. Dato que falta: si en producción alguien llamó alguna vez a `PUT /admin/content-access` | **Resuelta: (a)**, por el usuario. Se insertan todas las filas faltantes, idempotente; hoy no hay UI para destildar. Revertir borra sólo lo insertado (ids deterministas, `design.md` D8) |
| **D2** | **Cómo se gatean Gestión de fuentes y Sincronización** | (a) `require_admin_subject()`, que ya existe (`rbac.py:459`); (b) reusar una clave de administración existente; (c) una clave nueva, que choca con los "6 de administración" de `rbac-authorization:117` y del PRD §6.4, y con `api-endpoints:2025` (*MUST NOT introducirse ninguna clave nueva*). También hay que decidir el alcance: solo el menú, o también la ruta y los endpoints de lectura (`sources`, `drive-sync-events`). Ocultar el menú no es autorizar | **Resuelta: (a)**, por el usuario, en las tres capas: menú, ruta y **toda** la superficie de fuentes (incluidos `POST .../sources` y `/formats`) y la bitácora |
| **D3** | **"Nueva fuente" queda imposible para todos** | La subida exige `gestionar_fuentes_propias`, que es de plataforma (`sources.py:148`), y un Admin nunca ejerce claves de plataforma (`access_resolution.py:295-296`). Con la pantalla solo para el Admin, nadie sube a mano. Opciones: (a) aceptarlo y dejar Drive como único camino, ocultando el botón; (b) una clave de administración para subir; (c) diferirlo con un no-goal escrito | **Resuelta, con una opción que no estaba en la lista**: el Admin es el **único** que sube a mano, por sujeto y sin clave; los demás roles sólo consultan en el chat. `gestionar_fuentes_propias` queda reservada y sin efecto (`design.md` D3 y D7) |
| **D4** | **El Admin no puede restringir su acceso desde la UI** | El endpoint existe, pero `usePutAdminContentAccess` (`usePutContentAccess.ts:59`) no tiene llamador de producto, y `level-access-grants:93` pide que los checkboxes tengan consumidor real. Opciones: cablearlo en este ciclo o diferirlo según el PRD §6.5.6 | **Diferida**, por el usuario. Sigue siendo no-goal |
| **D5** | **Predicados de "vinculada" divergentes** | `/collections` usa `drive_id IS NOT NULL AND drive_folder_id IS NOT NULL`; Áreas usa `drive_link IS NOT NULL` (`areas.py:170-174`). Un vínculo legacy cuenta en uno y no en el otro. Opciones: unificar o documentar que la divergencia es deliberada | **Diferida**, por el usuario |
| **D6** | **El bucket sin colección de la bitácora** | `unattributed=true` devuelve los eventos de **toda la org** a cualquiera con alguna colección en su alcance (`drive_sync_events.py:141-146`; `api-endpoints:2030+`). Si D2 gatea el **endpoint**, la exposición se cierra; si solo gatea el menú, sigue abierta | **Cerrada por D2**: el endpoint de la bitácora queda sólo para el Admin |

## Las tres preguntas que el repo exige

1. **¿Qué pierde el usuario que hoy tiene?** **Un Miembro de área pierde Gestión de fuentes y
   Sincronización de documentos**: la entrada de menú y, según D2, la ruta. Es deliberado (decisión 2).
   Como la subida manual ya le exigía `gestionar_fuentes_propias`, un Miembro con esa clave **pierde
   la única superficie de subida**; esa pérdida se ve también en D3. El Admin no pierde nada: gana
   áreas en el chat.
2. **¿Qué pasa si una operación async resuelve cuando el componente ya no está?** El completado es
   una operación de datos y no tiene componente. En el frontend, el riesgo es la pantalla gateada: si
   un Miembro entra por URL directa, la página **no debe** disparar la consulta de fuentes o de
   bitácora antes de que resuelvan los claims. Tampoco un `onSuccess` de nivel hook debe sobrevivir a
   la redirección. Si D4 cablea `usePutAdminContentAccess`, esa mutación invalida el perfil de acceso,
   y la invalidación **no puede** vivir solo en un callback por llamada.
3. **¿Qué controles navegan a la URL que este cambio congela?** `/sources` y `/drive-sync-log` tienen
   como único enlace entrante las dos entradas de `UserMenuClient`, cuyo `onClick` que cierra el menú
   no es opcional. Un Miembro que llegue por URL directa o por un marcador guardado necesita un destino
   definido (403, redirección o estado vacío), no una pantalla rota. El selector (C) no navega, pero
   su opción vacía **no debe** poder elegirse como colección.

## Capabilities

### New Capabilities
- Ninguna.

### Modified Capabilities
- `level-access-grants`: toda área nueva nace con los grants del Admin, y las existentes se completan (D1).
- `api-endpoints`: `post-areas-crea-area-con-tres-carpetas-y-tres-niveles` (`:1271`) siembra los grants del Admin; autorización de `get-bitacora-...` (`:2019`) y de los listados de fuentes según D2.
- `frontend-app-shell`: gate de las entradas de menú; se reescribe la invariante C2 (`:247-257`) y el escenario `:719-724`; **se reescribe** `la-barra-de-scroll-del-area-de-contenido-queda-junto-al-contenido` (`:736-739`); el guard de margen se amplía a componentes que hacen de raíz de página.
- `sources-management` y `drive-sync-event-log`: las dos pantallas pasan a ser solo para el Admin.
- `chat-query`: `selector-de-coleccion-se-puebla-...` (`:202`) agrega el estado "ninguna elegida".
- `rbac-authorization`: solo si D2 elige la opción (b) o la (c).
- `frontend-e2e`: los flujos de viewer y analyst que recorren `/sources`.

### Por qué se reescribe el requirement de la barra de scroll

`frontend-app-shell/spec.md:738-739` dice que la barra *"MUST quedar adyacente al borde derecho del
contenido"*. **Ese requirement nació de una descripción equivocada** que el orquestador le dio al
usuario: le dijo que la barra estaba pegada a la ventana, cuando en realidad flotaba 24px adentro
porque el scroller está dentro del contenedor con `px-6`. **El pedido original del usuario fue "¿no
puede usarse el scroll del navegador?"**, es decir, la barra en el borde de la ventana. El
requirement se reescribe para expresar esa intención. Lo que sí se conserva: un único scroller, un
único gutter y el guard `no-viewport-height-in-app-shell-pages`.

## Approach

- **Backend**: `POST /areas` agrega las tres filas `admin` con `ON CONFLICT (org_id, area_id,
  sensitivity) WHERE subject_kind='admin' DO NOTHING`, que es la misma forma de
  `roles_permissions.py:124-130`. El completado sigue la política que fije D1. Si es una migración de
  datos, tiene que nombrar el tenant por org, porque RLS con `FORCE` no ve filas sin el GUC.
- **Consecuencia buscada, no un riesgo oculto**: `POST /query` autoriza con `profile.collection_ids`,
  que nace de estas filas. **Sembrarlas le abre al Admin las áreas nuevas también en el chat**, que es
  lo que el spec ya manda.
- **Frontend**: se gatean las dos entradas con el mismo criterio que D2 fije para el servidor. Se
  mueve el gutter a `<main>`. Se quita el `p-8` de los seis componentes y se amplía el guard. El
  selector recibe una opción vacía que no se puede elegir.

## Affected Areas

| Área | Impacto | Descripción |
|---|---|---|
| `apps/backend/.../api/routers/areas.py` | Modified | Siembra de grants del Admin en `POST /areas` |
| `apps/backend/.../postgres/versions/` o script de semilla | New | Completado (D1) |
| `apps/backend/.../api/routers/{sources,drive_sync_events}.py` | Modified | Autorización según D2 |
| `apps/frontend/app/(app)/layout.tsx` | Modified | Gutter en el scroller |
| `apps/frontend/components/organisms/{Home,AreasList,AreaDetail,RolesList,RoleAdminDetail,RoleAreaDetail}*.tsx` | Modified | Se quita el `p-8` |
| `apps/frontend/components/organisms/UserMenuClient.tsx` | Modified | Gate de las dos entradas |
| `apps/frontend/components/molecules/CollectionSelector.tsx` | Modified | Opción vacía |
| `apps/frontend/tests/unit/no-app-shell-page-gutter.test.ts` | Modified | El guard ve componentes que hacen de raíz |
| `apps/frontend/tests/e2e/{viewer,analyst}-flow.spec.ts` | Modified | Los no-Admin ya no recorren `/sources` |
| `openspec/specs/{level-access-grants,api-endpoints,frontend-app-shell,sources-management,drive-sync-event-log,chat-query,frontend-e2e}` | Modified | Deltas |

## Risks

| Riesgo | Prob. | Mitigación |
|---|---|---|
| **El completado toca datos de producción** y puede re-tildar un destildado (C3) | Media | Idempotente por índice único. Política explícita en D1. Test que corre el completado dos veces y compara |
| **Una migración de datos bajo RLS `FORCE` no ve filas** sin el GUC y completa cero en silencio | Alta si se ignora | Iterar por org con el GUC puesto; test de integración que **falla** si el conteo completado es 0 con áreas faltantes |
| **Se oculta el menú pero la ruta y el endpoint siguen abiertos** | Media | D2 decide la capa; la autorización del servidor, si se elige, lleva un test 403 por endpoint |
| **MUST colgados** en `frontend-app-shell:247-257,719-724`, `api-endpoints:2024-2028` y `rbac-authorization:120` | Alta | Los deltas reescriben cada uno en el mismo commit; grepear los tests citados contra el código |
| **Nadie puede subir fuentes a mano** (D3) | Certeza si no se decide | Decidirlo en `design`; como mínimo, que el botón no se muestre inalcanzable |
| **Guards transversales** (`token-ledger`, `no-viewport-height-...`, `native-control-themed-background`) | Media | Incluirlos en todo set dirigido; la opción vacía del `<select>` cae bajo el guard textual de fondo |

## Rollback Plan

- **Siembra en `POST /areas`**: se revierte el commit; las filas ya creadas son inocuas porque son lo
  que el spec manda.
- **Completado**: si es una migración, `downgrade` borra **solo** las filas que insertó. Eso exige
  identificarlas, por ejemplo con ids deterministas como los de `access_matrix.py:253`. Sin esa marca
  no hay rollback exacto, y eso condiciona D1.
- **Gate de pantallas**: se revierte el gate en `UserMenuClient` y en los endpoints; no hay datos
  involucrados.
- **A, B y C** son revertibles por separado y no dependen del backend.

## Dependencies

- Docker arriba (`docker version`) antes de cualquier fase que toque persistencia; `KB_REQUIRE_INTEGRATION=1`.
- Saber si en producción se llamó alguna vez a `PUT /admin/content-access` (cierra D1).
- Confirmación del usuario sobre C1 (Gestión de fuentes o Sincronización).

## Success Criteria

- [ ] Un área creada por `POST /areas` aparece en el conjunto resuelto del Admin en las tres sensibilidades, sin ninguna condición `is_admin` en la resolución.
- [ ] "IA + Microproductos" y toda área existente sin grants del Admin quedan completadas según D1; correr el completado dos veces no cambia nada.
- [ ] Con la carpeta vinculada, Sincronización ya no afirma "ninguna de tus colecciones tiene una carpeta de Drive vinculada" para el Admin.
- [ ] El Admin consulta desde el chat un área creada por la UI.
- [ ] Un Miembro de área no ve Gestión de fuentes ni Sincronización, y la capa que fije D2 lo rechaza con un test.
- [ ] La barra de scroll queda en el borde de la ventana; contenido y encabezado conservan 24px; `no-viewport-height-in-app-shell-pages` sigue verde.
- [ ] El guard de margen **falla** si se reintroduce `p-8` en cualquiera de los seis componentes (mutación confirmada).
- [ ] Sin colección elegida, el selector no muestra ninguna como elegida, y la primera opción real dispara `onSelect`.
- [ ] D1 a D6 quedan resueltas y registradas en `design.md`.
- [ ] Suite completa verde una vez, en gates, con mutación sobre la siembra, el completado y el gate de autorización.

## Proposal question round

Las decisiones de producto están cerradas. Quedan tres preguntas que `design` no puede inventar:

| Pregunta | Supuesto si no se contesta |
|---|---|
| **C1:** "todas las colecciones" ¿se refería a Gestión de fuentes (que ya las muestra) o a Sincronización (que filtra por vinculadas)? | Gestión de fuentes: no se toca el filtro de Sincronización |
| **D3:** ¿Drive pasa a ser el **único** camino para cargar fuentes? | Sí, y el botón "Nueva fuente" se oculta en lugar de quedar inalcanzable |
| **D1:** ¿alguien restringió a propósito el acceso del Admin por API en producción? | No: se completan las áreas sin ninguna fila `admin` (opción b) |

> **Respondidas (2026-09-23).** Dos de los tres supuestos **no** se confirmaron: **D1** se resolvió
> por la opción (a) —toda fila faltante—, no por la (b); y **D3** no es "Drive como único camino": el
> Admin sube a mano y el botón "Nueva fuente" queda **visible para el Admin**. **C1** no recibió
> respuesta explícita en el brief de `design`: rige el supuesto (Gestión de fuentes; el filtro de
> Sincronización no se toca).
