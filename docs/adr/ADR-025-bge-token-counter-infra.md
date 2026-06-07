# ADR-025 — `BgeTokenCounter` (tokenizer real de BGE-m3) en infraestructura

| Campo | Valor |
|-------|-------|
| ID | ADR-025 |
| Fecha | 2026-06-06 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

El `ChunkingService` de B3 trocea a "512 tokens" usando un proxy (`CharTokenCounter`, ~4 chars/token) — una aproximación que diverge del tokenizer real de BGE-m3. Como los chunks pasan por el modelo de embeddings (B4), el límite de 512 tokens solo es correcto si se mide con **el tokenizer real del modelo**. El servicio ya fue diseñado en B3 para inyectar el contador (`TokenCounter` Protocol, decisión G4). La librería `tokenizers` (HuggingFace) es un **vendor SDK**.

## Decisión

- **`BgeTokenCounter`** que implementa el Protocol `TokenCounter`, usando la librería **`tokenizers`** (standalone, Rust-backed — NO `transformers`, que es pesada), cargando el tokenizer de `BAAI/bge-m3` **una sola vez** en `__init__`.
- **Vive en `infrastructure/tokenizers/`**, NO en `application`. `tokenizers` es un vendor SDK que el contrato hexagonal `import-linter` confina a infraestructura; el Protocol `TokenCounter` y el `CharTokenCounter` quedan **puros** en `application/services/chunking.py`.
- Se **inyecta** en el `ChunkingService` desde el composition root del worker (`_worker_startup`, carga única en `ctx` — no por job). El **default sigue siendo `CharTokenCounter`** → regresión de B3 intacta (los tests que no inyectan el counter no cambian).

## Consecuencias

- El chunking respeta el límite **real** de tokens de BGE-m3 → los chunks no exceden la ventana del modelo de embeddings.
- `tokenizers` queda confinado a infra (lint 3/3); `application` se mantiene puro (sin excepción al contrato hexagonal).
- El tokenizer se descarga de HuggingFace Hub la primera vez (cacheado); en CI/imagen conviene pre-poblar `HF_HOME` para no depender de red en runtime.

## Alternativas descartadas

- **`transformers`**: ~GB de dependencias para solo tokenizar. `tokenizers` standalone hace el trabajo con footprint mínimo.
- **`tiktoken`**: es el tokenizer de OpenAI, NO el de BGE-m3 — daría conteos incorrectos.
- **`BgeTokenCounter` en `application/services/`**: importaría `tokenizers` en la capa de aplicación, rompiendo el contrato hexagonal "Domain is pure". La implementación va en infra; solo el Protocol vive en application.
- **Mantener `CharTokenCounter` en B4**: el proxy de chars subestima/sobreestima el conteo BPE real (ES+EN, términos técnicos), arriesgando chunks que exceden el límite del modelo.
