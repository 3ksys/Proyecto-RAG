# Reporte de archivado — 2026-08-21

Se archiva **un** cambio: `conversation-domain-backend` (la mitad backend del lote #2b).

## Qué se hizo

- **4 deltas de spec** sincronizados a `openspec/specs/`, sin requirements perdidos (verificado
  comparando cada `### Requirement` del delta contra el spec destino):
  - `conversation-persistence` — **NUEVA** capability, 13 requirements, 631 líneas.
  - `conversation-endpoints` — **NUEVA** capability, 8 requirements, 391 líneas.
  - `api-endpoints` — **MODIFIED**, reemplaza `post-query` (queda en 12 requirements).
  - `query-answering` — **MODIFIED**, reemplaza `router-composition-root-set-tenant-guc-antes-de-retrieval`,
    que pasa de 7 a 11 pasos (queda en 9 requirements).
- Entrada de `CHANGELOG.md` en `[Unreleased]`, con 7 items en `Known Issues`.

## DESVIACIÓN ACEPTADA — el gate de lifecycle no se cumplió

Esto es lo más importante de este reporte. **Este cambio se archiva sin receipt de review.**
No es un olvido: es una decisión explícita del usuario, tomada el 2026-08-21 con la evidencia
completa a la vista.

### Qué falta, exactamente

- Las **dos** cadenas de review de este cambio están **génesis-only** en el store autoritativo:
  `operation=review/start`, `state=reviewing`, `predecessor=None`, y
  `store_revision == genesis_revision`.
- Por lo tanto **no existe `receipt.json` ni `gate-context.json`**, y el gate nunca se satisfizo.
- El target quedó `scope-changed` de forma **permanente**: los 21 paths registrados como
  `intended_untracked` en el snapshot están hoy trackeados (commiteados), así que
  `intended_untracked_proof` no puede reproducir. Un lineage no se puede re-apuntar.
- Lineage 1 quedó `escalated`, que es estado terminal. Lineage 2 (`closes_c2: true`, tier medium,
  `severe_findings: 0`, congelado) tiene `scoped_fix_validation.run: false` con desviación declarada.

### Por qué se aceptó de todas formas

La condición **no es particular de este cambio**: los 6 lineages del repo están génesis-only,
incluidos los de `figma-shell-home-migration` y `figma-support-agent-migration`, que ya se
archivaron y shipearon en este mismo estado. Lo que falta es el **registro autoritativo**, no la
revisión.

Que la revisión ocurrió de verdad está sostenido por tres vías independientes entre sí:

1. Las lentes 4R corrieron y **encontraron los dos CRITICAL** (C2 y su residuo FIXVAL-001).
2. `sdd-verify` confirmó de forma independiente 23/23 requirements mapeados a test que los cubre,
   con los comandos de CI verbatim, `KB_REQUIRE_INTEGRATION=1` y Docker arriba: 1690 + 16 tests en
   verde, coverage 89%, y **cero líneas de `format_skip_summary`** — o sea, ningún test de
   integración se auto-salteó.
3. El CRITICAL del título derivado se probó **por ejecución** sobre el caso adversarial exacto
   (81 caracteres terminando en U+2026): devuelve 80 e es idempotente.

### Lo que este reporte NO afirma

No afirma que el gate se cumplió. No hay receipt y no se fabricó ninguno: escribir a mano los
eventos intermedios o el receipt habría producido un rastro de auditoría **falso**, afirmando un
lifecycle que nunca ocurrió en el store. El contrato es explícito en que transacciones y
aserciones de hash escritas por el llamador no son autoritativas.

### La lección transferible

**El receipt hay que sacarlo ANTES de commitear.** Al commitear los archivos revisados, los paths
declarados como `intended_untracked` pasan a trackeados, el proof deja de reproducir y el target
queda `scope-changed` sin vuelta atrás. El orden correcto es receipt → commit, nunca al revés.

Aparte, y como problema de tooling separado de este cambio: `gentle-ai review-step` es la vía para
avanzar una cadena, pero el CLI **no documenta el vocabulario de operaciones** (`--help` falla, y
una operación inválida responde `unsupported review lifecycle operation` sin listar las válidas).
Esa indescubribilidad es la explicación plausible de que ninguna cadena haya avanzado nunca.

## Tasks 8.4-8.7 quedan sin marcar

Están abiertas por **contabilidad, no por trabajo pendiente**: las lentes corrieron y los ocho
commits por unidad existen. `tasks.md:838-845` documenta la razón de no flipearlas — `tasks.md` es
un archivo trackeado, así que marcarlas cambiaría el `candidate_tree` y forzaría `scope-changed`
en el gate. Se dejan como están y la evidencia vive en `apply-progress.md` y en este reporte.

## Deuda arrastrada

Las 7 entradas de `Known Issues` del `CHANGELOG.md` (`W1`, `W2`, `W7`, `W8`, `S2`, `S3`, `H16`).
Se listan ahí, y no sólo dentro de la carpeta archivada, porque archivar es justamente cuando la
deuda se pierde de vista.

Vale marcar una: **`S3`** está clasificado SUGGESTION en el ledger, pero describe que `question`
no tiene cota de longitud y se persiste de forma durable incluso cuando la generación falla —
cualquier llamador con el rol mínimo puede escribir texto de tamaño arbitrario sin pagar coste de
LLM. Eso es un vector de abuso de recursos. No se re-clasifica acá (el ledger está congelado),
pero merece revisarse.
