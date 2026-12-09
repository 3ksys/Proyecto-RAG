# Runbook — el mapping del índice de OpenSearch quedó viejo

| Campo | Valor |
|-------|-------|
| Aplica a | Cualquier despliegue (dev/AWS o local) cuyo índice BM25 se haya creado **antes** de un cambio de mapping |
| Disparador inmediato | `areas-niveles-proyectos-mvp1` PR3 renombró el campo indexado `project_id` → `collection_id` |
| Síntoma | Las respuestas del RAG empeoran de forma difusa. Nada falla |
| Quién lo corre | Operador con acceso al cluster. **No** es un paso de código |

> **Por qué este runbook vive en `docs/setup/` y no dentro de `openspec/changes/`.**
> El rename de PR3 es la primera vez que pasa, no la última: el mecanismo —un mapping
> nuevo que no se aplica a un índice que ya existe— se repite con **cualquier** cambio
> de mapping futuro. Un runbook guardado dentro de una carpeta de cambio se archiva
> junto con el cambio, y el próximo que pise esto no lo encuentra. El precedente que
> se corrige es `openspec/changes/archive/identity-authz-and-areas/runbook-reset-dev.md`,
> que ya explicaba el mismo no-op de `ignore=400` y hoy está archivado.

---

## 1. Qué está roto, exactamente

`ensure_index` crea el índice con `indices.create(..., ignore=400)`. Sobre un índice que **ya
existe** eso es un **no-op silencioso**: el mapping nuevo no se aplica nunca, y no hay ningún
`put_mapping` en el backend que lo haga por su cuenta.

Entonces, en un despliegue que venía de antes del rename:

- el campo `collection_id` **no está en el mapping**;
- la rama léxica filtra con `{"terms": {"collection_id": [...]}}`;
- un `terms` sobre un campo no mapeado **no es un error**: OpenSearch contesta **HTTP 200 con
  cero hits**. Medido contra `opensearchproject/opensearch:2.13.0`
  (`test_a_terms_clause_on_an_unmapped_field_matches_nothing_without_raising`).

O sea: **la mitad léxica del RAG híbrido está muerta**, la fusión RRF entrega sólo semántica, y
como nada lanzó, nada lo dice. Es fail-closed y **mudo**.

**El camino de escritura no alcanza para enterarse.** `ensure_index` sólo corre en la
ingesta, y la ingesta sólo corre cuando alguien sube un documento. Un despliegue que
actualiza y después únicamente responde preguntas puede servir respuestas degradadas
indefinidamente sin tocar jamás el código que lo detectaría.

Por eso `lexical_search` **desambigua su propio resultado vacío** y lanza
`StaleSearchIndexError`. Los hits prueban el mapping (un hit no puede volver si la cláusula de
colección no matcheó), así que la comprobación no cuesta nada cuando hay resultados: sólo el cero
ambiguo paga la respuesta.

---

## 2. Cómo detectar que el índice está viejo

### 2.a — Por el log (lo más probable: ya está pasando)

```
lexical_search cannot use the index — semantic-only until it is re-indexed.
This does NOT recover on retry: index 'mobeats-kb-chunks' has no 'collection_id' field ...
```

Nivel **ERROR**, no WARNING, y el nivel es funcional: **OTel está apagado por default** en el
chart (dev exporta trazas a signoz-dev, pero una traza se lee, no alerta), así que donde los
atributos de span son un no-op **esta línea de log es la única señal que llega a un operador**.

En la traza (si OTel está prendido) el span `rag.lexical_search` lleva (desde
`bm25-terminos-de-busqueda` es el span propio del nodo léxico; antes estos atributos iban en
`rag.retriever`):

| Atributo | Qué distingue |
|---|---|
| `rag.lexical_degraded = true` | la rama léxica no funcionó |
| `rag.lexical_degraded_reason = "StaleSearchIndexError"` | **no se arregla reintentando** — es migración de datos, no infra caída |
| `rag.hits_count = 0` | por sí solo **no** distingue nada: vale para las tres causas |
| `rag.collection_scope_size = 0` | tercera causa: el sujeto no tiene ninguna carpeta habilitada |

### 2.b — Preguntándole al índice

**No se hace con un `curl` desde una laptop.** En AWS/dev, OpenSearch vive **dentro de la VPC** y
con auth **SigV4** (`values-dev.yaml`), así que el endpoint no es alcanzable desde afuera y las
requests hay que firmarlas. Se corre desde adentro — un `kubectl exec` en el pod de la API, que ya
tiene el adaptador con SigV4 resuelto:

```bash
kubectl exec -n mobeats-kb-dev deploy/mobeats-kb-api -- python - <<'PY'
import asyncio
from mobeats_kb.api.settings import get_settings
from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import (
    OpenSearchSearchAdapter, COLLECTION_FILTER_FIELD, DEFAULT_INDEX,
)

async def main():
    s = get_settings()
    a = OpenSearchSearchAdapter(
        base_url=s.opensearch_url,
        use_ssl=s.opensearch_use_ssl,
        auth_mode=s.opensearch_auth_mode,
        aws_region=s.opensearch_aws_region,
    )
    resp = await a._client.indices.get_mapping(index=DEFAULT_INDEX)
    props = resp[DEFAULT_INDEX]["mappings"]["properties"]
    print("campos mapeados:", sorted(props))
    print("VIEJO" if COLLECTION_FILTER_FIELD not in props else "OK")
    await a._client.close()

asyncio.run(main())
PY
```

Un índice viejo imprime `VIEJO` y una lista que incluye `project_id` y **no** `collection_id`.

---

## 3. Cómo reindexar

> **Antes de cualquiera de las dos opciones: apagar el worker**
> (`apps/backend/scripts/scale-worker.sh 0`).
> Si entra una re-ingesta a mitad de camino, el worker soft-deletea los chunks viejos e indexa una
> tanda nueva, y la remediación escribiría después su lectura vieja —resucitando documentos cuyos
> chunks en Postgres ya están borrados—. Es la misma precondición que declara
> `backfill_search_index.py` en su docstring.

### Opción A (RECOMENDADA) — borrar el índice y reconstruirlo desde Postgres

Postgres es la fuente de verdad: los chunks y sus embeddings viven en `chunks`, así que el índice
BM25 es **derivado** y se puede tirar sin perder nada.

1. **Borrar el índice.** Es la única forma de que se recree con el mapping vigente:
   `ignore=400` nunca actualiza uno existente.
   ```
   DELETE /mobeats-kb-chunks
   ```
2. **Correr el backfill como Job de K8s** (no `kubectl exec`: el port-forward SSM va contra un nodo
   que rota, y una corrida larga se corta a la mitad sin dejar rastro):
   ```bash
   BACKFILL_ORG_IDS=<uuid-org-1>,<uuid-org-2> \
     python -m mobeats_kb.infrastructure.workers.backfill_search_index
   ```
   `BACKFILL_ORG_IDS` es obligatorio: la tabla `orgs` tiene RLS y no se puede enumerar desde la DB,
   así que el alcance se declara explícitamente. El Job sale **0 sólo si lo indexado coincide con
   lo esperado por org**; cualquier discrepancia aborta con exit 1.
3. Volver a prender el worker.

### Opción B — conservar el índice y migrar el campo in-place

Más rápida sobre un índice grande, y **más fácil de dejar a medias**. Sólo tiene sentido si
reconstruir desde Postgres es prohibitivo.

```
PUT /mobeats-kb-chunks/_mapping
{ "properties": { "collection_id": { "type": "keyword" } } }

POST /mobeats-kb-chunks/_update_by_query?refresh=true&conflicts=proceed
{
  "script": {
    "lang": "painless",
    "source": "ctx._source.collection_id = ctx._source.project_id; ctx._source.remove('project_id');"
  },
  "query": { "exists": { "field": "project_id" } }
}
```

> ### ⚠️ La trampa de la opción B, medida
>
> **`PUT _mapping` solo NO arregla nada, y encima apaga la alarma.**
>
> Verificado el 2026-09-05 contra `opensearchproject/opensearch:2.13.0`: después del `PUT
> _mapping`, el campo figura como mapeado (la detección del punto 2.b dice `OK`) y
> `lexical_search` **deja de lanzar** — pero sigue devolviendo **0 hits**, porque los documentos
> viejos no tienen ningún valor en `collection_id`. El estado resultante es **peor que el
> original**: la degradación silenciosa vuelve, ahora con el guard satisfecho.
>
> Recién con el `_update_by_query` la búsqueda devuelve el documento (medido: 0 hits → 1 hit).
>
> Consecuencia operativa: **la verificación del punto 4 es obligatoria, y NO se puede reemplazar
> por mirar el mapping.** El mapping dice que el índice *puede* responder; sólo una consulta real
> dice que *responde*.

---

## 4. Verificación (obligatoria, con una consulta real)

```bash
kubectl exec -n mobeats-kb-dev deploy/mobeats-kb-api -- python - <<'PY'
import asyncio
from mobeats_kb.api.settings import get_settings
from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import (
    OpenSearchSearchAdapter, COLLECTION_FILTER_FIELD, DEFAULT_INDEX,
)

ORG = "<uuid-org>"
COLS = ["<uuid-collection-con-contenido>"]
TERMINO = "<una palabra que exista en un documento de esa colección>"

async def main():
    s = get_settings()
    a = OpenSearchSearchAdapter(
        base_url=s.opensearch_url, use_ssl=s.opensearch_use_ssl,
        auth_mode=s.opensearch_auth_mode, aws_region=s.opensearch_aws_region,
    )
    hits = await a.lexical_search(
        DEFAULT_INDEX, TERMINO, size=5,
        filters={"org_id": ORG, COLLECTION_FILTER_FIELD: COLS},
    )
    print("hits:", len(hits))
    await a._client.close()

asyncio.run(main())
PY
```

Esperado: **`hits: >= 1`**.

Los dos resultados que **no** cierran el runbook:

| Resultado | Qué significa |
|---|---|
| `StaleSearchIndexError` | el mapping sigue sin el campo — la remediación no se aplicó |
| `hits: 0` sin excepción | el mapping está bien pero **los documentos no tienen el valor** — es exactamente la trampa de la opción B, o el backfill no escribió nada |

Un `hits: 0` acá **no** se puede leer como "no había nada que matchear": elegir un término que
existe en un documento de esa colección es parte del procedimiento, no un detalle.

---

## 5. Cómo evitar la próxima

Cualquier cambio futuro al mapping de `mobeats-kb-chunks` arrastra este mismo runbook, porque
`indices.create(ignore=400)` va a seguir siendo un no-op sobre un índice existente. Al cambiar el
mapping:

1. Agregar el campo nuevo a la comprobación de `_raise_if_collection_field_is_unmapped` (hoy sólo
   verifica `COLLECTION_FILTER_FIELD`, que es el único eje de aislamiento).
2. Anotar el paso de reindexado en el plan de deploy **antes** de mergear, no después de que
   alguien note que las respuestas empeoraron.

## Referencias

- `apps/backend/src/mobeats_kb/infrastructure/adapters/search/opensearch_adapter.py` — el guard y su razón
- `apps/backend/src/mobeats_kb/infrastructure/workers/backfill_search_index.py` — precondiciones del Job
- `apps/backend/tests/integration/test_opensearch_adapter.py` — la premisa medida contra un cluster real
- [b8-deploy-runbook.md](b8-deploy-runbook.md) — Fase D (orden del deploy)
