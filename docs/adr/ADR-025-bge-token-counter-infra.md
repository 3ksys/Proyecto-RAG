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
- **Actualizado (sources-debt-paydown C2, design.md D9 — hecho, ya no aspiración).** La imagen de producción NO depende de red en runtime: el `Dockerfile` descarga `tokenizer.json` en el **stage builder**, en **build time**, pineado por un hash de revisión de 40 caracteres (inmutable — un commit futuro en `main` no puede cambiar qué bytes resuelve la URL) y verificado con `--checksum=sha256:...` (prueba que los bytes que llegaron son los esperados), hacia `/opt/tokenizers/bge-m3/tokenizer.json`; el stage runtime lo copia con un único `COPY --from=builder` (una sola capa, neutral de arquitectura — sirve tanto amd64 como arm64 sin duplicar peso). La variable `KB_BGE_TOKENIZER_PATH` se resuelve en el composition root (`worker_settings.py`) y hace que `BgeTokenCounter` cargue el archivo vía `Tokenizer.from_file`, sin ninguna petición saliente al Hub. En desarrollo local y en la suite de tests, `KB_BGE_TOKENIZER_PATH` no está seteada, así que se mantiene el comportamiento previo sin cambios: `Tokenizer.from_pretrained("BAAI/bge-m3")` descarga y cachea desde HuggingFace Hub la primera vez (`~/.cache/huggingface/hub` o `HF_HOME`). El log de arranque "You are sending unauthenticated requests to the HF Hub" es **esperado** en ese camino de dev/test — nunca aparece en la imagen de producción, donde no se hace ninguna petición de ese tipo. No se optó por pre-poblar el caché de `from_pretrained` vía `HF_HOME`: depende del layout interno (no documentado) del caché de `hf-hub`, y un cambio de layout en una futura versión de `tokenizers` reintroduciría el fetch en runtime silenciosamente — el mismo modo en que falló la aspiración original de este ADR.

## Alternativas descartadas

- **`transformers`**: ~GB de dependencias para solo tokenizar. `tokenizers` standalone hace el trabajo con footprint mínimo.
- **`tiktoken`**: es el tokenizer de OpenAI, NO el de BGE-m3 — daría conteos incorrectos.
- **`BgeTokenCounter` en `application/services/`**: importaría `tokenizers` en la capa de aplicación, rompiendo el contrato hexagonal "Domain is pure". La implementación va en infra; solo el Protocol vive en application.
- **Mantener `CharTokenCounter` en B4**: el proxy de chars subestima/sobreestima el conteo BPE real (ES+EN, términos técnicos), arriesgando chunks que exceden el límite del modelo.
