# Proposal: reintentar-fuentes-fallidas

> Carril **Medio**: capability nueva (reintento por fila) que cruza backend, aplicación, comando de
> operación y frontend; **sin migración, sin auth/RLS nueva, sin clave de permiso nueva**. El ciclo
> saltea `propose` y `design`: el diseño llegó **resuelto** en el brief del orquestador y este archivo
> lo **registra**, no lo rediseña.
>
> **Reclasificación declarada.** `docs/planning/pendientes.md` I-09 lo estimaba **Grande (permisos)**.
> La exploración (`sdd/reintentar-fuentes-fallidas/explore`) mostró que toda la superficie de fuentes
> ya exige el sujeto Admin (`require_admin_subject()`) y que la tabla `sources` no tiene columna de
> autor: "fuente ajena" no es una distinción que exista. El reintento usa el mismo sujeto que el
> borrado y la subida, así que no toca permisos. I-09 se cierra en el commit que lo resuelve.

## Intent

Una fuente `failed` solo se re-encola hoy con el comando de operación
`infrastructure/ops/reenqueue_failed_sources.py`, que corre el equipo. La copia de varios fallos
transitorios (`embedding_throttled`, `orphaned`, `storage_failed`…) manda al usuario a "avisarle al
equipo" o a volver a subir el archivo — imposible para una fuente de Drive. Además, la tabla de
`/sources` no tiene polling y no ofrece cómo refrescarla sin recargar la página.

## Scope

1. **Endpoint** `POST /collections/{collection_id}/sources/{source_id}/retry` (sujeto Admin): 202 /
   404 / 409 / 503, transición condicional `failed`→`queued`, restauración del diagnóstico previo si
   el encolado falla, una línea de log INFO por reintento aceptado (`api-endpoints`).
2. **Caso de uso y lista cerrada de códigos reintentables** en la capa de aplicación; el clasificador
   de códigos de fallo se muda de `api/routers/sources.py` a `application/services/`. El comando de
   operación lo reutiliza y reporta como no elegible un código no reintentable (`ingestion-pipeline`).
3. **Acción por fila** «Reintentar {documento}» en la columna `Acciones`, solo para filas `failed`
   con código reintentable; mutación con invalidación a nivel hook y pendiente por fila derivado del
   estado de mutaciones; errores en una alerta del panel (`sources-management`).
4. **Botón «Actualizar fuentes»** en la barra de filtros, que invalida solo las consultas de fuentes.
5. **Copia**: los seis códigos reintentables apuntan a «Reintentar»; los demás no cambian.

### Lista cerrada

| Reintentable | No reintentable |
|---|---|
| `embedding_throttled`, `orphaned`, `persistence_failed`, `enqueue_failed`, `storage_failed`, `timeout_failed` | `parse_failed`, `no_text_extracted` (deterministas), `drive_fetch_failed`, `drive_too_large`, `invalid_job_payload`, `unknown` |

Los fallos del motor de Drive pueden no tener objeto crudo, o tener uno **viejo**: reintentarlos daría
un `storage_failed` engañoso o re-indexaría bytes desactualizados como `completed`.

## Lo que el usuario pierde (decidido, se especifica)

- El motivo del fallo anterior se **reemplaza** al reintentar: no hay historial.
- Con el filtro Estado = Fallido, la fila reintentada **sale de la vista** tras el refresco.
- Sin polling, la fila reintentada muestra «En cola» hasta el próximo refresco o invalidación.

## Non-goals

Historial de intentos o columna de auditoría en base (sería migración) · polling de estado ·
reintento en lote desde la UI · reintento de fallos del motor de Drive (su camino es el sync) ·
distinguir autor de la fuente.

## Rollback Plan

Revertir el commit. No hay datos que migrar: una fuente reintentada queda en un estado que el
pipeline ya conoce (`queued` → `completed`/`failed`). El comando de operación vuelve a su SQL propio.
