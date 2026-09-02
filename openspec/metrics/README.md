# Métricas de ciclo SDD

`sdd-cycle-times.jsonl` — una fila JSON por **ejecución de fase**. Append-only.

Existe para que las decisiones de proceso se tomen con medición y no con impresión. La decisión de
velocidad del 2026-08-21 salió de estos datos: contradijeron la intuición de que los tests eran el
costo dominante.

## Formato

```json
{"change":"...","date":"YYYY-MM-DD","lane":"chico|medio|grande","phase":"explore|propose|spec|design|tasks|apply|review|correction|verify|archive","agent":"...","effort":"low|medium|high|xhigh","wall_clock_min":0.0,"subagent_tokens":0,"tool_uses":0,"note":"..."}
```

- `wall_clock_min` — de `duration_ms` de la notificación del agente, dividido 60000.
- `lane` — el carril del cambio según `CLAUDE.md` (`process_lanes` en `openspec/config.yaml`).
- `agent` — rol y **modelo**, porque sin el modelo la comparación entre fases no es atribuible.
- `effort` — el reasoning effort de esa ejecución. **Agregado el 2026-08-24; las 82 filas anteriores
  no lo tienen**, así que cualquier consulta que lo use debe tratar su ausencia como desconocido y
  no como un valor por defecto.
- `note` — para qué sirvió la fase, no qué hizo. Lo que importa después es el rendimiento.

## Cómo se escribe una fila

**No se tipea el JSON.** Se usa el script, que estampa lo observable y rechaza lo inventable:

```bash
task metrics:row --   --change areas-niveles-proyectos-mvp1   --lane grande   --phase "apply (cluster 1, 6 unidades)"   --agent "sdd-apply (sonnet)"   --duration-ms 276154 --subagent-tokens 149491 --tool-uses 46   --levers 3_big_batches,6_scoped_mutation   --note "..."
```

Qué pone el script y qué exige:

| Campo | De dónde sale |
|---|---|
| `effort` | **Estampado** de `$CLAUDE_EFFORT`, con `~/.claude/settings.json:effortLevel` de respaldo |
| `date`, `session_id` | Estampados del entorno |
| `wall_clock_min` | **Derivado** de `--duration-ms`. No hay flag para pasarlo a mano |
| `agent` | Obligatorio, y tiene que traer el modelo entre paréntesis |
| `levers` | Validado contra la lista vigente; una palanca inventada es un error |

**Por qué no hay flag para el wall clock.** Cuando se le pidió a un agente que escribiera su
propia fila, declaró 76 min contra 55,2 medidos — 38% de sobredeclaración — y todas las filas con
`subagent_tokens: 0`. Una autoestimación indistinguible de una medición envenena lo único para lo
que existe el archivo. Si de verdad no hay medición, `--no-measurement --why "..."` escribe la fila
sin números y con el motivo, que es honesto; olvidarse no es una opción disponible.

**Por qué el effort se puede estampar y el modelo no.** El effort de la sesión está en
`$CLAUDE_EFFORT` y en `settings.json`. El modelo **no está expuesto** en ninguna variable ni
archivo de configuración, verificado el 2026-09-02, así que hay que declararlo.

Durante mucho tiempo se creíó que el effort tampoco era observable — hay 18 filas históricas que
lo dicen textualmente, con `"no observable (heredado de la sesión)"` en el campo. **Era falso**, y
un `env | grep` de dos segundos lo refutaba. Queda un hueco real y sin verificar: si a un
subagente se le pasa un effort distinto al del padre, el script le estamparía el del padre.

## El gate

`task ci:validate` corre `metrics.py health --strict`, que **falla** si una fila con fecha
posterior a `EFFORT_MANDATORY_FROM` no tiene un effort atribuible. La fecha de corte es el día
siguiente al que se instrumentó esto, a propósito: 19 filas del 2026-09-02 se escribieron antes de
que la regla existiera y gatearlas obligaría a backfillear un dato que ya nadie puede recuperar.

`task metrics:health` sin `--strict` imprime la cobertura y no falla. **Ese comando reemplaza a
cualquier número escrito en prosa**: los dos que estaban en `CLAUDE.md` se pusieron rancios, y al
re-medirlos uno se reproducía exacto y el otro no se reproducía bajo ninguna lectura.

### Por qué `effort` y no solo el modelo

Es probablemente el dial más caro de los dos, y era el único sin instrumentar. Las reglas globales
dicen que `xhigh` en implementación rutinaria es la mayor fuente de lentitud evitable — pero con 82
filas registrando el modelo y ninguna el effort, un ciclo más lento no se podía atribuir a uno, al
otro, o al trabajo. Registrar el modelo sin el effort deja la mitad de la respuesta afuera.

**La escribe siempre el orquestador, nunca el agente**, por lo mismo que el resto de la fila: un
agente no ve su propio wall clock ni su consumo, y cuando se le pidió la fila sobredeclaró 38%.

## Por qué JSONL y no una tabla markdown

Append-only sin conflictos: dos sesiones agregando filas no chocan en la misma línea. Y se agrega
con una consulta en vez de leerse.

## La consulta

Ojo con las filas de fase `cycle`: son resúmenes de CICLO COMPLETO y **duplican** las filas por
fase del mismo cambio. Hay dos, y sumarlas junto al resto infla el total de 44,3 h a 52,5 h y de
22,58 M a 26,10 M de tokens. Cualquier consulta de totales tiene que **excluir `phase == "cycle"`**.

Ojo con las lentes: **el 4R corre en paralelo**, así que el wall clock del bloque de review es el
**máximo** de las lentes, no la suma. Esta consulta lo ajusta; una suma ingenua infla el review
tres veces y hace parecer caro lo más barato del proceso.

```bash
cd "$(git rev-parse --show-toplevel)" && python - <<'PY'
import io, json, collections
PH=('explore','propose','spec','design','tasks','apply','review','correction',
    'verify','archive','gates')
def norm(p):
    p=(p or '?').lower()
    return next((k for k in PH if p.startswith(k)), p.split()[0][:12])
rows=[json.loads(l) for l in io.open('openspec/metrics/sdd-cycle-times.jsonl',encoding='utf-8') if l.strip()]
rows=[r for r in rows if norm(r.get('phase'))!='cycle' and (r.get('phase') or '').lower()!='cycle']
def mins(r):
    v=r.get('wall_clock_min'); return v if isinstance(v,(int,float)) else 0.0
by=collections.defaultdict(lambda: collections.defaultdict(float))
nn=collections.defaultdict(int)
for r in rows:
    by[r.get('change','?')][norm(r.get('phase'))] += mins(r)
    if not isinstance(r.get('wall_clock_min'),(int,float)): nn[r.get('change','?')]+=1
for change, ph in sorted(by.items(), key=lambda x:-sum(x[1].values())):
    lenses=[mins(r) for r in rows if r.get('change')==change and norm(r.get('phase'))=='review'
            and 'review-' in (r.get('agent') or '') and 'validator' not in (r.get('agent') or '')]
    adj=dict(ph)
    if len(lenses)>1: adj['review']=ph['review']-(sum(lenses)-max(lenses))
    total=sum(adj.values())
    if total<=0: continue
    extra=f"  [{nn[change]} fila(s) sin numero, no sumadas]" if nn[change] else ""
    print(f'{change} -> {total:.0f} min ({total/60:.1f} h){extra}')
    for p,m in sorted(adj.items(), key=lambda x:-x[1]):
        if m: print(f'   {p:12} {m:6.1f} min {m/total*100:4.0f}%')
PY
```

## Estado de los datos

- **`conversation-domain-backend`** — ciclo COMPLETO y línea base con las palancas APAGADAS.
  Su fila `cycle` declara 440 min (7,3 h) — apply 68%, corrección 14%, review 4% — pero sus filas
  de detalle suman 534. Usar **440-534 min** como base, no 440 a secas; ver trampa 1 más abajo.
- **`conversation-hard-delete`** — ciclo COMPLETO con las palancas ENCENDIDAS, 234,7 min (3,9 h)
  cruzando 2026-08-21 y 2026-08-22. Mismo carril (Grande) que la línea base, así que es la primera
  comparación válida: **47% a 56% menos wall clock**. Lo que hace creíble ese número no es el número
  sino el segundo instrumento: los tokens bajaron solo 9% (3,30 M contra 3,63 M). Si el cambio
  hubiera sido simplemente más chico, los tokens habrían caído en proporción. Apply sigue siendo la
  fase dominante con 65%, no 68%.
  - **Dentro de apply, batchear rinde 2,14x**: U1, U2 y U6 sueltas costaron 34,6 min por unidad;
    U3+U4+U5 juntas, 16,1. El costo fijo por agente (arranque, lectura de contexto) se paga una vez
    por agente, no por unidad. En dos slices de frontend ese costo fijo fue **más de la mitad** del
    wall clock de la fila.
  - **El gate de suite completa cuesta 16,2 min** (10,6 de los cuales son el gate de memoria). Es la
    medición que justifica no saltearlo: saltearlo una vez costó 18 tests rotos commiteados y
    reportados como verdes.
- **`figma-support-agent-migration`** — **PARCIAL**, solo 5 fases. Las anteriores son previas a que
  se empezara a registrar `duration_ms`, así que su total de 127 min **no es comparable** con un
  ciclo completo. No usarlo como base.

## Migracion de Figma — donde retomarla

Tres archivos, cada uno con un trabajo distinto. Se separaron a proposito: el alcance cambia por
decisiones de producto, los tiempos solo se agregan, y el checklist se ejecuta a mano.

| Archivo | Qué contiene |
|---|---|
| `figma-migration-ledger.json` | **El alcance.** Los 30 items enumerados desde el archivo de Figma (no desde la prosa del roadmap, que omitia una seccion entera), con puntos ponderados, estado, medicion por sub-lote, y el motivo exacto de cada bloqueo. Tambien lo que quedo fuera de alcance y por decision de quien. |
| `figma-progress.py` | **El porcentaje, calculado.** No se escribe a mano en ningun lado. Separa lo bloqueado por backend, lo atado a un consumidor, y lo construible — sin eso el numero parece estancarse sin decir por que. Correr: `python openspec/metrics/figma-progress.py` |
| `figma-migration-smoke-test.md` | **La verificacion a mano**, ordenada por riesgo y no por pantalla. Dice que esperar y, donde importa, que NO esperar: varias cosas estan deliberadamente deshabilitadas y confundirlas con bugs cuesta tiempo. |

### Estado al 2026-08-23

**36 de 36 puntos construibles hechos.** Lotes B (Asistente de Proyecto), C (Gestion de fuentes) y
D (Modulo de usuarios) cerrados al 100%. Todo lo pendiente esta en el lote F, y nada de eso es
trabajo de estilos:

- **8 puntos** los desbloquea UN endpoint de usuarios/destinatarios: el modal de compartir (F.26,
  F.27), su selector de personas (F.31), y el item "Compartir" del menu de conversacion (F.30).
- **1 punto** necesita un campo de estado en la entidad `Project` (F.29, tooltip de proyecto
  bloqueado).
- **1 punto** necesita un consumidor: el toast (F.28) solo lo usa el flujo de compartir.
- **3 puntos** son variantes de navbar (F.32, F.34, F.35) que se desbloquean solas cuando aparezca
  una pantalla que las use. Construirlas antes seria el caso `SourceCitation` otra vez.

Fuera de alcance por decision del usuario: **login** (5 frames, pasa a Google Workspace) y
**roles y permisos** (9 puntos, desarrollo aparte).

### La medicion que cambia decisiones

La tasa por punto no depende de si un lote es greenfield: depende de **si sus primitivos existen**.
Medido: 17,5 min/pt construyendo desde cero (F.25), 4,9 extendiendo componentes que ya estaban (B),
11,6 creando el primer `<table>`/paginador/filtro de la app (C), 8,2 consumiendo esos mismos
primitivos sin modificarlos (D). Construir el primer `<table>` fue caro en C precisamente para que
D lo encontrara hecho.

Corolario del otro lado: D.6 fueron 2 puntos a 10,7 min/pt, contra 6,9 del sub-lote de 6 puntos
anterior. Un lote chico paga el costo fijo de arranque y gates entero. Es la leccion del batcheo
medida al reves.

## Trampas del instrumento

Las tres se descubrieron consultando los datos el 2026-08-22, y las tres hacen que una lectura
ingenua dé un número equivocado con cara de exacto.

1. **Las filas `phase: "cycle"` son AGREGADOS: sumarlas junto con las filas de detalle duplica.**
   `conversation-domain-backend` tiene una fila `cycle` de 440 min y además 18 filas de detalle que
   suman 534. Al totalizar por día hay que excluir `cycle`, o el día se infla. Y los dos números no
   coinciden entre sí: la fila `cycle` se escribió en un checkpoint anterior a las fases de
   corrección y gates, así que la línea base es un **rango de 440 a 534 min**, no un punto. Toda
   comparación contra ella hereda ese margen del 21%.

2. **Una fase con agentes en PARALELO cuesta `max()`, no la suma.** El review 4R del 2026-08-22
   fueron 16,6 min de wall clock y 40,6 min de tiempo de agente. Si se compara un review paralelo
   contra uno secuencial usando la misma columna, se están mezclando dos instrumentos distintos.
   Cuando una fila cubre trabajo paralelo, decirlo en la nota.

3. **Solo se mide trabajo DELEGADO.** El hilo del orquestador no emite `duration_ms`, así que toda
   corrección hecha inline es invisible. El 2026-08-22 se arreglaron cuatro hallazgos de review así,
   y el ciclo se ve más barato de lo que fue. Un ciclo con mucha corrección inline **subestima
   sistemáticamente**. Preferir una fila con `wall_clock_min: null` y el motivo escrito antes que
   ninguna fila: un hueco declarado se puede corregir, uno silencioso se lee como cero.

Regla general de las tres: **comparar solo mediciones del mismo instrumento.** Los ratios suelen
transferir entre instrumentos; los absolutos casi nunca.

## Qué hacer con esto

Al cerrar cada ciclo, agregar las filas y correr la consulta. Lo que se busca:

1. **¿Bajó el porcentaje de apply?** Era 68%. Las palancas 1 a 3 apuntan ahí.
2. **¿Los carriles Chico y Medio están costando lo que deberían?** Un Chico que tarde como un
   Grande significa que el umbral está mal puesto, no que el carril no sirva.
3. **¿La corrección sigue siendo 14%?** Ese 14% es el precio de los hallazgos del review. Si crece
   mucho, el problema está antes: en el design o en el spec.
