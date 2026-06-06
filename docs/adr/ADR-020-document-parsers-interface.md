# ADR-020 — Parsers de documentos: interfaz `Parser` por formato + `ParserFactory`

| Campo | Valor |
|-------|-------|
| ID | ADR-020 |
| Fecha | 2026-06-06 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

El worker de ingesta (B3.7) debe convertir bytes de documentos heterogéneos (PDF, DOCX, TXT) en
**texto limpio** para chunkear. Cada formato necesita una librería distinta (`pypdf`,
`python-docx`, detección de encoding para texto plano). Dos restricciones:

1. **Regla hexagonal (ADR-001):** el dominio y la aplicación NO pueden conocer `pypdf`/`python-docx`.
   Esas libs son detalles de infraestructura — el `import-linter` las prohíbe fuera de los adapters.
2. **Selección en runtime:** el worker recibe el `content_type` de la fuente y debe resolver el
   parser correcto sin un `if/elif` gigante esparcido por el pipeline.

## Decisión

### Interfaz `Parser` (puerto de infraestructura)

```python
# infrastructure/parsers/base.py
class Parser(abc.ABC):
    @abc.abstractmethod
    def parse(self, raw: bytes) -> str: ...   # bytes -> texto limpio
```

Implementaciones, una por formato, en `infrastructure/parsers/`:

| Formato | content_type | Librería | Nota |
|---------|--------------|----------|------|
| PDF | `application/pdf` | `pypdf` (`PdfReader`, concatena páginas) | puro Python, liviano |
| DOCX | `application/vnd.openxmlformats-officedocument.wordprocessingml.document` | `python-docx` (concatena párrafos) | estándar de facto |
| TXT | `text/plain` | `charset-normalizer` (detecta encoding) + decode nativo | tolera Latin-1/UTF-8 |

### `ParserFactory` — selección por `content_type` (NO por extensión)

Un mapa `content_type -> Parser`. El worker resuelve el parser por el `content_type` de la
`Source`/objeto, no por la extensión del filename (que puede mentir o faltar).

### Manejo de error (R5) — nunca crashea el worker

- `content_type` no soportado → `UnsupportedFormatError` → `Source` `failed` con motivo claro.
- PDF/imagen sin texto extraíble → el parser devuelve `""` → el worker marca `failed`
  (`"No text extracted from document"`) y **no** crea chunks vacíos.
- DOCX/PDF corrupto → excepción del parser → capturada por el worker → `failed` + dead-letter
  (ADR-019). El proceso del worker sigue vivo para los demás jobs.

### Barrier de vendor (import-linter)

`pypdf`, `docx` (python-docx) y `charset_normalizer` están en `forbidden_modules` del contrato
"Only adapters touch infrastructure SDKs". Sólo los archivos bajo `infrastructure/parsers/` los
importan.

## Consecuencias

- **Agregar un formato es localizado:** un `Parser` nuevo + una entrada en la factory. El use
  case y el dominio no cambian (Open/Closed).
- **Testeable por formato:** cada parser se prueba aislado con un fixture real (PDF/DOCX/TXT
  reales en `tests/fixtures/`, no mocks de string).
- **El dominio nunca ve las libs de parsing** — la regla hexagonal se mantiene verificada por el
  linter.
- **Deuda documentada (no bloqueante):**
  - `DOCXParser` concatena párrafos pero **no extrae tablas** — un DOCX con contenido tabular
    pierde esas celdas. Decidir si entra en scope (B4) o se quita la expectativa.
  - La selección por `content_type` confía en que el `content_type` declarado sea correcto (no
    hace sniffing de magic bytes). Un `content_type` mentiroso → parser equivocado → `failed`.
  - PDFs con tablas/columnas complejas pueden dar texto degradado con `pypdf` — `pdfplumber`
    queda reservado para ese caso si aparece.

## Alternativas descartadas

### Selección por extensión de archivo

Frágil: la extensión puede mentir, y no siempre hay filename (fuentes sincronizadas). El
`content_type` es el contrato real del objeto en storage. Rechazado.

### Una función con `if content_type == ... elif ...`

Viola Open/Closed y mezcla la lógica de todos los formatos en un punto; difícil de testear
aislado. La interfaz `Parser` + factory separa responsabilidades y permite tests por parser.

### Librerías "todo en uno" (`unstructured`, `textract`, `pdfplumber` para todo)

Más pesadas, más dependencias transitivas, y overkill para el caso común de B3. `pypdf` +
`python-docx` cubren PDF/DOCX simples con footprint mínimo; `pdfplumber` queda reservado.

### OCR (Tesseract) para PDFs escaneados

Fuera de scope de B3. Un PDF sin texto extraíble se marca `failed` con motivo claro; el OCR es
una decisión futura (B4+) con su propio ADR si se adopta.
