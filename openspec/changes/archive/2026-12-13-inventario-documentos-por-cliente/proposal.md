# Propuesta: Inventario de documentos por cliente

Origen: OpenProject Tekiio #55909 (relacionado #55910). Carril **Grande** (migración + RLS + 4R).
Trazabilidad PRD (`docs/requirements/prd-knowledge-platform-v1.0.0.md`): §5.2 (`query_analyzer` clasifica intención y extrae filtros), §4.2 paso 8 (índice de fuentes), §3 (RBAC).

## Intención

"¿Qué documentos de clientes tenés disponibles?" hoy devuelve tipos de plantilla con placeholders o campos fiscales de manuales, omite documentos reales visibles (p. ej. `Tekiio - Lopez Hermanos - BRD - Limite de crédito`) y varía entre corridas. Causa: un inventario no es una búsqueda semántica top-10; no existe dato de "cliente" por fuente. Requisito confirmado: **lista de clientes con sus documentos; si no hay, decirlo explícitamente**. No hay lista maestra: los clientes se infieren de la documentación.

## Alcance

### Incluido
- Extracción en ingesta (fast_llm, tool call forzada) sobre nombre de archivo + ruta + primeros chunks: clientes con **evidencia** obligatoria; sin evidencia, sin cliente. Relación N:M documento↔cliente.
- Catálogo derivado (canónico + alias); cada documento nuevo recibe el catálogo vigente y elige o propone.
- Backfill de ~3050 fuentes, idempotente, sin re-embedding.
- Intent `inventory` con rama determinística: SQL sobre `sources` vivas dentro de los `collection_ids` autorizados del turno, agrupado por cliente, filtro opcional por nombre; vacío → "No hay documentos de clientes en las áreas a las que tenés acceso."
- Medición de precisión sobre muestra antes de cerrar.

### Excluido
- Importar lista maestra; UI de curaduría (merge/renombre).
- Cambios a la respuesta semántica de consultas normales.
- MCP (rfc-001), salvo reuso trivial.

## Capacidades

### Nuevas
- `client-catalog-extraction`: extracción con evidencia, consolidación de alias, backfill, comportamiento ante fallas/borrado.
- `client-document-inventory`: intent `inventory`, agrupación acotada a colecciones autorizadas, respuesta vacía explícita.

### Modificadas
- `rag-graph`: nuevo valor de `intent`, campos de `RAGState` (hoy "exactamente 25"), ruteo desde la barrera del reranker.
- `aggregate-query-guard`: su MUST enumera `query|validate|aggregate`.
- `ingestion-pipeline`, `reingestion`, `sources-management`: paso de extracción no fatal; re-sync reemplaza vínculos; borrado los excluye.
- `rls-multitenancy`: tablas nuevas bajo RLS por org.
- `query-streaming` / `query-answering`: si la respuesta determinística requiere contrato propio (a confirmar en diseño).

## Enfoque

Dos tablas derivadas (catálogo de clientes y vínculo fuente↔cliente con evidencia). Extracción como job asíncrono posterior a la ingesta: su falla deja estado reintentable y **nunca** falla la ingesta; la escritura verifica que la fuente siga viva y versión vigente. Rama `inventory` análoga a `aggregate_guard`/`aggregate_decline`, con kill switch.

## Áreas afectadas

| Área | Impacto |
|---|---|
| `apps/backend/src/mobeats_kb/rag/nodes/query_analyzer.py`, `rag/graph.py` | Modificado |
| Nodo nuevo de inventario en `rag/nodes/` | Nuevo |
| Worker de ingesta + job de extracción/backfill | Nuevo |
| Migración Alembic + políticas RLS | Nuevo |
| `api/query_turn.py` (paso de `collection_ids`) | Lectura |

## Riesgos

| Riesgo | Prob. | Mitigación |
|---|---|---|
| Falso positivo de ruteo: preguntas de contenido enviadas a inventario (el prompt sugerido de Ripio SÍ es inventario, decisión 1) | Alta | Criterio de intent acotado + set de preguntas etiquetadas + kill switch |
| Filtrar nombres de clientes de colecciones no autorizadas | Media | Nombres solo vía join con fuentes autorizadas y no borradas; 4R |
| Alucinación de clientes (plantillas, NetSuite/Oracle, Tekiio) | Media | Evidencia obligatoria + muestra de precisión |
| Duplicados por alias | Media | Catálogo en el prompt; curaduría diferida |
| Costo/tiempo del backfill | Baja | Job reanudable, por lotes |

## Rollback

Kill switch del intent (vuelve a `query`); desactivar job de extracción; migración aditiva con `downgrade` que elimina solo las tablas nuevas. Ninguna tabla existente cambia.

## Dependencias

- Disponibilidad de fast_llm para backfill.

## Criterios de éxito

- [ ] La pregunta del reporte, con su scope, lista a Lopez Hermanos y ningún placeholder.
- [ ] Mismo resultado en corridas repetidas.
- [ ] Usuario sin acceso a un cliente nunca lo ve nombrado (test de integración).
- [ ] Precisión de atribución ≥ 0,9 en muestra (umbral a confirmar).
- [ ] Preguntas de contenido etiquetadas no cambian de ruta.

## Decisiones de producto (confirmadas por el usuario, 2026-12-11)

1. "¿Qué documentación tenemos del proyecto Ripio?" es **inventario**: lista los documentos del cliente Ripio, no resume su contenido.
2. Cliente = **solo empresas externas clientes de Tekiio**. Se excluyen Tekiio, Oracle/NetSuite y proveedores.
3. Cada ítem muestra **nombre del documento con enlace**, agrupado por cliente, con **tope de 10 por cliente** y "y N más" a partir de ahí.
4. Durante el backfill se **responde con lo disponible y una aclaración** de que el catálogo todavía se está completando.
