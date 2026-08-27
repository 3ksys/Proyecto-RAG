# 4R — ledger congelado y transacción de corrección

Target: commits `1987b79..HEAD` más el árbol de trabajo de B4. 47 archivos, ~5060 líneas.
`.claude/settings.local.json` excluido, ajeno al cambio.

Cuatro lentes iniciales, en paralelo, una barrida exhaustiva cada una. Costo real:
**~34 min de wall clock** (el máximo de las cuatro, no la suma — corren en paralelo) y
**778 018 tokens de subagente** sumados, porque el gasto sí se suma.

| lente | wall clock | tokens | tool uses |
|---|---|---|---|
| `review-risk` | 7,2 min | 215 868 | 55 |
| `review-readability` | 6,4 min | 163 785 | 33 |
| `review-reliability` | 7,5 min | 192 798 | 86 |
| `review-resilience` | 11,9 min | 205 567 | 54 |

---

## Ledger

| id | severidad | evidencia | estado | qué era |
|---|---|---|---|---|
| RISK-001 | CRITICAL | deterministic | **fixed** | La clave privada RS256 declarada como `str` pelado, no `SecretStr` |
| RESIL-001 | CRITICAL | deterministic | **open — decisión del usuario** | Un 401 pasó a ser rutinario y no hay degradación elegante; `sessionExpired` es copy huérfana |
| RESIL-002 | CRITICAL | inferential → **deterministic (medido)** | **fixed** | Un par de claves desparejo arranca y produce login-y-401-en-todo |
| RDBL-001 / RELY-001 | CRITICAL | deterministic | **fixed** | El docstring de `providers.tsx` describe el silent renew como vivo |
| RDBL-002 | CRITICAL | deterministic | **fixed** | Dos archivos dicen «NOT WIRED YET» de un adapter que B2 cableó |
| RDBL-003 | CRITICAL | inferential → **deterministic (sonda propia)** | **fixed** | `oidc_adapter.py` describe como control tres opciones inertes, violando un MUST de este mismo cambio |
| RISK-002 / RESIL-003 | WARNING | deterministic | **fixed** | `build.yml` y `values-dev.yaml` con tres narrativas sobre cuál IdP está vivo |
| RESIL-004 | WARNING | deterministic | **fixed** | El runbook afirmaba que una misconfiguración falla «ruidosa»; falla en silencio |
| RDBL-004 | WARNING | deterministic | **fixed** | La guarda de `iat` copiada textual en los dos caminos de resolución |
| RESIL-005 | SUGGESTION | deterministic | **open — declarado** | El intercambio no tiene retry ni cliente HTTP pooleado |

## Dos convergencias independientes

Dos lentes que no se hablan llegaron al mismo defecto por caminos distintos, y eso es la
corroboración más fuerte que da este proceso:

- **`providers.tsx`**: readability lo encontró leyendo el docstring; reliability lo encontró
  buscando comportamientos no pinneados.
- **Los comentarios de config**: risk lo encontró auditando la frontera de confianza;
  resilience lo encontró caminando el rollback.

## Tres cosas que las lentes me corrigieron a MÍ

1. **RESIL-004 contradijo el brief de frente.** Yo afirmé —en el brief, en el runbook y en
   `tasks.md`— que `NEXT_PUBLIC_DEV_AUTOLOGIN` contra Google «falla ruidosa, 401 inmediato».
   Es falso: el gate retorna `false` antes de cualquier request, así que no hay 401, ni log,
   ni error. Cero señal. Verificado leyendo el código.
2. **Reliability acotó un MUST que escribí sin calificar.** El spec decía que un 401 «MUST
   NOT intentar renovación alguna»; el camino de dev-autologin todavía intenta un
   `devRenew()`. Un MUST incondicional que el código no cumple convierte el spec en algo
   inservible para verificar.
3. **Readability rechazó un juicio explícito mío.** Yo había decidido *señalar* el docstring
   de `oidc_adapter.py` y no editarlo. Argumentó que no es defendible, y tenía razón por un
   motivo que yo mismo creé: el spec de este cambio dice que esas opciones **MUST NOT**
   describirse como el control, y ese archivo las describe así. Un MUST colgado.

## Lo que quedó ABIERTO, y por qué no lo cerré

**RESIL-001 (CRITICAL) — degradación ante un 401.** El hallazgo es correcto y verificado:
`sessionExpired` existe en los dos locales y tiene **cero referencias** en código, o sea que
la UX pensada para este escenario nunca se conectó; y `ChatPanel` suprime explícitamente su
único cartel de error para un 401, así que una generación larga que cruce el límite de 8 h
desaparece sin mensaje ni línea de consola.

No lo cerré porque **no es una decisión técnica sino de producto**: qué pasa con el trabajo
en vuelo (¿se preserva el borrador? ¿se avisa antes?) y qué se le dice a la persona. Cablear
`sessionExpired` a un `?reason=` en el redirect de `AuthGuard` es la mitad barata; la otra
mitad es alcance de UX. Queda con el diagnóstico resuelto para que sea barato de tomar.

**RESIL-005 (SUGGESTION) — sin retry ni pooling en el intercambio.** Impacto acotado: corre
antes de que exista sesión, así que el recurso de la persona es volver a apretar el botón,
no pérdida de datos. Declarado, no implementado.

## Mutación, contra el código que se embarca

Re-corrida DESPUÉS de las correcciones, porque tocar el código caduca la evidencia:
**32/32 mutantes muertos** en cuatro tandas (14 sobre el token de sesión y sus settings, 9
sobre el intercambio, 6 sobre router y middleware, 3 sobre las guardas nuevas).

Dos cosas que la re-corrida enseñó:

- **El chequeo de correspondencia volvió redundante al shape-check**, que pasó a
  SOBREVIVIR: el parse rechaza igual un valor no-PEM, así que el shape-check ya solo cambia
  el *mensaje*. Se lo hizo verificable asertando su mensaje propio, en vez de dejar un guard
  que ningún test distingue.
- **El script perdió un ancla** cuando renombré un predicado, y lo reportó como
  `ANCHOR-NOT-FOUND` en vez de pasar en silencio. Para eso está esa comprobación.
