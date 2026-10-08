# Delta para text-parsers — `extraccion-pdf-letras-separadas`

Causa medida (Engram #3099): pypdf 6.13.0 `extract_text()` sobre plantillas Canva emite líneas
"letra-espaciadas" — letras separadas por UN espacio, palabras por DOS o más. Los límites de
palabra son recuperables. `extraction_mode="layout"` devuelve texto VACÍO en ese PDF y queda
descartado. El arreglo vive en el parser: `text-sanitization` prohíbe alterar caracteres que no
sean NUL y NO se toca.

## MODIFIED Requirements

### Requirement: pdf-parser

`PDFParser` MUST extraer texto de archivos PDF con texto embebido usando `pypdf`. MUST retornar el texto concatenado de todas las páginas, separado por saltos de línea. Si el PDF no tiene texto extraíble, MUST retornar `""` (no lanzar excepción). Si el PDF está corrupto o no es un PDF válido, MUST lanzar `ParseError`.

Sobre el texto de cada página, `PDFParser` MUST re-unir las líneas **letra-espaciadas** y MUST dejar byte-idéntica toda otra línea:

| Término | Definición normativa |
|---|---|
| token | segmento no vacío de la línea al partir por espacios (U+0020) |
| token de una letra | token de longitud 1 cuyo carácter es alfabético Unicode (`ó` cuenta; `9`, `%`, `-` NO) |
| línea letra-espaciada | cantidad de tokens **> 5** Y (tokens de una letra / **todos** los tokens) **> 0,7**. Dígitos y puntuación cuentan en el denominador, nunca en el numerador |
| re-unión | la línea se parte por corridas de 2+ espacios; dentro de cada segmento se eliminan los espacios simples; los segmentos se unen con UN espacio |

Ambos umbrales MUST ser constantes con nombre. El predicado "línea letra-espaciada" MUST tener una única definición, reutilizada por la capability `pdf-letter-spaced-reingest`. Límite conocido y aceptado: dos títulos adyacentes separados por un solo espacio se fusionan (1 de 257 tokens en el PDF real).
(Previously: el texto de `extract_text()` se devolvía sin transformación.)

#### Scenario: PDFParser extrae texto de PDF con contenido

- **GIVEN** `sample.pdf` (fixture con texto conocido en 3 párrafos)
- **WHEN** `pdf_parser.parse(data=open("sample.pdf", "rb").read())`
- **THEN** retorna un string no vacío que contiene el texto de los párrafos
- _Verificación pytest:_ `test_pdf_parser_returns_text_from_sample_pdf` — assert `len(text) > 0`; assert texto conocido presente

#### Scenario: PDFParser retorna string vacío para PDF sin texto

- **GIVEN** `sample_no_text.pdf` (fixture imagen escaneada)
- **WHEN** `pdf_parser.parse(data=...)`
- **THEN** retorna `""` (sin lanzar excepción)
- _Verificación pytest:_ `test_pdf_parser_returns_empty_string_for_scanned_pdf`

#### Scenario: PDFParser lanza ParseError para bytes inválidos

- **GIVEN** `data = b"not a pdf at all"`
- **WHEN** `pdf_parser.parse(data=data)`
- **THEN** se lanza `ParseError` con mensaje que menciona el tipo de documento
- _Verificación pytest:_ `test_pdf_parser_raises_parse_error_for_invalid_bytes`

#### Scenario: PDF letra-espaciado se re-une conservando los límites de palabra

- **GIVEN** un PDF sintético construido en memoria en el test (nunca un PDF real de usuario) cuya extracción con pypdf produce `y  r e a l i z o  e l  a n a l i s i s` — verificado por extracción, y RED contra el código sin el arreglo
- **WHEN** `pdf_parser.parse(raw)`
- **THEN** el texto contiene `y realizo el analisis`
- _Verificación pytest:_ `test_pdf_parser_rejoins_letter_spaced_line_keeping_word_boundaries`

#### Scenario: letras acentuadas cuentan como letras

- **GIVEN** la línea `y  r e a l i z ó  e l  a n á l i s i s`
- **WHEN** se aplica la re-unión
- **THEN** produce `y realizó el análisis`
- _Verificación pytest:_ `test_rejoin_counts_accented_letters_as_letters`

#### Scenario: línea normal con palabras de una letra queda intacta

- **GIVEN** la línea `Juan y a veces Ana o Luis van a la oficina`
- **WHEN** se aplica la re-unión
- **THEN** la línea es byte-idéntica (ratio de una letra ≤ 0,7)
- _Verificación pytest:_ `test_rejoin_leaves_normal_spanish_line_with_single_letter_words_untouched`

#### Scenario: los umbrales son estrictos

- **GIVEN** `a b c d e` (5 tokens) y una línea de 10 tokens con exactamente 7 de una letra
- **WHEN** se aplica la re-unión
- **THEN** ambas quedan intactas; `a b c d e f` (6 tokens) produce `abcdef`
- _Verificación pytest:_ `test_rejoin_thresholds_are_strict`

#### Scenario: página mixta — solo cambian las líneas letra-espaciadas

- **GIVEN** una página con una línea normal, una letra-espaciada y otra normal
- **WHEN** se aplica la re-unión
- **THEN** solo la letra-espaciada cambia; saltos de línea y demás líneas byte-idénticos
- _Verificación pytest:_ `test_rejoin_changes_only_letter_spaced_lines_in_mixed_page`

#### Scenario: dígitos y puntuación dentro de una línea letra-espaciada

- **GIVEN** `R e s u l t a d o  9 9 %` (12 tokens, 9 de una letra: 0,75)
- **WHEN** se aplica la re-unión
- **THEN** produce `Resultado 99%`
- _Verificación pytest:_ `test_rejoin_counts_digits_and_punctuation_in_denominator_only`

#### Scenario: idempotencia

- **GIVEN** la página mixta del escenario anterior
- **WHEN** se aplica la re-unión dos veces
- **THEN** el resultado es igual a aplicarla una vez
- _Verificación pytest:_ `test_rejoin_is_idempotent`
