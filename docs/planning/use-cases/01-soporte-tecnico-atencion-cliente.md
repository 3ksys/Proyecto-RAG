# 01 — Soporte técnico y atención al cliente

> **Documento histórico.** Los casos de uso vigentes están en
> [`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md`](../../requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md); ver [`README.md`](README.md).

> Análisis detallado del **Grupo 1 — Soporte técnico y atención al cliente** del relevamiento
> [casos-de-uso-rag-empresas.md](./casos-de-uso-rag-empresas.md), contrastado contra las capacidades
> reales de la plataforma.
>
> - **Fecha de análisis**: 2026-08-04
> - **Release analizada**: v0.11.0 (rama `dev`)
> - **Método**: exploración SDD (`sdd/casos-uso-soporte/explore`) leyendo código, ADRs, PRD y CHANGELOG.
>   Los gaps de conectores se confirmaron por ausencia en el código (grep sin resultados), no por
>   documentación explícita.
> - **Advertencia**: `docs/architecture/estado-actual.md` (2026-06-11) está desactualizado respecto al
>   CHANGELOG (0.11.0, 2026-07-29). Cualquier diseño derivado de este análisis debe re-verificar el
>   estado real del código.

---

## 1. Línea base: qué es la plataforma hoy

Todo el análisis se apoya en estas verificaciones sobre el código:

| Capacidad | Estado | Evidencia |
| --- | --- | --- |
| Retrieval híbrido (pgvector BGE-M3 1024d + BM25 OpenSearch + RRF) | ✅ Operativo (verificado en AWS dev 2026-07-29) | `rag/nodes/reranker.py`, ADR-024/027/028 |
| Grafo RAG LangGraph de 5 nodos (`query_analyzer → retriever → reranker → generator → validator`) | ✅ Operativo | `apps/backend/src/mobeats_kb/rag/`, ADR-030 |
| Grounding estricto con cita de fuente | ✅ Operativo | `rag/nodes/generator.py` (`_GROUNDING_SYSTEM_PROMPT`), PRD §5.3 |
| Score de confianza (`confidence` derivado de RRF) | ✅ Existe como dato | ADR-029 |
| Multi-tenancy por `org_id` (RLS) + RBAC por proyecto | ✅ Operativo | `application/services/rbac.py` |
| Conversación / sesión / historial en backend | ❌ No existe — `/query` es stateless por request | `api/routers/query.py`, `rag/state.py` |
| Historial de chat persistido | ❌ Solo estado de UI en frontend | `components/organisms/ChatPanel.tsx` |
| Rol o portal de "cliente final" externo | ❌ No existe — 5 roles, todos internos (`org_admin, project_manager, analyst, qa, viewer`) | `application/services/rbac.py` |
| Conectores de ticketing (Zendesk, InvGate, Jira SM, …) | ❌ No existe ningún `SourceType` de ticketing | `domain/value_objects/enums.py` |
| Conectores de mensajería (Slack, Teams, WhatsApp, email) | ❌ Cero implementación (el bot de Mattermost quedó solo en la arquitectura objetivo) | grep en `apps/backend/src` sin resultados |
| Autenticación de servicio headless (bots, M2M) | ❌ Solo OIDC humano interactivo (Keycloak local / Cognito AWS) | ADR-018, ADR-032 |
| Fuentes soportadas | `google_drive`, `openproject`, `transcript`, `video`, `manual` | `api/schemas/source_config.py` |

---

## 2. Análisis caso por caso

### Caso 1 — Búsqueda inteligente sobre documentación técnica de implementaciones NetSuite anteriores

- **Audiencia**: Interno · **Referencia**: [Glean](https://www.glean.com) · **Complejidad estimada: S/M**

**Qué cubre la plataforma hoy.** Es el caso MÁS CERCANO al producto actual — prácticamente lo ES. El
pipeline completo (ingesta → chunking → embeddings → retrieval híbrido → respuesta con citas) ya
resuelve "buscar en documentación técnica dispersa y responder en lenguaje natural con fuente". Si
cada implementación NetSuite se modela como un `Project`, el RBAC por proyecto y el RLS multi-tenant
ya aíslan por implementación.

**Gaps identificados.**

1. Conector automático de Google Drive: no existe: la ingesta en AWS se hizo por script batch
   (deuda registrada en CHANGELOG).
2. OCR: los PDFs escaneados sin capa de texto no se parsean — frecuente en documentación legacy de
   implementaciones.
3. Metadata específica de NetSuite (versión, módulo, cliente): hoy solo hay metadata genérica
   (`source_type/source_url/chunk_index/language` — nota: `author` figura en el PRD pero NO está
   implementado, ver corrección en [06](./06-desarrollo-it.md)). Los filtros avanzados del `query_analyzer`
   existen en diseño pero no está confirmado que estén expuestos end-to-end en la API.
4. Búsqueda cross-project: `/query` recibe UN solo `project_id`; "implementaciones anteriores" en
   plural implica revisar si se habilita consultar múltiples proyectos por request.

**Conclusión.** Mayormente configuración y cierre de conectores existentes, no capacidad nueva.

### Caso 2 — Mesa de ayuda post-implementación del lado del cliente (1er nivel automático, 2do nivel escala a consultor)

- **Audiencia**: Cliente final · **Referencia**: [Intercom Fin](https://www.intercom.com/fin) · **Complejidad estimada: L/XL**

**Qué cubre la plataforma hoy.** Solo el motor de respuesta grounded como "primer nivel automático",
si se decidiera exponerlo. Nada más.

**Gaps identificados.**

1. No existe rol/portal de "cliente final" distinto del RBAC interno — hay que definir un nuevo tipo
   de audiencia y su aislamiento (¿un `project` por cliente? ¿un nivel de tenant nuevo?).
2. No existe workflow de escalado: no hay entidad ticket/conversación, ni estados
   (abierto/escalado/cerrado), ni hand-off a consultor, ni canal para que el consultor lo reciba.
3. No hay lógica de negocio conectada al `confidence`: el score existe, pero ninguna decisión
   "respondo automático vs. escalo" lo consume.
4. Sin integración con ticketing externo.

**Conclusión.** Es la base de un "customer support workflow" que hoy no existe en absoluto. Depende
de los building blocks 1, 2 y 5 (ver §3).

### Caso 3 — Sugerencia de artículos de la base de conocimiento al consultor mientras redacta la respuesta a un ticket

- **Audiencia**: Interno · **Referencia**: [InvGate AI Hub](https://invgate.com/es/service-desk/ai/) · **Complejidad estimada: M**

**Qué cubre la plataforma hoy.** El retrieval híbrido + RRF ya hace exactamente esto: dado un texto
(el draft o el contenido del ticket), devuelve los chunks/documentos más relevantes. Incluso podría
hacerse sin el nodo `generator` (retrieval-only), más rápido y barato.

**Gaps identificados.**

1. La integración con el sistema de tickets es el 100% del bloqueo: el "draft en curso" tiene que
   llegar como input desde la herramienta de ticketing, y esa integración no existe.
2. Falta un endpoint liviano de "suggest" (retrieval-only, near-real-time) — construible reutilizando
   `retriever` + `reranker`, pero hoy no está expuesto.

**Decisión de producto previa.** ¿Con qué sistema de ticketing se integra? (InvGate, Zendesk,
Jira SM, …). Sin esa definición no tiene sentido diseñar.

### Caso 4 — Agente virtual integrado en Slack, Teams o WhatsApp

- **Audiencia**: Interno · **Referencia**: [InvGate](https://invgate.com/es) · **Complejidad estimada: L por canal (×3 si se quieren los tres)**

**Qué cubre la plataforma hoy.** El backend expone `/query` vía REST con JWT — cualquier bot podría
consumirlo como backend. El "Mattermost Bot (Node.js)" de la arquitectura objetivo nunca se
implementó.

**Gaps identificados.**

1. Cero conectores de canal: Slack Bot API, Teams Bot Framework y WhatsApp Business API habría que
   construirlos desde cero, cada uno con su modelo propio de auth/identidad a mapear contra la
   plataforma.
2. Autenticación de servicio headless: el auth actual es OIDC humano interactivo. Un bot necesita
   client credentials / API keys, flujo que no existe (verificado además que el `client_credentials`
   de Cognito NO sirve tal cual con la infra actual).
3. Conversación multi-turno: estos canales operan por hilos con contexto; el backend no tiene
   historial (gap transversal).

**Conclusión.** No es "otro cliente HTTP": es auth de servicio + adaptación de formato por canal
(Slack blocks, Teams cards, WhatsApp templates) + gestión de sesión conversacional.

### Caso 5 — Detección de riesgo de incumplimiento de SLA en tickets abiertos, con alerta anticipada

- **Audiencia**: Interno · **Referencia**: [InvGate AI Hub](https://invgate.com/es/service-desk/ai/) · **Complejidad estimada: XL**

**Qué cubre la plataforma hoy.** Nada. El dominio no tiene `Ticket` ni `SLA` (las entidades son
`Organization, Project, Source, Chunk, User, ProjectRole`), y las únicas alertas existentes son de
observabilidad de infraestructura (P1/P2/P3), no de negocio.

**Gaps identificados.**

1. Depende 100% de una integración de ticketing que aporte datos estructurados (antigüedad,
   prioridad, SLA target, estado).
2. El problema NO es de RAG: predecir riesgo de incumplimiento es un modelo predictivo/heurístico
   sobre datos estructurados, no una consulta semántica sobre documentos.
3. Requiere motor de reglas o modelo de riesgo + mecanismo de notificación de negocio.

**Pregunta de producto abierta.** ¿Le corresponde a esta plataforma construir un motor de riesgo de
SLA, o esa es responsabilidad del sistema de ticketing? Evaluar como decisión separada antes de
invertir.

### Caso 6 — Soporte omnicanal que mantiene el contexto completo de la cuenta entre canales

- **Audiencia**: Cliente final · **Referencia**: [Pylon](https://www.usepylon.com) · **Complejidad estimada: XL**

**Qué cubre la plataforma hoy.** Nada. No hay modelo de "cuenta de cliente" que agregue interacciones
entre canales, ni concepto de "canal" en el dominio.

**Gaps identificados.**

1. Mismo rol/tenant de cliente externo que el caso 2.
2. Modelo de datos de "cuenta" — distinto de `Organization`/`Project`, que hoy representan tenants
   internos de Tekiio, no cuentas de clientes finales — agregando conversaciones de email, chat y
   Slack Connect.
3. Conectores por canal (gap del caso 4) + agregación de contexto cross-canal que no existe en
   ningún nivel.

**Conclusión.** Es la combinación de los casos 2 + 4 más un modelo de agregación propio. Proponerlo
solo cuando esos dos estén resueltos como building blocks.

### Caso 7 — Resumen automático del historial de conversaciones de un cliente antes de que un consultor tome el caso

- **Audiencia**: Interno · **Referencia**: [Fini](https://www.usefini.com) · **Complejidad estimada: M (S en su variante mínima)**

**Qué cubre la plataforma hoy.** La generación grounded con LLM existe (`generator`, `LLMPort` con
múltiples adapters) — "resumir un texto dado" es barato dentro de esta arquitectura. Hay precedente
de contrato en `/documents/generate` (202 + `job_id`), aunque sin implementación real.

**Gaps identificados.**

1. El dato: no existe "historial de conversaciones de un cliente" como concepto ingerido y agrupable
   (mismo gap de conversación/cuenta que los casos 2 y 6).
2. Sin ese dato estructurado no hay nada que resumir — este caso es un CONSUMIDOR del building block
   de contexto de cuenta, no un problema de generación.

**Variante mínima (S).** Aplicado sobre transcripts ya ingeridos, sería un "resumen de documento"
genérico usando el pipeline existente — entregable casi inmediato, sin esperar el building block.

---

## 3. Building blocks compartidos

Los casos del grupo NO son independientes. Cinco piezas de infraestructura se repiten como
prerequisito — conviene proponerlas como cambios transversales, no re-diseñarlas por caso:

| # | Building block | Qué implica | Lo necesitan |
| --- | --- | --- | --- |
| BB1 | Modelo de conversación/cuenta de cliente | Persistencia de historial multi-turno ligado a una "cuenta" (hoy `RAGState` y `/query` son stateless por diseño) | Casos 2, 6, 7 |
| BB2 | Rol/tenant de "cliente final" | Audiencia externa separada del RBAC interno de 5 roles; decisión de aislamiento y exposición | Casos 2, 4 (parcial), 6 |
| BB3 | Conectores de canal externo + auth de servicio | Slack/Teams/WhatsApp/email + autenticación headless (client credentials / API keys) que hoy no existe | Casos 4, 6 |
| BB4 | Integración con sistema de ticketing | Nuevo `SourceType` + datos estructurados (SLA, prioridad, estado), no solo texto | Casos 3, 5, 2 |
| BB5 | Workflow de escalado / hand-off a humano | Decisión de negocio sobre `confidence` (que ya existe como dato) + notificación al consultor | Casos 2, 6 |

---

## 4. Orden recomendado de avance

| Orden | Qué | Por qué |
| --- | --- | --- |
| 1 | **Caso 1** | Bajo riesgo; cierra deuda existente (Drive automático, OCR) y valida el patrón `Project` = implementación NetSuite |
| 2 | **Caso 3** | Barato del lado RAG; bloqueado solo por la decisión de producto "¿qué ticketing?" (BB4) |
| 3 | **BB1 — conversación/cuenta de cliente** | Propuesta transversal dedicada: 3 casos la necesitan y el diseño (rol externo + historial + aislamiento) conviene resolverlo UNA vez |
| 4 | **Caso 7** | Incremental una vez resuelto BB1 (su variante mínima sobre transcripts puede adelantarse como S) |
| 5 | **Caso 2** | Necesita BB1 + BB5; recién acá tiene sentido decidir la integración de ticketing real |
| 6 | **Caso 4** | Paralelizable; arrancar por UN canal (Slack) + auth de servicio (BB3) |
| 7 | **Caso 6** | Combinación de 2 + 4; solo cuando ambos estén resueltos |
| 8 | **Caso 5** | El más caro y aislado; evaluar primero si es responsabilidad de esta plataforma o del ticketing |

---

## 5. Riesgos y advertencias

- **Cliente final = nuevo perímetro de seguridad.** Los casos 2 y 6 exponen la plataforma a usuarios
  externos. Es una decisión de producto/seguridad de primer orden — NO una extensión incremental del
  RBAC actual.
- **Documentación de arquitectura desactualizada.** `estado-actual.md` (2026-06-11) no refleja los
  releases hasta 0.11.0; re-verificar estado real antes de diseñar.
- **Gaps confirmados por ausencia.** Ningún conector de mensajería/ticketing existe en el repo; cada
  plataforma externa (Slack, Teams, WhatsApp Business, ticketing elegido) tiene modelos de auth y
  rate limits propios que quedaron fuera del alcance de esta exploración — requieren investigación
  técnica dedicada antes del diseño.

---

## 6. Estado del desglose

Sección de trabajo para registrar el avance del análisis fino por caso.

| Caso | Desglose detallado | Propuesta SDD | Notas |
| --- | --- | --- | --- |
| 1 — Búsqueda docs NetSuite | Pendiente | Pendiente | Candidato a primera propuesta |
| 2 — Mesa de ayuda cliente | Pendiente | — | Bloqueado por BB1/BB2/BB5 |
| 3 — Sugerencia de artículos | Pendiente | — | Requiere decisión de ticketing (BB4) |
| 4 — Agente Slack/Teams/WhatsApp | Pendiente | — | Requiere BB3 |
| 5 — Riesgo de SLA | Pendiente | — | Evaluar pertinencia de producto primero |
| 6 — Omnicanal | Pendiente | — | Depende de casos 2 y 4 |
| 7 — Resumen de historial | Pendiente | — | Variante mínima (transcripts) adelantable |
