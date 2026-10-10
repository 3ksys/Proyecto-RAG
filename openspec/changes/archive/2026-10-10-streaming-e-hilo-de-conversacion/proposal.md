# Proposal: streaming-e-hilo-de-conversacion

> Carril **Grande**: migración (`conversation_messages`), frontera de autorización (historial y
> feedback deben respetar D8 sobre una tabla hija sin eje de colección) y un contrato nuevo junto a
> `/query`. Agrupa en un solo ciclo las tres necesidades de schema/auth conocidas. Ciclo completo + 4R.
> Exploración: Engram #3134. Decisiones del usuario: #3137 (2026-10-09). Línea base: #3056.
>
> **Trazabilidad al PRD**: ninguna sección cubre hilo, streaming ni feedback persistido. El umbral
> k6 de `prd-knowledge-platform-v1.0.0.md:294` (P95 2 s para `POST /query`) **no se cumple hoy**
> (P50 7,7 s) y este cambio no lo reclama: introduce TTFT como métrica percibida. Requerimiento del
> usuario del 2026-10-06.

## Intent

1. **El chat no tiene hilo.** Ningún paso del pipeline ve los turnos previos (`RAGState` no tiene
   historial): "¿y el segundo?" se responde como si fuera la primera pregunta.
2. **La respuesta tarda y llega de golpe.** `POST /query` P50 7,7 s; el generador es *output-bound*
   (9,27 s, 936 tokens de salida a ~100 tok/s). Ver texto antes es la ganancia percibida mayor.
3. **El voto se pierde al recargar** (desvío D6, `chat-query §answer-feedback-persists-in-memory-only-declared-deviation`).

## Scope

### In Scope

- **Hilo.** Historial de los últimos 3 turnos visibles, respuestas truncadas a ~500 tokens,
  ambos **configurables**. Se lee en el router después de `set_tenant_guc`, filtrando con
  `_visible_turn` contra `readable = authorized.profile.collection_ids` (D8) y salteando
  `answer IS NULL`. El generador recibe el historial como multi-turno.
- **Reescritura de seguimientos** antes de retrieval, dentro de la llamada del analyzer. La primera
  pregunta no paga nada; en seguimientos se pierde el solape analyzer‖retrieval. El costo (~0,9 s)
  es **una estimación**: se mide con span propio.
- **`POST /query/stream`** (SSE sobre `StreamingResponse`); `/query` JSON se conserva. Evento de
  fuentes antes de los tokens, heartbeats (ALB 60 s), un evento final autoritativo. Validator y
  aggregate emiten un único evento final.
- **Desconexión del cliente**: el servidor termina de generar y persiste el turno **completo**
  (escritura protegida). Una falla del LLM a mitad persiste el turno fallido, como hoy.
- **Puerto LLM con streaming y `usage` al final** en los 4 adaptadores.
- **Feedback persistido**: columnas nullable en `conversation_messages` (voto + comentario),
  `PUT /conversations/{id}/messages/{mid}/feedback`. Comentario solo en `down`; el voto se cambia y
  se borra; pasar a `up` borra el comentario; turno oculto por D8 → 404. Las copias compartidas
  nacen sin votos.
- **Frontend**: lector de stream (`fetch` + `ReadableStream`, timeout de inactividad en vez de 30 s
  totales), marcadores de cita parciales retenidos durante el stream, feedback cableado.
- **Spans**: TTFT, costo en tokens del historial, latencia del rewrite, desenlace del stream.

### Out of Scope

Largo de respuesta / `max_tokens` (aislar el efecto del streaming) · acceso a reportes DNA ·
tamaño del pool · reescribir la primera pregunta · UI de explotación del feedback · cambiar el
idle timeout del ALB · el umbral k6 del PRD.

## Las tres preguntas del repo

1. **¿Qué pierde el usuario?** (a) Cada pregunta deja de ser independiente: un cambio de tema puede
   reescribirse contaminado por el historial; el prompt del rewrite MUST devolver intacta una
   pregunta autocontenida. (b) Los seguimientos pagan ~0,9 s más antes del primer token. (c) Un
   turno cuya colección se revocó desaparece del hilo (correcto por D8, pero la conversación
   "olvida"). (d) Si el stream se corta, ve texto parcial y luego un error, en vez de solo un
   toast: el cliente recarga los turnos (el servidor tiene el turno completo). (e) El texto
   streameado puede diferir del final (filtrado de citas): el evento final reemplaza. Las respuestas
   por validator/aggregate no mejoran.
2. **¿Async con el componente desmontado?** El lector de stream MUST abortar (`AbortController`)
   al desmontar y descartar eventos tardíos; el servidor sigue y persiste. La canonicalización
   `?new=1` → `/chat/{id}` MUST ocurrir con el evento **final**, no con el primero: `router.replace`
   desmonta el panel y mataría el stream. Mantiene los dos chequeos de "Abandono del contexto
   emisor". La mutación de feedback MUST NOT apoyarse en callbacks por llamada (un segundo `mutate`
   los descarta) y MUST NOT hacer `setState`/toast tras desmontar; invalida la caché de turnos.
3. **¿Controles que navegan a una URL congelada?** "Nueva consulta" **dentro de `/chat?new=1`
   mientras streamea** apunta a la URL actual: el reinicio por intención de navegación MUST además
   abortar el stream en vuelo, o los tokens viejos aparecerían en el chat vacío. Desde `/chat/{id}`
   desmonta y aplica (2). El sidebar hacia la misma conversación en vuelo cae en el mismo caso.

## Capabilities

### New Capabilities
- `query-streaming`: contrato SSE de `/query/stream` (orden de eventos, heartbeats, error en banda
  después del 200, política de desconexión, sesión dueña del generador).
- `answer-feedback`: semántica del voto/comentario, endpoint, D8 → 404, copias sin votos.

### Modified Capabilities
- `query-answering`: `router-composition-root-set-tenant-guc-antes-de-retrieval` (la MISMA
  transacción ahora vive dentro del generador de respuesta; lectura de historial),
  `contrato-completo-post-query-json-schema` (sin cambio de forma; el historial aplica a los dos).
- `rag-graph`: historial en el estado, rewrite en el analyzer, writer de stream en el generador.
- `llm-generation`: método de streaming con `usage`.
- `custom-spans-llm-rag`: TTFT, tokens de historial, span del rewrite, desenlace del stream.
- `conversation-persistence`: columnas de feedback; downgrade con pérdida declarada; la copia no
  arrastra votos.
- `conversation-endpoints`: ruta de feedback; la proyección del turno expone el voto.
- `chat-query`: `use-query-knowledge-mutation-solo-en-lib-api`, `spinner-durante-loading`,
  `new-chat-url-is-canonicalized-after-first-answer`, D6 (REMOVED), `e2e-mock-backend-stubs-conversation-routes`.
- `support-agent-answer-experience`: `feedback-confirmation-is-an-announced-live-region-not-a-tooltip`
  (el "MUST NOT red" pasa a MUST persistir; `test_thumb_click_makes_no_network_request` se reemplaza).

## Approach

Ver Engram #3134. `astream(stream_mode=["custom","values"])` + `get_stream_writer()` en el nodo
generador (no hay chat model de LangChain). La política `FOR ALL` de dos ejes ya cubre el `UPDATE`;
el eje de colección se aplica en la aplicación (`el-eje-de-coleccion-no-lo-cubre-rls…`).

**Orden de work units (clústeres):**

| Lote | Contenido |
|---|---|
| 1 | Migración de feedback + repo + `PUT` + proyección del turno + copia sin votos |
| 2 | Lectura de historial D8 + prompt multi-turno + rewrite + setting + spans |
| 3 | Puerto/adaptadores con streaming + writer del generador |
| 4 | `/query/stream`: sesión, heartbeats, desconexión protegida, errores en banda |
| 5 | Frontend: lector, citas parciales, canonicalización al final, feedback |
| 6 | Deltas de spec, e2e, mocks |

## Risks (por gravedad)

| Riesgo | Prob. | Mitigación |
|---|---|---|
| Fuga D8 por el historial (respuesta de colección revocada en el prompt) o por el `PUT` | Media | `_visible_turn` en ambos; **mutación obligatoria** del filtro D8, RLS y propiedad del feedback |
| Sesión cerrada antes del cuerpo, o `CancelledError` que hace rollback y pierde el turno | Alta | Sesión dueña del generador; escritura final protegida (`shield`) |
| `usage` faltante → contabilidad de costo rota | Media | `usage` en el evento de cierre del puerto; test por adaptador |
| Buffering ALB/proxy o idle 60 s | Media | Heartbeats, `X-Accel-Buffering: no`, prueba en dev |
| Markdown/citas parciales | Media | Retener marcadores incompletos (`citas-antes-del-markdown`) |
| 409 por turno concurrente tras desconexión | Baja | Toast + refetch existente |
| PR grande | Alta | PR único con `size:exception` |

## Rollback Plan

1. Frontend vuelve a `/query` JSON (flag de configuración; hilo y feedback siguen).
2. Setting de historial a 0 turnos → sin historial ni rewrite.
3. Revertir el commit + `alembic downgrade` a revisión explícita: borra votos (pérdida declarada).

## Success Criteria

- [ ] SigNoz, n ≥ 20: TTFT P50/P95 y tiempo total por endpoint; TTFT P50 < 50% del total P50 de la misma muestra.
- [ ] Costo del historial (tokens) y latencia del rewrite medidos en seguimientos; la estimación de 0,9 s se confirma o corrige.
- [ ] Tasa de error y de desconexión visibles; un turno desconectado queda persistido completo.
- [ ] Un turno oculto por D8 no aparece en el prompt ni acepta voto (404); los mutantes dan rojo.
- [ ] El voto y el comentario sobreviven a la recarga; la copia nace sin votos.
- [ ] Review 4R (auth/RLS + chokepoint `/query`).

## Proposal question round

Decisiones de producto 1-7 cerradas (#3137). Supuestos a confirmar: votar **no** reordena el
sidebar (sin touch de `updated_at`); el flag de rollback del frontend; falla del LLM a mitad
descarta el parcial.
