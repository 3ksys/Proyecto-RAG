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

## Transacción de corrección (única)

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
  `defusedxml` `iterparse`): queda como **S-06** en `docs/planning/pendientes.md`.

- Validador acotado: pendiente, sobre el delta `09af0ca9..654acf4d`.
