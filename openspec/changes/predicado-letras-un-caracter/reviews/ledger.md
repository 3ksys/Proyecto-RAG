# Ledger congelado — predicado-letras-un-caracter

> **Espejo, NO es un receipt.** Este archivo es un registro no autoritativo, escrito por el actor de
> corrección. No existe cadena nativa de review para este cambio: no hay lineage en
> `<git-common-dir>/gentle-ai/review-transactions/v1/`, ni topics
> `sdd/predicado-letras-un-caracter/review/*` en Engram. Los lineages de este repo nunca pasan de la
> génesis, y un receipt escrito a mano está prohibido. Ningún gate (pre-PR, release) puede validar
> contra este archivo.
> Fuente: el brief del orquestador para la transacción de corrección, contrastado con los commits de
> corrección listados abajo.

- Operación: review posterior al apply y anterior a la mutación (tarea 3.1), carril Chico. Target
  `dev..6093761b`.
- Lentes iniciales: **reliability** — una pasada, Opus, effort `high`.
- Hallazgos severos: **uno**, RELIABILITY-001 (CRITICAL). **Corroborado por ejecución del
  orquestador** (regla vieja contra regla nueva sobre las tres líneas del claim), así que no hubo
  refuter. Las otras dos filas son WARNING (`info`); el orquestador decidió corregirlas igual.
- Refuter: ninguno (el único severo es determinístico).
- Transacción de corrección: **una**, de dos unidades de trabajo, cada una con su propio límite de
  rollback:
  1. `029e2574` — el predicado pasa a ser la unión de la regla alfabética anterior, entera, y la regla
     de un carácter; tests de rótulos de 5 letras y de piso de tokens (RELIABILITY-001 y 003).
  2. `62b61156` — delta y canónico de `text-parsers` (bloque `pdf-parser` idéntico) y runbook: la
     unión, la conservación de la regla anterior y el costo aceptado de la regla de un carácter
     (RELIABILITY-002).
- Validador acotado del fix-delta: **PENDIENTE**.

## Hallazgos

| id | severidad | claim | estado |
|---|---|---|---|
| RELIABILITY-001 | CRITICAL | El piso nuevo de letras (> 5 tokens de una letra) deja sin re-unir las líneas de exactamente 5 letras que la regla alfabética anterior re-unía: `F e c h a :`, `F i r m a :`, `T o t a l :  $1.500` (vieja True, nueva False). La corrida de la reingesta (> 5 letras seguidas) nunca las ve: regresión silenciosa en la reingesta. Error de diseño del brief del orquestador | corroborated (ejecución del orquestador) → fixed (`029e2574`: `is_letter_spaced_line` = regla alfabética **o** regla de un carácter. RED observado por aserción, 2 failed / 20 passed: `'F e c h a :' == 'Fecha:'` y `'a b c d e :' == 'abcde:'`. GREEN 22 passed; 91 con los tests de parsers) |
| RELIABILITY-002 | WARNING (`info`) | La regla nueva también fusiona líneas que no están letra-espaciadas, con más de 5 letras y proporción alfabética ≤ 0,7: `1 A 2 B 3 C 4 D 5 E 6 F` → `1A2B3C4D5E6F`, `x = a + b - c * d / e ^ f` → fusionada. El delta decía que el usuario no pierde nada | fixed (`62b61156`, solo documentación: costo aceptado declarado en el delta, el canónico y el runbook; se quita "qué pierde el usuario: nada". Comportamiento sin cambio: la fusión sigue ocurriendo, verificado por ejecución) |
| RELIABILITY-003 | WARNING (`info`) | `LETTER_SPACED_MIN_TOKENS_EXCLUSIVE` quedó muerta (letras > 5 implica tokens > 5); la aserción `a b c d e` de `test_rejoin_thresholds_are_strict` ya no podía fallar por su contrato; ningún mutante del piso de tokens | fixed (`029e2574`: con la unión el piso vuelve a decidir en la regla alfabética. `test_rejoin_token_floor_is_strict_for_lines_with_five_letters` — `a b c d e` intacta, `a b c d e :` → `abcde:`, RED observado; la parte de proporción queda en `test_rejoin_ratio_threshold_is_strict`) |

Mutantes agregados a la tarea 3.2: **M5** (quitar la regla alfabética del `or`), **M6** (quitar la
regla de un carácter) y **M7** (piso de tokens `> 5` → `>= 5`); M4 re-apuntado al test renombrado.
Evidencia por unidad de trabajo: Engram `sdd/predicado-letras-un-caracter/apply-progress`.
