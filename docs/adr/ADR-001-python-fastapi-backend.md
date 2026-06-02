# ADR-001 — Backend: Python + FastAPI

| Campo | Valor |
|-------|-------|
| ID | ADR-001 |
| Fecha | 2026-06-01 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

El backend de la Mobeats Knowledge Platform cubre tres responsabilidades simultáneas: API HTTP con contratos OpenAPI, workers asíncronos de ingesta y generación de documentos, y orquestación del grafo RAG (LangGraph). La arquitectura v0.1.0 asumía un stack mixto con API/RBAC en Node.js y workers en un lenguaje sin definir, con BullMQ como cola.

El roadmap dejó este punto abierto (AD-001, prioridad alta, bloqueante para B3+). Resolver el lenguaje define toda la codebase, los modelos de dominio, las dependencias y el modelo de deploy.

El ecosistema de AI/RAG es nativamente Python: LangGraph, `anthropic`, `opensearch-py`, modelos de embedding vía Ollama, Whisper STT. Mezclar lenguajes (por ejemplo, API en Node.js y RAG en Python) implicaría duplicar modelos de dominio, contrato de serialización y mantenimiento cruzado de tipos.

## Decisión

**Python ≥3.12 + FastAPI** como único lenguaje del backend: API REST, workers asíncronos y orquestación RAG comparten la misma codebase, los mismos modelos de dominio y el mismo toolchain.

La arquitectura interna sigue el patrón hexagonal (ports & adapters): el dominio es stdlib-puro, los puertos definen contratos como ABCs, los adaptadores son el único lugar donde viven los SDKs externos. Esto garantiza que el dominio y la capa de aplicación son portables sin importar el proveedor de infraestructura.

El gestor de dependencias es `uv` (ADR-012). La verificación de calidad usa `ruff` (linter + formatter), `mypy --strict` e `import-linter` para enforcement automático de las reglas hexagonales.

## Consecuencias

- Un solo lenguaje, un solo conjunto de tipos y entidades de dominio compartidos entre API y workers — sin fricción de serialización cross-language.
- FastAPI genera la especificación OpenAPI automáticamente (cumple PRD DoD §10.1 desde el día uno) y es async-first, lo que encaja con la cola Arq y los clientes httpx.
- Acceso directo y de primera clase al stack AI: LangGraph, `anthropic`, `opensearch-py`, `httpx` hacia Ollama. No hay capa de traducción entre el lenguaje de la lógica y el lenguaje de las herramientas.
- Python async exige disciplina: no mezclar I/O sync y async en el mismo event loop. Se mitiga con la regla `ASYNC` de ruff y los tipos estrictos de mypy.
- La performance bruta es inferior a Go o Rust, pero el cuello de botella de la plataforma es LLM + I/O, no CPU — Python es irrelevante en ese contexto.

## Alternativas descartadas

### Node.js / TypeScript

La arquitectura v0.1.0 asumía API y RBAC en Node.js con BullMQ como cola. Descartado por dos razones independientes:

1. **Fragmentación del dominio:** el núcleo RAG (LangGraph, embeddings, LLM) es Python. Tener la API en Node.js y el RAG en Python obliga a duplicar los modelos de dominio, serializar entre procesos y mantener dos codebases con tipos que deben mantenerse en sync. Eso es deuda estructural desde el día uno.
2. **BullMQ es Node.js-only:** adoptar Node.js para la API habría atado la cola de procesamiento a BullMQ, que no es compatible con un backend Python (ver ADR-008).

### Go

Excelente para APIs de alta performance, pero el ecosistema de AI/ML en Go es inmaduro: no hay equivalente a LangGraph, los bindings de modelos de embedding son experimentales y la integración con `anthropic` o Ollama requiere implementar clientes desde cero. El costo de integración del stack AI en Go supera cualquier ventaja de performance.

### Python + otro framework (Django, aiohttp, Starlette puro)

FastAPI elegido sobre alternativas Python por: generación automática de OpenAPI, soporte nativo de Pydantic v2 para validación y esquemas, arquitectura async-first con Starlette como base, y madurez en producción para APIs REST. Django agrega ORM y admin que no necesitamos; aiohttp/Starlette son más low-level sin beneficio concreto.
