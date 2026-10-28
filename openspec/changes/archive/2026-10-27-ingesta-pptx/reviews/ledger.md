# Ledger congelado — ingesta-pptx

> **Espejo, NO es un receipt.** Registro no autoritativo. No existe cadena nativa de review para este
> cambio (los lineages de este repo nunca pasan de la génesis) y un receipt escrito a mano está
> prohibido. Ningún gate (pre-PR, release) puede validar contra este archivo.

- Operación: review posterior al apply, carril Medio, **un lente** (`risk`: el riesgo dominante es un
  parser nuevo que recibe archivos de cualquier usuario, por subida o por sincronización de Drive).
  Target: la rama `feat/ingesta-pptx` hasta `09af0ca9`.
- Lente: una pasada, Opus, effort `high`. Hallazgos severos: **uno** (RISK-001, CRITICAL).
- Refuter: no hizo falta. El orquestador subió la evidencia de RISK-001 de `inferential` a
  `deterministic` con un experimento sobre la misma primitiva (`defusedxml.ElementTree.iterparse` con
  `forbid_dtd=True`, lo que usa `XmlPartReader.parse`):

  | forma | parte | pico `tracemalloc` | factor |
  |---|---|---|---|
  | URI de 64 KiB × 200 nombres distintos | 0,06 MiB | 25,5 MiB | 397× |
  | URI de 128 KiB × 400 nombres distintos | 0,13 MiB | 100,9 MiB | 786× |
  | mismo nombre repetido, URI de 128 KiB × 400 elementos | — | plano (8×) | CPU 0,24 s, ∝ URI × elementos |
  | un elemento con muchos atributos cortos distintos | — | 26× | ~400 MiB al tope de 16 MiB por parte |

  El crecimiento es ≈ largo de URI × nombres distintos: una parte de ~1 MiB llega a GB y mata al
  worker antes de que salte cualquier tope `pptx_*`.

| id | ubicación | severidad | claim | evidencia | estado |
|---|---|---|---|---|---|
| RISK-001 | `apps/backend/src/mobeats_kb/infrastructure/parsers/pptx_bounds.py` (`XmlPartReader.parse`) | CRITICAL | El lector acota bytes y elementos por parte, pero no la memoria ni la CPU que dependen de la FORMA de los nombres: el parser puro de Python que usa defusedxml conserva cada nombre expandido distinto `{uri}local` toda la parte (dict de intern de pyexpat + `XMLParser._names`) y expat copia la URI en cada nombre que expande. Alcanzable por cualquier usuario que suba o sincronice un `.pptx`. | deterministic (experimento del orquestador, tabla de arriba) | fixed (`654acf4d`) |
| SCOPED-001 | `apps/backend/src/mobeats_kb/infrastructure/parsers/pptx_bounds.py` (`_MarkupScanner.feed`, `_UTF16_STARTS`) | CRITICAL | Causado por `654acf4d`. El scanner rechazaba UTF-16 solo si los dos primeros bytes eran `FE FF`, `FF FE`, `00 3C` o `3C 00`; expat también infiere UTF-16 por un 0x00 en el byte 0 (BE) o en el byte 1 (LE), por ejemplo una parte UTF-16LE sin BOM que empieza con espacio. expat decodifica UTF-16 mientras el scanner lee UTF-8: un carácter cuya unidad contiene 0x22/0x27/0x3E dentro de un valor de atributo (U+2200 = `00 22` en LE) desalinea el scanner, que deja de contar la etiqueta contra `pptx_max_tag_bytes` y reabre la forma C de RISK-001 (~200 MiB por parte, sobre el techo de 160 MiB). Las formas A y B siguen cerradas (hooks independientes de la codificación). | premisa deterministic (experimento del orquestador: `' <r a="x"/>'` y `'\n<r a="x"/>'` en UTF-16LE, `iterparse` de defusedxml con `forbid_dtd=True`, expat los parsea); desalineación inferential | fixed (`2c45a847`) |

## Transacción de corrección 1

Un actor de corrección, Opus, effort `high`. Diseño elegido —cada costo con su tope, aplicado en el
primer punto que puede verlo—:

- **Bytes crudos, antes del parser** (`_MarkupScanner`): `pptx_max_tag_bytes` = 64 KiB por etiqueta.
  Es lo único que acota UNA etiqueta: expat construye todos sus atributos antes de cualquier callback.
  Saltea comentarios, CDATA e instrucciones de procesamiento con el terminador exacto de expat (si no,
  su estado de comillas se desalinea y una etiqueta se esconde detrás de un `>` dentro de un valor).
  Rechaza UTF-16: expat lo detecta por los primeros bytes aunque se le pida UTF-8 (medido), y el
  scanner lee bytes UTF-8.
- **Al declarar un namespace** (`StartNamespaceDeclHandler`, antes de expandir ningún nombre):
  `pptx_max_xml_name_chars` = 256 para la URI. El chequeo por elemento solo corre después de cada
  `feed` de 16 KiB, cuando ya se expandieron miles de nombres.
- **Por elemento**: `pptx_max_part_attributes` = 1.000.000 (declaraciones incluidas; sin él los
  diccionarios de atributos crecen con los bytes: 139 MiB medidos en una parte de 16 MiB),
  largo del nombre expandido (mismo setting) y `pptx_max_part_distinct_names` = 4096 (nombres,
  prefijos y URIs).
- Valores calibrados con cuatro presentaciones reales (80–260 miembros): URI máxima 73, nombre
  expandido 93, 121 nombres distintos, etiqueta de 1010 bytes, 6171 atributos por parte.
- Descartados: bajar `pptx_max_part_bytes` (la amplificación es por byte, no lo resuelve); un tope de
  atributos por elemento (no acota el total por parte); detectar "sin progreso" envolviendo los
  handlers de expat (depende de internals de ElementTree); forzar `encoding="utf-8"` en expat (no
  impide la autodetección de UTF-16, medido).

En la misma transacción, por decisión del usuario: `pptx_max_members` = 8192, pasado a
`archive_bounds` con la etiqueta opcional `max_members_setting` (sin etiqueta el mensaje queda byte a
byte igual para DOCX/XLSX); `ooxml_max_members` sigue en 1024.

Evidencia:

- RED → GREEN: 13 tests nuevos o modificados fallaban antes del fix por la razón esperada
  (`DID NOT RAISE`, mensaje sin `pptx_max_members`, kwarg inexistente); después, 53/53 en
  `test_pptx_parser.py` + `test_archive_bounds.py`.
- Pico antes → después, por forma (fixtures del corpus, `tracemalloc`): URI 16 KiB × 400
  12,8 → 0,1 MiB; URI 64 KiB × 200 25,5 → 0,2 MiB; un elemento con 400k atributos 117,2 → 0,8 MiB;
  mismo nombre en URI de 16 KiB × 20k: 0,78 → 0,04 s. Techo de memoria: `every_part_at_element_cap`
  122,8 MiB y texto 48,0 MiB sin cambios; caso nuevo `name_shapes_at_caps` 125,9 MiB (techo 160).
- Mutaciones (rc=1 todas, restauradas por sha256): sin hook de namespace, sin nombres distintos, sin
  scanner, sin conteo de atributos por elemento, comentarios leídos como etiqueta, `>` por `>=` en el
  tope de etiqueta, y tope de miembros compartido en lugar del propio.
- Costo: el peor caso admitido parsea ~1,7× más lento (0,9–1,1 s → 1,8 s por parte, sin
  `tracemalloc`); una parte real (~7k elementos) no lo nota.

## Fuera de alcance

- La misma primitiva existe en XLSX (`xlsx_bounds.py` ~L228 y las hojas que openpyxl lee con
  `defusedxml` `iterparse`): queda como **S-07** en `docs/planning/pendientes.md`.

- Validador acotado (transacción 1), sobre el delta `09af0ca9..654acf4d`: **`escalate`**, por
  SCOPED-001 (defecto causado por el fix). `escalate` es terminal para la transacción 1: no habilita
  otra corrección ni otra validación dentro de ella.

## Segunda transacción de corrección (autorizada por el usuario, alcance: solo SCOPED-001)

El usuario autorizó explícitamente una segunda transacción acotada a SCOPED-001. Un actor de
corrección, Opus.

- **Diseño**: en lugar de imitar la heurística de expat por los primeros bytes, una invariante
  estructural: `_MarkupScanner.feed` rechaza todo fragmento que contenga un byte 0x00, antes de que el
  parser lo reciba, en cualquier posición de la parte. NUL no es un carácter de XML 1.0, así que una
  parte UTF-8 válida nunca lo contiene; todo `<` en UTF-16 es `3C 00` o `00 3C`, así que expat en
  modo UTF-16 nunca recibe una etiqueta que construir. Subsume `_UTF16_STARTS`, que se elimina (un
  solo mecanismo). Costo: `b"\x00" in chunk` (memchr), una vez por byte.
- **Otras codificaciones** (medido con `iterparse` de defusedxml): una declaración UTF-16 sobre bytes
  de 8 bits falla (`encoding specified in XML declaration is incorrect`); `UTF-32`, `shift_jis` y
  `utf-7` declaradas fallan (`multi-byte encodings are not supported`); `cp037` falla
  (`unknown encoding`: `XmlInitUnknownEncoding` exige que los bytes ASCII de marcado se mapeen a sí
  mismos); `cp1252` parsea, con el marcado en sus valores ASCII. UTF-32 con BOM se ve como UTF-16LE
  seguido de NUL. Un BOM UTF-16 sin ningún carácter ASCII detrás falla en la columna 1.
- **Todas las lecturas pasan por el scanner**: presentación, rels, diapositivas y notas se leen con
  `XmlPartReader.parse`, cuyo `_GovernedPartStream.read` alimenta el scanner antes de devolver el
  fragmento.
- **RED → GREEN**: 5 tests fallaban antes del fix por la razón esperada (la parte UTF-16 sin BOM, LE
  y BE, llegaba hasta `pptx_max_part_distinct_names`, es decir después de que expat construyera la
  etiqueta de 20.000 atributos; el NUL tardío daba el `invalid token` de expat; el scanner no
  rechazaba NUL); el control UTF-8 pasaba. Después: 51/51 en `test_pptx_parser.py`; 214/214 en PPTX,
  techo de memoria PPTX, archive bounds, DOCX/texto, XLSX (parser y bounds), contrato de formatos,
  formatos tabulares y NUL de parsers, con `KB_REQUIRE_INTEGRATION=1 --no-cov`.
- **Mutación** (rc=1, restaurada por `cp` y verificada por sha256): sin la regla NUL mueren los 5
  tests nuevos o modificados.
- Validador acotado (transacción 2): **`approve`** sobre `aec90465..ad2fda28`, sin hallazgos nuevos
  (Opus, effort `high`, solo lectura: todo byte pasa por la regla NUL antes de expat, el orden del
  chequeo es correcto, ningún UTF-16 con markup evita el `0x00`, los tests aseveran el mensaje
  específico y el control UTF-8 prueba que el tope de etiqueta sigue activo).
- Estado terminal: `approved`. RISK-001 y SCOPED-001 en `fixed`.
