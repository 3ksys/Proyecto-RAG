# Delta for auto-instrumentation

Base: `openspec/specs/auto-instrumentation/spec.md`. Fuente: brief del orquestador del 2026-10-06
(carril Chico).

- **MODIFIED** `httpx-instrumentor-cubre-embeddings-ollama`: el embedding de la pregunta ya no ocurre
  en el nodo `retriever` sino en el nodo `embedder` (`rag-graph §embedder-calcula-el-vector-de-la-pregunta`),
  así que el padre esperado del span httpx pasa a ser `rag.embedder`. Sin el cambio, el texto
  nombraría un padre que ya no puede serlo. El estado "SIN VERIFICAR" no cambia.

## MODIFIED Requirements

### Requirement: httpx-instrumentor-cubre-embeddings-ollama

`HTTPXClientInstrumentor` MUST instalarse de forma global (instrumenta todos los clientes httpx del proceso). Esto cubre las llamadas a Ollama en `infrastructure/adapters/embeddings/ollama_adapter.py` que generan los embeddings para la busqueda semantica.

Cada llamada HTTP saliente a Ollama DEBE generar un span hijo con `attributes["http.method"] == "POST"` y `attributes["http.url"]` apuntando al endpoint de embeddings de Ollama, anidado bajo el span padre activo (el span de nodo `rag.embedder`, o el span HTTP como padre directo en el gate F1).

(Previously: el padre nombrado era "el span de nodo `rag.retriever` cuando este implementado", porque
el retriever embebía la pregunta.)

#### Scenario: POST /query genera un span httpx hijo para la llamada a Ollama embeddings

- **GIVEN** `OTEL_ENABLED=true` con `InMemorySpanExporter`
- **AND** app levantada con `configure_otel(app)` (incluye `HTTPXClientInstrumentor`)
- **AND** Ollama mockeado (o testcontainer si disponible) — el `ollama_adapter.py` hace una llamada HTTP real a Ollama
- **WHEN** `POST /query` es invocado (que en el nodo `embedder` llama `embedding.embed(question)`)
- **THEN** `exporter.get_finished_spans()` contiene al menos un span con `attributes["http.method"] == "POST"`
- **AND** ese span tiene `parent_id != None` (anidado — no es root)
- **AND** `attributes["http.url"]` contiene la URL del endpoint Ollama embeddings
- _Verificacion pytest:_ **SIN VERIFICAR.** Lo citaba
  `test_httpx_span_appears_for_ollama_embeddings_call`, que no hace ninguna llamada httpx:
  setea `http.method=POST` y `http.url` a mano sobre un span propio y después los asserta.
  Renombrado a `test_exporter_captures_nested_httpx_span_smoke`.
  Verificarlo de verdad exige un servidor HTTP escuchando, y no alcanza con el test client:
  `HTTPXClientInstrumentor` parchea `httpx.HTTPTransport.handle_request`, mientras el
  `TestClient` de Starlette usa su propio transport, así que un request del test client no
  produce span de cliente httpx (medido).
  Que el instrumentor se instale está verificado en el unit test citado en el requirement
  `instrumentors-se-instalan-una-unica-vez-tras-el-provider`.
