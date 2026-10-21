# ADR-029 — Confidence: heurística derivada de scores RRF (AD-005)

| Campo | Valor |
|-------|-------|
| ID | ADR-029 |
| Fecha | 2026-06-07 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

El contrato de `POST /query` incluye un campo `confidence: float | None` en `QueryResponse`. Este campo debe reflejar qué tan bien el contexto recuperado soporta la respuesta generada. Calcularlo con una segunda llamada al LLM (faithfulness en runtime) tiene un costo directo en latencia y viola el SLA P95 de 2000ms.

Los scores RRF del reranker ya están disponibles en el estado del grafo antes de invocar al generador. La pregunta es si son suficientes como señal de confianza.

## Decisión

- **`confidence = min(1.0, top1_rrf / NORM)`** donde `NORM = 2 / (k + 1) = 2 / 61 ≈ 0.0328`. Esta normalización usa el score RRF máximo teórico: si un documento es rank-1 en AMBAS listas, su score es `1/(60+1) + 1/(60+1) = 2/61`. Dividir el top1_rrf por ese máximo escala la confianza al rango [0, 1].
- **`confidence = 0.0` cuando no hay hits**: si el retrieval devuelve 0 chunks, la confianza es 0.0 y el `answer` debe declarar explícitamente la falta de contexto (grounding estricto).
- **`confidence: float | None`** se agrega a `QueryResponse` como campo **aditivo** — los clientes existentes que no lo usan no se ven afectados.
- **Faithfulness → RAGAS offline** (ADR, B5.10): la evaluación de faithfulness queda diferida a la eval offline con RAGAS, nunca en el hot path del endpoint.
- **Derivado de RRF scores (sin 2ª llamada LLM)**: el cálculo es `O(1)`, no agrega latencia al hot path y respeta el SLA P95 2000ms.

## Consecuencias

- La confianza refleja la calidad del retrieval (¿qué tan bien rankeó el reranker?), no directamente la faithfulness de la respuesta. Es una señal proxy, no una garantía de grounding.
- El campo es aditivo: no rompe el contrato de `/query` establecido en B3 (el schema se extiende, no se modifica).
- Los tests de confianza son puramente determinísticos: dado un score RRF de top1, el valor de confidence es computado analíticamente.
- La evaluación de faithfulness real queda offline, en `mobeats_kb.infrastructure.ops.evaluate_answers` (`faithfulness_judged`, juzgada por LLM). *(Actualizado por `evaluacion-de-respuestas`: antes nombraba `eval/ragas_eval.py`, borrado; el disparador `context_precision < 0.75` de ADR-028 quedó sin instrumento.)*

## Alternativas descartadas

- **Faithfulness en runtime (2ª llamada LLM)**: una llamada adicional al LLM duplica aproximadamente la latencia del endpoint — viola el SLA P95 2000ms. Postergado a RAGAS offline.
- **Score cosine del top-1 chunk como proxy**: los scores cosine de pgvector y BM25 son heterogéneos; el score RRF ya es una agregación normalizada y es más representativo del retrieval combinado.
- **`confidence` como campo obligatorio (non-nullable)**: se decidió `float | None` para compatibilidad futura con paths donde el cálculo no aplica (e.g., validación pura).
