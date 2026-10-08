# Delta for text-parsers

Base: `openspec/specs/text-parsers/spec.md`. Fuente: brief del orquestador del 2026-10-08 (carril
Chico, solo el parser del backend). Cierra `SCOPED-001` de
`openspec/changes/archive/2026-10-08-extraccion-pdf-letras-separadas/reviews/ledger.md`.

**Evidencia medida en dev (2026-10-08), sobre los archivos reales, letras enmascaradas como `x`:**
después de la reingesta, 14 de 76 sources siguen `STILL_SPACED` y las 14 tienen exactamente una
línea residual, la cabecera de fecha de la plantilla: `x x x x x :  x x x x x x  2 0 2 6`. Son 16
tokens, 11 de una letra: con la regla vigente (tokens de una letra **alfabética** / todos) da
11/16 = 0,6875 ≤ 0,7, así que el parser no la re-une. Pero el chunk conserva la corrida de 6 letras
sueltas de la segunda palabra (el `:` corta la corrida de la primera), y el predicado de corrida de
la reingesta (más de 5 seguidas) la sigue viendo: `STILL_SPACED` en cada corrida.

**Cambio de regla:** el predicado pasa a ser la **unión** de dos reglas, ambas sobre líneas de más
de 5 tokens. La **regla alfabética** es la vigente, entera: tokens de una letra alfabética / todos
> 0,7. La **regla de un carácter** es nueva: tokens de **un carácter** (letra, dígito o puntuación)
/ todos > 0,7 Y más de 5 tokens de una letra (el piso impide re-unir una fila solo de dígitos o de
puntuación). La re-unión no cambia. Sobre la cabecera real: 16/16 y 11 letras → `xxxxx: xxxxxx 2026`,
sin corrida.

**Qué se conserva:** todo lo que la regla vigente re-une se sigue re-uniendo, porque es una de las
dos ramas de la unión. La regla de un carácter sola no alcanzaba: los rótulos de exactamente 5 letras
(`F e c h a :`, `F i r m a :`, `T o t a l :  $1.500`) dejaban de re-unirse, y la corrida de la
reingesta (más de 5 letras seguidas) nunca los ve, así que la regresión era silenciosa
(`RELIABILITY-001` del review de este cambio).

**Costo aceptado de la regla de un carácter:** además de las líneas letra-espaciadas con dígitos,
re-une líneas que **no** están letra-espaciadas y que la regla vigente deja intactas: secuencias de
tokens de un carácter alternados, con más de 5 letras y proporción alfabética ≤ 0,7. Esas líneas
pierden sus espacios y se indexan fusionadas: una clave de respuestas `1 A 2 B 3 C 4 D 5 E 6 F` →
`1A2B3C4D5E6F`, una fórmula espaciada `x = a + b - c * d / e ^ f` → `x=a+b-c*d/e^f`, una
enumeración `a ) b ) c ) d ) e ) f )` → `a)b)c)d)e)f)`. Es una pérdida real de legibilidad para esas
líneas (`RELIABILITY-002`), aceptada a cambio de re-unir las líneas letra-espaciadas con dígitos.

**Fuera de alcance:** el predicado de corrida de la reingesta (`has_letter_spaced_run`) no cambia;
el delta solo agrega el escenario que prueba que la línea re-unida ya no lo dispara.

## MODIFIED Requirements

### Requirement: pdf-parser

`PDFParser` MUST extraer texto de archivos PDF con texto embebido usando `pypdf`. MUST retornar el texto concatenado de todas las páginas, separado por saltos de línea. Si el PDF no tiene texto extraíble, MUST retornar `""` (no lanzar excepción). Si el PDF está corrupto o no es un PDF válido, MUST lanzar `ParseError`.

Sobre el texto de cada página, `PDFParser` MUST re-unir las líneas **letra-espaciadas** y MUST dejar byte-idéntica toda otra línea:

| Término | Definición normativa |
|---|---|
| token | segmento no vacío de la línea al partir por espacios (U+0020) |
| token de un carácter | token de longitud 1, sea letra, dígito o puntuación (`ó`, `9`, `%`, `:` cuentan) |
| token de una letra | token de un carácter cuyo carácter es alfabético Unicode (`ó` cuenta; `9`, `%`, `-` NO) |
| regla alfabética | (tokens de una letra / **todos** los tokens) **> 0,7** — la regla anterior, entera |
| regla de un carácter | (tokens de un carácter / **todos** los tokens) **> 0,7** Y cantidad de tokens de una letra **> 5** |
| línea letra-espaciada | cantidad de tokens **> 5** Y (regla alfabética **O** regla de un carácter) |
| re-unión | la línea se parte por corridas de 2+ espacios; dentro de cada segmento se eliminan los espacios simples; los segmentos se unen con UN espacio |

Los tres umbrales MUST ser constantes con nombre. El predicado "línea letra-espaciada" MUST tener una única definición, reutilizada por la capability `pdf-letter-spaced-reingest`. Límites conocidos y aceptados: (1) dos títulos adyacentes separados por un solo espacio se fusionan (1 de 257 tokens en el PDF real); (2) por la regla de un carácter, una línea de tokens de un carácter alternados con más de 5 letras y proporción alfabética ≤ 0,7, que NO está letra-espaciada, se fusiona: una enumeración `a ) b ) c ) d ) e ) f )` → `a)b)c)d)e)f)`, una clave de respuestas `1 A 2 B 3 C 4 D 5 E 6 F` → `1A2B3C4D5E6F`, una fórmula espaciada `x = a + b - c * d / e ^ f` → `x=a+b-c*d/e^f`; todo lo que re-une la regla alfabética se conserva; (3) una línea cuya proporción de tokens de un carácter es ≤ 0,7 pero que contiene **más de 5 tokens de una letra seguidos** —un rótulo letra-espaciado seguido de palabras normales en la misma línea, p. ej. `N o m b r e  Juan Pérez Gómez` (9 tokens, 6 de un carácter: 0,67)— no se re-une, y la reingesta la sigue viendo como corrida (`STILL_SPACED`); el remedio es `--exclude-source-id`.
(Previously: el predicado era solo la regla alfabética —hoy una de las dos ramas de la unión—, con dígitos y puntuación solo en el denominador; una línea letra-espaciada con dígitos o puntuación —`T e l é f o n o :  5 5 1 2 3 4 5 6 7 8`, 0,42; la cabecera de fecha, 0,6875— quedaba sin re-unir.)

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
- **THEN** la línea es byte-idéntica (proporción de un carácter 4/11 ≤ 0,7)
- _Verificación pytest:_ `test_rejoin_leaves_normal_spanish_line_with_single_letter_words_untouched`

#### Scenario: prosa sana con proporción baja queda intacta

- **GIVEN** una línea de prosa de 8 tokens con uno solo de un carácter (0,125, el orden de la proporción medida en el PDF sano)
- **WHEN** se aplica la re-unión
- **THEN** la línea es byte-idéntica
- _Verificación pytest:_ `test_rejoin_leaves_healthy_prose_with_low_single_character_ratio_untouched`

#### Scenario: el umbral de proporción es estricto

- **GIVEN** una línea de 10 tokens con exactamente 7 de una letra (y 7 de un carácter: 0,7 en las dos reglas)
- **WHEN** se aplica la re-unión
- **THEN** la línea es byte-idéntica
- _Verificación pytest:_ `test_rejoin_ratio_threshold_is_strict`

#### Scenario: el piso de tokens es estricto

- **GIVEN** `a b c d e` (5 tokens, 5 letras) y `a b c d e :` (6 tokens, 5 letras: 0,83); con 5 letras solo la regla alfabética puede decidirlas
- **WHEN** se aplica la re-unión
- **THEN** la primera es byte-idéntica; la segunda produce `abcde:`, y `a b c d e f` produce `abcdef`
- _Verificación pytest:_ `test_rejoin_token_floor_is_strict_for_lines_with_five_letters`

#### Scenario: los rótulos de 5 letras que re-une la regla alfabética se conservan

- **GIVEN** `F e c h a :`, `F i r m a :` (6 tokens, 5 letras: 0,83) y `T o t a l :  $1.500` (7 tokens, 5 letras: 0,71)
- **WHEN** se aplica la re-unión
- **THEN** producen `Fecha:`, `Firma:` y `Total: $1.500` (la regla de un carácter sola los dejaba sin re-unir)
- _Verificación pytest:_ `test_rejoin_keeps_rejoining_five_letter_labels_of_the_alphabetic_ratio_rule`

#### Scenario: página mixta — solo cambian las líneas letra-espaciadas

- **GIVEN** una página con una línea normal, una letra-espaciada y otra normal
- **WHEN** se aplica la re-unión
- **THEN** solo la letra-espaciada cambia; saltos de línea y demás líneas byte-idénticos
- _Verificación pytest:_ `test_rejoin_changes_only_letter_spaced_lines_in_mixed_page`

#### Scenario: dígitos y puntuación cuentan como tokens de un carácter

- **GIVEN** `R e s u l t a d o  9 9 %` (12/12 de un carácter, 9 letras), la cabecera de fecha `F e c h a :  A g o s t o  2 0 2 6` (16/16, 11 letras; con la regla anterior 0,6875) y `T e l é f o n o :  5 5 1 2 3 4 5 6 7 8` (19/19, 8 letras; con la regla anterior 0,42)
- **WHEN** se aplica la re-unión
- **THEN** producen `Resultado 99%`, `Fecha: Agosto 2026` (el `:` queda pegado a la palabra) y `Teléfono: 5512345678`
- _Verificación pytest:_ `test_rejoin_counts_digits_and_punctuation_as_single_characters`

#### Scenario: una línea de un carácter sin más de 5 letras ni proporción alfabética > 0,7 queda intacta

- **GIVEN** la fila de tabla solo de dígitos `1 2 3 4 5 6 7 8`, la enumeración `a ) b ) c ) d ) e )` (10/10 de un carácter, 5 letras, alfabética 0,5) y `a b c d e 1 2 %` (8/8, 5 letras, alfabética 0,625)
- **WHEN** se aplica la re-unión
- **THEN** las tres son byte-idénticas; con 6 letras, `a ) b ) c ) d ) e ) f )` produce `a)b)c)d)e)f)` (el piso de letras es estricto)
- _Verificación pytest:_ `test_rejoin_requires_more_than_five_single_letters`

#### Scenario: la cabecera de fecha re-unida ya no dispara la corrida de la reingesta

- **GIVEN** la cabecera de fecha `F e c h a :  A g o s t o  2 0 2 6`, que `has_letter_spaced_run` (capability `pdf-letter-spaced-reingest`, sin cambios) marca como corrida
- **WHEN** se le aplica `rejoin_letter_spaced_lines`
- **THEN** `has_letter_spaced_run` sobre el resultado es falso: la source converge a `OK` en la siguiente corrida
- _Verificación pytest:_ `test_rejoined_date_header_no_longer_has_a_letter_spaced_run`

#### Scenario: idempotencia

- **GIVEN** la página mixta del escenario anterior
- **WHEN** se aplica la re-unión dos veces
- **THEN** el resultado es igual a aplicarla una vez
- _Verificación pytest:_ `test_rejoin_is_idempotent`
