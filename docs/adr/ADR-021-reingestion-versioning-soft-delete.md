# ADR-021 — Re-ingesta: versioning de chunks + soft-delete

| Campo | Valor |
|-------|-------|
| ID | ADR-021 |
| Fecha | 2026-06-06 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

Una `Source` se re-ingesta cuando el documento de origen cambió o se reprocesa con un pipeline
mejorado. Los chunks viejos deben dejar de ser visibles para las queries, pero borrarlos
físicamente tiene tres problemas:

1. **Pérdida de trazabilidad/historial:** no se puede auditar qué se devolvió en respuestas
   pasadas ni comparar versiones.
2. **Embeddings huérfanos (B4):** un `DELETE` de chunks dejaría embeddings/índices vectoriales
   colgando o forzaría borrados en cascada frágiles.
3. **Queries concurrentes:** un `DELETE`+`INSERT` deja una ventana en la que una query ve 0
   chunks (o un mix de versiones) mientras corre la re-ingesta.

Además, el pipeline necesita **distinguir** una ingesta inicial de una re-ingesta para decidir si
hay chunks previos que retirar.

## Decisión

### Soft-delete: nunca `DELETE FROM chunks`

Los chunks tienen `deleted_at TIMESTAMPTZ NULL`. Retirar chunks viejos es un **UPDATE**, no un
DELETE:

```sql
UPDATE chunks SET deleted_at = now()
WHERE source_id = :source_id AND deleted_at IS NULL;
```

Toda lectura filtra `WHERE deleted_at IS NULL`. Existe un **índice parcial**
`ix_chunks_source_active` sobre `(source_id) WHERE deleted_at IS NULL` para que el filtro de
chunks activos sea eficiente.

### Versioning monotónico por `Source`

`sources.version INTEGER` y `chunks.version INTEGER`. La re-ingesta hace, **dentro de una única
transacción**:

1. `bump_source_version` → `UPDATE sources SET version = version + 1, status = 'processing'`.
2. `get_source_version` → lee la versión recién bumpeada.
3. `soft_delete_active_chunks` → marca `deleted_at = now()` en los chunks de la versión anterior.
4. `persist_chunks(chunks, version=<bumpeada>)` → inserta los chunks nuevos con la versión nueva.

Como todo ocurre en una transacción bajo RLS (`set_tenant_guc`), una query concurrente ve
**siempre** un conjunto consistente: o todos los chunks de la versión vieja, o todos los de la
nueva — nunca un mix ni un hueco.

### Detección re-ingesta vs ingesta inicial

`has_active_chunks(source_id)` → `SELECT EXISTS(... WHERE deleted_at IS NULL)`. El
`IngestDocumentUseCase` la consulta para decidir si ejecuta los pasos de soft-delete + bump
(re-ingesta) o sólo el INSERT con `version=1` (ingesta inicial).

## Consecuencias

- **Historial preservado:** los chunks viejos quedan en la tabla con su `version` y `deleted_at`;
  auditables y disponibles para diffs entre versiones.
- **Aislamiento de versiones:** las queries nunca ven un estado intermedio gracias a la txn única
  + RLS.
- **B4 (embeddings) sin sorpresas:** un embedding apunta a un chunk que sigue existiendo (soft-
  deleted), no a una fila borrada.
- **Costo de almacenamiento:** la tabla `chunks` crece monotónicamente (los soft-deleted no se
  borran). **Deuda:** hace falta una política de **purga/retención** futura (job que borre
  físicamente chunks soft-deleted con N versiones de antigüedad). Aún no implementada.
- **Deuda documentada (no bloqueante):** el raw correspondiente a versiones viejas también queda
  en MinIO (ver ADR-019); la purga debe coordinar chunks soft-deleted + objetos raw huérfanos.

## Alternativas descartadas

### `DELETE FROM chunks` + re-insert

Pierde historial, deja embeddings huérfanos (B4) y abre una ventana de inconsistencia para
queries concurrentes. Rechazado — es justamente lo que el soft-delete evita.

### Tabla de historial separada (`chunks_archive`)

Mover los chunks viejos a otra tabla en cada re-ingesta. Duplica el esquema, complica los JOINs
de auditoría y las migraciones, y no aporta sobre un `deleted_at` + índice parcial. Rechazado por
complejidad innecesaria.

### Versionar la `Source` en una tabla aparte (event-sourcing de fuentes)

Modelar cada re-ingesta como un evento inmutable. Potente pero desproporcionado para la necesidad
de B3 (saber qué chunks están activos y poder volver atrás). Un contador `version` + `deleted_at`
cubre el caso con mínima superficie. Reservado para si el versionado de fuentes se vuelve un
requisito de primera clase.

### `TRUNCATE`/borrado lógico por flag en la `Source` (sin tocar chunks)

Marcar la `Source` como "reingestada" sin retirar los chunks viejos dejaría chunks de versiones
mezcladas visibles a las queries. Rechazado: rompe la consistencia de resultados.
