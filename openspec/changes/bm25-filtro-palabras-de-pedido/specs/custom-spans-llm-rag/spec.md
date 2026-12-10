# Delta: custom-spans-llm-rag

> **Change:** `bm25-filtro-palabras-de-pedido` (ticket Tekiio #55910, continuación de
> `bm25-terminos-de-busqueda`).
> **Causa medida:** el LLM de dev devolvió `documentación proyecto Ripio` tres de tres veces para
> "¿Qué documentación tenemos del proyecto Ripio?", aunque el prompt pide dejar afuera las palabras
> de pedido. La guarda ahora las filtra con una lista fija (`§query-analyzer-extrae-terminos-de-busqueda-validados`).
> **Decisión:** el span cuenta cuántas palabras filtró la lista y cuántos tokens llegaron a
> `lexical_query`, para ver en SigNoz cuánto se apoya la búsqueda en el filtro y no en el prompt.
> Solo números: nunca el texto.

## MODIFIED Requirements

### Requirement: span-query-analyzer-marca-los-terminos-de-busqueda

El span `rag.query_analyzer` MUST setear:

- `rag.search_terms.applied` (bool): `true` sólo si el nodo escribió `lexical_query`;
- `rag.search_terms.dropped` (int): cuántos tokens de `search_terms` rechazó la guarda por no aparecer
  en el texto recuperado;
- `rag.search_terms.filtered` (int): cuántos tokens quitó la guarda por pertenecer a la lista de
  palabras de pedido (cada repetición cuenta, igual que en `dropped`; un token ausente del texto
  cuenta en `dropped`, no acá);
- `rag.search_terms.count` (int): cuántos tokens tiene la `lexical_query` escrita, `0` cuando no se
  escribió.

Los tres contadores son `0` cuando el campo falta o se ignoró entero. Ningún atributo MUST llevar el
texto de `search_terms`, de `lexical_query` ni de la pregunta: solo tamaños y flags, como el resto de
este span.

#### Scenario: el span marca los términos sin su texto

- **GIVEN** el fixture `span_exporter` y `question = "¿Qué documentación tenemos del proyecto Ripio?"`
- **WHEN** el analyzer devuelve `search_terms` = `"ripio wallet cripto"`, `"wallet"`, ninguno, uno en blanco, `"documentación proyecto Ripio"`, `"documentación ripio wallet DOCUMENTACION"`, `"info Ripio"` o `"documentación proyecto"`
- **THEN** (`applied`, `dropped`, `count`, `filtered`) es, respectivamente: (`true`, 2, 1, 0), (`false`, 1, 0, 0), (`false`, 0, 0, 0), (`false`, 0, 0, 0), (`true`, 0, 1, 2), (`true`, 1, 1, 2), (`true`, 1, 1, 0) y (`false`, 0, 0, 2)
- **AND** ningún atributo contiene `ripio`, `wallet`, `documentación`, `documentacion`, `proyecto` ni `info`, sin importar mayúsculas
- _Verificacion pytest (mutaciones: no contar los descartados; `count` siempre 0; intercambiar `filtered` y `dropped`):_ `test_query_analyzer_span_marks_the_search_terms_without_their_text` (`tests/unit/observability/test_rag_node_spans.py`)
