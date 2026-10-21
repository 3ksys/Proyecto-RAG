# ADR-039 — Amazon Bedrock como proveedor de LLM y embeddings

| Campo | Valor |
|-------|-------|
| ID | ADR-039 |
| Fecha | 2026-09-02 |
| Autores | Equipo Mobeats |
| Enmienda | ADR-022 (bge-m3 1024 + HNSW), ADR-023 (adapter de embeddings Ollama), ADR-026 (puerto LLM + adapter Claude) — **sólo en su cláusula de proveedor DESPLEGADO**. Los puertos, los adapters y la dimensión del vector siguen vigentes. Ver §Relación con los ADRs previos. |
| No enmienda | ADR-035 / ADR-036 (SigNoz + OTel). La observabilidad está apagada en dev por un bloqueo operativo con causa y plan ya escritos en `charts/mobeats-kb/values-dev.yaml:206-218` (la imagen `otel/opentelemetry-collector-contrib:0.115.0` migró de Docker Hub a GHCR → `ErrImagePull`, y no hay backend OTLP externo hasta Fase F). Eso NO es una decisión de arquitectura tácita y no pertenece a este ADR. |

## Estado: Decidido

> **Este ADR se escribe RETROACTIVAMENTE.** La decisión ya estaba tomada y desplegada; lo que
> faltaba era el registro. Se documenta como `Decidido` porque `openspec/specs/adrs-docs/spec.md`
> (`adr-estado-decidido`) prohíbe `Propuesto` para cualquier ADR nuevo: *"una decisión no se
> documenta como propuesta, se documenta cuando ya está decidida"*.
>
> **§Por qué fue completada por el equipo el 2026-09-02.** Los hechos técnicos se verificaron
> contra el árbol; el razonamiento es del equipo y está registrado tal como lo dieron, incluido
> lo que NO se evaluó.
>
> **Alcance:** el nombre del archivo dice `en-dev` porque así se creó, pero la decisión cubre
> **también producción** (respuesta 5). El archivo no se renombra: su nombre ya es un
> identificador citado en `docs/adr/README.md` y en `dev`.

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

## Por qué

Respondido por el equipo el 2026-09-02. Se registra también lo que **no** se evaluó, porque eso es
lo que un lector futuro necesita saber antes de confiar en la elección.

**1. Bedrock en vez de Anthropic directo: facturación consolidada en AWS y no querer una API key.**
Las dos razones son de operación, no de capacidad del modelo — el modelo es el mismo Claude por los
dos caminos. Evitar la API key elimina un secreto de larga vida de Secrets Manager y su rotación;
el acceso pasa a ser el rol IRSA que el backend ya tenía para S3 y OpenSearch
(`values-dev.yaml:21`, "sin claves estáticas"). **Ese IRSA es una consecuencia aprovechada, no la
razón**: ya existía por otros motivos.

**2. Cohere `embed-multilingual-v3` en vez de bge-m3: disponibilidad en Bedrock.**
**La calidad de retrieval en español NO se comparó entre los dos modelos.** Se registra explícito
porque es la afirmación más importante de este ADR para el futuro: el corpus de este RAG es en
español, y el modelo de embeddings —que determina qué se recupera— se eligió por estar disponible
en el proveedor, no por medición. No es un error: era la opción disponible y el sistema funciona.
Pero es un supuesto **sin validar**, así que si alguna vez la calidad de recuperación en español se
pone en duda, **esto es lo primero que hay que mirar**, no lo último. El instrumento para medirlo ya
existe en el repo: la herramienta de operador `mobeats_kb.infrastructure.ops.evaluate_answers` (hit@k, MRR y recall@k por
`source_url`; ver `docs/setup/evaluate-answers-runbook.md`). *(Actualizado por
`evaluacion-de-respuestas`: antes citaba `apps/backend/eval/ragas_eval.py`, un stub que nunca pudo
correr en el pod y que se borro.)*

**3. El split Sonnet/Haiku: costo, ~3× más barato en el hot path.**
El validator se queda en Sonnet como red de seguridad, así que el ahorro se cobra en el camino de
alto volumen sin bajar el piso de calidad donde importa. **La procedencia del ~3× no está
registrada** — si viene del precio por token publicado y no de una factura comparada, el ahorro real
depende de la mezcla de tokens de entrada y salida, que no es la misma en todos los nodos del grafo.
Vale confirmarlo contra una factura cuando haya un mes completo con el split activo.

**4. Ollama queda soportado para desarrollo local.**
Por lo tanto **ADR-023 NO pasa a `Obsoleto`**: su decisión sigue vigente para local y su adapter
sigue siendo el default del código (`settings.py:343`). Consecuencia práctica: el camino de Ollama
**tiene que seguir funcionando**, no es código muerto tolerado. Los dos proveedores de embeddings
conviven y ambos deben producir 1024 dimensiones (ver §Consecuencias verificadas).

**5. Aplica también a producción.**
O sea que esto **no es un experimento de dev**. Y ahí hay una brecha: no existen `values-prod.yaml`
ni `prod.tfvars` en el repo, así que la decisión está tomada y su artefacto de configuración todavía
no. Cuando se cree el perfil de producción, esta elección es su punto de partida, y el prerequisito
manual de habilitar *model access* en la consola de Bedrock **se repite por cuenta y por región**.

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
**Confirmado por la respuesta 4**: Ollama queda soportado para desarrollo local, así que ADR-023
sigue `Decidido` y su camino debe seguir funcionando.
