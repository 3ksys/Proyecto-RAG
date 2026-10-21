# Delta for ci-cd-scaffold

Base: `openspec/specs/ci-cd-scaffold/spec.md`. Carril **Chico** (sin migración, sin capability
nueva, sin auth/RLS): spec delta + tasks inline, sin `proposal` ni `design`. Se AGREGA un
requirement; `gate-de-citas-ve-lineas-de-verificacion-calificadas` no cambia.

**Problema.** El gate de citas (`scripts/check-spec-citations.py`) leía línea por línea. Con el
marcador `_Verificación <herramienta>:_` solo en su línea y los nombres en la siguiente, el cuerpo
capturado quedaba vacío y la cita desaparecía del corpus; con el calificador partido en dos líneas
(`(…` en una, `…):_` en la siguiente), el marcador ni siquiera matcheaba. Es un falso negativo: se
ve igual que "ninguna cita nueva sin resolver". Medido el 2026-10-21 al cerrarlo: **103 citas**
que el gate no miraba (2008 → 2111 tipadas).

**Fuera de alcance (limitación conocida).** Una línea cuyo cuerpo ya trae un backtick que no es un
test (`level-access-grants`, `ChatPanel.test.tsx`) y el `test_…` en la línea de abajo sigue sin
producir cita: un cuerpo con nombres se trata exactamente como antes. El remedio es de escritura
(nombre del test primero, en la misma línea del marcador). Tampoco se ve un nombre vivo que cae
recién en la línea de abajo de la que resuelve un `citaba` ("citaba `a`; ahora" + `b` abajo): esa
línea termina la continuación, porque distinguirlo del relato del test retirado exige leer prosa.

## ADDED Requirements

### Requirement: gate-de-citas-lee-citas-multilinea

Cuando una línea abre una cita tipada (`_Verificación <herramienta>:_`, con o sin calificador) y su
cuerpo en esa misma línea no tiene ningún nombre entre backticks, el gate MUST seguir leyendo el
cuerpo en las líneas siguientes hasta un corte —línea en blanco, item nuevo de lista (`- `, `* `,
`+ `, numerado), encabezado, línea `**GIVEN/WHEN/THEN/AND**`, fence de código u otro marcador
`_Verificación`— o hasta un tope de `MAX_CONTINUATION_LINES` líneas. Un calificador abierto al
final de la línea MUST unirse con las líneas siguientes hasta cerrar en `):_`, con el mismo tope.
La cita MUST reportarse en el número de línea del marcador.

El gate MUST NOT mirar la línea siguiente cuando el cuerpo de la propia línea ya tiene nombres
(sea o no `test_…` el primero), MUST NOT extraer ninguna cita de un marcador citado entre backticks
(una mención en prosa) —ni de su propia línea ni por continuación; si más adelante en la misma línea
hay un marcador real, la cita MUST ser de ése—, y MUST tratar `citaba` como historia de la cita, no como cita.

`citaba` MUST excluir SOLO el nombre que gobierna —el nombre entre backticks que le sigue
inmediatamente, aunque caiga al principio de la línea siguiente— y MUST NOT excluir nada más: un
nombre vivo después de la historia, en la misma línea, MUST seguir siendo la cita, y un `citaba` que
no gobierna ningún nombre MUST NOT negarle la continuación al cuerpo. La línea donde aparece el
nombre gobernado MUST terminar la continuación (lo de abajo es el relato del test retirado), y un
marcador cuyo único nombre en su propia línea es el gobernado no produce cita ni toma continuación.

#### Scenario: los nombres en la línea siguiente se extraen en la línea del marcador

- **GIVEN** `_Verificación pytest (integración):_` solo en la línea 2 y `` `test_…` `` en la 3
- **WHEN** el checker recolecta las citas
- **THEN** la cita es ese nombre, con herramienta `pytest`, reportada en la línea 2
- _Verificación pytest (unit):_ `test_names_on_the_line_after_the_marker_are_extracted_at_the_marker_line`

#### Scenario: la continuación abarca varias líneas

- **GIVEN** un marcador seguido de dos líneas de prosa y el nombre en la tercera
- **WHEN** el checker recolecta las citas
- **THEN** la cita es ese nombre, y solo el primero cuenta
- _Verificación pytest (unit):_ `test_the_continuation_spans_several_lines_until_a_name_appears`

#### Scenario: cada corte termina la continuación

- **GIVEN** un marcador vacío seguido de una línea en blanco, un bullet, un item numerado, un encabezado, una línea `**THEN**`/`**AND**` o un fence, y un nombre después del corte
- **WHEN** el checker recolecta las citas
- **THEN** no se extrae ninguna cita
- _Verificación pytest (unit):_ `test_each_stop_condition_ends_the_continuation`

#### Scenario: otro marcador termina la continuación y conserva su propia cita

- **GIVEN** un marcador `pytest` vacío seguido de un marcador `vitest` vacío y un nombre
- **WHEN** el checker recolecta las citas
- **THEN** la única cita es del segundo marcador, en su línea
- _Verificación pytest (unit):_ `test_another_marker_ends_the_continuation_and_keeps_its_own_citation`

#### Scenario: la continuación tiene tope

- **GIVEN** un nombre a `MAX_CONTINUATION_LINES` líneas del marcador y otro una línea más abajo
- **WHEN** el checker recolecta las citas
- **THEN** solo se extrae el primero
- _Verificación pytest (unit):_ `test_the_continuation_is_bounded`

#### Scenario: un calificador partido en dos líneas se extrae

- **GIVEN** `_Verificación pytest (integración, … requiere Docker y` y en la línea siguiente `` `KB_REQUIRE_INTEGRATION=1`):_ `test_…` ``, y otro calificador partido con el nombre en una tercera línea
- **WHEN** el checker recolecta las citas
- **THEN** ambos producen su cita en la línea del marcador
- _Verificación pytest (unit):_ `test_a_qualifier_split_across_two_lines_is_extracted`

#### Scenario: un calificador que nunca cierra no se come el archivo

- **GIVEN** un `(` abierto que cierra recién después de `MAX_CONTINUATION_LINES` líneas
- **WHEN** el checker recolecta las citas
- **THEN** no se extrae ninguna cita
- _Verificación pytest (unit):_ `test_a_split_qualifier_is_bounded`

#### Scenario: una cita en la misma línea no cambia

- **GIVEN** un marcador con `test_same_line` en su línea, y otro cuyo primer nombre es `QueryRequest`, cada uno con un `test_…` en la línea de abajo
- **WHEN** el checker recolecta las citas
- **THEN** la única cita es `test_same_line`, en su línea
- _Verificación pytest (unit):_ `test_a_same_line_citation_is_unchanged`

#### Scenario: un marcador entre backticks es una mención

- **GIVEN** una nota que dice "la base tiene **8** líneas `` `_Verificación pytest:_` ``" y un `test_…` en la línea de abajo; y otra línea con el marcador entre backticks y un `test_…` entre backticks en esa MISMA línea
- **WHEN** el checker recolecta las citas
- **THEN** no se extrae ninguna cita
- _Verificación pytest (unit):_ `test_a_marker_quoted_in_inline_code_takes_no_continuation`
- _Verificación pytest (unit):_ `test_a_quoted_marker_produces_no_citation_even_with_a_name_on_its_own_line`

#### Scenario: un marcador real después de una mención en la misma línea se extrae

- **GIVEN** una línea con un marcador `vitest` entre backticks y, más adelante, un marcador `pytest` real con su nombre; y otra con la mención primero y un marcador real vacío cuyo nombre está en la línea de abajo
- **WHEN** el checker recolecta las citas
- **THEN** cada línea produce la cita de su marcador REAL —herramienta, cuerpo y continuación—, no la de la mención
- _Verificación pytest (unit):_ `test_a_real_marker_after_a_quoted_one_on_the_same_line_is_extracted`

#### Scenario: `citaba` es historia, no cita

- **GIVEN** `**SIN VERIFICAR.** Lo citaba` con el nombre retirado abajo; un cuerpo que es un comando seguido de "(Corregido: citaba `` `test_…` ``)"; y una continuación `` `test_live_name` — … (Previously: citaba `test_old_name`) ``
- **WHEN** el checker recolecta las citas
- **THEN** las dos primeras no producen cita y la tercera produce `test_live_name`
- _Verificación pytest (unit):_ `test_a_historical_citaba_mention_is_not_taken_as_the_continuation_citation`

#### Scenario: `citaba` excluye solo el nombre que gobierna

- **GIVEN** una continuación "antes citaba `` `test_…` ``; ahora `` `test_…` ``", y otra "(Previously: citaba `` `test_…` ``, renombrado a `` `test_…` ``)"
- **WHEN** el checker recolecta las citas
- **THEN** cada una produce el nombre vivo, el que va después de la historia, en la línea del marcador
- _Verificación pytest (unit):_ `test_a_live_name_after_a_citaba_mention_on_a_continuation_line_is_extracted`

#### Scenario: un `citaba` sin nombre gobernado no bloquea la continuación

- **GIVEN** un cuerpo "citaba la capa equivocada; ahora:" con el nombre vivo en la línea de abajo; un cuerpo con el nombre gobernado y otro vivo en la misma línea; y un cuerpo cuyo único nombre es el gobernado, con un `test_…` abajo
- **WHEN** el checker recolecta las citas
- **THEN** las dos primeras producen su nombre vivo y la tercera no produce cita
- _Verificación pytest (unit):_ `test_citaba_in_a_marker_body_without_a_governed_name_does_not_block_the_continuation`

#### Scenario: la línea que resuelve la historia termina la continuación

- **GIVEN** "Lo citaba" al final de la línea del marcador, el nombre retirado al principio de la siguiente, y otro nombre retirado ("renombrado desde …") una línea más abajo
- **WHEN** el checker recolecta las citas
- **THEN** no se extrae ninguna cita
- _Verificación pytest (unit):_ `test_the_line_that_resolves_a_citaba_mention_ends_the_continuation`

#### Scenario: los specs reales tienen citas multilínea en el corpus

- **GIVEN** `openspec/specs/api-endpoints/spec.md`, con una cita de nombre en la línea siguiente y otra de calificador partido
- **WHEN** el checker recolecta las citas del árbol real
- **THEN** las dos figuran como citas de `api-endpoints`
- _Verificación pytest (unit):_ `test_the_real_tree_has_multiline_citations_in_the_corpus`
