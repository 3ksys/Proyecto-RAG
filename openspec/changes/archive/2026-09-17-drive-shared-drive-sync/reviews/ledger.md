# Ledger del review 4R — `drive-shared-drive-sync`

| | |
|---|---|
| **Fecha** | 17 de septiembre de 2026 |
| **Target** | `dev..HEAD` de `feat/drive-shared-drive-sync` — 98 archivos, 19.920 inserciones |
| **Carril** | Grande → 4R (cuatro lentes), no un lente |
| **Estado terminal** | `approve` del validador acotado del fix-delta |

> **Por qué este archivo existe, y por qué NO hay receipt.** El tooling de `gentle-ai review-start`
> está instalado (1.47.0) y hay seis lineages en el store, **todos génesis-only**: ninguna cadena de
> este repositorio avanzó nunca más allá del evento inicial, así que un receipt validable no era
> obtenible. Se decidió no abrir un lineage formal.
>
> Esa decisión fue correcta y **la conclusión que se sacó de ella no**: se confundió *"no hay receipt
> validable"* con *"no hay nada que registrar"*. El resultado fue que el 4R, la refutación, la
> corrección y el validador existieron durante horas **únicamente como filas de métricas y mensajes
> de conversación**. Lo detectó `verify` (WARNING-1), señalando que SFV-002 se perdía al archivar.
> Este archivo es la reparación.
>
> **No es un receipt y no debe usarse como tal**: ningún gate lo valida, no está ligado por hash al
> contenido revisado, y no habilita ninguna compuerta de lifecycle. Es el registro de qué se buscó,
> qué se encontró y cómo se resolvió.

---

## Cómo se ejecutó

| Fase | Agentes | Wall clock | Tokens |
|---|---|---:|---:|
| Cuatro lentes, **en paralelo** | `review-risk`, `review-reliability`, `review-resilience`, `review-readability` | 9,6 min | 990.768 |
| Refutación, **tanda única** | `review-refuter` | 4,6 min | 124.503 |
| Corrección, **transacción única** | `sdd-apply` | 141,1 min | 535.202 |
| Validador acotado del fix-delta | `review-reliability` en rol de validador | 5,4 min | 187.695 |
| **Total** | | **160,7 min** | **1.838.168** |

**Ganancia medida de `8_parallel_readonly`**: las cuatro lentes habrían tardado **34,0 min en serie**
y tardaron **9,6 de wall clock** — manda la más lenta, no la suma. Es la primera medición de esa
palanca sobre un review en este repo.

**Dato de calibración**: la corrección fue el **88%** del tiempo del review. Encontrar es barato
(19,6 min entre lentes y refutación); arreglar es caro. El repo tenía medido el review entre 2,2% y
7,2% del ciclo; acá dio **23%**, y la diferencia entera está en la corrección, no en la búsqueda.

---

## Hallazgos severos — 8, todos corroborados

Ninguno fue refutado. Ninguno quedó inconcluso.

| ID | Severidad | Lentes | Evidencia | Fix |
|---|---|---|---|---|
| **RELI-001 / RESI-004** | BLOCKER | reliability + resilience | determinista, verificado por el orquestador | `8d7d58c` |
| **RESI-001 / RISK-002** | BLOCKER | resilience + risk | determinista, verificado | `359ebf1` |
| **RISK-001** | CRITICAL | risk | determinista, verificado | `709fb1d` |
| **RESI-002** | CRITICAL | resilience | determinista, verificado | `4d42170` |
| **READ-002** | CRITICAL | readability → **promovido** | determinista, verificado | `8507e74` |
| **RELI-002** | CRITICAL | reliability | inferencial → **corroborado** por refutación | `a6a8329` |
| **RELI-003** | CRITICAL | reliability | inferencial → **corroborado** | `68d596d` |
| **RESI-003** | CRITICAL | resilience | inferencial → **corroborado** | `55c282e` |

**Cinco severos se corroboraron sin gastar refutación**, por ser deterministas y verificables
ejecutando. Para eso sirve clasificar por clase de evidencia: lo determinista se comprueba, no se
debate.

**Dos lentes ciegas entre sí llegaron al mismo hallazgo, dos veces** — el backstop inexistente y el
techo de tamaño ausente. Esa coincidencia **es** su corroboración.

### Los dos BLOCKER, en una línea cada uno

**El cron nunca recogía una carpeta `pendiente`.** Tres caminos del código prometían un backstop que
no existía: `run_drive_sync` solo barría cursores, nadie llamaba `run_initial`, y ninguna consulta
seleccionaba colecciones por `drive_sync_state`. El peor camino era **la secuencia normal de
rollout**: con el flag apagado se vincula una carpeta, se prende el flag, y esa carpeta no sincroniza
nunca — con la UI mostrando `pendiente`, el cron logueando `ok` y ningún test fallando.

**La materialización no tenía techo de tamaño.** El camino HTTP tiene `upload_max_bytes` con 413 y
topes por formato; el camino de Drive encolaba el mismo `ingest_source` **salteándose los dos**. Con
`max_jobs = 1` y el worker compartido entre tenants, un archivo grande mata la ingesta de todos — y
como la fila queda `pending`, es la primera del tick siguiente: **bucle de OOM cada 15 minutos**.

### La promoción de severidad

**READ-002** lo encontró la lente de *legibilidad* como WARNING —un log que dice *"la fuente queda
failed"* cuando la escritura está dentro de un `if`—, pero su consecuencia es de comportamiento: un
fallo terminal sobre un archivo **ya ingerido** publica `synced`. El orquestador lo promovió a
CRITICAL tras verificarlo. **Una lente de prosa encontró un defecto de conducta** siguiendo una
afirmación falsa hasta el código que la contradecía.

---

## Qué hizo la refutación

Los tres inferenciales entraron en **una sola tanda** — el presupuesto es uno por transacción, y uno
o veinte candidatos cuestan lo mismo. Devolvió `corroborated` en los tres, con trabajo real:

- En **RELI-002**, el contra-chequeo decisivo falló: `soft_delete_source_chunks` **no escribe nada en
  `sources`**, así que ninguna de las dos delete-fences puede ver un corte.
- En **RESI-003**, el mejor candidato a refutación —que el presupuesto se recalcula por corpus—
  **falló en la dirección equivocada**: recalcular hace la inanición **determinística** en vez de
  accidental.
- En **RELI-003** **acotó el hallazgo en vez de agrandarlo**: la premisa alcanzable no es que el
  archivo se edite (eso cambiaría el hash y se auto-curaría) sino cualquier evento con los **mismos
  bytes exportados** — un rename, un re-guardado. Más estrecha y más probable.

---

## Qué corrigió la corrección, y qué corrigió de su propio brief

Las ocho unidades quedaron cerradas en 10 commits, cada una con su RED observado y su límite de
rollback independiente. **Seis mutantes muertos por aserción** contra el código que se embarcaba.

**Corrigió dos diseños del orquestador:**

- El piso de reparto `max(1, budget // n)` escrito plano **rompía la invariante de D16**: despacha un
  job por corpus con la cola ya en el techo. Se aplica solo cuando hay capacidad real.
- `resolve_max_bytes` **no es importable** desde `application/` — el import-linter pone `api` por
  encima. Se inyecta como callable desde la raíz de composición.

**Y declaró dos límites en vez de acomodarlos**: C-6 no cubre la reingesta con chunks viejos vivos, y
C-2 no protege la memoria del worker de sync durante un export (acotar la lectura exigiría cambiar la
firma del puerto).

**El hallazgo que no estaba en ningún ledger**: una guarda preexistente asertaba que `collections`
tiene **exactamente una** policy, y la nueva la ponía en rojo. En vez de ampliarla para que pasara,
**la endureció** — y midió por qué: sin la cláusula `TO`, el rol de la aplicación pasaba a ver **dos
filas de dos organizaciones distintas**. Una policy permisiva sin `TO` le entrega a cada tenant las
carpetas vinculadas de todos los demás.

> **Lección reutilizable, más allá de este cambio: una policy de RLS sin cláusula `TO` es permisiva
> para todos los roles y se combina con OR.** No se ve leyendo la migración —la policy *parece*
> restrictiva por su `USING`— y solo aparece midiendo qué ve cada rol.

---

## Decisión de seguridad tomada por el usuario

**Aceptada** el 2026-09-17: la corrección de C-1 amplía la superficie cross-tenant del rol
`mobeats_drive_sync` con una segunda policy sobre `collections`. D20 la había mantenido
deliberadamente en "solo cursores".

Verificado que es angosta: `FOR SELECT`, con cláusula **`TO mobeats_drive_sync`**, filas restringidas
a `pendiente` con identidad resuelta, y `GRANT` de **cinco columnas** — `name` y `sensitivity` dan
`permission denied` incluso sobre filas que la policy permite, con test que lo asserta.

**Alternativa que no se vio a tiempo, anotada para un ciclo futuro**: **crear la fila de cursor al
vincular**. El barrido cross-tenant que ya existe descubriría el corpus, y las carpetas `pendiente`
de ese org se buscarían con el **rol de aplicación** y el GUC puesto — sin tocar `collections`
cross-tenant y con D20 intacto. Es más limpia. Se descartó porque el presupuesto de corrección estaba
consumido y rehacerla exigía un lineage nuevo, a cambio de una diferencia de superficie chica sobre
una policy ya medida.

---

## Validador acotado del fix-delta — `approve`

Alcance: **solo** `780bee9..f245163`. No reabrió el diff original. 8 de 8 unidades `verified` con su
`file:line`.

Verificó **los cuatro casos de borde del reparto** en vez de creerle al test —cero y un corpus no
dividen; la división exacta da 10 y después 5 porque la profundidad se re-lee por corpus; el piso no
puede despachar sobre el techo porque `budget == 0` corta antes— y confirmó que **los dobles nuevos
no son más permisivos que la base**, que es el defecto que apareció cuatro veces en este ciclo.

### Reservas escritas, sin escalar

**SFV-001** — `WARNING`, `deterministic`. El log del rescate afirmaba *"la carpeta sigue pendiente y
el tick siguiente la reintenta"*, y eso era **falso** para todo fallo posterior a que la carpeta
pasara a `listando`: nadie escribía nunca `listando → pendiente`, y la consulta de rescate filtra por
`pendiente`. Una carpeta cuyo listado inicial se cortaba quedaba invisible para siempre.

No escaló porque el callejón vivía en código que el delta del fix no tocó. **Arreglado después como
trabajo nuevo**: `108b136` (el `try/except` que restituye `pendiente` y propaga) y `5ec31c5` (el
invariante de entrada de `run_initial_sync`, que no estaba escrito en ningún lado).

**SFV-002** — `SUGGESTION`, `deterministic`, **reportada y NO arreglada**. `list_pending_initial_syncs()`
está sin guardar dentro del `try` del cron, así que un fallo de la consulta cross-tenant nueva —el
caso obvio: código desplegado antes de `alembic upgrade head`, que da `permission denied for table
collections`— **aborta el tick entero**, incluido el barrido de corpus que antes funcionaba. Misma
forma que el `list_corpora()` preexistente, también sin guardar. Queda registrada acá porque era el
único lugar donde existía.

---

## Lo que el review NO cubrió

- **Tres commits quedaron fuera del snapshot del 4R**: `f245163`, `108b136` y `5ec31c5`, todos
  posteriores al `approve`. Los tests de `108b136` se revisaron y no son vacuos (pares
  positivo/negativo reales), pero **no pasaron por lente**.
- **La evidencia de mutación de la tarea 4.5 caducó** por culpa de esta misma corrección: ocho
  commits tocaron los archivos mutados y los md5 dejaron de coincidir, justo en las dos fronteras de
  seguridad. Lo detectó `verify` (CRITICAL-1) y se re-corrió después contra HEAD.
- **No hay receipt**: ningún gate de lifecycle tiene qué validar al commitear, pushear o archivar.

---

## Límites residuales, declarados y aceptados

| | |
|---|---|
| **C-6** | no cubre la reingesta con chunks viejos vivos — misma carrera, otra premisa |
| **C-2** | no protege la memoria del worker de sync durante un export; el chequeo es post-transferencia |
| **C-8** | no elimina la asimetría del orden fijo: el primer corpus se lleva la porción mayor. Degradación proporcional, no inanición |
| **C-7** | cobra una reingesta de bytes idénticos cuando el feed reporta un archivo dos veces antes de su primer despacho |
| **Alembic** | el head se movió dos revisiones; los entornos necesitan `alembic upgrade head` antes de que el código corra |

---

## Lo que este review dice sobre el proceso

Ocho tandas de `apply` con instrucción explícita de contradecir al orquestador produjeron **74
hallazgos**, y aun así el 4R encontró **dos BLOCKER**. Los dos comparten forma: **funcionan en los
tests y no existen en producción** — el backstop porque nadie lo escribió, el techo de tamaño porque
el camino de Drive no atraviesa el router donde vive la guarda.

Ese es el argumento a favor de correr el 4R aunque la implementación venga auto-auditada: **un agente
que implementa verifica que su código hace lo que él quiso; una lente adversarial verifica que el
sistema hace lo que el contrato dice.** No son la misma pregunta.

Y el patrón dominante del cambio entero, con siete instancias contadas: **fallas silenciosas con todo
en verde**. Todas se ven idénticas desde afuera — la suite pasa, el cron loguea `ok`, y nada funciona.
