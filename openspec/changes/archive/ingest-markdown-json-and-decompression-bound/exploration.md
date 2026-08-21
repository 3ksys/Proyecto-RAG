# Exploración — `ingest-markdown-json-and-decompression-bound`

> Fase SDD: `sdd-explore`. Artifact store **hybrid**; espejo en Engram bajo
> `sdd/ingest-markdown-json-and-decompression-bound/explore` (obs. 1952).
> Toda afirmación sobre este repo está citada con `path:línea` y verificada contra
> la rama `dev` el 2026-08-14.

## Alcance decidido con el usuario

Agregar **Markdown** y **JSON** a la ingesta, y cerrar **RISK-002** (bound de
descompresión) en el mismo cambio.

**Por qué RISK-002 entra acá y no en XLSX/PPTX como estaba planeado.** Todas las
menciones previas lo difieren "al cambio de XLSX/PPTX, que ya toca la capa de
parsers" (`docs/architecture/estado-actual.md:631`,
`sources-debt-paydown/design.md:468`, `.../proposal.md:36`,
`source-duplicate-detection/proposal.md:57`). Esa redacción sugiere un riesgo
**futuro**. Es falso: **DOCX ya es OOXML** y está en producción hoy, así que el
vector está vivo. Adelantarlo es una desviación deliberada del plan registrado,
no un descuido.

## Estado actual — verificado

### El seam de formatos es limpio, y de dos piezas

| Pieza | Ubicación | Rol |
|---|---|---|
| `_REGISTRY` | `infrastructure/parsers/parser_factory.py:57` | **Única autoridad de membresía**: qué content_types existen |
| `_FORMAT_META` | `api/schemas/formats.py:24` | Única pieza hand-maintained: label + extensiones |
| Drift gate | `tests/unit/test_formats_contract.py` | Corre sobre el registry REAL; falla si una key nueva no tiene metadata |

**No hay allowlist duplicada.** `ManualConfig.content_type`
(`api/schemas/source_config.py:111`) es un `str` plano, no un `Literal`; cero
referencias a `content_type` en `domain/`.

### El frontend NO requiere cambios — confirmado, no asumido

Cero atributos `accept=` en todo `apps/frontend/`: el input es un
`<input type="file">` pelado (`components/molecules/SourceConfigFields.tsx:227-233`).
Tanto `deriveContentType()` (`components/organisms/CreateSourceForm.tsx:96-108`)
como el `<select>` de formato derivan del endpoint `/formats`, que a su vez deriva
del registry vivo. **Agregar un formato al registry lo propaga solo hasta la UI.**

### El chunker es agnóstico a la estructura

`application/services/chunking.py:143-144` hace split por whitespace y límites de
oración. No hay conciencia de markdown ni de JSON, ni planeada. Esto **condiciona
directamente** el tradeoff crudo-vs-stripeado de los dos formatos nuevos: el
chunker no se beneficia de estructura que no entiende.

### El saneo es universal — los parsers nuevos lo heredan gratis

`application/use_cases/ingest_document.py:251,279` llama `sanitize_text()` después
de **todo** `parser.parse()`, sin importar el parser. Los formatos nuevos quedan
cubiertos por `I-NUL-1` sin código adicional.

### RISK-002 — mecanismo confirmado y magnitud medida

El cap `upload_max_bytes = 26_214_400` (`api/settings.py:215`) lo aplica
`assert_within_limit()` (`application/services/upload_policy.py:151-161`) sobre el
stream **entrante** (`api/routers/sources.py:683,703`), o sea **bytes comprimidos**.

Grep repo-wide sobre `apps/backend/src/`: **cero** `ZipFile`, `infolist`,
`compress_size` o cualquier bound de descompresión.

**Punto de inyección: no existe.** Verificado contra la librería instalada, no
asumido — `.venv/Lib/site-packages/docx/opc/phys_pkg.py:79-83`:

```python
def blob_for(self, pack_uri):
    return self._zipf.read(pack_uri.membername)
```

`python-docx` llama `zipfile.ZipFile.read()` directo: sin hook, sin callback, sin
bound. La única forma de acotar sin reimplementar ni monkeypatchear la librería es
**pre-validar los bytes crudos con un pase propio de `zipfile`** antes de llamar
`docx.Document()`.

**Magnitud, medida en este repo (no estimada):**

```
comprimido: 49.9 KiB   expandido: 50 MiB   ratio: 1026x
=> un upload de 25 MiB (el cap actual) puede expandir a ~25 GiB
```

**`ZipInfo.file_size` es teatro, y hay que decirlo explícitamente.** Es un campo
del **header**, o sea dato controlado por el atacante. Peor: `ZipExtFile.read()`
no trunca en el tamaño declarado — descomprime el stream DEFLATE completo y recién
después chequea el CRC-32, así que para cuando una discrepancia sería detectable el
daño ya está hecho. Un bound que confíe en `file_size` **no protege nada**.

El único mecanismo robusto es una **lectura gobernada**: `.open(entry)` + lectura
por chunks (p. ej. 64 KiB) sumando los bytes **realmente producidos**, abortando en
el instante en que se cruza el cap — antes de materializar el payload.

### Markdown

No hay ninguna dependencia de markdown en producción. `markdown-it-py` aparece solo
como transitiva de `rich` (`uv.lock:3530-3536`), traída por herramientas del grupo
`dev` (`import-linter`, `instructor`, `ragas`); nunca la importa código de aplicación.

`TXTParser` (`infrastructure/parsers/txt_parser.py`) **nunca levanta** y siempre
devuelve un `str` decodificado. Como Markdown es texto plano UTF-8/Latin-1,
funcionaría sin modificación sobre bytes `.md`. La pregunta abierta es solo si
aliasear `text/markdown` al **mismo** `TXTParser` o construir un parser que
stripee formato.

### JSON

**No hay colisión de código, sí una falsa amistad conceptual.** El `SourceType` enum
(`domain/value_objects/enums.py:11-18`) es `GOOGLE_DRIVE, OPENPROJECT, TRANSCRIPT,
VIDEO, MANUAL`. Lo que la documentación llama "los 4 legacy JSON source types"
(`source_repository_port.py:41`, `source.py:34`, `source_repository.py:164`,
`ingest_document.py:227`) describe cómo se persiste el `config` de esos tipos como
`jsonb` opaco con `storage_key IS NULL` — **no** tiene nada que ver con subir un
archivo `.json` con `content_type=application/json`. Vale aclararlo en el proposal
para que nadie lea una colisión que no existe.

**Hoy un `.json` da 415**, camino exacto: `application/json` no está en el registry,
así que `api/routers/sources.py:751-752` levanta `HTTPException(415, ...)`.

**La linealización de JSON no tiene precedente en el repo.** Es la decisión de
diseño más grande del cambio.

### Tests existentes

`tests/unit/test_text_parsers.py` (factory + PDF/DOCX/TXT + test de frontera
hexagonal en `:389`), `test_parsers_do_not_sanitize_nul_themselves.py`,
`test_ingest_document_nul_sanitization.py`, `test_formats_contract.py` (el drift
gate), `test_formats_endpoint.py`.

Ningún test referencia hoy `application/json`, `text/markdown`, `.md` ni un bound de
descompresión: es terreno virgen.

## Áreas afectadas

- `infrastructure/parsers/parser_factory.py` — entradas nuevas en `_REGISTRY`.
- `api/schemas/formats.py` — entradas correspondientes en `_FORMAT_META` (lo exige el drift gate).
- `infrastructure/parsers/` — módulo(s) nuevos para JSON, y para Markdown si no se aliasea.
- `infrastructure/parsers/docx_parser.py` — el bound, envuelto antes de `docx.Document(...)`.
- Helper compartido del guard zip-bomb — ubicación por decidir; XLSX/PPTX lo van a reusar.
- `pyproject.toml` — solo si se elige una librería real de markdown. JSON no necesita nada (`json` es stdlib).
- `tests/unit/test_text_parsers.py`, `test_formats_contract.py` — casos nuevos.
- `docs/architecture/estado-actual.md:631` — la fila de RISK-002 al cerrarlo (docs, no bloqueante).
- **`apps/frontend/` — sin cambios** (confirmado arriba).

## Enfoques comparados

### A — Markdown

| # | Enfoque | Pros | Contras | Esf. |
|---|---|---|---|---|
| A1 | Aliasear `text/markdown` al `TXTParser` existente | Cero código y cero dependencia nueva; consistente con que PDF/DOCX tampoco preservan estructura | El markdown crudo (`#`, `**`, links, code fences) entra sin stripear al chunker | S |
| A2 | `MarkdownParser` dedicado que stripea formato | Texto más limpio para embeddings | Necesita dependencia nueva o un stripper a mano frágil (tablas, listas anidadas, HTML embebido); desproporcionado frente al precedente de parsers finos; la mejora de retrieval **no está verificada** (no hay eval) | M |
| A3 | `MarkdownParser` dedicado, idéntico en comportamiento a A1 | Punto de extensión para chunking markdown-aware futuro | Una clase que hoy no agrega nada | S |

### B — Linealización de JSON

| # | Enfoque | Pros | Contras | Esf. |
|---|---|---|---|---|
| B1 | Passthrough pretty-printed (`json.dumps(json.loads(raw), indent=2)`) | Barato; valida que sea JSON bien formado | Llaves y comillas contaminan el chunker; anidamiento profundo puede separar una clave de su valor entre chunks | S |
| B2 | Aplanado por key-path (`key.path: value` por línea, arrays indexados) | Mejor forma para retrieval; técnica estándar de JSON→RAG | Trabajo real de diseño (separadores, arrays de objetos); **necesita guard de profundidad**: `json.loads()` no tiene cap de anidamiento | M-L |
| B3 | Passthrough crudo, sin interpretar estructura | El más barato | Peor calidad de retrieval; deja el soporte JSON casi cosmético | S |

### C — Bound de descompresión (RISK-002)

| # | Enfoque | Veredicto | Esf. |
|---|---|---|---|
| C1 | Pre-validar con **lectura gobernada** antes de python-docx | **Único correcto** dado que no hay punto de inyección; directamente reusable por XLSX/PPTX. Costo: doble descompresión acotada en cada DOCX legítimo | M |
| C2 | Confiar en `ZipInfo.file_size` / ratio declarado | **Rechazar explícitamente** — teatro, por el mecanismo documentado arriba. Debe quedar escrito para que no se reconsidere en silencio más adelante | S (falsa seguridad) |
| C3 | Monkeypatch/subclase global de `zipfile.ZipFile` | Un solo choke point, pero frágil entre versiones de Python y más acoplamiento que un helper explícito | M-L |

**Ubicación del bound — sin decidir.** Junto a los parsers
(`infrastructure/parsers/`, al lado de `docx_parser.py`, reusable por OOXML futuros)
vs. función pura en `application/services/` al lado de `assert_within_limit()`.
Nota: `zipfile` es stdlib, no un SDK vendor, así que los contratos de import-linter
**no bloquean** ninguna de las dos ubicaciones — pero la segunda estira "policy pura"
para incluir descompresión real.

## Riesgos y decisiones que NO deben tomarse por inferencia

1. **Colisión de identificador `RISK-002`** — ya registrada, nunca resuelta.
   `openspec/changes/archive/sources-debt-paydown/reviews/verify.md:310-315` documenta
   que `RISK-002` denota **dos hallazgos distintos** entre artefactos archivados: uno de
   resiliencia ya FIXED (`ledger.json:50`) y el bound comprimido-vs-descomprimido
   DIFERIDO (`receipt.json:83`). Ese verify ya recomendó renombrarlo "en una lineage
   futura" y nunca se hizo.
2. **Desviación del plan registrado** — cerrar RISK-002 acá en vez de en XLSX/PPTX.
   Técnicamente sólido; hay que decirlo explícito para que no se lea como descuido.
3. **Linealización de JSON sin decidir** — el ítem de mayor blast radius del cambio.
4. **DoS por profundidad de anidamiento en JSON** — adyacente pero **distinto** de
   RISK-002; el bound de zip no lo cubre. Necesita llamada explícita de in/out of scope.
5. **Markdown crudo vs stripeado** — tradeoff de calidad no resoluble desde el código
   (al chunker le da igual; no hay eval).
6. **Ratio/cap numérico y ubicación del bound** — sin convención previa en el repo.
   Los únicos precedentes son caps de bytes planos (`upload_max_bytes`,
   `_MAX_NAME_LENGTH = 200` en `upload_policy.py:45`); **cero** precedente de ratio.

## Listo para proposal

Sí en contenido: la superficie de código está mapeada. Antes o durante el proposal
necesitan decisión explícita del usuario: la linealización de JSON, el tratamiento de
Markdown, el scope del DoS por profundidad, y el identificador de RISK-002.
