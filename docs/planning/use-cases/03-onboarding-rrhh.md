# 03 — Onboarding y RRHH (empleados de Tekiio)

> **Documento histórico.** Los casos de uso vigentes están en
> [`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md`](../../requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md); ver [`README.md`](README.md).

> Análisis detallado del **Grupo 3 — Onboarding y RRHH (empleados de Tekiio)** del relevamiento
> [casos-de-uso-rag-empresas.md](./casos-de-uso-rag-empresas.md), contrastado contra las capacidades
> reales de la plataforma. Continúa el análisis de los grupos
> [1](./01-soporte-tecnico-atencion-cliente.md) y [2](./02-comercial-preventa-marketing.md) —
> reutiliza su línea base y sus building blocks BB1-BB11 sin re-derivarlos.
>
> - **Fecha de análisis**: 2026-08-04
> - **Release analizada**: v0.11.0 (rama `dev`)
> - **Método**: exploración SDD (`sdd/casos-uso-onboarding-rrhh/explore`) leyendo código
>   (`domain/entities`, `application/services/rbac.py`, `api/routers`, `rag/`, `ports/auth_port.py`),
>   ADRs (030/035/036), PRD y CHANGELOG. Los gaps de tablas/entidades (checklist, historial de
>   consultas, notificaciones) se confirmaron por ausencia en el código (grep sin resultados y
>   revisión directa de las 6 tablas que existen hoy: `orgs, users, projects, project_roles, sources,
>   chunks`), no por documentación explícita.
> - **Advertencia heredada de los grupos 1 y 2**: `docs/architecture/estado-actual.md` (2026-06-11)
>   sigue desactualizado respecto al CHANGELOG (0.11.0, 2026-07-29).
> - **Hallazgo nuevo de alcance**: el PRD (`docs/requirements/prd-knowledge-platform-v1.0.0.md`,
>   §1.1/§1.3) define el producto EXCLUSIVAMENTE para conocimiento de proyectos de implementación
>   de clientes (una software factory con múltiples proyectos; el término "NetSuite" NO aparece en el
>   PRD — ver corrección en [06](./06-desarrollo-it.md)), consultado por PM/Analista Funcional/QA —
>   nunca contempla RRHH ni "empleado de Tekiio"
>   como audiencia. La única mención de "onboarding" en el PRD (§1.1, §10 roadmap Fase 4) es
>   onboarding de un nuevo miembro a un PROYECTO cliente, un concepto distinto al de este grupo
>   (onboarding corporativo de un empleado nuevo de Tekiio). Adoptar este grupo es una decisión de
>   ALCANCE DE PRODUCTO, no una extensión incremental de algo ya contemplado.

---

## 1. Línea base reutilizada de los grupos 1 y 2 (spot-check, no re-derivada)

Verificado de nuevo puntualmente — sigue vigente, más los hallazgos específicos de este grupo:

| Capacidad | Estado | Evidencia |
| --- | --- | --- |
| Modelo de dominio: `Organization → Project → Source/Chunk`, `User`, `ProjectRole` | ✅ Confirmado — 6 tablas en total (`orgs, users, projects, project_roles, sources, chunks`) | `domain/entities/*.py`, migraciones alembic (RLS multitenant, sources/chunks) |
| `User` no tiene ningún campo de rol de trabajo, persona ni estado propio — solo `id, org_id, email, display_name, created_at` | ✅ Confirmado | `domain/entities/user.py` |
| `Source` es SIEMPRE hijo de un `Project` (`project_id` no-nulo) — no existe un ámbito de contenido a nivel de organización | ✅ Confirmado | `domain/entities/source.py` |
| RBAC: `Role` = `org_admin/project_manager/analyst/qa/viewer`, permisos por PROYECTO, vía `ProjectRole` | ✅ Confirmado — son niveles de PERMISO, no roles de trabajo (ver caso 3) | `domain/value_objects/enums.py`, `application/services/rbac.py` |
| Membership de proyecto (`claims.project_ids` + `claims.roles`) viene 100% del JWT (IdP), no hay endpoint de alta/invitación self-service | ✅ Confirmado — `GET /projects` solo LISTA proyectos ya presentes en el claim | `ports/auth_port.py`, `api/routers/projects.py` |
| Hoy Tekiio accede con un rol `viewer` GENÉRICO, sin diferenciar roles finos | ✅ Confirmado | `CHANGELOG.md` |
| `/query` es stateless; sin historial de conversación server-side | ✅ Confirmado (heredado del grupo 1, BB1) | `api/routers/query.py`, `rag/state.py` |
| Grounding estricto: el prompt de sistema está hardcodeado en `generator.py`, NO en `LLMPort` | ✅ Confirmado — `LLMPort.generate()`/`generate_with_usage()` reciben `system: str` arbitrario; el puerto es agnóstico de contenido | `rag/nodes/generator.py` (`_GROUNDING_SYSTEM_PROMPT`), `ports/llm_port.py` |
| `query_analyzer` clasifica intent SOLO en `{"query", "validate"}` — no existe intent de simulación/roleplay | ✅ Confirmado | `rag/nodes/query_analyzer.py` |
| No existe ninguna tabla ni puerto de historial de consultas/interacciones a nivel de negocio | ✅ Confirmado por ausencia (grep sin resultados de `query_log/audit_log/interaction`) | grep en `apps/backend/src` |
| No existe ningún puerto de notificación (email/webhook/Slack) | ✅ Confirmado por ausencia (grep sin resultados de `NotificationPort/send_email/webhook`) | grep en `apps/backend/src` |
| Observabilidad OTel (ADR-035/036) es trazas de infraestructura efímeras (SigNoz/exporter `debug`), NO un log de negocio consultable por usuario/interacción; y hoy está **apagada en dev** | ✅ Confirmado | ADR-035, ADR-036, CHANGELOG "Unreleased" |
| No existe ningún concepto de checklist, tarea, workflow ni estado de progreso en el dominio | ✅ Confirmado por ausencia (grep sin resultados de `checklist/workflow/task_state`) | grep en `apps/backend/src` |
| `/documents/generate` sigue siendo un stub 100% vacío (heredado del grupo 2, BB6) | ✅ Confirmado | `api/routers/generate.py`, `application/use_cases/generate_document.py` |

---

## 2. Análisis caso por caso

### Caso 1 — Onboarding, convenios, licencias, políticas de viáticos y respuestas a consultas frecuentes del personal

- **Audiencia**: Interno · **Referencia**: [Factorial](https://factorial.es) · **Complejidad estimada: S/M**

**Qué cubre la plataforma hoy.** Es el caso MÁS CERCANO al producto actual de todo el grupo —
análogo al caso 1 del grupo 1. El pipeline completo (ingesta `manual`/`google_drive` → chunking →
embeddings → retrieval híbrido → respuesta grounded con cita) ya resuelve "responder preguntas
frecuentes sobre políticas de RRHH con fuente citada", siempre que las políticas/convenios/FAQ se
ingesten como `Source` dentro de un `Project`. No requiere ningún cambio de código para una prueba de
concepto: modelar "RRHH" como un `Project` más, ingerir las políticas como documentos, y dar acceso
`viewer` a los empleados.

**Gaps identificados.**

1. **El modelo `Organization → Project → Source` no tiene ámbito de contenido a nivel de
   organización.** Todo `Source` es hijo obligatorio de un `Project` (`source.py`, `project_id` no
   nulo). Usar un `Project` "RRHH" es un workaround funcional, no un fit real: el modelo fue
   diseñado para "un `Project` = una implementación cliente" (PRD §1.1), y mezclar contenido
   corporativo transversal bajo la misma primitiva es deuda de modelado si el uso interno crece
   (ver BB12).
2. **Dar acceso a "todos los empleados" es 100% manual y no escala.** `claims.project_ids`/`roles`
   vienen del JWT (IdP — Cognito `roles_json` / grupos Keycloak), no de un endpoint de alta
   self-service (`ports/auth_port.py`, `api/routers/projects.py`). Agregar cada empleado nuevo al
   `Project` RRHH implica editar su claim a mano en el IdP — viable para el tamaño actual de Tekiio,
   pero es trabajo operativo recurrente, no un flujo de producto (BB13).
3. **Sin OCR** (deuda ya conocida, heredada de los grupos 1 y 2): convenios/políticas escaneados sin
   capa de texto no se parsean.
4. **Sin metadata específica de RRHH** (tipo de política, vigencia, país/convenio aplicable) — hoy
   solo hay metadata genérica de chunk (`source_type/source_url/chunk_index/language` — nota:
   `author` figura en el PRD pero NO está implementado, ver corrección en [06](./06-desarrollo-it.md)).

**Conclusión.** Mayormente una decisión de modelado + carga de contenido, no capacidad nueva. Es el
candidato natural para una primera propuesta del grupo, con la salvedad explícita de que "RRHH como
Project" es una solución de corto plazo, no la arquitectura final si el alcance crece.

### Caso 2 — Agente que acompaña al empleado durante todo su ciclo de vida en la empresa

- **Audiencia**: Interno · **Referencia**: [Lara AI](https://www.meetlara.ai) · **Complejidad estimada: XL**

**Qué cubre la plataforma hoy.** Muy poco de forma directa. A diferencia del caso equivalente del
grupo 1 (BB1, cliente externo), aquí la identidad SÍ existe de entrada: `User` es una entidad de
dominio real y autenticada (`domain/entities/user.py`). Pero eso es todo — no hay ningún campo ni
tabla de estado, historial o memoria asociada a un `User` más allá de `email/display_name`.

**Gaps identificados.**

1. **Cero persistencia de estado por usuario.** `/query` sigue siendo stateless (mismo gap
   transversal que BB1 del grupo 1, pero aplicado ahora a un empleado interno en vez de una cuenta
   de cliente) — no hay historial multi-sesión, ni memoria de qué se le respondió antes a esa
   persona (BB14).
2. **"Todo el ciclo de vida", no solo la primera semana, implica PROACTIVIDAD**, no solo respuesta a
   consulta: el agente debería iniciar contacto (aniversarios, cambios de beneficio, vencimiento de
   licencia). Eso es un tipo de capacidad que NO existe en ningún nivel: no hay scheduler de negocio,
   ni trigger basado en eventos, ni canal de salida (email/Slack) para contactar proactivamente a un
   empleado — mismo gap de "cero notificación" que el caso 4.
3. **Los "eventos de ciclo de vida" (antigüedad, cambios de rol, beneficios) viven en un sistema de
   RRHH real (ej. Factorial), no en `mobeats-kb`.** No hay ningún `SourceType` ni adapter para un
   HRIS; sin ese dato estructurado, no hay nada que dispare la proactividad.
4. Depende de BB13 (acceso org-wide) para que el agente esté disponible para cualquier empleado, no
   solo quienes tengan `project_id` asignado a mano.

**Conclusión.** Es el caso más ambicioso y menos acotado del grupo — no es una extensión del RAG,
es un producto de acompañamiento continuo que requiere integrar una fuente de eventos de RRHH
externa que hoy no existe en absoluto. Antes de invertir, decidir si esta plataforma debe construir
esa proactividad o si el rol correcto es limitarse a la capa de consulta (caso 1) y dejar el
disparo proactivo a un HRIS dedicado.

### Caso 3 — Checklist personalizado de onboarding según el rol del empleado (consultor, PM, comercial)

- **Audiencia**: Interno · **Referencia**: [Crealia.ai](https://crealia.ai/agentes-de-ia/agente-ia-onboarding/) · **Complejidad estimada: L**

**Qué cubre la plataforma hoy.** Nada de forma directa. Existen piezas reusables sueltas: el
pipeline de generación grounded (`generator.py`, `LLMPort`) podría producir el CONTENIDO textual de
un checklist a partir de políticas ingeridas (caso 1), y `GenerateDocumentUseCase`
(`application/use_cases/generate_document.py`, hoy 100% stub, ver BB6 del grupo 2) sería el contrato
natural para "generar un documento de checklist" — pero generar contenido no es lo mismo que
llevar el ESTADO de un checklist.

**Gaps identificados.**

1. **El RBAC actual NO es un rol de trabajo.** `Role` (`org_admin/project_manager/analyst/qa/
   viewer`) son niveles de PERMISO por proyecto, asignables distinto proyecto a proyecto para la
   MISMA persona vía `ProjectRole`/claims del IdP — no un atributo estable de "soy consultor" o "soy
   comercial". Que exista un valor `project_manager` en el enum es una coincidencia de nombre, no un
   modelo de persona/job-role (BB15). Refuerza esto el hallazgo del CHANGELOG: hoy ni siquiera se usa
   esa granularidad en la práctica — todo Tekiio accede como `viewer` genérico.
2. **Cero primitiva de checklist/tarea con estado de progreso en el dominio.** Las 6 tablas actuales
   (`orgs, users, projects, project_roles, sources, chunks`) no tienen ningún lugar para modelar
   "ítem N de M completado por el usuario X" (BB16, greenfield total).
3. **Contenido "personalizado por rol" requiere una plantilla de checklist por rol de trabajo**, no
   solo el texto de políticas — esto es una pieza de producto/contenido nueva, además de la pieza
   técnica.

**Conclusión.** Combina dos building blocks nuevos e independientes (BB15 + BB16) más un catálogo de
contenido por rol que hoy no existe. No es caro en el sentido de "requiere integraciones externas
complejas" (a diferencia de los casos 2 y 4), pero sí requiere diseñar dominio nuevo desde cero.

### Caso 4 — Detección proactiva de bloqueos o confusión en el onboarding, con alerta a RRHH

- **Audiencia**: Interno · **Referencia**: [Crealia.ai](https://crealia.ai/agentes-de-ia/agente-ia-onboarding/) · **Complejidad estimada: XL**

**Qué cubre la plataforma hoy.** Nada. Es el caso más especulativo y menos definido de producto del
grupo: "detectar confusión" requiere primero decidir QUÉ señal cuenta como confusión (¿preguntas
repetidas? ¿checklist estancado? ¿confidence bajo reiterado?), y hoy no existe NINGUNA de esas
señales persistida de forma consultable.

**Gaps identificados.**

1. **No hay historial de consultas/interacciones a nivel de negocio, solo trazas OTel efímeras — y
   ni siquiera esas están activas.** ADR-035/036 documentan spans de infraestructura (`rag.pipeline
   → rag.<nodo> → llm.generate`) exportados a SigNoz o al exporter `debug` (stdout), pensados para
   diagnóstico de LATENCIA/errores de ingenieros, NO como un log de negocio consultable por
   usuario/pregunta con retención a largo plazo. El CHANGELOG "Unreleased" confirma además que la
   observabilidad está **apagada en dev hoy**. Construir la señal de este caso (BB17) es un dato
   NUEVO — "prender OTel" no alcanza ni es el mecanismo correcto.
2. **Sin la primitiva de checklist del caso 3 (BB16), "bloqueo en el onboarding" no tiene contra qué
   medirse.** Este caso depende funcionalmente del caso 3, no es independiente de él.
3. **Cero motor de detección de patrones** (heurística o modelo) sobre esas interacciones (BB18,
   greenfield).
4. **Cero canal de notificación a RRHH.** No existe ningún puerto de email/Slack/webhook en el
   backend — a diferencia del caso 5 del grupo 1 (que al menos reusaba un `confidence` YA existente
   por consulta), aquí hay que construir tanto la señal como el canal desde cero.

**Conclusión.** El caso más caro y menos acotado de producto del grupo junto al caso 2. Depende de
BB16 (caso 3) + BB17 + BB18. Evaluar primero, igual que el caso 5 del grupo 1 (riesgo de SLA), si
"detectar confusión humana" es responsabilidad de este RAG o si corresponde a una herramienta de
People Analytics dedicada.

### Caso 5 — Simulación de escenarios reales para entrenar consultores nuevos antes de tomar un cliente

- **Audiencia**: Interno · **Referencia**: [Coderhouse (referencia de práctica de mercado)](https://www.coderhouse.com/coderlibrary/onboarding-empleados-con-ia-empresas-tech-latam) · **Complejidad estimada: L**

**Qué cubre la plataforma hoy.** Parcialmente más de lo esperado a nivel de infraestructura: el
`LLMPort` en sí NO impone grounding estricto — `generate()`/`generate_with_usage()` reciben un
`system: str` arbitrario (`ports/llm_port.py`); el prompt `_GROUNDING_SYSTEM_PROMPT` está hardcodeado
únicamente en `rag/nodes/generator.py`, no en el puerto. Esto significa que la arquitectura de ports
SÍ acomoda un modo de generación distinto sin romper la frontera hexagonal.

**Gaps identificados.**

1. **El grafo actual no tiene ruta para un modo "roleplay".** `query_analyzer` clasifica el intent
   SOLO en `{"query", "validate"}`; `route_after_rerank` solo enruta a `generator` o `validator`. Un
   tercer intent/nodo ("simulate") es código nuevo, aunque de bajo riesgo arquitectónico dado el
   punto anterior (BB19).
2. **Tensión directa con el contrato de grounding del PRD §5.3.** El prompt actual obliga a "NUNCA
   inventes" y a responder solo desde los chunks — exactamente lo opuesto de lo que necesita un
   roleplay de cliente difícil, que por definición debe poder improvisar diálogo. Es una decisión de
   producto/seguridad explícita, no solo técnica: qué parte del escenario sigue anclada a documentos
   reales del proyecto (para no enseñarle mal a un consultor nuevo) y qué parte es licencia
   narrativa del LLM.
3. **Sin entidad de "escenario de entrenamiento"** que agrupe qué proyecto/rol/dificultad simular —
   dato de producto nuevo, aunque liviano comparado con BB16.

**Conclusión.** Es el caso técnicamente más barato de construir del grupo en términos de
infraestructura (el `LLMPort` ya lo permite; no depende de integraciones externas ni de historial
persistido), pero exige la decisión de producto más sensible: cuánto se relaja el grounding y bajo
qué salvaguardas. Es independiente de los demás casos del grupo — puede avanzar en paralelo sin
esperar BB13-BB18.

---

## 3. Building blocks compartidos (continúa la numeración de los grupos 1 y 2 — BB1-BB11 no se repiten)

| # | Building block | Qué implica | Lo necesitan |
| --- | --- | --- | --- |
| BB12 | Ámbito de contenido a nivel de organización | Hoy todo `Source` exige un `project_id` (`source.py`); un ámbito real "org-wide" (no atado a la semántica de "un Project = una implementación cliente") es la solución de largo plazo si el uso interno crece más allá del caso 1 — el corto plazo usa el workaround "RRHH como Project" | Caso 1 (largo plazo); relevante a cualquier contenido corporativo futuro |
| BB13 | Acceso interno por defecto para "todos los empleados" | `claims.project_ids`/`roles` vienen 100% del JWT (IdP), sin endpoint de alta self-service (`ports/auth_port.py`); dar acceso a TODA la organización sin edición manual por persona en el IdP requiere un mecanismo nuevo de membership por defecto — distinto de BB2 (grupo 1), que trataba audiencia EXTERNA nueva, no interna sin membership de proyecto | Casos 1 (mejora), 2 |
| BB14 | Estado/historial por usuario interno | Memoria multi-sesión ligada a un `User` YA existente y autenticado (más barato que BB1 del grupo 1, que debía crear identidad externa desde cero) — sigue sin existir ningún campo/tabla de historial | Caso 2; insumo parcial del caso 4 |
| BB15 | Rol de trabajo / persona del empleado | Dato nuevo (consultor/PM/comercial) explícitamente DISTINTO del `Role` de RBAC (que es permiso por proyecto, no atributo estable de la persona) — evitar confundir ambos solo porque comparten nombres (`project_manager`) | Caso 3 |
| BB16 | Primitiva de checklist/tarea con estado de progreso | Ninguna de las 6 tablas actuales del dominio modela "ítem completado por usuario X"; greenfield total | Caso 3; sustrato funcional del caso 4 |
| BB17 | Historial de interacciones persistido y consultable a nivel de negocio | Las trazas OTel (ADR-035/036) son de infraestructura, efímeras, y hoy apagadas en dev — NO sirven como log de negocio por usuario/pregunta; es un dato y un almacenamiento nuevos | Caso 4 |
| BB18 | Motor de detección de patrones + canal de notificación a RRHH | Ni la heurística de detección ni ningún puerto de notificación (email/Slack/webhook) existen hoy — a diferencia de BB5 (grupo 1), que solo consumía un `confidence` ya existente, aquí hay que construir la señal Y el canal desde cero | Caso 4 |
| BB19 | Modo de generación no estrictamente grounded (roleplay/simulación) | Nuevo intent/nodo en el grafo LangGraph + system prompt alternativo; el `LLMPort` ya lo permite (el grounding está hardcodeado solo en `generator.py`, no en el puerto) — el costo real es la decisión de producto/seguridad, no la infraestructura | Caso 5 |

**Building blocks de los grupos 1 y 2 reutilizados o relacionados (sin cambios):**

- **BB1** (grupo 1, conversación/cuenta de cliente externo) — mismo tipo de gap que BB14, pero para
  audiencia EXTERNA; no se fusionan porque la identidad de partida es distinta (`User` ya existe
  para empleados; no existía para clientes).
- **BB2** (grupo 1, rol/tenant de cliente final) — ortogonal a BB13: BB2 trata una audiencia EXTERNA
  nueva; BB13 trata una audiencia INTERNA ya autenticada pero sin membership de proyecto.
- **BB5** (grupo 1, workflow de escalado) — precedente conceptual de BB18, pero BB5 consumía una
  señal por-consulta YA existente (`confidence`); BB18 necesita detectar patrones a lo largo de
  MÚLTIPLES interacciones, lo que exige BB17 primero.
- **BB6** (grupo 2, pipeline real de generación de documentos) — reusable para el CONTENIDO textual
  del checklist del caso 3, aunque no resuelve el ESTADO de progreso (BB16).

---

## 4. Orden recomendado de avance

| Orden | Qué | Por qué |
| --- | --- | --- |
| 1 | **Caso 1** | Bajo riesgo; casi configuración pura sobre el pipeline existente; valida el workaround "RRHH como Project" antes de invertir en BB12 |
| 2 | **Caso 5** | Independiente de todo lo demás del grupo; solo necesita BB19; buen candidato de exploración en paralelo con el caso 1 |
| 3 | **BB15 — rol de trabajo/persona** | Barato (dato nuevo, sin integraciones externas); desacoplar explícitamente del `Role` de RBAC desde el diseño |
| 4 | **BB16 — checklist/task-state** | Dominio nuevo pero acotado; no depende de integraciones externas |
| 5 | **Caso 3** | Incremental una vez resueltos BB15 + BB16 |
| 6 | **BB12/BB13 — decisión de arquitectura de acceso org-wide** | Evaluar SOLO si el uso interno crece más allá del caso 1; hasta entonces el workaround manual vía IdP es aceptable para el tamaño actual de Tekiio |
| 7 | **BB14 — historial por usuario interno** | Más barato que su equivalente del grupo 1 (BB1) porque `User` ya existe; sigue siendo trabajo nuevo de persistencia |
| 8 | **BB17 — historial de interacciones consultable** | Bloqueado conceptualmente hasta decidir qué señal de "confusión" se quiere medir (ver riesgos); no confundir con "prender OTel" |
| 9 | **BB18 — motor de detección + canal de notificación** | Depende de BB17; construye tanto la señal como el canal desde cero |
| 10 | **Caso 4** | El más caro y menos definido de producto del grupo; depende de BB16 + BB17 + BB18 |
| 11 | **Caso 2** | El más ambicioso; depende de BB14 + una fuente de eventos de ciclo de vida de RRHH que hoy no existe en ningún nivel — evaluar primero si corresponde a esta plataforma o a un HRIS dedicado (Factorial) |

---

## 5. Riesgos y decisiones de producto

- **Cambio de alcance de producto, no extensión incremental.** El PRD v1.0.0 (§1.1/§1.3) define el
  producto exclusivamente para conocimiento de proyectos de implementación de clientes, consultado por
  PM/Analista/QA — nunca contempla RRHH ni "empleado de Tekiio" como audiencia. Adoptar cualquier
  caso de este grupo requiere una decisión explícita de alcance, no solo de diseño técnico.
- **Sensibilidad de datos distinta a la de los grupos 1 y 2.** Contenido de RRHH (licencias,
  convenios, viáticos) y cualquier dato de progreso de onboarding de una persona es dato laboral/
  personal de EMPLEADOS de Tekiio, con requisitos de privacidad distintos a la confidencialidad de
  datos de CLIENTE que ya cubre el RLS/RBAC actual. Evaluar si el mismo modelo de aislamiento
  (`org_id` + `project_id`) es suficiente sin una revisión de privacidad dedicada.
- **"RRHH como Project" es un workaround, no un fit arquitectónico real.** El modelo
  `Organization → Project → Source` fue diseñado para "un Project = una implementación cliente";
  usarlo para contenido corporativo transversal funciona en el corto plazo (caso 1) pero mezcla dos
  conceptos de dominio bajo la misma primitiva — documentar como deuda de modelado (BB12) si el
  alcance interno crece.
- **La membership de proyecto es 100% manual vía IdP.** `Claims.project_ids`/`roles` vienen del JWT
  (Cognito `roles_json` / grupos Keycloak); no hay endpoint de alta self-service. Dar acceso "a todos
  los empleados" a un Project RRHH implica editar el claim de cada persona a mano — viable hoy, no
  escalable sin BB13.
- **Observabilidad (OTel) NO es auditoría de negocio, y hoy está apagada en dev.** ADR-035/036
  documentan trazas de infraestructura efímeras (SigNoz/exporter `debug`) para diagnóstico de
  ingenieros, no un log de negocio por usuario/interacción; el CHANGELOG "Unreleased" confirma que
  ni siquiera están activas en dev. El caso 4 confunde fácilmente ambos conceptos: BB17 es un dato
  NUEVO que hay que diseñar y persistir, no una bandera de OTel para encender.
- **Grounding estricto vs. simulación (caso 5) es una decisión de seguridad/calidad de
  entrenamiento.** Relajar el prompt de "NUNCA inventes" para permitir roleplay exige decidir
  explícitamente qué parte del escenario sigue anclada a documentos reales del proyecto (para no
  enseñarle prácticas incorrectas a un consultor nuevo) y qué parte es licencia narrativa del LLM.
- **RBAC role ≠ rol de trabajo (caso 3).** `project_manager`/`analyst`/`qa` en el RBAC actual son
  niveles de PERMISO por proyecto (pueden variar proyecto a proyecto para la misma persona), no un
  atributo estable de "soy PM"/"soy comercial" — cualquier diseño de BB15 debe evitar la confusión
  aunque los nombres coincidan parcialmente.
- **El caso 2 depende de datos que hoy viven fuera de la plataforma.** "Ciclo de vida del empleado"
  (aniversarios, cambios de rol, beneficios) es información de un HRIS real (ej. Factorial), no de
  `mobeats-kb`. Evaluar si corresponde construir esa integración o limitar el rol de esta plataforma
  a la capa de consulta (caso 1), dejando la proactividad al sistema de RRHH dedicado.
- **Documentación de arquitectura desactualizada** (heredado de los grupos 1 y 2): re-verificar
  `estado-actual.md` antes de diseñar cualquier propuesta de este grupo.

---

## 6. Estado del desglose

Sección de trabajo para registrar el avance del análisis fino por caso.

| Caso | Desglose detallado | Propuesta SDD | Notas |
| --- | --- | --- | --- |
| 1 — FAQ/onboarding RRHH | Pendiente | — | Candidato a primera propuesta; workaround "RRHH como Project" |
| 2 — Acompañante de ciclo de vida | Pendiente | — | Bloqueado por BB14 + fuente de eventos de RRHH inexistente; evaluar pertinencia de plataforma |
| 3 — Checklist por rol | Pendiente | — | Bloqueado por BB15 + BB16 |
| 4 — Detección de bloqueos | Pendiente | — | Bloqueado por BB16 + BB17 + BB18; evaluar pertinencia de plataforma primero |
| 5 — Simulación de entrenamiento | Pendiente | — | Bloqueado por BB19; independiente de los demás casos, paralelizable |
