# Runbook — re-ingesta de PDFs letra-espaciados

> **Qué se ejecutó y qué no.** El módulo se ejercitó con la suite de integración
> (`apps/backend/tests/integration/test_reingest_letter_spaced_pdfs.py`): Postgres real con
> todas las migraciones y RLS, rol `mobeats_app`, cola y OpenSearch reemplazados por fakes. Los
> comandos de abajo contra el cluster de `dev` **no se ejecutaron**: son los pasos manuales 5.1 y
> 5.2 del cambio `extraccion-pdf-letras-separadas`.

## Cuándo aplica

Antes del arreglo de `PDFParser` (spec `text-parsers` §pdf-parser), pypdf devolvía texto como
`y  r e a l i z o  e l  a n a l i s i s` para PDFs que posicionan cada glifo por separado
(plantillas de Canva, Engram #3099). Esos chunks quedaron guardados así y copan las fuentes de
consultas no relacionadas.

El arreglo solo corrige lo que se ingiere **de ahora en adelante**. Para lo ya ingerido no hay
otro camino: ningún endpoint re-ingiere una source existente y drive-sync saltea un archivo con el
mismo hash.

## Qué hace el módulo

`python -m mobeats_kb.infrastructure.ops.reingest_letter_spaced_pdfs`

| Flag | Default | Efecto |
|---|---|---|
| `--org-id <uuid>` | — (obligatorio, repetible) | Alcance. Sin él sale con exit 2 sin tocar nada: la tabla `orgs` tiene RLS y no se enumera |
| `--apply` | apagado | Sin él: **solo lista**, no escribe ni encola |
| `--max-in-flight N` | 2 | Máximo de sources de la corrida sin terminar a la vez |
| `--poll-seconds S` | 5 | Cada cuánto mira el estado de lo encolado |
| `--timeout-seconds S` | 1800 | Si una source no termina en ese tiempo, se deja de encolar el resto |

Corre con el rol de la app (NOBYPASSRLS), una transacción por consulta con
`set_config('app.current_org_id', org, true)` y filtro `org_id` explícito — el mismo mecanismo que
`backfill_search_index`. No usa `mobeats_reconciler` ni necesita rol, grant o policy nuevos.

Una source es **afectada** si no está borrada, su `config.content_type` es `application/pdf`, está
`completed` o `failed`, y al menos un chunk activo tiene una línea letra-espaciada según el mismo
predicado del parser (`pdf_parser.is_letter_spaced_line`).

`--apply` encola el job existente `ingest_source` con el payload de la fila guardada (`org_id`,
`project_ids=[collection_id]`, `source_id`, `source_type`, `config`, `storage_key`). El archivo ya
está en S3: no se re-sube, no se corre detección de duplicados y no se toca el estado de
drive-sync. La source conserva id, nombre y colección; los ids de chunk cambian, y los turnos de
conversación no se ven afectados porque guardan su propia copia de las fuentes.

## Pasos

0. **Precondición: el worker ya corre la imagen con el arreglo del parser.** Re-ingerir con la
   imagen vieja vuelve a producir los mismos chunks letra-espaciados, y el reporte sale `OK`
   igual, porque solo compara conteos.

1. **Dry-run** con las orgs afectadas, desde un pod que tenga la configuración de la app:

   ```bash
   python -m mobeats_kb.infrastructure.ops.reingest_letter_spaced_pdfs \
     --org-id <uuid-org-1> --org-id <uuid-org-2>
   ```

   Cada línea muestra `source`, `org`, `nombre` y `chunks_afectados=<afectados>/<activos>`.

2. **Revisar la lista.** Un PDF sano no debería aparecer. Si aparece, mirar sus chunks antes de
   seguir: el predicado exige más de 5 tokens y más de 70% de tokens de una letra por línea.

3. **Apply**, con un límite bajo para no saturar el worker:

   ```bash
   python -m mobeats_kb.infrastructure.ops.reingest_letter_spaced_pdfs \
     --org-id <uuid-org-1> --apply --max-in-flight 2
   ```

4. **Leer el reporte.** Por source: `resultado`, `estado` final, `pgvector` (chunks activos) y
   `opensearch` (documentos). Las filas `[DISCREPANCIA]` hacen salir con exit 1:

   | `resultado` | Qué significa | Qué hacer |
   |---|---|---|
   | `finished`, conteos distintos | La escritura en OpenSearch es best-effort y quedó corta | Paso 5 |
   | `finished`, `estado=failed` | La ingesta falló | Ver `error_message` de la source y reintentar |
   | `sin storage_key, salteada` | La fila no tiene el archivo en S3 | Re-subirla a mano |
   | `enqueue_failed` | Redis rechazó el encolado | Reintentar la corrida |
   | `timeout` / `not_enqueued` | Una source no terminó a tiempo y se dejó de encolar | Revisar el worker; volver a correr |

5. **Si hay discrepancia de conteos**, correr el Job de
   `infrastructure/workers/backfill_search_index.py` para esas orgs
   (ver `opensearch-index-mapping-drift-runbook.md`).

## Recuperación

Volver a correr es seguro: una source ya corregida deja de cumplir el predicado y no se lista de
nuevo. Si la sesión se corta a mitad del `--apply`, los jobs ya encolados siguen en el worker;
correr otra vez el **dry-run** muestra lo que falta.
