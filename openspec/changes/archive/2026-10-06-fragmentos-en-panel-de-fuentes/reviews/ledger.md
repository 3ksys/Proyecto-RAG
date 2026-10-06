# Ledger congelado — fragmentos-en-panel-de-fuentes

> **Espejo, NO es un receipt.** Este archivo es un registro no autoritativo, escrito al archivar.
> No existe cadena nativa de review para este cambio: no hay lineage en
> `<git-common-dir>/gentle-ai/review-transactions/v1/`, ni topics `sdd/fragmentos-en-panel-de-fuentes/review/*`
> en Engram (verify W-2). Los lineages de este repo nunca pasan de la génesis, y un receipt escrito a
> mano está prohibido. Ningún gate (pre-PR, release) puede validar contra este archivo.
> Fuente: el brief del orquestador, contrastado con los commits de corrección (todos ancestros de
> `52ada04`, verificado con `git merge-base --is-ancestor`) y con `verify-report.md` §5.

- Operación: review 4R posterior al apply y anterior a la mutación (tarea 2.3). Carril Medio, pero
  4R por exposición de datos: el texto del fragmento se persiste en el turno y se copia al compartir.
- Lentes iniciales: **risk, reliability, resilience, readability** — una pasada cada una, Opus, effort `high`.
- Refuter: el brief no registra ninguna operación de refuter; no se infiere una.
- Transacción de corrección: **una**, con los commits listados abajo.
- Validador acotado del fix-delta: **approve**, 0 filas `SCOPED`. Las notas que dejó se cerraron en `2d52e02`.

## Hallazgos

| id | severidad | claim | estado |
|---|---|---|---|
| RISK | — | Ledger vacío | — |
| RESILIENCE | — | Ledger vacío | — |
| RELIABILITY-001 | WARNING/SUGGESTION (`info`) | Ningún test probaba que un fragmento largo llegara sin recortar del modelo al turno persistido | fixed (`e583853`: fixtures de más de 1.000 caracteres en unit e integración) |
| RELIABILITY-002 | WARNING/SUGGESTION (`info`) | Un `text` vacío (`""`) podía confundirse con un turno anterior al cambio y mostrar el texto de reemplazo | fixed (`d9ce6a9`: `test_fragment_with_empty_text_is_not_the_legacy_fallback`) |
| RELIABILITY-003 | WARNING/SUGGESTION (`info`) | El MUST de "exactamente N campos" de `RAGState` era falso contra el código y no tenía test | fixed (`8eb207b`: test de contrato y delta reconciliado a 21 campos) |
| READABILITY-001 | WARNING/SUGGESTION (`info`) | El segmento de cita seguía cargando `sourceUrl` sin usarlo | fixed (`a4bb4b5`) |
| READABILITY-002 | WARNING/SUGGESTION (`info`) | La prosa de citas describía el contrato congelado y no el vigente | fixed (`b095841`) |
| READABILITY-003 | WARNING/SUGGESTION (`info`) | Un nombre de test no decía lo que verificaba (`test_groups_only_read_source_url_and_chunk_index` → `test_group_title_is_the_source_url_basename`) | fixed (`fb93818`) |

## Mutación (tareas 2.4 y 2.5, contra el código que se embarca)

- Backend: **11/11** mutantes muertos por aserción.
- Frontend: **22/24** en la primera ronda; los 2 sobrevivientes (M11 `break-words`, M23 el pill pasa
  el evento de click como grupo) se cerraron en `a7ca242`, que agrega las aserciones que los matan.

Evidencia por unidad de trabajo (RED/GREEN, hashes de backup y reversión): Engram
`sdd/fragmentos-en-panel-de-fuentes/apply-progress` (#3031) y `sdd/fragmentos-en-panel-de-fuentes/verify-report` (#3036).
