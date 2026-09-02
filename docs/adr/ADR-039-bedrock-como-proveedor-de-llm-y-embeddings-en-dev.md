# ADR-039 — Amazon Bedrock como proveedor de LLM y embeddings en dev/cloud

| Campo | Valor |
|-------|-------|
| ID | ADR-039 |
| Fecha | 2026-09-02 |
| Autores | Equipo Mobeats |
| Enmienda | ADR-022 (bge-m3 1024 + HNSW), ADR-023 (adapter de embeddings Ollama), ADR-026 (puerto LLM + adapter Claude) — **sólo en su cláusula de proveedor DESPLEGADO**. Los puertos, los adapters y la dimensión del vector siguen vigentes. Ver §Relación con los ADRs previos. |
| No enmienda | ADR-035 / ADR-036 (SigNoz + OTel). La observabilidad está apagada en dev por un bloqueo operativo con causa y plan ya escritos en `charts/mobeats-kb/values-dev.yaml:206-218` (la imagen `otel/opentelemetry-collector-contrib:0.115.0` migró de Docker Hub a GHCR → `ErrImagePull`, y no hay backend OTLP externo hasta Fase F). Eso NO es una decisión de arquitectura tácita y no pertenece a este ADR. |

## Estado: Decidido

> **Este ADR se escribe RETROACTIVAMENTE.** La decisión ya está tomada y desplegada; lo que faltaba
> era el registro. Se documenta como `Decidido` porque `openspec/specs/adrs-docs/spec.md`
> (`adr-estado-decidido`) prohíbe `Propuesto` para cualquier ADR nuevo: *"una decisión no se documenta
> como propuesta, se documenta cuando ya está decidida"*.
>
> **La sección §Por qué está DELIBERADAMENTE INCOMPLETA.** Los hechos de abajo se verificaron contra
> el árbol; el razonamiento es del equipo y no se puede inferir de la configuración. Ver las preguntas
> concretas en esa sección.

## Contexto

Este ADR existe porque una auditoría de documentación (2026-09-02) encontró que **tres ADRs describen
una configuración que no está desplegada**, y que la elección que sí está desplegada no tenía ningún
registro. Alguien que lea ADR-023 hoy concluiría que Ollama sirve los embeddings en dev. No los sirve.

Es la misma clase de defecto que esa auditoría persiguió en toda la documentación —prosa afirmando un
estado previo— pero al nivel de decisión de arquitectura, que es donde más cuesta: el ADR es el
documento que alguien consulta **antes** de tocar el área.

## Lo desplegado, contra los defaults del código

Verificado leyendo el árbol. Los defaults del código **no cambiaron**: la divergencia vive
enteramente en `values-dev.yaml`.

| Eje | Default del código (lo que describen los ADRs) | Desplegado en dev |
|---|---|---|
| Proveedor de LLM | `llm_provider: "claude"` (Anthropic directo) — `settings.py:373` | `llmProvider: "bedrock"` — `values-dev.yaml:30` |
| Modelo de LLM | `llm_model: "claude-sonnet-4-6"` — `settings.py:366` | `bedrockModelId: "us.anthropic.claude-sonnet-4-6"` (inference profile regional) — `values-dev.yaml:47` |
| Modelo rápido | `bedrock_fast_model_id: None` → sin split, todos los nodos usan el mismo modelo — `settings.py:395` | `bedrockFastModelId: "us.anthropic.claude-haiku-4-5-20251001-v1:0"` — `values-dev.yaml:52` |
| Proveedor de embeddings | `embedding_provider: "ollama"` — `settings.py:343` | `embeddingProvider: "bedrock"` — `values-dev.yaml:31` |
| Modelo de embeddings | `embedding_model: "bge-m3"` — `settings.py:336` | `bedrockEmbeddingModel: "cohere.embed-multilingual-v3"` — `values-dev.yaml:53` |
| Región | `bedrock_region: "us-east-1"` — `settings.py:387` | `bedrockRegion: "us-east-1"` — `values-dev.yaml:45` |

Nota sobre el `bedrockModelId`: el comentario del propio values registra que Claude 4.x en Bedrock es
un **inference profile regional** (prefijo `us.`) y que requiere habilitar *model access* por consola,
y que el id del profile de Haiku fue **verificado con `aws bedrock-runtime converse`**. Eso es
evidencia ejecutada, no configuración copiada.

## Por qué — PENDIENTE DEL EQUIPO

**No completar esta sección con una inferencia.** Un ADR con un "por qué" inventado es peor que un
ADR ausente: el ausente se nota, el inventado se cita.

Las preguntas que hay que contestar, y que la configuración no responde:

1. **¿Por qué Bedrock y no Anthropic directo?** Candidatos plausibles que la config no distingue:
   facturación consolidada en AWS, no querer una API key de Anthropic en Secrets Manager, requisitos
   de residencia de datos, o el IRSA que ya existe (`values-dev.yaml:21` anota que el SA del backend
   llega a S3, Bedrock y OpenSearch **sin claves estáticas** — eso es un beneficio real y verificable,
   pero no sé si fue **la** razón o una consecuencia agradable).
2. **¿Por qué Cohere `embed-multilingual-v3` y no bge-m3 en Bedrock?** Y en particular: ¿se comparó
   la calidad de retrieval en español, o se eligió por disponibilidad en Bedrock?
3. **¿Por qué existe el split Sonnet/Haiku ahora, cuando el default del código es "sin split"?** El
   comentario dice "~3× más barato" y que el validator se queda en Sonnet como red de seguridad.
   ¿Fue una decisión de costo medida o estimada?
4. **¿Ollama queda como camino soportado para desarrollo local, o es legado en camino a retirarse?**
   Esto decide si ADR-023 sigue vigente para local o pasa a `Obsoleto`.
5. **¿Esta elección aplica a producción, o dev es un experimento?** No hay `values-prod.yaml` ni
   `prod.tfvars` en el repo, así que el registro no lo dice.

## Consecuencias verificadas

Esto sí se puede afirmar sin conocer el razonamiento.

**La dimensión del vector sobrevive intacta, y por eso el cambio no necesitó migración.** El schema
fija `vector(1024)` (`versions/20260605_0001_b3c4d5e6f7a8:15,27,75`), y tanto bge-m3 como
`cohere.embed-multilingual-v3` producen 1024 dimensiones. La decisión de dimensionalidad de ADR-022
**no fue reemplazada**; sólo cambió qué modelo la produce. Consecuencia práctica: cualquier modelo de
embeddings futuro que no sea de 1024 dimensiones **sí** exige migración de columna y de índice HNSW,
y eso es un cambio de otro tamaño.

**Los adapters de Ollama y de Claude directo siguen existiendo y siguen siendo el default.** Nada se
borró: el proveedor se elige por configuración y los tres caminos coexisten. Por eso este ADR
**enmienda** a los previos en su cláusula de despliegue en vez de superseder sus decisiones — el
puerto y sus adapters son exactamente los que ADR-023 y ADR-026 decidieron.

**Requiere habilitar *model access* en la consola de Bedrock**, un paso manual fuera de Terraform y
fuera del chart. No hay artefacto en el repo que lo pruebe, así que es un prerequisito que sólo vive
en la memoria de quien lo hizo — vale anotarlo en el runbook de despliegue.

## Lo que NO cambia

- El puerto `LLMPort` y el puerto de embeddings: sin cambios.
- La dimensión del vector y el índice HNSW: sin cambios (ver arriba).
- Keycloak como IdP local y Google Workspace como IdP de dev/cloud: no tienen relación con este ADR.
- La observabilidad: apagada por el bloqueo de imagen ya documentado, no por esta decisión.

## Relación con los ADRs previos

| ADR | Qué sigue vigente | Qué quedó divergente en el despliegue |
|---|---|---|
| **ADR-022** (bge-m3, 1024, HNSW) | La dimensionalidad 1024 y el índice HNSW — **intactos y load-bearing** | El modelo concreto: `cohere.embed-multilingual-v3` en dev |
| **ADR-023** (adapter de embeddings Ollama) | El adapter existe y es el default del código; sirve desarrollo local | No es el proveedor desplegado en dev |
| **ADR-026** (puerto LLM + adapter Claude) | El puerto y la forma del adapter — intactos | El proveedor desplegado es Bedrock, no Anthropic directo |

Ninguno pasa a `Obsoleto`: sus decisiones no fueron revertidas, y sus adapters siguen en el código.
Si la respuesta a la pregunta 4 de §Por qué es "Ollama se retira", entonces ADR-023 **sí** debería
transicionar a `Obsoleto (superseded by ADR-039)` — y eso es parte de lo que falta decidir.
