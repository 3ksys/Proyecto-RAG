# Ledger del review 4R — `drive-sync-event-log`

| | |
|---|---|
| **Fecha** | 19 de septiembre de 2026 |
| **Target** | `merge-base(origin/dev, HEAD)..HEAD` de `feat/drive-sync-event-log` — 29 commits, 60 archivos, 12.982 inserciones |
| **Carril** | Grande → 4R completo, por migración, RLS, permisos y multitenancy |
| **Estado terminal** | `approve` del validador acotado del fix-delta |

> **Por qué este archivo existe y por qué NO es un receipt.** Los lineages del store de `gentle-ai`
> siguen siendo génesis-only, así que no hay receipt validable que obtener y no se abrió lineage
> formal. En el ciclo anterior se sacó de ahí la conclusión equivocada —*no hay receipt* se confundió
> con *no hay nada que registrar*— y el review entero existió durante horas solo como filas de
> métricas. Lo detectó `verify` y bloqueó el archivado. Este archivo es la reparación adelantada.
>
> **Ningún gate lo valida y no habilita ninguna compuerta de lifecycle.** Es el registro de qué se
> buscó, qué se encontró y cómo se resolvió.

---

## Cómo se ejecutó

| Fase | Wall clock | Tokens |
|---|---:|---:|
| Cuatro lentes, **en paralelo** | 7,5 min | 701.540 |
| Refutación, **tanda única** | 2,7 min | 78.978 |
| Corrección, **transacción única** | 89,4 min | 458.730 |
| Validador acotado del fix-delta | 6,0 min | 199.116 |
| **Total** | **105,6 min** | **1.438.364** |

**Ganancia medida de `8_parallel_readonly`**: las cuatro lentes habrían tardado **23,5 min en serie**
y tardaron **7,5 de wall clock**. Segunda medición de esa palanca sobre un review; la del ciclo
anterior dio 34,0 contra 9,6.

**Calibración**: la corrección fue el **85%** del review, contra 88% del ciclo anterior. La forma se
repite: encontrar es barato (10 min entre lentes y refutación), arreglar es caro.

---

## Hallazgos severos — 5, todos corroborados

| ID | Severidad | Lentes | Evidencia | Unidad |
|---|---|---|---|---|
| **READ-001 / RISK-003** | CRITICAL | readability + risk | determinista, **corroborado por coincidencia** | U1 |
| **RESI-001** | CRITICAL | resilience | determinista | U2 |
| **RESI-002** | CRITICAL | resilience | determinista | U3 |
| **RESI-004 + RELI-003** | CRITICAL (promovido) | resilience + reliability | determinista | U4 |
| **RISK-001** | CRITICAL | risk | inferencial → **corroborado acotado** | U5 |

**Cuatro se corroboraron sin gastar refutación.** El primero porque **dos lentes ciegas entre sí
llegaron al mismo defecto por caminos distintos**, y esa coincidencia es su corroboración; los otros
tres por ser deterministas y verificables leyendo.

### Los cuatro deterministas, en una línea cada uno

**Tres códigos del conjunto cerrado eran permanentemente ilegibles.** El listado filtra
`collection_id` por igualdad, y `unattributed`, `cursor_held` y `budget_starved` se emiten con nulo
porque el parámetro tiene default `None` y esas sedes no lo pasan. Se escribían, se contaban, y
ninguna consulta del producto podía devolverlos. El ciclo entero existe para que un archivo que
desaparece en silencio deje de desaparecer en silencio, y **el evento que lo registra no se podía
leer**. La rama de la pantalla era código muerto y su test fabricaba el dato, así que pasaba con el
defecto y sin él.

**`folder_listing` reintroducía SFV-001, y el comentario de arriba nombraba el defecto que estaba
cometiendo.** La emisión quedó fuera del `try` que restituye `pendiente`, después de escribir
`listando`, que es el único estado de carpeta que es callejón sin salida. El razonamiento del
comentario —emitir después para no varar la carpeta— es **correcto para las otras dos ramas** y está
invertido justo para ésta.

**`except Exception` no atrapa la cancelación.** Un timeout llega como `CancelledError`, que hereda
de `BaseException`. El comentario afirmaba cubrir timeout y agotamiento de memoria y no cubría
ninguno. El repo ya había pagado exactamente este error: hay un `except asyncio.CancelledError`
dedicado en el worker de ingesta cuyo comentario registra un job cancelado tras **8 h 29 min** que
dejó una fuente colgada para siempre.

**La señal que justificaba la retención infinita era de solo escritura, y mentía.** `events_emitted`
no tenía **ningún** consumidor, no salía en el resumen del cron, y valía cero en las corridas
fallidas — que es justo la ráfaga que existe para detectar. D3 apoyaba en esa columna su disparador
de reapertura: como estaba, no podía dispararse nunca. No era un contador faltante sino un **valor
falso persistido en una tabla append-only sin purga**.

---

## Qué hizo la refutación

Dos candidatos en **una sola tanda**. El presupuesto es uno por transacción, y uno o veinte cuestan
lo mismo.

**RISK-001 — `corroborated`, ACOTADO.** El endpoint publicaba hasta 300 bytes verbatim del cuerpo de
error de Google. El refutador trabajó los cuatro contra-chequeos y los cuatro fallaron: no hay
transformación en el camino (el único truncado es a 2.000 caracteres, **siete veces mayor** que los
300 que ya vienen), el hermano del endpoint **sí** clasifica a conjunto cerrado y acá no había nada
equivalente, y el alcance no era más estrecho.

**Y lo acotó a la baja en vez de agrandarlo**, dos veces: la mención de "ruta interna de Drive" es
débil porque el path contiene el `file_id`, que **ya es columna publicada del evento**; y de las dos
sedes de `removed_in_drive`, **una usa texto fijo en español** y no filtra nada de terceros.

**RESI-003 — `refuted`.** Decía que el escritor nunca descarta su engine, usando como prueba el
contraste con otro que sí lo descarta. **`dispose()` es materialmente inerte bajo `NullPool`**: no
retiene conexiones, y la conexión se cierra al salir del bloque `begin()`. O sea que lo que falta
descartar no retiene nada que descartar, y **el contraste que probaba el defecto no prueba un
defecto**. Además el engine no se crea por emisión sino ~2 por corpus por tick. Lo que sobrevive es
churn de handshakes sin medir, no agotamiento de conexiones.

---

## Qué corrigió la corrección, y qué corrigió de su propio brief

Seis unidades, 7 commits, **21 mutantes muertos**, con los 6 decisivos re-corridos contra HEAD
porque el formateador corrió después.

**Dos mediciones dieron vuelta la prescripción de U1:**

1. **La consulta base solo usa el índice bajo RLS**, porque el SQL del listado **no nombra
   `org_id`**: lo pone la policy. Medido como superusuario, la línea base es un `Seq Scan` y **la
   conclusión sale invertida**.
2. **Un `IS NULL` no puede caminar el índice ordenado.** No es una igualdad, así que el planificador
   no puede tratar la columna como constante y las pathkeys no matchean el `ORDER BY`. Forzando los
   planes a mano, **el `Sort` sigue apareciendo** — y un `Sort` sobre esa tabla es el `COUNT(*)` que
   D4 prohíbe, con otro nombre.

| Forma | Buffers |
|---|---:|
| Base | 5 |
| Con `OR collection_id IS NULL` | 1.116 |
| Con el cuarto índice, parcial | 8 |

Por eso hizo falta un **cuarto índice parcial**, agregado **editando** la migración en vez de
encadenar otra. Verificado por el orquestador: esa migración existe **solo en esta rama**.

**Dos unidades del brief estaban subdimensionadas**, y lo reportó en vez de hacer solo lo pedido: las
ramas de cancelación eran **cuatro** sedes y no dos, y los artefactos que afirmaban la atomicidad
falsa eran **nueve** y no cuatro, más uno de otra clase y un diagrama con la dirección invertida.

**Decisión de producto declarada**: el bucket sin colección quedó **opt-in**, no siempre incluido.
`unattributed` se emite una vez por archivo por cambio de feed, o sea que es el código de mayor
volumen, e incluirlo siempre inundaría la primera página de **toda** colección con eventos de
archivos que no son de ninguna. El costo asumido es de descubrimiento.

---

## Validador acotado del fix-delta — `approve`

Alcance: **solo** los 7 commits de la corrección. No reabrió el diff original. 6 de 6 unidades
`verified`, **cero defectos causados por el fix**.

**Declaró su límite de instrumento en vez de simularlo**: corrió sin shell, así que no pudo verificar
el estado de merge de la migración, reproducir el `EXPLAIN`, ni la re-corrida de mutantes. **El
orquestador verificó las dos primeras**: la migración está solo en esta rama, y **cero commits tocan
`src/` después de la ronda de mutación**, así que la evidencia no caducó — que es exactamente lo que
sí pasó en el ciclo anterior.

**Su mejor trabajo fue verificar una afirmación fuerte en vez de creerla.** La corrección afirmaba
que solo tres códigos traían texto de Drive; si eso era falso, U5 no cerraba su hallazgo. Recorrió
**los seis** `message=` del motor y encontró que `fetch_failed` **no** publica cuerpo de Google,
porque su único call site recibe `DriveExportTooLarge`, que es **la única rama de `_translate` que no
interpola `response.text[:300]`**.

### Seis reservas, ninguna escaló

1. **El bucket sin colección es de alcance ORG sobre una ruta de alcance COLECCIÓN.** Alguien con
   acceso a una sola colección lee nombres de archivo de toda la unidad de Drive de la org. No es
   defecto porque esos archivos no pertenecen a ninguna colección y el spec lo pide con esas
   palabras, pero es un ensanchamiento **declarado**. **Elevado al usuario.**
2. **El agregado del tick sigue sin contar las corridas fallidas**, mientras la fila sí las mide. El
   disparador de D3 es por corrida sobre la tabla, así que la mitad que importa quedó correcta; la
   asimetría no está declarada en ningún comentario, a diferencia de la de `drained`/`dispatched`.
3. **El docstring del test de plan cita un volumen que el test ya no crea** (10.000 contra 20.000).
   Es la forma de "medición escrita como prosa que se pone rancia" que este repo documenta.
4. **El guard de U6 cubre 4 de los 9 artefactos.** Los otros cinco quedaron corregidos sin guard.
5. **Sin test del reseteo de la pila de cursores al cambiar de bucket**, que es condición de
   corrección del keyset y no de usabilidad. El mismo agujero ya existía en dos handlers hermanos.
6. **El camino del bucket solo tiene cobertura de ejecución en integración.** Sin Docker esos tests
   se auto-saltean y esa mitad queda sin señal.

---

## Lo que este review dice sobre el proceso

Ocho clústeres de apply con instrucción explícita de contradecir al orquestador produjeron
**veinticinco correcciones**, muchas excelentes — incluido el descubrimiento de que el `NULLIF` de
**todas** las policies del repo no lo verificaba ningún test. Y aun así el 4R encontró **cinco
severos**.

**Tres de los cinco tienen la misma forma que los dos BLOCKER del ciclo anterior: el código hace algo
distinto de lo que su propio comentario afirma.** El comentario de `folder_listing` nombra el defecto
que comete; el de la cancelación promete cubrir timeouts que no cubre; el de la señal de deterioro
describe un disparador que no puede dispararse.

Ése es el argumento a favor de correr el 4R aunque la implementación venga auto-auditada: **un agente
que implementa verifica que su código hace lo que él quiso; una lente adversarial verifica que el
sistema hace lo que el contrato dice.** Y una lente de *prosa* encuentra defectos de conducta
siguiendo afirmaciones falsas hasta el código que las contradice — por segundo ciclo consecutivo.

El patrón dominante del cambio, con **ocho** instancias contadas durante apply más las del review:
**el test no podía fallar**. Dos de los hallazgos más caros aparecieron por la misma vía, y vale
escribirla como regla: **un mutante que sobrevive es más informativo que uno que muere**, porque
destapa que el test verificaba un caso distinto del que su nombre dice.
