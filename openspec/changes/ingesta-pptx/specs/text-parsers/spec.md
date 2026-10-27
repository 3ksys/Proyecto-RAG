# Delta for text-parsers

Base: `openspec/specs/text-parsers/spec.md`. Carril **Medio** (capability nueva de ingesta, sin
migración, sin auth/RLS): spec + tasks, sin `proposal` ni `design`.

**Problema.** Un `.pptx` subido por Área se rechaza con 415 (el MIME no está en el registro) y uno
que llega por Google Drive termina en `parse_failed` en el worker: el registro de parsers no conoce
`application/vnd.openxmlformats-officedocument.presentationml.presentation`. Era el ítem I-01 de
`docs/planning/pendientes.md` ("Next on the roadmap: PPTX, then OCR" en `parser_factory.py`).

**Decisión.** Extractor escrito a mano con `zipfile` + `defusedxml` (ya es dependencia directa); no
se agrega `python-pptx` ni ninguna otra dependencia. Solo se registra el MIME de `.pptx`; `.pptm`,
`.ppsx`, `.potx` y el `.ppt` binario siguen sin soporte. La proyección sigue la convención C1 de
XLSX/CSV (cada línea se autodescribe porque `ChunkingService` tokeniza con `text.split()` y pierde
los saltos de línea). El acotamiento tiene tres capas, como XLSX: el bound de descompresión OOXML
existente sin cambios, un lector gobernado por parte XML y un presupuesto de proyección.

## ADDED Requirements

### Requirement: pptx-parser

`PPTXParser` MUST parsear `application/vnd.openxmlformats-officedocument.presentationml.presentation`
sin ninguna biblioteca de PowerPoint: solo `zipfile` y `defusedxml`, y TODA lectura de XML del
paquete MUST pasar por `defusedxml` con DTD prohibido.

El orden de las diapositivas MUST salir de `p:sldIdLst` de `ppt/presentation.xml`, resolviendo cada
`r:id` contra `ppt/_rels/presentation.xml.rels` (rutas relativas resueltas contra el directorio de la
parte de origen, rutas absolutas contra la raíz del paquete). El nombre de archivo de una parte MUST
NOT usarse para ordenar. El número de diapositiva es la posición 1-based en `sldIdLst`. Las notas del
orador MUST leerse desde las relaciones de cada diapositiva, tipo `.../notesSlide`.

Una relación con `TargetMode="External"` MUST NOT seguirse nunca: si es la de una diapositiva, el
parseo falla con `ParseError`; si es de notas o un hipervínculo, se ignora. Un destino que resuelve
fuera de la raíz del paquete MUST fallar con `ParseError`. El parser MUST NOT abrir medios, objetos
OLE incrustados (`ppt/embeddings/`), `vbaProject.bin` ni partes de gráficos.

Las diapositivas ocultas (`show="0"`) MUST incluirse: su contenido sigue siendo conocimiento del
cliente aunque no se proyecte en la presentación.

Proyección, en orden de documento de `p:spTree`, recorriendo `p:grpSp` (y el primer `mc:Choice` de
un `mc:AlternateContent`):

- Una línea por diapositiva con texto: `Diapositiva {n} | Título: {título} | {texto} | {texto}.` El
  título es el primer placeholder `title` o `ctrTitle` con texto y va primero; cada párrafo no vacío
  de los demás cuadros de texto es un segmento. Los placeholders `sldNum`, `dt`, `ftr` y `hdr` de la
  diapositiva se omiten.
- Una línea por fila no vacía de cada `a:tbl`: `Diapositiva {n} | Tabla: {c1} | {c2} | {c3}.`
- Una línea de notas: `Diapositiva {n} | Notas: {párrafo} | {párrafo}.`, tomada SOLO del
  placeholder `body` de la parte de notas (nunca de la imagen de la diapositiva, el número, la fecha,
  el encabezado ni el pie).
- Cada línea MUST terminar en un carácter de fin de oración: se agrega `.` salvo que ya termine en
  `.`, `!` o `?`.

Una presentación sin texto extraíble MUST devolver `""` — el mismo contrato que DOCX y XLSX — para que
el worker la lleve al camino existente `no_text_extracted`. Bytes que no son un PPTX válido (zip
corrupto, parte faltante, XML mal formado, DTD o entidad) MUST producir `ParseError`, que es la única
excepción que `parse()` puede lanzar.

#### Scenario: título y cuerpo se proyectan en una línea autodescriptiva por diapositiva

- GIVEN una presentación de dos diapositivas con título y cuadros de texto
- WHEN `PPTXParser.parse()` corre
- THEN cada diapositiva produce `Diapositiva {n} | Título: ... | ... .`
- _Verificación pytest:_ `test_pptx_title_and_body_render_as_one_self_describing_line_per_slide`

#### Scenario: el placeholder ctrTitle cuenta como título

- GIVEN una portada cuyo título es un placeholder `ctrTitle`
- WHEN se parsea
- THEN la línea lo rotula `Título:`
- _Verificación pytest:_ `test_pptx_ctrtitle_placeholder_counts_as_title`

#### Scenario: una línea que ya termina en signo de fin de oración no recibe otro punto

- GIVEN un cuadro de texto que termina en `?`
- WHEN se parsea
- THEN la línea termina en `?`, sin `.` agregado
- _Verificación pytest:_ `test_pptx_line_already_ending_in_sentence_punctuation_gets_no_extra_period`

#### Scenario: el orden sale de sldIdLst y no de los nombres de archivo

- GIVEN tres diapositivas guardadas como `slide1..3.xml` cuyo `sldIdLst` las lista en orden 3, 1, 2
- WHEN se parsea
- THEN las líneas salen en el orden de `sldIdLst`, numeradas por su posición en él
- _Verificación pytest:_ `test_pptx_slides_follow_sldidlst_order_not_file_names`

#### Scenario: un nombre de archivo engañoso no altera el orden

- GIVEN la parte llamada `slide1.xml` es la SEGUNDA en `sldIdLst`
- WHEN se parsea
- THEN su contenido sale como `Diapositiva 2`
- _Verificación pytest:_ `test_pptx_slide_order_ignores_misleading_part_file_names`

#### Scenario: las formas agrupadas se extraen en orden de documento

- GIVEN una diapositiva con un grupo que anida otro grupo entre dos cuadros de texto
- WHEN se parsea
- THEN el texto de los grupos aparece entre los dos cuadros, en orden de documento
- _Verificación pytest:_ `test_pptx_grouped_shapes_are_extracted_in_document_order`

#### Scenario: una tabla produce una línea por fila con las celdas separadas

- GIVEN una tabla de tres filas, la última vacía
- WHEN se parsea
- THEN salen dos líneas `Diapositiva {n} | Tabla: c1 | c2 | c3.` y la fila vacía no produce línea
- _Verificación pytest:_ `test_pptx_table_renders_one_line_per_row_with_cells_joined`

#### Scenario: las notas salen solo del placeholder body

- GIVEN una parte de notas con imagen de diapositiva, cuerpo de dos párrafos y número de diapositiva
- WHEN se parsea
- THEN la línea `Notas:` lleva los dos párrafos y nunca el número
- _Verificación pytest:_ `test_pptx_speaker_notes_render_from_body_placeholder_only`

#### Scenario: una diapositiva oculta se incluye

- GIVEN una diapositiva con `show="0"`
- WHEN se parsea
- THEN su contenido aparece con su número de posición
- _Verificación pytest:_ `test_pptx_hidden_slide_is_included`

#### Scenario: los placeholders de número, fecha y pie se omiten

- GIVEN una diapositiva con placeholders `sldNum`, `dt` y `ftr` con texto, y un `body`
- WHEN se parsea
- THEN solo el título y el `body` llegan a la salida
- _Verificación pytest:_ `test_pptx_slide_number_date_and_footer_placeholders_are_skipped`

#### Scenario: imágenes e hipervínculos externos se ignoran sin error

- GIVEN una diapositiva con una imagen y una relación de hipervínculo externa
- WHEN se parsea
- THEN el parseo termina bien y la salida solo tiene el título
- _Verificación pytest:_ `test_pptx_pictures_and_external_hyperlinks_are_ignored_without_error`

#### Scenario: una presentación sin texto devuelve cadena vacía

- GIVEN una presentación cuyas diapositivas solo tienen una imagen y un cuadro vacío
- WHEN se parsea
- THEN el resultado es `""` y el worker la lleva a `no_text_extracted`
- _Verificación pytest:_ `test_pptx_empty_deck_returns_empty_string_for_no_text_extracted`

#### Scenario: bytes corruptos lanzan ParseError

- GIVEN bytes que no son un zip
- WHEN se parsean
- THEN se lanza `ParseError`
- _Verificación pytest:_ `test_pptx_corrupt_bytes_raise_parse_error`

#### Scenario: un zip sin ppt/presentation.xml lanza ParseError

- GIVEN un zip válido que no es una presentación
- WHEN se parsea
- THEN se lanza `ParseError` nombrando `ppt/presentation.xml`
- _Verificación pytest:_ `test_pptx_zip_without_presentation_part_raises_parse_error`

#### Scenario: XML mal formado en una diapositiva lanza ParseError

- GIVEN una diapositiva con XML sin cerrar
- WHEN se parsea
- THEN se lanza `ParseError` ("Invalid or corrupt PPTX")
- _Verificación pytest:_ `test_pptx_malformed_slide_xml_raises_parse_error`

#### Scenario: la puntuación terminal permite cortar chunks en el borde de una línea

- GIVEN una presentación de 60 diapositivas
- WHEN su texto pasa por `ChunkingService`
- THEN todo chunk salvo el último termina en `.`
- _Verificación pytest:_ `test_pptx_c1_terminal_punctuation_lets_chunking_service_snap_boundaries_to_line_edges`

#### Scenario: las relaciones externas nunca se siguen

- GIVEN una diapositiva con dos relaciones de notas externas, una a un archivo real del disco y otra
  cuyo destino coincide con una parte señuelo dentro del paquete
- WHEN se parsea
- THEN no se abre ningún archivo del disco y el texto del señuelo no aparece en la salida
- _Verificación pytest:_ `test_pptx_external_relationships_are_never_followed`

#### Scenario: un destino fuera del paquete lanza ParseError

- GIVEN una relación de diapositiva con destino `../../../etc/passwd`
- WHEN se parsea
- THEN se lanza `ParseError` ("outside the package")
- _Verificación pytest:_ `test_pptx_relationship_target_escaping_the_package_raises_parse_error`

#### Scenario: una diapositiva con relación externa lanza ParseError

- GIVEN `sldIdLst` apunta a una relación con `TargetMode="External"`
- WHEN se parsea
- THEN se lanza `ParseError` y la URL no se sigue
- _Verificación pytest:_ `test_pptx_external_slide_relationship_raises_parse_error`

#### Scenario: un DTD con entidad en una diapositiva lo rechaza defusedxml

- GIVEN una diapositiva con un DTD interno y una referencia a entidad dentro de un texto (un parser
  de la biblioteca estándar la expandiría en silencio)
- WHEN se parsea
- THEN se lanza `ParseError` cuya causa es una excepción de `defusedxml`
- _Verificación pytest:_ `test_pptx_dtd_entity_in_slide_is_rejected_by_defusedxml`

#### Scenario: billion laughs en una diapositiva se rechaza

- GIVEN una diapositiva con entidades anidadas en expansión exponencial
- WHEN se parsea
- THEN se lanza `ParseError` cuya causa es una excepción de `defusedxml`
- _Verificación pytest:_ `test_pptx_billion_laughs_in_slide_is_rejected`

#### Scenario: XXE en una diapositiva se rechaza

- GIVEN una diapositiva con una entidad externa `SYSTEM "file:///etc/passwd"`
- WHEN se parsea
- THEN se lanza `ParseError` cuya causa es una excepción de `defusedxml`
- _Verificación pytest:_ `test_pptx_xxe_in_slide_is_rejected`

### Requirement: pptx-projection-bounds

El parseo de un PPTX MUST estar acotado en tres capas, y superar cualquier tope MUST fallar cerrado
con `ParseError` cuyo mensaje nombra su propio setting — nunca truncar en silencio:

1. **Contenedor.** `archive_bounds.assert_decompression_within_bounds` con los settings compartidos
   `ooxml_max_decompressed_bytes` y `ooxml_max_members`, sin cambios, ANTES de abrir cualquier parte
   y fuera del `try` (como en `docx_parser.py`), para que su diagnóstico llegue textual.
2. **Parte XML.** Cada parte (presentación, rels, diapositivas, notas) se lee con un lector gobernado:
   `pptx_max_part_bytes` (bytes descomprimidos por parte), `pptx_max_part_elements` (elementos
   parseados por parte, que es lo que acota el DOM de esa parte) y `pptx_max_xml_bytes` (bytes de XML
   parseados en total, relecturas incluidas). El parser MUST retener como máximo un DOM de parte a la
   vez.
3. **Proyección.** `pptx_max_slides` (entradas de `sldIdLst`, no partes distintas),
   `pptx_max_shapes` (formas visitadas, acumulado en diapositivas y notas, incluidas las de grupos),
   `pptx_max_group_depth` (anidamiento de grupos) y `pptx_max_output_bytes` (bytes UTF-8 proyectados).

#### Scenario: el bound de descompresión OOXML se reutiliza sin cambios

- GIVEN `OOXML_MAX_DECOMPRESSED_BYTES` y `OOXML_MAX_MEMBERS` configurados
- WHEN se parsea un PPTX
- THEN `assert_decompression_within_bounds` se llama una vez con exactamente esos dos valores
- _Verificación pytest:_ `test_pptx_reuses_the_ooxml_decompression_bound_unmodified`

#### Scenario: una bomba zip la rechaza el bound de descompresión

- GIVEN un PPTX de menos de 50 KB con un medio que descomprime por encima del tope
- WHEN se parsea
- THEN se lanza `ParseError` del bound de descompresión
- _Verificación pytest:_ `test_pptx_zip_bomb_is_rejected_by_the_decompression_bound`

#### Scenario: demasiados miembros se rechazan

- GIVEN un PPTX con más miembros que `ooxml_max_members`
- WHEN se parsea
- THEN se lanza `ParseError`
- _Verificación pytest:_ `test_pptx_too_many_members_is_rejected`

#### Scenario: el anidamiento de grupos por encima del tope se rechaza

- GIVEN `pptx_max_group_depth = 5`, una diapositiva con 5 grupos anidados y otra con 6
- WHEN se parsean
- THEN la de 5 se acepta y la de 6 lanza `ParseError` nombrando `pptx_max_group_depth`
- _Verificación pytest:_ `test_pptx_group_nesting_beyond_depth_cap_is_rejected`

#### Scenario: el tope de profundidad por defecto frena un ataque de anidamiento

- GIVEN 500 grupos anidados y los settings por defecto
- WHEN se parsea
- THEN se lanza `ParseError` nombrando `pptx_max_group_depth`
- _Verificación pytest:_ `test_pptx_default_group_depth_cap_rejects_a_deep_nesting_attack`

#### Scenario: el presupuesto de formas cuenta las formas dentro de grupos

- GIVEN una diapositiva con 6 formas, 2 de ellas dentro de un grupo
- WHEN se parsea con `pptx_max_shapes = 6` y luego con 5
- THEN la primera pasada se acepta y la segunda lanza `ParseError` nombrando `pptx_max_shapes`
- _Verificación pytest:_ `test_pptx_shape_budget_counts_shapes_inside_groups`

#### Scenario: el presupuesto de formas es acumulado entre diapositivas

- GIVEN tres diapositivas de 40 formas y `pptx_max_shapes = 100`
- WHEN se parsea
- THEN se lanza `ParseError` nombrando `pptx_max_shapes`
- _Verificación pytest:_ `test_pptx_shape_budget_is_cumulative_across_slides`

#### Scenario: el tope de diapositivas cuenta entradas de sldIdLst

- GIVEN una sola parte de diapositiva listada 30 veces en `sldIdLst` y `pptx_max_slides = 29`
- WHEN se parsea
- THEN se lanza `ParseError` nombrando `pptx_max_slides`
- _Verificación pytest:_ `test_pptx_slide_budget_counts_sldid_entries_not_distinct_parts`

#### Scenario: el tope de salida falla cerrado y nunca trunca

- GIVEN `pptx_max_output_bytes` 20 bytes menor que la salida completa
- WHEN se parsea
- THEN se lanza `ParseError` nombrando `pptx_max_output_bytes`, sin salida parcial
- _Verificación pytest:_ `test_pptx_output_budget_fails_closed_never_truncates`

#### Scenario: una parte XML por encima del tope de bytes se rechaza

- GIVEN una diapositiva de ~200 KB y `pptx_max_part_bytes = 100000`
- WHEN se parsea
- THEN se lanza `ParseError` nombrando `pptx_max_part_bytes`
- _Verificación pytest:_ `test_pptx_part_bytes_cap_rejects_an_oversized_xml_part`

#### Scenario: una inundación de elementos en una parte se rechaza

- GIVEN una diapositiva con 5000 párrafos vacíos y `pptx_max_part_elements = 1000`
- WHEN se parsea
- THEN se lanza `ParseError` nombrando `pptx_max_part_elements`
- _Verificación pytest:_ `test_pptx_part_elements_cap_rejects_an_element_flood`

#### Scenario: el tope acumulado de XML acota las relecturas

- GIVEN una parte de ~10 KB listada 30 veces en `sldIdLst`, con `pptx_max_xml_bytes = 100000`
- WHEN se parsea
- THEN se lanza `ParseError` nombrando `pptx_max_xml_bytes`
- _Verificación pytest:_ `test_pptx_cumulative_xml_bytes_cap_bounds_repeated_slide_reads`

#### Scenario: el pico de memoria en los máximos queda bajo el techo declarado

- GIVEN (a) un PPTX donde cada parte parseada está en `pptx_max_part_elements` con elementos cargados
  de atributos, y (b) un PPTX con un texto en `pptx_max_part_bytes` que proyecta casi
  `pptx_max_output_bytes`
- WHEN cada uno se parsea bajo `tracemalloc`
- THEN ambos se aceptan y el pico queda bajo el techo declarado de 160 MiB y por encima de un piso de
  no vacuidad
- _Verificación pytest:_ `test_pptx_peak_memory_at_budget_maxima_stays_under_declared_ceiling`

### Requirement: pptx-format-registration

`ParserFactory` MUST resolver
`application/vnd.openxmlformats-officedocument.presentationml.presentation` a una instancia genuina
de `PPTXParser` y listarlo en `list_supported_types()`. `_FORMAT_META` MUST anunciarlo con la
extensión `.pptx` únicamente y su tope efectivo MUST ser el global `upload_max_bytes` (sin entrada en
`_FORMAT_MAX_BYTES`). Los MIME de `.pptm`, `.ppsx`, `.potx` y del `.ppt` binario MUST NOT
registrarse. En `tests/unit/rag/test_tabular_formats.py` el PPTX MUST clasificarse como NO tabular: la
guarda de agregación no rechaza preguntas de agregación sobre una presentación.

#### Scenario: ParserFactory resuelve el MIME de PPTX a un PPTXParser genuino

- GIVEN `ParserFactory()`
- WHEN se pide el parser del MIME de PPTX
- THEN `isinstance(parser, PPTXParser)` — no un alias a otro parser
- _Verificación pytest:_ `test_parser_factory_returns_pptx_parser_for_presentationml_presentation`

#### Scenario: list_supported_types() incluye el MIME de PPTX

- GIVEN el registro actual
- WHEN se llama `list_supported_types()`
- THEN el MIME de PPTX está presente
- _Verificación pytest:_ `test_list_supported_types_includes_pptx_mime`

#### Scenario: las variantes con macros, de presentación, de plantilla y el binario no se registran

- GIVEN los MIME de `.pptm`, `.ppsx`, `.potx` y `.ppt`
- WHEN se pide su parser
- THEN se lanza `UnsupportedFormatError`
- _Verificación pytest:_ `test_pptx_macro_show_template_and_legacy_variants_are_not_registered`

#### Scenario: los metadatos de formato anuncian solo .pptx y el tope global

- GIVEN `_FORMAT_META` y `resolve_max_bytes`
- WHEN se consulta el MIME de PPTX
- THEN las extensiones son exactamente `(".pptx",)`, la etiqueta nombra PowerPoint y el tope es
  `upload_max_bytes`
- _Verificación pytest:_ `test_pptx_format_metadata_lists_only_the_pptx_extension_and_the_global_cap`

#### Scenario: el PPTX se clasifica como no tabular

- GIVEN el registro real de parsers
- WHEN corre el tripwire de formatos tabulares
- THEN cada MIME registrado, PPTX incluido, está en el conjunto tabular o en el no tabular explícito
- _Verificación pytest:_ `test_every_registered_content_type_is_tabular_or_explicitly_excluded`
