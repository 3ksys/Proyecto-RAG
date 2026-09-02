# 4R — ledger congelado y transacción de corrección

Target inmutable: `42c8421..ab064a1` (dos commits: `3020db7` código, `ab064a1` docs).
Carril: **Grande en profundidad de review, planificación comprimida** — 4R completo, sin `propose`
ni `design`. Las dos dimensiones se decidieron por separado: 4R se justifica por dos criterios
independientes del `CLAUDE.md` (*algo que pueda exponer datos* — una entrada mal puesta da lectura
org-wide de todo el RAG; y *un modo de falla invisible cuando ocurre* — que la exploración
**descubrió**, no supuso). `propose`/`design` se saltearon porque el diseño ya estaba resuelto en
`explore.md`.

Esto anuló la recomendación "Medio" de la exploración en la dimensión de review, y anuló el "ciclo
completo" del orquestador en la de planificación. Dicho en voz alta para poder ser vetado.

## Costo de las cuatro lentes

Corrieron **en paralelo**: 9,2 min de wall clock contra 28,9 min de tiempo de agente sumado. La
distinción importa — comparar 9,2 contra un 4R secuencial sería comparar instrumentos distintos.

| lente | wall clock | tokens | tool uses |
|---|---|---|---|
| `review-risk` | 6,1 min | 117 187 | 40 |
| `review-reliability` | 6,5 min | 103 273 | 28 |
| `review-readability` | 7,1 min | 126 177 | 31 |
| `review-resilience` | 9,2 min | 152 298 | 44 |

**Las cuatro tuvieron Bash deshabilitado** y las cuatro lo declararon. O sea que toda su evidencia
es estática (`file:line`); ninguna ejecutó un comando. Eso no invalida los hallazgos deterministas
—los del tipo "esta aserción es implicada por la anterior" son álgebra de strings— pero sí significa
que ninguna observó una corrida.

## Ledger

| id | severidad | evidencia | estado | qué era |
|---|---|---|---|---|
| RISK-001 / RELY-001 / RDBL-002 / RESIL-001 | CRITICAL | deterministic, **4 convergencias independientes** | **fixed** | El test que dice guardar la enumeración completa del mensaje no puede fallar por eso: `tekiio.com` es substring de `tekiio.com.ar`, así que la segunda aserción está implicada por la primera y un mensaje con solo el primer dominio pasa igual |
| RELY-002 | WARNING | inferential → **deterministic (mutación propia del orquestador)** | **fixed** | El `.strip()` del **valor** producido no lo fija ningún test; el mutante sobrevivió 55 tests. `"a.com, b.com"` con espacio —como se escribe una lista en YAML— daría `" b.com"` y rechazaría todo login de ese dominio |
| RDBL-001 | WARNING | deterministic | **fixed** | Seis sitios de prosa indican chequear el **campo crudo** cuando el código chequea la **tupla filtrada**, y el docstring de la property dice normativamente lo contrario. `if not settings.google_workspace_hd:` es limpio para mypy y ruff y reinstala el fail-open |
| RELY-003 / RDBL-004 | WARNING | deterministic | **fixed** | Prosa vieja en el módulo de tests de seguridad, incluido `:871` — la instrucción para re-correr la mutación nombrada citaba un atributo que ya no existe, así que **la mutación no era reproducible como estaba escrita** |
| RDBL-005 | WARNING | inferential | **fixed** | El formato de lista no estaba documentado en `configmaps.yaml`, el archivo que se lee al agregar un entorno. Un valor separado por espacios da UNA entrada no vacía: la guarda no dispara, el pod arranca sano y todo login da 401 |
| RISK-002 | WARNING | deterministic | **fixed** | `infra/secrets/README.md` §7.3 —la sección que declara el radio de explosión del self-service— subestimaba la población elegible por un dominio entero, con self-service vivo en dev |
| RESIL-002 | WARNING | deterministic | **fixed** | La frontera de auth efectiva pasó a ser un **resultado de parseo que ningún proceso emite**. Antes, el valor del ConfigMap ERA el dominio efectivo y se confirmaba por inspección. Y es operativamente inalcanzable: sin telemetría en dev y ningún job de CI lee logs del api |
| RESIL-003 | WARNING | deterministic | **fixed** | `ADR-038` seguía afirmando normativamente igualdad contra *el* dominio, singular. **Dos lentes discreparon**: reliability no lo reportó ("un ADR es un registro puntual"), resilience sí. Fallo del orquestador: no se reescribe la decisión, se le agrega nota de superseding |
| RESIL-004 | WARNING | deterministic | **fixed** | La única verificación post-deploy documentada usaba una cuenta del dominio **que ya funcionaba antes del cambio**, así que no podía distinguir "segundo dominio admitido" de "segundo dominio todavía rechazado" |
| RDBL-003 | SUGGESTION | deterministic | **fixed** | El docstring nuevo referenciaba el check hermano por número de línea, y el mismo commit insertó ~26 líneas moviéndolo: **la referencia ya estaba mal al commitear**. El número salió del brief del orquestador |
| RELY-004 | SUGGESTION | deterministic | **fixed** | El comentario de análisis por casos describía un mecanismo que el código no tiene ("la guarda de abajo *retorna*" cuando está después y *lanza*). La conclusión de seguridad se sostenía; el mecanismo no. También del brief del orquestador |
| RISK-003 | SUGGESTION | inferential | **open — deuda declarada** | Sin case folding ni punto final. Dirección **fail-closed** y el valor desplegado es minúscula, así que no hay defecto vivo. Cambiar la semántica de matcheo de una frontera de auth merece su propia decisión, no un slot en una transacción de corrección |
| RDBL-006 | SUGGESTION | deterministic | **open — deuda declarada** | `OIDCAuthAdapter.__init__` tiene seis parámetros posicionables. Agregar `*` es seguro porque todos los llamadores usan keywords, pero un cambio de firma es scope creep acá |

**Cero BLOCKER.** Ninguna lente encontró un defecto en el **código de producción**: la frontera de
autenticación —membresía exacta, cierre del set vacío, provisioning a una sola org, sin fuga al
cliente— aguantó todos los caminos trazados.

## El patrón, que vale más que los hallazgos sueltos

La mutación cubrió el **código** y salió 4/4. Las cuatro lentes, independientemente, encontraron
huecos en la **evidencia** y en la **prosa**. Ahí está el rendimiento de 4R sobre mutación: la
mutación prueba las mutaciones que a alguien se le ocurrió escribir, y ninguno de los cuatro
mutantes tocaba la construcción del mensaje.

Aporte que ninguna mutación habría dado: el **Gherkin del propio spec** codificaba la misma
condición no discriminante, así que arreglar el test no alcanzaba — el escenario normativo tampoco
restringía su MUST.

## Transacción de corrección — UNA, diez unidades, seis commits

`a874c85`, `4b482ec`, `19cf637`, `17c59cf`, `64f0c29`, `3c6ca83`. Más `b9f3fed` (el sexto sitio de
prosa, cerrado por el orquestador) y `e651f8e` (ver abajo).

**Solo WU8 tocó comportamiento de producción**: una línea de log al arrancar emitiendo el set
efectivo de dominios.

El CRITICAL quedó **probado en las dos direcciones**: primero se demostró la vacuidad ejecutándola
—con el mensaje mutado a `[0]` el test **pasó, exit 0**— y después del arreglo el mismo mutante
**falla, exit 1**.

Y el arreglo **evitó la trampa**: cambiar el fixture a un par sin superposición habría destruido el
poder del test de subdominio, cuyo mutante `endswith` necesita `tekiio.com` **dentro** del set. Se
usó cirugía de string, que conserva el par realmente desplegado y es independiente del formato.

### Gates de la corrección

Backend **1963 passed / 1 skipped / 0 failed** (el skip es un `@pytest.mark.skip` declarado por el
autor, y corrió con `KB_REQUIRE_INTEGRATION=1`, o sea que un salteo por Docker habría **fallado**).
Frontend: los cinco guards transversales, 43 passed. `ruff`/`format`/`mypy` 161/`lint-imports` 3-3
limpios. Mutación **última**, contra el código que se embarca: 4 mutantes, 4 muertos, cada revert
por `cp` con md5 verificado.

## Validador acotado — `approve`

`review-risk` como validador acotado, read-only, terminal. **Cero hallazgos apendeados.**

Verificó las dos mitades del CRITICAL de forma independiente y confirmó que el intercambio no
ocurrió. Y **declaró con precisión que no ejecutó nada** (Bash deshabilitado), así que cada número
de gate arriba es afirmación del corrector, no observación del validador.

Dejó **una incertidumbre condicional** que resultó ser un defecto real: no podía saber si la prosa
de `values-dev.yaml` pertenecía al diff original o al delta de fixes, y marcó para segunda mirada la
cláusula *"cada entrada fue verificada en un login real"*. Confirmado: `17c59cf` **es** WU6, así que
sí estaba en el delta — y la cláusula era **falsa**. `tekiio.com` fue verificada **rechazada**, nunca
admitida. Corregido en `e651f8e`, separando el estado de verificación de cada entrada.

Es la forma más útil de incertidumbre: en vez de afirmar o callar, acotó exactamente qué habría que
mirar y por qué.

## Deuda que sale de este ciclo

- **RISK-003** y **RDBL-006**, arriba.
- `test_logging_bootstrap.py:226` cita `main.py:98` para `configure_logging`, que ahora vive en
  `:136`. **Preexistente, no causado por los fixes** — el validador lo encontró y correctamente no
  lo levantó como defecto del delta.
- **La admisión de `tekiio.com` sigue sin verificar en dev.** Es el único ítem que no se puede
  cerrar desde el repo: requiere un login real. El paso está en `deploy-verification.md`.
