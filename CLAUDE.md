# Reglas de trabajo — mobeats-kb

Este archivo se carga en **cada** sesión, así que contiene únicamente lo que debe **regir**.
Los hechos viven en otro lado y no se duplican acá:

- **Stack, comandos, gates, umbrales de coverage** → `openspec/config.yaml` y el topic Engram
  `sdd-init/ai-knowledgebase`.
- **Evidencia, mediciones y descubrimientos** → Engram (`mem_search`).
- **Estado de un cambio en curso** → `openspec/changes/<change>/`.

---

## Velocidad — premisa nº 1 (decidido 2026-08-21, con medición)

Hay **dos mediciones**, de poblaciones distintas, y por eso no se promedian:

| Medición | Población | apply | corrección | review | planificación |
|---|---|---|---|---|---|
| 2026-08-21 | 4 días, 21 cambios, 28 h | 62,7% | 7,6% | 7,2% | 6,5% |
| 2026-09-08 | 1 ciclo Grande, 124 filas, 62,7 h | **68,1%** | **15,7%** | 2,2% | 7,0% |

**El porcentaje vigente NO se escribe acá, se consulta en el ledger** — misma regla que
para las palancas, y por el mismo motivo: van cuatro cifras de este archivo que se
pudrieron entre que se escribieron y que alguien las usó. Lo que sí es robusto y no
depende de la población está abajo.

Que la corrección subiera de 7,6% a 15,7% **no es una regresión**: es lo que cuesta que el
review encuentre cosas. En la línea base no había corrección porque el review no encontraba
nada.

Lo que el ajuste consiguió: **planificación cayó de 26,1% a 6,5%** — son los tres carriles
salteando `propose` y `design`. Esa ganancia ya está cobrada.

Lo que queda: **apply es el costo dominante**, y **3 cambios de carril Grande se comieron 53% de
las 28 h**. La palanca no es ejecutar Grande más rápido, es entrar menos veces.

El review es la fase más barata y la de mayor rendimiento por minuto: 7,2% del ciclo, y en dos
cambios encontró un CRITICAL, un WARNING y tres tests vacuos que 1140 tests verdes no veían. Que la
corrección pasara de 0% a 7,6% no es una regresión: en la línea base no había corrección porque el
review no encontraba nada.

1. **Docker arriba antes de cualquier fase que toque persistencia.** Los tests de integración usan
   testcontainers y solo necesitan el daemon; los puertos fijos son irrelevantes. Verificar con
   `docker version`, NUNCA con los puertos. Sin daemon, 46 tests de integración cuestan 30 s y dan
   cero señal: se auto-saltean y la suite reporta éxito igual.
2. **Suite completa UNA vez por cambio, NO NEGOCIABLE**, en la fase de gates. Dentro de apply,
   solo dirigido. El set dirigido MUST incluir siempre los guards transversales (`token-ledger`,
   `text-field`, contraste, `no-light-mode`, `no-viewport-height-in-app-shell-pages`) porque son
   los que cruzan archivos.
   Medido: estuvo apagada en **14 de 24** filas que la registran, y saltearla ya costó **18 tests
   rotos en un commit reportado como verde** — el set dirigido omitía el único archivo que mockeaba
   la función cambiada. **Un set dirigido es ciego exactamente donde está el cambio.**

   **Cuánto cuesta, medido el 2026-08-31 (antes solo estaba el número del frontend):**

   | suite | sin coverage | con coverage |
   |---|---|---|
   | frontend (130 archivos, 1233 tests) | ~4,5 min | — |
   | backend (1904 tests + 1 skip) | **37,2 min** | **89,1 min** |

   El coverage cuesta **2,4×**: agrega ~52 min. No es gate —no hay `--cov-fail-under` global— y la
   unidad de cobertura de este repo es la mutación, no el porcentaje, así que **en local se corre
   con `--no-cov`** y el número real lo produce CI.

   Y el costo sin coverage está **concentrado en dos archivos**: `test_xlsx_memory_ceiling.py` y
   `test_json_memory_ceiling.py` son el **91% del tiempo de unit**; un solo test tarda 11,2 min.
   Son caros POR DISEÑO —construyen workbooks grandes para medir techos de memoria— así que **no se
   recortan, se aíslan**: correr el resto de unit toma **6,5 min** medidos (yo había estimado ~1 min
   restando slices, y la medición directa me corrigió), lo que permite iterar rápido y pagar los dos
   archivos pesados una sola vez, en gates.

   **Pero el tiempo de esos dos archivos NO es reproducible, y por eso no sirve como línea base.**
   Tres mediciones del mismo par: **26,7 min** (la que estaba acá), **40,5 min** (2026-09-02,
   corriendo en paralelo con mutación, mypy y frontend) y **15,8 min** (2026-09-02, aislados). Span
   de 2,5× entre extremos, y **1,7× entre dos mediciones que ambas se creían aisladas**. Lo que SÍ
   es robusto en las tres es la conclusión estructural —dominan el tiempo de unit, así que se
   aíslan— y eso es lo único que se debe citar. Cualquier número puntual de este par es una anécdota
   de la carga de máquina de ese momento; si hace falta un número, se mide en el momento.

   Consecuencia práctica: la suite completa del backend **no cabe en una sola llamada de 10 min**.
   Partirla por lista ordenada de archivos (determinístico, reproducible) es lo que funciona; ver
   los gotchas de tooling sobre exit codes pipeados y `--durations`.
3. **Batches de apply por clúster de dependencias**, techo ~250k tokens y **piso ~4 unidades**.
   **Mantener el checkpoint del orquestador entre clústeres**: el batcheo es lo que atrapó tres
   errores de planificación antes de que llegaran al final.
   El piso tiene contraprueba en los propios datos: `D.6` hizo 2 puntos a **10,7 min/punto** y
   `D-ii` hizo 6 a **6,9**. El costo fijo por agente —arranque, lectura de contexto, gates— no se
   divide entre 2 igual que entre 6. Batchear mide **2,14× más barato por unidad** y estuvo apagado
   en 14 de 22. No delegar menos de ~4 unidades salvo que sea bloqueante.
4. **Tres carriles por RIESGO** (no por conteo de archivos — el tamaño NUNCA escala el tier):

   | Carril | Criterio | Proceso |
   |---|---|---|
   | **Chico** | sin migración, sin capability nueva, sin auth/RLS | spec delta de 1 página + tasks inline → apply 1 batch → 1 lente |
   | **Medio** | capability nueva o varios módulos, sin migración ni auth | explore corto + spec + tasks (sin propose ni design) → apply 1-2 batches → 1 lente |
   | **Grande** | migración, auth, RLS, permisos, multitenancy | ciclo completo + 4R |

   Revisable: si un cambio cosmético de muchos archivos cae en Chico y se revisa de menos, se
   ajusta el criterio.

5. **Agrupar en UN ciclo lo que exige carril Grande.** Dos migraciones separadas cuestan dos ciclos
   completos; juntas cuestan uno. Antes de abrir un Grande, preguntar qué otra necesidad conocida de
   schema, auth o RLS puede entrar en el mismo ciclo.

## Antes de delegar — tres preguntas que ya fallaron

El costo dominante ya no es el proceso, es **lo que se decide antes de delegar**. Los dos hallazgos
más caros de la sesión del 08-23 eran sabibles en diseño y no requerían un lente ni un test.

Antes de escribir el brief, responder las tres:

1. **¿Qué pierde el usuario que hoy tiene?** Atrapó un ciclo de orden de dos estados que volvía
   inalcanzable el orden de fetch (`created_at DESC`, y el cliente no puede reconstruirlo porque el
   campo no viaja en la respuesta). Ningún gate hace esta pregunta.
2. **¿Qué pasa si esta operación async resuelve cuando el componente ya no está?** El `onSuccess`
   de nivel hook de TanStack sobrevive al desmontaje. Habría atrapado un CRITICAL que costó
   **25,5 min y 198k tokens** de transacción de corrección.
3. **¿Qué controles navegan a la URL que este cambio congela?** Un `<Link>` a la URL actual no
   produce cambio de estado. Es el bug de "Nueva consulta", reportado dos veces.

**Y el brief lleva el diseño RESUELTO, no la consigna de resolverlo.** Medido: cuando el
diagnóstico va resuelto, el agente no gasta presupuesto redescubriéndolo y encima aporta lo que
faltó — apareció una dependencia de `box-sizing` que el orquestador no había visto. Pedirle
explícitamente que **reporte contradicciones con el brief** es la palanca más barata que hay: van
cuatro correcciones de agente en un día y las cuatro acertadas, una de ellas invalidando una
prescripción que habría dejado una guarda tautológica.

## Medir, y declarar el carril

**Al empezar un cambio, declarar el carril en una línea** antes de elegir fases: "esto es Medio
porque agrega capability y no toca migración ni auth". Si se clasifica en silencio, una
clasificación equivocada es invisible; dicha en voz alta, el usuario la puede vetar antes de que
cueste.

**En cada checkpoint de fase, agregar una fila con `task metrics:row -- ...`.** No se tipea el
JSON a mano. El dato ya llega solo: `duration_ms`, `subagent_tokens` y `tool_uses` vienen en la
notificación del agente que terminó. Formato y consulta en `openspec/metrics/README.md`.

La fila MUST llevar **modelo y `effort`**. Sin los dos, un ciclo más lento no se puede atribuir al
modelo, al effort o al trabajo, y el effort es el dial más caro de los dos.

**El `effort` lo estampa el script, no se declara.** Sale de `$CLAUDE_EFFORT`, con
`~/.claude/settings.json:effortLevel` como respaldo. Durante mucho tiempo se creyó que no era
observable —hay 18 filas que lo dicen textualmente— y era falso: un `env | grep` lo refutaba. El
**modelo** sí hay que declararlo en `--agent "rol (modelo)"`, porque ese no está expuesto en
ninguna variable ni archivo de configuración.

**La fila la escribe SIEMPRE el orquestador, nunca el agente.** Un agente NO PUEDE ver su propio
wall clock ni su consumo de tokens: ese dato solo existe en la notificación. Cuando se le pidió que
la escribiera, declaró **76 min contra 55,2 medidos** — 38% de sobredeclaración — y todas las
filas con `subagent_tokens: 0`. Una autoestimación indistinguible de una medición envenena la
comparación, que es lo único para lo que existe el archivo. **Si no hay medición, la fila va sin
número y se dice por qué; no se inventa.**

Registrar también **qué palancas estuvieron activas** (`--levers`). Sin eso la comparación entre
ciclos no es atribuible: se vería que un ciclo tardó menos sin poder decir por qué. Palancas
vigentes: `1_docker_up`, `2_suite_once`, `3_big_batches`, `4_lanes`, `5_group_grande`,
`6_scoped_mutation`, `7_design_resolved_before_delegating`, `8_parallel_readonly`,
`9_parallel_writers`. El script rechaza cualquier otra, así que agregar una palanca nueva
obliga a tocar `LEVERS_VIGENTES` y este archivo juntos.

### Las dos palancas de paralelización van SEPARADAS

Agregadas el 2026-09-02. **Este párrafo decía "las dos en 0-on: todavía no se probó
ninguna" y era FALSO**: al medirlo el 2026-09-07 sobre 271 filas daban **28 y 16**
activaciones. Es el mismo defecto que este archivo ya documenta para otras dos cifras, y por
eso la regla es: **el estado de una palanca NO se escribe acá, se consulta en el ledger**
(`openspec/metrics/sdd-cycle-times.jsonl`, o `task metrics:compare`).

Y una advertencia para leer ese conteo: **una activación no es un beneficio**. 28 filas dicen
que la palanca estuvo prendida, no que sirvió. La única ganancia medida hasta hoy es del
2026-09-07: tres auditorías de solo lectura lanzadas en un mismo mensaje, **18,7 min en serie
contra 7,8 de wall clock** —manda la más lenta— sin un solo archivo compartido entre ellas.

| Palanca | Qué significa | Riesgo |
|---|---|---|
| `8_parallel_readonly` | Varios agentes de solo lectura lanzados **en un mismo mensaje**, para que corran concurrentes | Ninguno. Su único modo de falla es olvidarse |
| `9_parallel_writers` | Escritores en **worktrees aislados** | Real: alguien paga el merge, y sin aislamiento da lecturas corruptas |

**Por qué no son una sola palanca.** Paralelizar lectura tiene riesgo cero y costo de merge
cero. Paralelizar escritores puede **perder** tiempo. Con una sola palanca, un ciclo donde la
lectura ayudó y la escritura perjudicó netearía en "sin efecto" y se concluiría mal — que es
exactamente el defecto de atribución que este archivo existe para evitar.

`9_parallel_writers` **exige `--note` con detalle**, y el script lo rechaza sin ella: decir
"paralelizamos" sin cuántos agentes corrieron, sobre qué archivos y si hubo costo de merge no
es atribuible.

**Advertencia sobre el piso.** El dato medido dice que batchear es **2,14× más barato por
unidad**, porque el costo fijo por agente —arranque, lectura de contexto, gates— no se divide.
Dos agentes de 2 unidades es **peor** que uno de 4. Paralelizar `apply` solo tiene sentido entre
clústeres que ya superan el piso de ~4 unidades cada uno.

**Y lo que NO se paraleliza, por naturaleza:** un rename que toca cientos de archivos. El
`projects → collections` del ADR-040 son 229 archivos y cinco FKs compuestas; dos worktrees
renombrando el mismo símbolo colisionan en casi todos, y el merge cuesta más que la ejecución.
Ese cambio es de escritor único.

**La regla de retiro por 0-on ya no le aplica a ninguna de las dos**: al 2026-09-07 las dos
tienen activaciones. Sigue vigente como criterio general —una palanca que nunca se activa no
prueba su premisa y solo ocupa lugar, que es por lo que se retiró `7_short_briefs`— pero
**antes de aplicarla hay que contar en el ledger, no leerlo de este archivo**.

**`7_short_briefs` queda RETIRADA.** Figuraba 0-on / 35-off: nunca se activó, así que su premisa
nunca se probó, y la evidencia la contradice — las dos mayores ganancias de apply vinieron de
briefs LARGOS con el diseño resuelto. La reemplaza `7_design_resolved_before_delegating`.

**Esta regla dejó de ser pasiva el 2026-09-02.** Era pasiva y estaba fallando; atarla al
checkpoint del orquestador no alcanzó. Ahora hay dos cosas que la sostienen sin depender de que
alguien se acuerde:

- `task metrics:row` **estampa** el effort y **deriva** el wall clock de `--duration-ms`. No
  existe un flag para pasar el wall clock a mano, así que una autoestimación no puede entrar
  aunque se quiera.
- `task ci:validate` corre `metrics.py health --strict`, que **falla** si una fila posterior a la
  fecha de corte no tiene un effort atribuible. Verificado que corta de verdad, no que esté de
  adorno.

**El wall clock de una fila puede mentir, y hay un chequeo que lo delata.** Un mismo `task-id`
puede notificar **dos veces**, y la segunda cronometra un bucle de espera muerto: el reloj se
infla y el conteo de tokens no. Por eso `task metrics:health` reporta las filas cuyo
**tokens/minuto** cae por debajo de **un tercio de la mediana de su fase**.

El cociente sirve porque es una **tasa de generación**: los tokens de razonamiento se producen
en serie igual que los visibles, así que no debería moverse mucho entre filas de la misma fase.
Cuando se mueve 3×, lo que cambió es el denominador. Medido el 2026-09-08: `apply` en `high`
parecía costar **4× más** que en `medium` —y habría sido el hallazgo del informe— hasta que el
cociente mostró 2.129 contra 6.299 tok/min. No era trabajo más duro, era reloj inflado; en
`spec`, donde el par está sano, los dos efforts difieren 10%.

**No es un gate**: una fila genuinamente lenta existe. Se reporta y se decide. Y el umbral sale
del dato, no de la intuición: nueve de once fases tienen su piso entre 0,40 y 0,83 de su propia
mediana, y solo las filas ya identificadas como infladas bajan a 0,17.

**El estado actual no se escribe acá: se consulta con `task metrics:health`.** Los dos números que
estaban en este párrafo se pusieron rancios, que es lo que le pasa a toda medición escrita como
prosa. Al re-medirlos el 2026-09-02: el de `effort` se reproducía exacto (7 sobre las primeras 107
filas, con "usable" queriendo decir un valor de `{low,medium,high,xhigh}` y no la cadena
`"default"`), y el de `levers` **no se reproducía bajo ninguna lectura** — 41 por presencia de la
clave sobre esas mismas 107, 84 sobre las 150 de hoy, 3 si se restringe a filas de tipo `cycle`.
Ninguno da 6, y queda como discrepancia sin explicar.

Lo que sigue valiendo, y no depende de ningún número: **mientras esos dos campos falten en una
fila, cualquier afirmación de que una palanca funcionó es una impresión, no una medición**, y hay
que decirlo así.

## Effort y modelo por fase — HIPOTESIS, no medicion

**La heuristica de como elegir el effort esta en el `CLAUDE.md` global** (*How to pick the effort:
follow the bottleneck*). Aca va solo el mapeo a las fases de este repo.

**Esta tabla es una hipotesis.** Al 2026-09-02, `task metrics:compare` reporta **2 filas
comparables** en todo el ledger: ninguna fase tiene dos efforts medidos, y **ninguna tiene una
comparacion valida entre modelos**. Ni una celda esta respaldada por evidencia.

Hubo dos intentos fallidos de sacar una conclusion de estos datos, y los dos eran artefactos de
parseo:

1. `apply` parecia tener 16 modelos distintos. Eran descripciones entre parentesis que el extractor
   confundia con el modelo.
2. `apply/opus` parecia empatar con `apply/sonnet` en wall clock (32,0 contra 34,8 min). Tres de
   esas cinco filas eran del **orquestador inline**, que siempre corre Opus y por lo tanto no es una
   eleccion de modelo. Delegadas quedan **n=2**, ambas de cambios chicos, contra **n=24** de Sonnet
   que incluye el ciclo mas grande del repo. No hay comparacion.

**Moraleja para leer este archivo: `compare` excluye las filas inline y avisa con `n<3`. Si una
conclusion no sobrevive a esos dos filtros, no es una conclusion.**

**Modelo: Opus en todas las fases** (decidido 2026-09-02). El costo por token no es una
restriccion hoy, y **no existe ninguna medicion que respalde bajar a Sonnet en ninguna fase**. Ante
la ausencia de evidencia, se elige el modelo mas capaz.

Consecuencia que hay que aceptar con los ojos abiertos: con el modelo constante, la columna
`modelo` **deja de tener contraste** y nunca se va a poder aprender si Sonnet alcanzaba. Es el mismo
efecto de seleccion que hizo invalidables los datos anteriores. Se acepta porque **solo vale la pena
conservar variacion en un dial sobre el que uno actuaria**: si el costo no aprieta, la respuesta
"Sonnet alcanzaba" no cambiaria nada.

El effort SI sigue variando por fase, porque su costo en tiempo **no lo elimina ningun presupuesto**:
los tokens de razonamiento se generan en serie.

| Fase | Effort | Por que ese effort |
|---|---|---|
| `explore` | `medium` | Domina el I/O: leer archivos y grepear. Pensar mas no acelera leer |
| `propose` | `high` | Decide alcance y encuadre, y un encuadre malo se paga en todas las fases siguientes |
| `spec` | `medium` | **MEDIDO, no hipótesis** (2026-09-08): `high` cuesta **46% más** de wall clock (14,2 contra 9,7 min/fila) con tasas de generación compatibles, n=6 y n=14. Es la única celda del ciclo con n≥3 de los dos lados |
| `design` | `high` | Es la fase de decidir. Es donde el effort rinde |
| `tasks` | `medium` | Parte en unidades un diseno ya resuelto |
| `apply` | `medium` | "Escribi el codigo que las tareas describen" |
| `review` (lentes) | `high` | El trabajo es *intentar refutar*, que es busqueda pura |
| `correction` | `high` | Razonar **por que** un fix es correcto. Un fix mal razonado embarca el bug que el review acababa de cazar |
| `verify` | `medium` | Ejecuta gates y contrasta contra el contrato |
| `gates` | `medium` | Es I/O puro: la suite tarda lo mismo a cualquier effort |
| `archive` | `medium` | Mecanico |

**`xhigh` no figura en ninguna fila a proposito.** Se reserva para un problema de correccion
genuinamente dificil donde equivocarse sale caro, y eso no es una fase: es una situacion que
aparece dentro de una. Cuando aparezca, se sube para ese paso y se baja despues.

### Declarar la config antes de arrancar

El `CLAUDE.md` global ya lo manda: **una o dos lineas con la config recomendada, antes de empezar
un cambio de tamano real. No preguntar — recomendar y seguir salvo correccion.**

Se incumplio en la pasada de requerimientos del 2026-09-02: no se declaro nada y corrio entera en
`xhigh`, que es justo lo que la tabla de arriba desaconseja para trabajo dominado por I/O. La regla
existia; lo que falto fue cumplirla.

Con la fila de metricas escrita por `task metrics:row`, lo declarado y lo que efectivamente corrio
quedan comparables, porque el effort se estampa del entorno y no de lo que alguien dijo que iba a
usar.

### Como se revisa esta tabla

Con `task metrics:compare`, que agrupa por fase x effort x modelo y **muestra el `n` de cada
celda**. Dos reglas al leerla:

1. **Una celda con `n < 3` es una anecdota.** Este repo ya se quemo: dos mediciones del mismo par
   de tests, ambas creyendose aisladas, difirieron **1,7x**, y el span entre extremos fue **2,5x**.
2. **Mismo effort no es mismo trabajo.** Una fase mas lenta puede serlo por el effort, por el
   modelo, o porque la unidad era mas grande. Sin el tamano de la unidad el contraste orienta pero
   no prueba.

Cada vez que una celda se revise contra datos, cambiar el "por que" de esa fila por la medicion que
lo respalda. Mientras diga un razonamiento y no un numero, sigue siendo hipotesis.

## Lo que NO se recorta para ganar velocidad

- **Mutación obligatoria donde el código es un guard o una frontera de seguridad**; opcional en el
  resto. Las mutaciones son la actividad con mayor rendimiento por minuto medido: encontraron un
  guard verde por coincidencia con dos bugs cancelándose, cinco tests que pasaban por una razón
  distinta a su nombre, un `INSERT` que era no-op silencioso, y un título de 81 caracteres que el
  propio endpoint rechazaba.
- **No escribir tests de integración sin base de datos corriendo.** Se paga el costo entero de
  autoría y se recibe cero señal. Si el stack no está, se declara y se difiere.
- **Un test se marca hecho solo con evidencia ejecutada.** Un test salteado es indistinguible de
  uno que pasa. Con `KB_REQUIRE_INTEGRATION=1` un salteo es un fallo.
- **La unidad de cobertura es la mutación, no el porcentaje.** El frontend está en ~95% de
  statements contra un gate de 80, y los tests son el **60-70% de las líneas escritas** de un
  cambio. Pero más tests no fue más cobertura: en dos cambios aparecieron **tres tests que no
  podían fallar**, inflando el porcentaje sin verificar nada. Los tres compartían forma — la
  aserción pasaba con la implementación correcta Y con la incorrecta, y **el nombre del test era lo
  que mentía, no el código**. Ninguno lo encontró la suite verde: dos por mutación, uno por el
  lente. Antes de dar por cubierto un contrato, mutar lo que la aserción lee y confirmar el rojo.
- **La mutación se corre AL FINAL, contra el código que se embarca.** La evidencia de mutación
  caduca: si un gate obliga a tocar el código después de correrla, ya no cubre lo que se commitea.

## Tooling — gotchas que ya costaron tiempo

- **`gentle-ai review-start` descarta los untracked en silencio.** Hay que pasar
  `--intended-untracked-manifest <path>`, flag que NO figura en `--help`. Sin él el target omite
  todos los archivos nuevos y el receipt miente.
- **`policy_hash` liga los BYTES de la política.** Escribirla y revisarla ANTES de `review-start`;
  editarla después obliga a un lineage nuevo.
- **Antes de `review-start`, el árbol NO debe tener modificaciones ajenas al cambio.** La mitad
  trackeada del target se llena con CUALQUIER archivo modificado, sin importar si pertenece al
  cambio: pasó tres veces con `design.md`/`tasks.md`/un spec, y con `openspec/config.yaml` editado
  por una decisión de proceso. Excluirlos del manifest no alcanza — el manifest solo cubre los
  untracked. Commitear o guardar aparte lo ajeno ANTES de arrancar.
- **Un lineage no se puede re-apuntar** (`review-start` es génesis, exige predecesor vacío) y
  `escalated` es estado **terminal**: no habilita otra corrección ni otra validación acotada.
- **Escribir markdown con backticks nunca desde un string de shell** — el shell los sustituye por
  comandos. Heredoc citado o escritura directa.
- **Revertir una mutación con `cp` desde backup, jamás `git checkout --`**: en un árbol sin
  commitear, checkout destruye trabajo no commiteado junto con la mutación.
- **Pipear la salida de un test runner le roba su exit code.** `pytest ... | tail -8` deja como
  estado del pipeline el de `tail`, que siempre triunfa: una corrida con `1 ERROR` reportó
  **exit 0** y me lo creí. Leer `${PIPESTATUS[0]}`, o no pipear y redirigir a archivo. El mismo
  pipe además **buffea todo hasta el final**, así que el archivo de salida queda en 0 bytes —
  89 minutos sin ninguna forma de ver progreso ni de saber si el proceso está vivo.
- **Una suite que parece colgada: correr `--durations` ANTES de concluir que murió.** Interpreté
  un archivo de salida congelado como "proceso matado por timeout" tres veces y las tres estaba
  equivocado: pytest estaba adentro de UN test durante 11,2 minutos
  (`test_xlsx_memory_ceiling.py`). Lo que costó esa conclusión no fue tiempo sino **evidencia**:
  borré tres testcontainers creyéndolos huérfanos cuando eran de la corrida VIVA, y el `ERROR`
  que apareció ya no se pudo atribuir a nada. Se reprodujo limpio después y no reapareció, o sea
  que era artefacto de la contaminación. **El resultado de una corrida que uno manipuló no es
  evidencia**, ni a favor ni en contra.
- **`ruff format` puede mover un `# type: ignore` fuera de su línea de error y desactivarlo en
  silencio.** Medido el 2026-09-01: al envolver una expresión en varias líneas, el formateo dejó el
  `# type: ignore[arg-type]` en una línea que ya no tenía el error, y **27 errores `arg-type`
  quedaron sin cubrir** sin que nada lo dijera. Se detectó comparando con `git stash` que mypy
  estaba limpio antes de la edición. Si `mypy` empieza a reportar errores en un archivo que solo se
  reformateó, mirar dónde quedó el `type: ignore` antes de tocar el tipo. La forma segura es una
  llamada por línea, de modo que el comentario no pueda separarse de su error.
- **`cat >>` desde Git Bash escribe LF, y este repo mezcla finales de línea por archivo.** Medido
  el 2026-09-02: al apendear a dos archivos de test que estaban en CRLF quedaron con finales
  mixtos, y `ruff format --check` quiso reescribir **todo el bloque apendeado**. Si se saltea ese
  gate —el mismo que ya puso el pipeline en rojo una vez— se embarca una reescritura de finales de
  línea de archivo entero y **el diff queda irrevisable**, tapando el cambio real. Normalizar en
  modo binario después de apendear. Ojo también con el aviso `LF will be replaced by CRLF`: dice
  que el árbol de trabajo y lo que git va a checkoutear NO coinciden.
- **Un backup para revertir con `cp` se pone RANCIO.** La regla de revertir con `cp` y nunca con
  `git checkout --` tiene un modo de falla propio: si el backup se tomó ANTES de ediciones
  intermedias al mismo archivo, revertir una mutación posterior desde él **destruye esas ediciones
  en silencio**. Pasó dentro de la transacción de corrección del 2026-09-02: el `.bak` era de HEAD
  y dos unidades de trabajo habían editado ese archivo después. Re-tomar el backup inmediatamente
  antes de cada ronda de mutación, y verificar por hash las dos veces: antes de mutar y después de
  revertir.
- **Un reemplazo de string que no matchea nada se ve EXACTAMENTE igual que uno exitoso.** Es la
  misma familia que "verificar que la mutación se aplicó", pero en edición de archivos, y aparece de
  dos formas medidas el 2026-09-02:
  1. **El heredoc de Bash colapsa `\n` a `
`**, así que un reemplazo que apuntaba a un
     backslash-n literal (dentro de un diagrama mermaid) matcheó cero y el script imprimió éxito.
     Lo cazó únicamente un conteo OK/MISS por reemplazo. Construir el literal con `chr(92)`.
  2. **Deducir la indentación de una salida que uno mismo padeó con `sed 's/^/  /'`**: creí 4
     espacios donde había 2, y fallé dos ediciones seguidas por eso. Sacar los bytes reales
     (`cat -A`, o imprimir la línea entre delimitadores) antes de escribir el patrón.

  La defensa es la misma en los dos casos: **`assert` sobre el match, o contar OK/MISS**, nunca
  imprimir "listo" después de un `.replace()`. Y para bloques largos, reemplazar **por índice de
  línea** en vez de por texto: es inmune a acentos, a la indentación y al encoding de la consola.
- **Un test de logging basado en `caplog` sobrevive a la mutación que más importa.** Cambiar
  `.info` por `.debug` en una línea de arranque deja la app muda en producción, y `caplog` lo deja
  pasar porque instala su propio handler. El test tiene que verificar el logger raíz real.
  Medido el 2026-09-02: así escrito, ese mutante muere (1 failed / 76 passed); con `caplog` habría
  sobrevivido.
- **`sed -i` sobre un archivo CRLF desde Git Bash convierte el archivo ENTERO a LF.** Medido el
  2026-09-07: reescribió `rls-multitenancy/spec.md` completo por un reemplazo de dos líneas, y el
  diff quedó irrevisable —el cambio real tapado bajo el archivo entero—. Lo cazó `git diff --stat`
  al ver un conteo desproporcionado. Este repo mezcla finales **por archivo**, así que no alcanza
  con saber "el repo es CRLF": hay que mirar el archivo. La forma segura es una herramienta que
  preserve el EOL (`io.open(..., newline="")` en Python), y **verificar siempre con
  `git diff --stat` que el conteo sea proporcional al cambio**. Es la contracara del gotcha de
  `cat >>`: aquél escribe LF en un CRLF, éste convierte el CRLF entero.
- **Un grep truncado con `head` se ve EXACTAMENTE igual que uno completo**, y es la misma familia
  que el `.replace()` que no matchea. Pasó **dos veces el 2026-09-07**: un `head -12` dejó afuera 2
  de 6 referencias al borrar una capability —o sea que el borrado iba a fabricar dos referencias
  colgadas—, y un `head -5` me hizo declarar inexistentes dos endpoints que sí existen. La defensa
  no es acordarse de no truncar: es **correr el barrido de verificación DESPUÉS de la acción, sin
  `head`**. Un conteo (`| wc -l`) antes de mirar la lista también sirve.
- **Agregar un bloque de comentario invalida en silencio TODA cita por número de línea que esté
  debajo.** Medido el 2026-09-08: un comentario de 27 líneas que suspendía un test lo corrió de
  `:141` a `:168`, y dejó apuntando al lugar viejo tanto el encabezado del propio archivo como la
  cita del spec que lo verificaba. **Un renombre se grepea; un corrimiento de líneas no deja nada
  que grepear** — el nombre sigue existiendo, el archivo sigue existiendo, y la cita sigue
  pareciendo válida.
  Esto explica algo que veníamos viendo sin nombrar: la **deriva de −2 a +14** entre los números de
  línea de un mapa de auditoría y el archivo al momento de editarlo no era mala medición, era
  desplazamiento acumulado por las ediciones anteriores del mismo lote. La defensa es la misma que
  la del grep truncado: **después de insertar un bloque, re-grepear las citas por línea del archivo
  tocado**, y preferir citar por **nombre de símbolo** antes que por número cuando se puede.
- **No paralelizar suites pesadas entre sí.** Medido el 2026-09-07: correr la del frontend
  concurrente con la del backend mató un worker de vitest por contención
  (`Timeout waiting for worker to respond`), **un archivo entero nunca arrancó** y la corrida quedó
  en 161 de 162 con todo lo demás verde y el coverage por encima del gate. Lo delató **el conteo de
  archivos, no el exit code**. El ahorro de wall clock se paga con una corrida que hay que repetir
  entera. Ojo también con el tiempo: la suite del frontend **con** coverage tarda ~15 min, no los
  ~4,5 de la tabla —ese número es SIN coverage— y por lo tanto **no entra en una llamada de
  10 min**: va en background.

## Proceso

- **Push, PR y merge son del usuario.** Los agentes solo commitean.
- Ramificar desde `dev`, nunca desde `main`.
- Conventional commits, subjects en español. **Nunca** `Co-Authored-By` ni atribución de IA.
- `task ci:validate` antes de push: un yml roto corre 0 jobs.
- **Borrar o reemplazar código exige revisar si algún requirement lo nombra normativamente.** El
  typecheck atrapa el import colgado; nada atrapa el MUST colgado. Van cinco casos.
- **Los dos contratos que dejó el archivado del 2026-09-02 están CERRADOS.** Se dejan anotados
  porque su forma se repite, no porque sigan abiertos — y porque este párrafo, mientras los
  sostuvo como vivos siendo falsos, hizo que yo mismo citara uno como abierto en una sesión
  posterior. **Una medición escrita como prosa se pone rancia; si dudás, verificá en el árbol.**
  1. La contradicción de `silentRenew` en `openspec/specs/frontend-auth/spec.md` se **resolvió el
     2026-09-02**: ese spec dice hoy "cuerpo reconciliado" en las filas de
     `api-client-adjunta-bearer-y-maneja-errores-http` y `token-en-memoria-nunca-localStorage`. Lo
     único que queda es una **nota de deriva declarada** —la fila "Archivos afectados" todavía
     nombra `silentRenew` entre los métodos de `oidc.ts`— y está anotada como tal en el propio
     spec. Es deriva documentada, no un MUST colgado.
  2. `openspec/specs/jwt-revocation/spec.md` se **borró el 2026-09-07** por decisión del usuario:
     era una capability con cero requirements. El razonamiento de los cuatro retiros vive en
     `docs/adr/ADR-038-google-idp-and-revocation-by-user-status.md` y en los bloques `REMOVED` de
     los deltas archivados. **La lección del borrado, que es lo reutilizable**: borrarlo a secas
     fabricaba SEIS referencias colgadas —cuatro con un `Ver openspec/specs/jwt-revocation/spec.md`
     explícito— o sea la misma clase de defecto que se estaba limpiando. Un borrado se hace con el
     grep de referencias en el mismo commit, o no se hace.
- **Grepear cada nombre de test citado en un spec contra el código** es uno de los controles más
  baratos que hay, y se usó tres veces en un día para cazar MUSTs colgados. **Re-medido el
  2026-09-02, después de archivar los seis cambios pendientes: 106 de 1062 citas únicas (10%) no
  resuelven**, concentradas en `ollama-helm-deploy` (19), `rag-evaluation` (16) y `rag-graph` (14)
  — esos tres son **49 de las 106, casi la mitad**. El corpus creció 26% (843 → 1062) y el ratio
  se mantuvo, así que el archivado no empeoró la proporción. La concentración sigue sugiriendo
  capabilities retiradas cuyo spec quedó, no citas mal escritas.

  El control tiene **tres** modos de falla propios, y los tres producen falsos positivos:
  1. Una cita puede nombrar un instrumento que **no puede** hacer el trabajo (un test de vitest
     para afirmar la forma de una interfaz de TypeScript, que se borra en compilación); ahí el
     requirement puede estar perfectamente verificado por otro medio — el typecheck.
  2. Un regex de `test_\w+` levanta también **nombres de archivo y de fixture** como si fueran
     funciones. Medido: de 17 sospechosos, 1 era un archivo. Hay que clasificar antes de reportar
     un número, o se declara deuda que no existe.
  3. **Un índice construido con `it("…")` pierde los `it.each(...)("…")`**, y ésos son tests
     reales. Medido el 2026-09-07: con el índice ingenuo figuraba colgado
     `test_login_copy_names_google_as_the_real_idp`, que **existe y está vivo**
     (`login-copy.test.ts:50`) y que era justamente el verificador sobre el que se apoyó un
     bloqueo de archivado. Corregir el índice bajó los no resueltos de 53 a 44 en una sola pasada.
     El patrón tiene que contemplar `it`, `it.each`, `test` y `test.each` — y lo mismo vale para
     `test.skip`/`test.fixme`, que siguen siendo el verificador nombrado aunque no corran.
