# 04 — Onboarding del cliente a la implementación

> **Documento histórico.** Los casos de uso vigentes están en
> [`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md`](../../requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md); ver [`README.md`](README.md).

> Análisis detallado del **Grupo 4 — Onboarding del cliente a la implementación** del relevamiento
> [casos-de-uso-rag-empresas.md](./casos-de-uso-rag-empresas.md), contrastado contra las capacidades
> reales de la plataforma. Continúa el análisis de los grupos
> [1](./01-soporte-tecnico-atencion-cliente.md), [2](./02-comercial-preventa-marketing.md) y
> [3](./03-onboarding-rrhh.md) — reutiliza su línea base y sus building blocks BB1-BB19 sin
> re-derivarlos. Este grupo es distinto de los tres anteriores en un eje crítico: el **usuario final
> es el cliente de Tekiio**, no un empleado — el checklist/cuestionario de implementación es
> específico de la carpeta de ESE cliente, por lo que el control de acceso por proyecto deja de ser
> un detalle de diseño y pasa a ser el requisito central de todo el grupo.
>
> - **Fecha de análisis**: 2026-08-04
> - **Release analizada**: v0.11.0 (rama `dev`)
> - **Método**: exploración SDD (`sdd/casos-uso-onboarding-cliente/explore`) leyendo código
>   (`application/services/rbac.py`, `ports/auth_port.py`, `api/middleware/auth.py`,
>   `api/dependencies/rbac.py`, `ports/retrieval_port.py`,
>   `infrastructure/persistence/postgres/retrieval_adapter.py`,
>   `infrastructure/persistence/postgres/tenant_guc.py`, las migraciones RLS de B2/B3,
>   `infrastructure/adapters/search/opensearch_adapter.py`, `rag/nodes/retriever.py`,
>   `api/routers/query.py|sources.py|projects.py|validate.py|generate.py`,
>   `components/organisms/AuthGuard.tsx`), ADRs (002, 018, 032, 034), `docs/setup/auth-access.md`,
>   el PRD y el CHANGELOG. Los gaps de identidad externa y de portal separado se confirmaron por
>   ausencia en el código y por lectura directa de `auth-access.md` (que documenta el modelo real de
>   alta de usuarios en AWS), no por documentación explícita de un gap.
> - **Advertencia heredada de los grupos 1-3**: `docs/architecture/estado-actual.md` (2026-06-11)
>   sigue desactualizado respecto al CHANGELOG (0.11.0, 2026-07-29).
> - **Hallazgo nuevo de alcance (el más importante del grupo)**: el RLS multi-tenant (B2/B3,
>   `20260603_..._rls_multitenant.py`, `20260605_..._create_sources_chunks.py`) filtra
>   ÚNICAMENTE por `org_id`. El aislamiento por `project_id` — la "carpeta" del caso 2 — NO está en
>   ninguna política RLS; se aplica EXCLUSIVAMENTE en la capa de aplicación: `RbacService.authorize`
>   (membership + rol) y un `WHERE project_id = :pid` explícito en cada adapter de retrieval
>   (`retrieval_adapter.py`, `retriever.py` con `filters={org_id, project_id}` para
>   OpenSearch). Esto es aceptable hoy porque el 100% de los usuarios reales es personal interno de
>   Tekiio (`docs/setup/auth-access.md` §1-3: un solo tenant real "Tekiio dev", altas manuales vía
>   Cognito). Exponer la plataforma a un actor EXTERNO cambia el cálculo de riesgo de este mismo
>   hecho: un bug de un WHERE olvidado en un endpoint futuro (p. ej. BB7 del grupo 2, retrieval
>   cross-project) filtraría datos entre proyectos SIN que RLS lo detenga. Dato adicional: el GUC
>   `app.current_project_ids` YA se setea en cada request (`tenant_guc.py`) pero NINGUNA política
>   RLS lo lee todavía — es infraestructura a medio construir, no ausente.

---

## 1. Línea base reutilizada de los grupos 1-3 (spot-check, no re-derivada)

Verificado de nuevo puntualmente — sigue vigente, más los hallazgos específicos de este grupo:

| Capacidad | Estado | Evidencia |
| --- | --- | --- |
| `/query` acepta UN `project_id`, RBAC `require(Action.READ)` antes de abrir la sesión de DB | ✅ Confirmado | `api/routers/query.py`, `api/dependencies/rbac.py` |
| RBAC: membership (`project_id` ∈ `claims.project_ids`) + rol por proyecto (`ProjectRole`) | ✅ Confirmado | `application/services/rbac.py` |
| RLS multi-tenant filtra SOLO por `org_id` — `project_id` es exclusivamente aplicación | ✅ **Confirmado por lectura directa del SQL** (nuevo hallazgo, ver arriba) | `versions/20260603_..._rls_multitenant.py`, `versions/20260605_..._create_sources_chunks.py`, docstrings de `ports/retrieval_port.py` y `retrieval_adapter.py` ("RLS only isolates by org, not by project") |
| GUC `app.current_project_ids` se setea por request pero sin política que lo consuma | ✅ Confirmado por ausencia de `CREATE POLICY` que lo referencie | `tenant_guc.py`, grep sin resultados en `versions/*.py` |
| Retrieval híbrido (pgvector + OpenSearch) filtra `project_id` explícitamente en AMBOS adapters | ✅ Confirmado | `retrieval_adapter.py` (`WHERE project_id = :pid`), `rag/nodes/retriever.py` (filtro OpenSearch `{org_id, project_id}`) |
| Todo usuario real hoy es personal de Tekiio, un solo tenant real ("Tekiio dev"), alta 100% manual vía Cognito CLI, SIN self-service | ✅ Confirmado | `docs/setup/auth-access.md` §1-4 |
| `Claims.org_id` es un `str` SINGULAR (no lista) — un usuario/token vive en UN solo org | ✅ Confirmado | `ports/auth_port.py` |
| Revocación de sesión (`jti` blacklist Redis, TTL corto) YA existe y sirve para offboarding inmediato | ✅ Confirmado | ADR-002, `ports/auth_port.py.revoke` |
| CORS del backend acepta EXACTAMENTE un origin (`settings.frontend_origin`, string) | ✅ Confirmado | ADR-034, `api/settings.py` |
| Frontend es una SPA ÚNICA (`AuthGuard.tsx`) sin distinción de audiencia — mismo login, misma marca, para cualquier rol | ✅ Confirmado | `components/organisms/AuthGuard.tsx`, ausencia de una segunda app/portal en `apps/frontend` |
| Otorgar `WRITE` (necesario para que alguien cargue sus propios documentos, `POST /sources`) también habilita `POST /validate/test-case` y `POST /documents/generate` — mismo nivel de acción, sin granularidad por endpoint | ✅ Confirmado | `api/routers/sources.py`, `validate.py`, `generate.py` — los 3 usan `require(Action.WRITE)` |
| Sin checklist/task-state, sin notificaciones, sin historial server-side, `/documents/generate` 100% stub | ✅ Confirmado (heredado grupos 1-3) | Ver docs 01/02/03 |

---

## 2. Análisis caso por caso

### Caso 1 — Agente que ayuda al cliente a completar su checklist/cuestionario: qué campos hay que cargar y cómo sigue el proceso

- **Audiencia**: Cliente final · **Referencia**: [Engageware (Customer Self-Service)](https://engageware.com/customer-self-service/) · **Complejidad estimada: L**

**Qué cubre la plataforma hoy.** Solo el pipeline de RAG grounded como motor de FAQ, SI existiera la
identidad de cliente (BB2, ver §3) y SI la guía/manual de onboarding estuviera ingerida como `Source`
dentro del `Project` de ese cliente — mismo patrón de workaround que el caso 1 del grupo 3 (RRHH como
`Project`), pero aquí el `Project` YA es la unidad correcta del dominio (un `Project` = una
implementación cliente, PRD §1.1), así que no hay ni siquiera ese desajuste de modelado. "Qué campos
hay que cargar" es respondible hoy mismo como pregunta grounded sobre un manual ingerido — pero
"cómo sigue el proceso" DE ESE cliente específico (su progreso real) no, porque no hay estado.

**Gaps identificados.**

1. **BB2 (rol/tenant de cliente final) es un bloqueo total y previo a cualquier otra cosa** — hoy no
   existe ninguna identidad externa en el IdP; ver elaboración concreta en §3.
2. **BB16 (checklist/task-state, grupo 3) no es reutilizable tal cual — necesita una variante externa
   (BB21).** BB16 fue diseñado para que un CONSULTOR de Tekiio lleve el estado de checklists de
   OTROS empleados; acá el actor que escribe su propio progreso y potencialmente sube sus propios
   documentos es el CLIENTE. Además, `POST /sources` (la vía natural para que el cliente "cargue" un
   campo/documento) exige `Action.WRITE` — el mismo nivel de acción que también habilita
   `/validate/test-case` y `/documents/generate`, dos endpoints internos sin sentido para un cliente
   (ver hallazgo de línea base). Otorgar WRITE a un cliente hoy sería "todo o nada" a nivel de
   recurso, no una acción acotada a "puedo cargar mis propios archivos".
3. **Contenido "qué campos hay que cargar" es una plantilla de checklist por tipo de implementación**,
   no solo el texto libre de un manual — pieza de contenido/producto nueva, análoga al catálogo por
   rol del caso 3 del grupo 3.
4. Sin OCR (deuda heredada): si el cuestionario de origen es un PDF escaneado, no se puede procesar.

**Conclusión.** El MVP más barato (S, una vez resuelto BB2) es RAG puro sobre un manual de onboarding
ingerido — responde "qué hay que cargar" en general, sin seguimiento personalizado. La versión
completa del caso (que sepa "cómo sigue TU proceso") depende de BB21.

### Caso 2 — El agente conoce la implementación puntual de ese cliente a partir de lo cargado en su propia carpeta, con acceso restringido a esa carpeta únicamente

- **Audiencia**: Cliente final · **Referencia**: [Onyx (patrón de RAG con permisos por documento)](https://onyx.app) · **Complejidad estimada: L**

**Qué cubre la plataforma hoy — verificación end-to-end.** La MECÁNICA de aislamiento por proyecto
ya existe y es correcta en cada capa verificada:

- **RBAC (aplicación)**: `RbacService.authorize` exige que `project_id` esté en `claims.project_ids`
  Y que el rol en ESE proyecto permita la acción — se ejecuta ANTES de tocar la base
  (`api/dependencies/rbac.py`, `require(Action.READ)` en `query.py`).
- **Retrieval pgvector**: `PgVectorRetrievalAdapter.semantic_search` hace
  `WHERE project_id = :pid AND deleted_at IS NULL` explícito — el docstring lo declara sin
  ambigüedad: *"RLS only isolates by org, not by project"* (`retrieval_adapter.py`,
  `ports/retrieval_port.py`).
- **Retrieval OpenSearch (BM25)**: el filtro léxico usa EXACTAMENTE `{org_id, project_id}`
  (`rag/nodes/retriever.py`), y el índice declara `project_id` como `keyword`
  (`opensearch_adapter.py`).
- **RLS (base de datos)**: filtra SOLO por `org_id` — es defensa en profundidad de TENANT, no de
  PROYECTO (confirmado leyendo el SQL de las dos migraciones RLS; ver hallazgo de línea base).

Es decir: para la audiencia de HOY (100% interna, un solo tenant real), el aislamiento por proyecto
funciona de punta a punta — pero descansa ÍNTEGRAMENTE en que la capa de aplicación nunca se
equivoque, sin un backstop de base de datos si algo lo hace.

**Gaps identificados.**

1. **BB2 es el bloqueo real, no la mecánica de retrieval.** No hay identidad de cliente externo en
   el IdP hoy — ver elaboración concreta en §3.
2. **La ausencia de RLS a nivel `project_id` (BB20) es tolerable con audiencia interna y deja de
   serlo con audiencia externa.** Un error de aplicación que hoy expondría datos de OTRO proyecto de
   Tekiio a UN empleado de Tekiio (grave, pero interno) se convierte en una fuga de datos entre DOS
   CLIENTES distintos si el mismo bug ocurre con audiencia externa — el radio de exposición cambia de
   categoría. El GUC `app.current_project_ids` ya existe sin consumidor (ver hallazgo de línea base):
   es la pieza que falta conectar, no una pieza nueva a diseñar desde cero.
3. **Ningún invariante impide asignar `project_ids` con MÁS de un proyecto a un cliente por error.**
   El alta es 100% manual en el IdP (heredado de BB13/grupo 3); con audiencia interna un error así es
   una molestia operativa, con audiencia externa es una fuga real de un cliente hacia la carpeta de
   otro.

**Conclusión.** Es el caso TÉCNICAMENTE más barato del grupo una vez resuelto BB2 — la lógica de
retrieval/RBAC se reutiliza tal cual, sin cambios. Es, a la vez, la justificación más directa y
completa de por qué BB2 y su defensa en profundidad (BB20) no son opcionales para este grupo: es
literalmente el caso de uso "acceso restringido a esa carpeta únicamente" tal como lo nombra el
relevamiento.

### Caso 3 — Seguimiento del progreso del propio onboarding, con visibilidad de qué falta, sin preguntarle al consultor

- **Audiencia**: Cliente final · **Referencia**: [Engageware (Customer Self-Service)](https://engageware.com/customer-self-service/) · **Complejidad estimada: M**

**Qué cubre la plataforma hoy.** Nada de forma directa. Es el consumidor de SOLO LECTURA del mismo
estado que el caso 1 necesita escribir — no es un caso independiente, es la otra cara de BB21. A
diferencia de una pregunta RAG típica, "qué me falta" es una consulta ESTRUCTURADA sobre una tabla de
progreso, no una búsqueda semántica sobre chunks — la forma más barata de resolverlo NO pasa por el
grafo LangGraph en absoluto (no hace falta LLM ni retrieval): un endpoint de lectura simple sobre el
estado de checklist, filtrado por proyecto (misma RBAC que el resto), alcanza. Envolverlo en lenguaje
natural vía el `generator` es una capa opcional de UX, no un requisito funcional.

**Gaps identificados.**

1. Mismo bloqueo de BB2 que todo el grupo.
2. **Depende funcionalmente del caso 1 (BB21) — no es paralelizable con él.** No hay "qué falta" que
   mostrar sin que exista primero el estado que el caso 1 crea.
3. `query_analyzer` solo clasifica `{"query", "validate"}` — si se quiere una respuesta conversacional
   ("preguntale al agente qué me falta") en vez de un widget de progreso en la UI, hace falta un
   tercer intent que consulte la tabla de checklist en lugar de chunks (extensión menor, análoga en
   espíritu a BB19 del grupo 3 pero mucho más acotada: no relaja el grounding, solo cambia la fuente
   de datos).
4. "Sin preguntarle al consultor" es el requisito de producto que justifica que esto viva en el
   portal de cliente y no como una consulta manual de un Tekiio interno — si no hay portal de cliente
   (BB22), el caso se resuelve igual hoy con un Excel y un consultor, lo cual anula el propósito del
   caso de uso.

**Conclusión.** Es el caso más barato del grupo EN TÉRMINOS DE INFRAESTRUCTURA NUEVA (cero
retrieval, cero generación si se resuelve como widget) — todo su costo real es el de BB21, que ya
tiene que construirse para el caso 1.

### Caso 4 — Mesa de ayuda post-implementación del lado del cliente, con escalado a un consultor cuando el caso lo requiere

- **Audiencia**: Cliente final · **Referencia**: [Pylon](https://www.usepylon.com) · **Complejidad estimada: L/XL en aislamiento; M/L dentro de este grupo**

**Cross-referencia — verificación de la referencia de mercado.** Es el MISMO caso de uso funcional
que el caso 2 del grupo 1 (mesa de ayuda post-implementación del lado del cliente, con escalado a un
consultor humano), pero las referencias de mercado difieren: el grupo 1 cita **Intercom Fin** para
ese caso, y Pylon aparece en el grupo 1 asociado a un caso DISTINTO (caso 6, "soporte omnicanal").
Es una discrepancia menor del relevamiento (dos referencias de mercado distintas para el mismo
patrón de producto) que no cambia el análisis técnico, pero corresponde señalarla en vez de asumirla
sin chequear.

**Qué cubre la plataforma hoy.** Exactamente lo mismo que se documentó para el caso 2 del grupo 1
(motor de respuesta grounded como "primer nivel", nada de workflow de escalado) — no se re-deriva
acá. La diferencia real de este grupo es de CONTEXTO, no de mecánica: cuando este caso se aborda
DESPUÉS de los casos 1-3 de este mismo grupo, BB2 (el bloqueo más caro) ya está resuelto, y el "primer
nivel automático" es literalmente el caso 2 de este grupo (chat grounded restringido a la carpeta del
cliente) reutilizado sin cambios.

**Gaps identificados (heredados del grupo 1, no re-derivados).**

1. BB1 (grupo 1): modelo de conversación/cuenta de cliente — sigue sin existir.
2. BB5 (grupo 1): workflow de escalado/hand-off a un consultor — sigue sin existir; ninguna lógica
   consume el `confidence` para decidir "resuelvo automático vs. escalo".
3. BB4 (grupo 1): integración de ticketing — solo necesaria si Tekiio quiere un sistema de tickets
   real del lado del consultor; un hand-off mínimo (notificación interna) puede sustituirlo en una
   primera versión.

**Conclusión.** Es el mismo caso ya analizado en el grupo 1, evaluado ahí como L/XL de forma aislada
porque BB2 era, en ese momento, un bloqueo completamente abierto y especulativo. Dentro de ESTE
grupo, si se ordena después de los casos 1-3, BB2 llega resuelto "gratis" y el costo incremental real
es solo BB1 + BB5 (y opcionalmente BB4) — de ahí la doble estimación de complejidad.

---

## 3. Building blocks compartidos (continúa la numeración de los grupos 1-3 — BB1-BB19 no se repiten)

| # | Building block | Qué implica | Lo necesitan |
| --- | --- | --- | --- |
| BB20 | RLS de defensa en profundidad a nivel `project_id` | Hoy la RLS (`tenant_isolation_sources`/`_chunks`) filtra SOLO por `org_id`; el aislamiento por proyecto es 100% aplicación (RBAC + `WHERE project_id` explícito). El GUC `app.current_project_ids` ya se setea por request (`tenant_guc.py`) pero ninguna política lo lee — es la pieza a conectar, no a diseñar desde cero. Alternativa/complemento: decidir si cada cliente externo obtiene su PROPIO `org_id` (la RLS actual, sin cambios, ya sería suficiente), lo cual exige rediseñar `Claims.org_id` (hoy `str` singular) para que un consultor de Tekiio pueda seguir operando cross-cliente | Caso 2 (endurecimiento); implícito en 1, 3, 4 porque todos dependen de la misma frontera |
| BB21 | Checklist/task-state con actor EXTERNO (variante de BB16, grupo 3) | BB16 asume que un CONSULTOR interno lleva el estado de checklists de otros empleados; acá el actor que escribe su propio progreso — y potencialmente carga sus propios documentos vía `POST /sources` (`Action.WRITE`) — es el CLIENTE mismo. Implica: (a) una acción de escritura acotada a "mi propio proyecto, mis propios items", distinta de otorgar WRITE genérico (que hoy también habilita `/validate/test-case` y `/documents/generate`); (b) plantilla de contenido de checklist por tipo de implementación | Casos 1, 3 |
| BB22 | Portal / separación de UX para cliente externo | Hoy hay una SOLA SPA (`AuthGuard.tsx`) sin distinción de audiencia, y el backend acepta un ÚNICO origin CORS (`settings.frontend_origin`, ADR-034). Materializar BB2 del lado de producto exige decidir branding, dominio y flujo de login separados del panel interno de Tekiio (y, técnicamente, que CORS deje de ser un string único) | Casos 1, 2, 3, 4 |

**Building blocks de los grupos 1-3 reutilizados sin cambios de diseño:**

- **BB2** (grupo 1, rol/tenant de cliente final) — el bloqueo DOMINANTE de los 4 casos de este grupo;
  ver elaboración concreta abajo.
- **BB1** (grupo 1, conversación/cuenta de cliente externo) — necesario para el caso 4.
- **BB4** (grupo 1, integración de ticketing) — opcional para el caso 4 según alcance decidido.
- **BB5** (grupo 1, workflow de escalado) — necesario para el caso 4; mismo gap ya documentado, sin
  cambios.
- **BB6** (grupo 2, pipeline real de generación de documentos) — reusable si se decide generar el
  checklist personalizado del caso 1 como documento, en vez de solo estado estructurado.
- **BB13** (grupo 3, acceso interno por defecto) — precedente conceptual del riesgo de alta manual
  señalado en el caso 2, pero NO es el mismo mecanismo: BB13 resuelve "todo empleado sin membership
  explícita", BB2/BB21 resuelven "un cliente con membership a UN solo proyecto y nada más".

### BB2 en términos de código para este grupo

Este grupo es la justificación más completa de BB2 de todo el relevamiento — los 4 casos lo
requieren, no solo 2 de 7 como en el grupo 1. Concretamente, en términos de código, BB2 exige
decidir y construir:

1. **Identidad externa en el IdP.** Hoy Cognito (`docs/setup/auth-access.md`) tiene un solo pool con
   3 custom attributes (`org_id`, `project_ids`, `roles_json`) pensados para personal de Tekiio, de
   alta 100% manual vía script (`provision_cognito_users.sh`). Un cliente externo podría técnicamente
   crearse en el MISMO pool con los mismos atributos — pero eso deja sin resolver el punto 2.
2. **Claims escopeados a UN solo proyecto — decisión de aislamiento.** `Claims.org_id` es un `str`
   singular (`ports/auth_port.py`); hoy solo existe un `org_id` real. Dos caminos, con tradeoffs
   reales y NO triviales:
   - **(A) Org compartido + RLS de proyecto (BB20).** Menor costo de migración, pero exige diseñar
     una política RLS nueva sobre `app.current_project_ids` (hoy CSV en un GUC de texto — convertir
     eso en un predicado seguro con `= ANY(...)`/`string_to_array` es trabajo de diseño, no un
     one-liner) y sigue dejando a Tekiio y a TODOS sus clientes en el mismo `org_id`.
   - **(B) Un `org_id` dedicado por cliente.** Reutiliza la RLS de `org_id` YA probada sin tocarla —
     más fuerte por defecto — pero exige que un consultor de Tekiio, que hoy tiene un token con UN
     `org_id`, pueda seguir operando sobre MÚLTIPLES clientes: eso es un rediseño de `Claims` (¿lista
     de orgs? ¿un token por org con re-login?), no solo un cambio de datos.
3. **Portal/UX separado (BB22).** CORS hoy acepta un único origin (ADR-034); el frontend es una SPA
   única sin distinción de audiencia (`AuthGuard.tsx`).
4. **Granularidad de acción para el cliente.** Si el caso 1 requiere que el cliente cargue sus propios
   documentos, la única acción disponible hoy (`Action.WRITE`) también habilita endpoints internos
   (`/validate/test-case`, `/documents/generate`) sin sentido para esa audiencia — no rompe el
   aislamiento por proyecto, pero expone superficie interna innecesaria.
5. **Revocación ya resuelta (no es un gap).** La blacklist de `jti` en Redis (ADR-002) ya permite
   offboarding inmediato de un cliente si la relación termina — es una pieza que BB2 puede heredar
   sin cambios.

---

## 4. Orden recomendado de avance

| Orden | Qué | Por qué |
| --- | --- | --- |
| 1 | **BB2 — decisión de arquitectura de identidad de cliente externo** | Decisión de producto/seguridad previa a cualquier línea de código de este grupo: ¿org compartido + BB20, u org dedicado por cliente con `Claims` rediseñado? Ninguno de los 4 casos puede empezar sin esto resuelto |
| 2 | **BB20 — RLS de defensa en profundidad a nivel `project_id`** | Barato relativo (el GUC ya existe, falta la política); necesario en el camino (A) de BB2 y recomendable como cinturón-y-tiradores incluso en el camino (B) |
| 3 | **Caso 2** | Una vez resuelto BB2, es casi gratis — la mecánica de retrieval/RBAC ya es correcta y no cambia; es el caso ancla para validar el perímetro de seguridad end-to-end con un cliente real antes de construir nada más |
| 4 | **BB21 — checklist/task-state externo** | Dominio nuevo pero acotado, sin integraciones externas; desbloquea los casos 1 y 3 a la vez |
| 5 | **Caso 1** | Incremental sobre el caso 2 + BB21; el MVP mínimo (S) puede adelantarse apenas BB2 esté resuelto, ingiriendo un manual de onboarding sin esperar BB21 |
| 6 | **Caso 3** | Casi gratis una vez BB21 existe — vista de solo lectura del mismo estado que escribe el caso 1; no requiere retrieval ni generación |
| 7 | **BB1 + BB5 (reutilizados del grupo 1)** | Precondición del caso 4; mismo diseño ya pendiente desde el grupo 1, sin cambios |
| 8 | **Caso 4** | Igual al caso 2 del grupo 1, pero más barato en este contexto porque BB2 ya está resuelto por los casos 1-3; decidir el alcance de BB4 (ticketing real) como decisión de producto separada |

---

## 5. Riesgos y decisiones de producto

- **Este grupo es la justificación completa de BB2, no un caso adicional que lo necesite "también".**
  A diferencia del grupo 1 (2 de 7 casos) o el grupo 2 (0 casos), acá los 4 casos de 4 dependen de
  BB2 — es la decisión de arquitectura/seguridad que gatea el 100% del grupo, y debe tratarse como
  tal en la priorización, no como un building block más de una lista.
- **La RLS actual protege el tenant, no el proyecto — y eso deja de ser suficiente con audiencia
  externa.** Es un hallazgo de código verificado (no una suposición): las políticas RLS de
  `sources`/`chunks` filtran solo por `org_id`; el aislamiento por proyecto es 100% responsabilidad
  de la capa de aplicación. Con audiencia 100% interna, un bug ahí es grave pero contenido dentro de
  Tekiio; con un cliente externo en el mismo `org_id` que otros clientes, el mismo bug es una fuga de
  datos entre clientes. Decidir el camino (A) o (B) de BB2 (§3) antes de exponer el caso 2 a un
  cliente real.
- **El aprovisionamiento manual (heredado del grupo 3, BB13) es más riesgoso con audiencia externa.**
  Asignar por error `project_ids` de más de un proyecto a un cliente hoy sería un error operativo
  interno; con un cliente externo es una fuga real y visible para el titular del dato.
- **Otorgar `WRITE` a un cliente para que cargue sus propios documentos también le da acceso a
  endpoints internos sin sentido para esa audiencia** (`/validate/test-case`, `/documents/generate`)
  — la matriz RBAC actual (READ/WRITE/DELETE/ADMIN) no distingue "puedo subir MI documento" de "puedo
  usar cualquier función de nivel WRITE del proyecto". No es una fuga entre clientes (sigue acotado
  al project_id propio), pero es superficie interna innecesaria expuesta a un actor externo.
- **Sensibilidad de los datos.** La carpeta de un cliente contiene su implementación puntual —
  probablemente configuración de negocio y procesos internos del cliente. El titular del dato tiene
  visibilidad directa de cualquier fuga (a diferencia de un empleado interno de Tekiio, que puede no
  notar una filtración entre proyectos). El nivel de exposición reputacional de un incidente en este
  grupo es más alto que en los grupos 1-3.
- **Decisión de producto: ¿vale la pena un portal separado (BB22) antes de tener volumen de clientes
  que lo justifique?** Igual que las decisiones de alcance señaladas en los grupos 1-3 para casos
  periféricos, esto es una decisión de negocio, no solo técnica — construir BB2+BB20+BB22 es la
  mayor inversión de todo el relevamiento hasta ahora, y su retorno depende de cuántos clientes
  usarían el portal.
- **Discrepancia menor de referencia de mercado en el caso 4** (ver análisis del caso): el
  relevamiento cita Pylon acá y Intercom Fin en el caso equivalente del grupo 1 — no cambia el
  análisis técnico, pero se señala por rigor.
- **Documentación de arquitectura desactualizada** (heredado de los grupos 1-3): re-verificar
  `estado-actual.md` antes de diseñar cualquier propuesta de este grupo.

---

## 6. Estado del desglose

Sección de trabajo para registrar el avance del análisis fino por caso.

| Caso | Desglose detallado | Propuesta SDD | Notas |
| --- | --- | --- | --- |
| 1 — Checklist de implementación | Pendiente | — | Bloqueado por BB2; MVP (S) adelantable con RAG puro tras BB2 |
| 2 — Carpeta restringida (Onyx) | Pendiente | — | Caso ancla del grupo; mecánica ya correcta, solo bloqueado por BB2/BB20 |
| 3 — Seguimiento de progreso | Pendiente | — | Bloqueado por BB2 + BB21 (consumidor de solo lectura del caso 1) |
| 4 — Mesa de ayuda post-implementación | Pendiente | — | Mismo caso que grupo 1 caso 2; más barato acá si se ordena después de 1-3 |
