# Runbook — evaluación de respuestas (`evaluate_answers`)

> **Qué se ejecutó y qué no.** La herramienta se ejercitó con tests unitarios sobre puertos falsos
> (`apps/backend/tests/unit/test_evaluate_answers_*.py`): el runner corre el grafo real con
> dependencias falsas, y el reporte, el juez y la CLI corren completos sin red, base ni LLM. Los
> comandos de abajo contra el cluster de `dev` **no se ejecutaron**: son el procedimiento de
> operador, y su primera corrida real es la que va a validar este runbook.

## Cuándo aplica

Para medir la calidad de las respuestas del RAG sobre un conjunto fijo de conversaciones y
**comparar corridas**: antes y después de cambiar un modelo, un prompt, el reranker, los tunables de
historial o el modelo de embeddings (ADR-039 deja asentado que la calidad de retrieval en español
de Cohere **no se midió**: esta es la herramienta para medirla).

No es un gate de CI ni de deploy: ningún job la ejecuta (no hay staging), y en CI corren solo sus
tests unitarios.

## Qué hace la herramienta

`python -m mobeats_kb.infrastructure.ops.evaluate_answers`

Corre cada turno del dataset con `QueryKnowledgeUseCase.stream(...)`, compuesto igual que el turno
T1 de `api/query_turn.py`: GUC de la org con un sujeto sintético (`sub = "eval-runner"`), retrieval
acotado a las colecciones de `--collection-id`, y los mismos adaptadores que la API (en dev, Bedrock
por IRSA: **no hace falta `ANTHROPIC_API_KEY`**). **No escribe nada en la base**: no crea
conversaciones ni turnos, y cada transacción se revierte.

Dentro de un caso, la respuesta **generada** de cada turno entra como historial del siguiente
(respetando `history_turns` y `history_answer_max_chars` de la org), así que un seguimiento se
reescribe como en producción. Cada corrida empieza cada caso desde cero. Cada turno tiene el mismo
techo que en producción (`turn_max_duration_s`); pasado ese tiempo queda registrado como
`TimeoutError` y el caso sigue.

### Las métricas NO son RAGAS

Las métricas son propias, se nombran distinto a propósito y el reporte trae la definición de cada
una. **Ningún número es comparable con un benchmark RAGAS externo.**

| Métrica | Qué mide | PRD §6.1 |
|---|---|---|
| `hit_at_k` | 1 si alguna fuente esperada está entre los primeros k `source_url` distintos | sin mapear |
| `mrr` | 1/rango del primer `source_url` esperado; 0 si ninguno | sin mapear |
| `recall_at_k` | fracción de las fuentes esperadas entre los primeros k | sin mapear |
| `citation_validity` | fracción de las citas `[source: X]` cuyo X fue recuperado | sin objetivo |
| `declined` | 1 si no hubo fuentes o la respuesta está vacía (cota inferior) | sin objetivo |
| `ttft_ms`, `total_latency_ms` | desde invocar el stream hasta el primer delta / hasta el final | sin objetivo |
| `faithfulness_judged` | juez: ¿lo afirmado está soportado por los textos recuperados? | **≥ 0,85** |
| `answer_relevance_judged` | juez: ¿responde lo preguntado? | **≥ 0,80** |
| `answer_correctness_judged` | juez: ¿coincide con `reference_answer`? (solo si el turno la trae) | sin objetivo |

Las de retrieval **no se mapean** a Context Precision/Recall del PRD: miden otra cosa
(`expected_sources` lista las fuentes *necesarias*, no todas las pertinentes). Se publican con
estado `unmapped` y nunca deciden el exit code. El disparador de cross-encoder de ADR-028
(`context_precision < 0.75`) quedó **sin instrumento**: esa decisión la toma una persona comparando
corridas.

`ttft_ms` **no** es comparable con `rag.stream.ttft_ms` de la observabilidad, que se mide desde la
apertura del turno HTTP.

## Formato del dataset

Un archivo JSON. Un caso es **una conversación**; sus turnos corren en orden.

```json
{
  "format_version": 1,
  "cases": [
    {
      "id": "alta-de-proveedor",
      "turns": [
        {
          "question": "¿Cuáles son los pasos para dar de alta un proveedor?",
          "expected_sources": ["guia-alta-proveedores.pdf"]
        },
        {
          "question": "¿Y qué pide el segundo paso?",
          "expected_sources": ["guia-alta-proveedores.pdf"],
          "reference_answer": "El formulario de cumplimiento fiscal firmado."
        }
      ]
    }
  ]
}
```

- `id`: único en el archivo. `turns`: lista no vacía.
- `question`: no vacía. `expected_sources`: los `source_url` esperados **tal como los guarda la
  ingesta** (la URL, o el `filename` de lo subido), **nunca ids de chunk**, que cambian al
  re-ingerir. Una lista vacía significa "sin fuente esperada": ese turno queda fuera de los
  agregados de retrieval y el reporte cuenta cuántos se excluyeron.
- `reference_answer`: opcional; sin ella no se juzga `answer_correctness_judged`.
- Cualquier clave desconocida, en cualquier nivel, rechaza el archivo entero (un `reference_anwser`
  mal escrito no puede perder una métrica en silencio).

En el repo hay **solo** un ejemplo sintético:
`apps/backend/tests/fixtures/eval/synthetic_conversations.json`. El dataset real **no se
versiona** (ver la regla PII).

## Flags

| Flag | Obligatorio | Default | Notas |
|---|---|---|---|
| `--org-id <uuid>` | sí | — | org cuyo GUC acota las lecturas |
| `--dataset <path>` | sí | — | fuera del repo |
| `--collection-id <uuid>` | sí, repetible | — | el conjunto vacío no es "sin filtro": es 0 chunks |
| `--out <path>` | sí | — | se rechaza dentro de cualquier árbol de Git |
| `--runs N` | no | 2 | ≥ 1 |
| `--top-k K` | no | 10 | 1..100: el `top_k` del retrieval (mismo default que `QueryRequest`) y la k de hit@k/recall@k |
| `--judge` / `--no-judge` | no | `--judge` | sin juez, las métricas mapeadas quedan `not_evaluated` |

Un argumento faltante o fuera de rango, un dataset inválido o un `--out` rechazado terminan con
exit 2 **antes** de abrir sesión o invocar un LLM.

**El juez** usa el modelo **primario** (`bedrock_model_id`, Sonnet en dev); las respuestas las genera
el **rápido** (`bedrock_fast_model_id`, Haiku en dev), así el modelo no se autoevalúa. Si no hay
división de modelos (proveedor `claude`, o `bedrock` sin modelo rápido), los dos coinciden: la
herramienta lo advierte por stderr y el reporte lo marca `judge_is_generator_model: true`. No hay
`--judge-model` (ver limitaciones).

## Regla PII — dónde viven el dataset y el reporte

Los documentos del KB de dev contienen datos personales, **y también sus nombres de archivo**, que
son justamente lo que `expected_sources` nombra. El reporte contiene además las respuestas
generadas a partir de esos documentos.

- El dataset y el reporte viven **fuera del repo** y **fuera de volúmenes compartidos** (nada de
  carpetas sincronizadas, buckets compartidos ni volúmenes montados por otros pods).
- La herramienta rechaza un `--out` dentro de cualquier árbol de Git (exit 2), pero **no** controla
  dónde está el dataset: eso es responsabilidad del operador.
- Los `source_url` también pueden ser datos personales: no pegar el reporte en issues, MRs, chats ni
  en Engram. Para compartir un resultado, compartir los agregados (`metrics`), no los turnos.
- Borrar las copias del pod al terminar (paso 4).

## Pasos

1. **Copiar el dataset al pod**, a su disco efímero (no a un volumen):

   ```bash
   kubectl exec -i -n mobeats-kb-dev deploy/mobeats-kb-api -- \
     sh -c 'mkdir -p /tmp/eval && cat > /tmp/eval/golden.json' < ~/eval-privado/golden.json
   ```

2. **Correr la evaluación**, al menos tres corridas si el resultado se va a comparar:

   ```bash
   kubectl exec -n mobeats-kb-dev deploy/mobeats-kb-api -- \
     python -m mobeats_kb.infrastructure.ops.evaluate_answers \
       --org-id <uuid-org> \
       --collection-id <uuid-coleccion-1> --collection-id <uuid-coleccion-2> \
       --dataset /tmp/eval/golden.json \
       --out /tmp/eval/report.json \
       --runs 3
   echo "exit=$?"
   ```

   La última línea por stderr resume el exit code, si el reporte está completo y cuántos errores de
   turno y de juez hubo. Costo: cada turno es un turno completo de query más hasta tres llamadas al
   juez, por corrida.

3. **Traer el reporte** a una carpeta privada fuera del repo:

   ```bash
   kubectl exec -n mobeats-kb-dev deploy/mobeats-kb-api -- cat /tmp/eval/report.json \
     > ~/eval-privado/report-$(date +%Y%m%d-%H%M).json
   ```

4. **Limpiar el pod**:

   ```bash
   kubectl exec -n mobeats-kb-dev deploy/mobeats-kb-api -- rm -rf /tmp/eval
   ```

### Exit codes

| Exit | Significado |
|---|---|
| 0 | toda métrica mapeada **y evaluada** pasa su umbral (con `--no-judge` no hay ninguna evaluada) |
| 1 | alguna métrica mapeada queda bajo su umbral (se compara la **media entre corridas**, `>=`) |
| 2 | error de la herramienta: argumentos, dataset, `--out` rechazado, error de un turno o salida inválida del juez. Si ya había resultados, el reporte se escribe igual con `complete: false` |

Si concurren 1 y 2, **gana 2**: un agregado sobre datos incompletos no es un FAIL comparable.

## Leer el reporte

- `complete`: `false` si algún turno falló (`runs[].cases[].turns[].error`) o el juez devolvió algo
  inválido (`judge_error`: puntaje ausente o fuera de [0, 1]; **nunca se redondea**). Mirar
  `errors.turn_errors` y `errors.judge_errors`.
- `metrics.<nombre>`: `definition`, `prd_target`, `threshold`, `status`
  (`pass`/`fail`/`not_evaluated`/`unmapped`) y `aggregate` con `mean`, `min`, `max`, `stdev` y `n`
  **entre corridas** (cada corrida aporta la media de sus turnos). `excluded_turns` en las de
  ranking cuenta los turnos sin fuente esperada.
- **`anecdotal: true` (n < 3) es una anécdota**, no una medición: el LLM no es determinista y con
  una o dos corridas la dispersión no se puede estimar. No sacar conclusiones de un agregado
  anecdótico.
- Por turno: `retrieval_question` y `rewritten` muestran cómo se reescribió un seguimiento, y
  `retrieved_source_urls` qué se recuperó, en orden.
- `config`, `models` (generador según `usage.model`, juez, embeddings), `dataset_sha256` y
  `git_sha` identifican la corrida. La ruta del dataset no figura a propósito.

## Comparar dos corridas

Dos reportes son comparables solo si coinciden en **`dataset_sha256`**, en `config` (salvo
`runs`), en `config.tuning` y en `models` — salvo la variable que se quiere medir. Si cambió
algo más, la diferencia no es atribuible.

Resumen lado a lado, en la máquina del operador y fuera del repo:

```bash
for r in ~/eval-privado/report-antes.json ~/eval-privado/report-despues.json; do
  jq '{dataset_sha256, git_sha, models, top_k: .config.top_k, tuning: .config.tuning,
       metrics: (.metrics | map_values({status, mean: .aggregate.mean,
                 stdev: .aggregate.stdev, n: .aggregate.n, anecdotal: .aggregate.anecdotal}))}' "$r"
done
```

Una diferencia de medias menor que la dispersión (`stdev`) de las corridas no es una mejora: es
ruido. Con `n < 3` en cualquiera de los dos lados, la comparación es una anécdota.

## Limitaciones conocidas

1. **Sin `--judge-model`.** El juez corre siempre sobre el adaptador primario
   (`get_llm_adapter()`). Juzgar con otro modelo exigiría duplicar la composición del adaptador de
   `api/dependencies`; queda fuera hasta decidir cómo exponerla.
2. **`git_sha` sale de la variable de entorno `GIT_SHA`**, que la imagen del api trae horneada: en
   una imagen construida por CI es el commit completo (`$CI_COMMIT_SHA`, también en la etiqueta
   `org.opencontainers.image.revision`). Una imagen construida localmente (`task` / `docker build`
   sin `--build-arg GIT_SHA=...`) la deja vacía y el reporte escribe `null`: en ese caso, anotar a
   mano la imagen al comparar.
3. **El dataset no se valida contra la org**: una fuente esperada mal escrita o de otra colección
   simplemente nunca aparece y baja hit@k. Revisar `retrieved_source_urls` antes de culpar al
   retrieval.
4. **`declined` es una cota inferior**: una respuesta que dice "no tengo información" teniendo
   fuentes no se cuenta.
5. Solo evalúa el camino de **query**; el validator de `/validate` no se evalúa.
