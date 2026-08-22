# Métricas de ciclo SDD

`sdd-cycle-times.jsonl` — una fila JSON por **ejecución de fase**. Append-only.

Existe para que las decisiones de proceso se tomen con medición y no con impresión. La decisión de
velocidad del 2026-08-21 salió de estos datos: contradijeron la intuición de que los tests eran el
costo dominante.

## Formato

```json
{"change":"...","date":"YYYY-MM-DD","lane":"chico|medio|grande","phase":"explore|propose|spec|design|tasks|apply|review|correction|verify|archive","agent":"...","wall_clock_min":0.0,"subagent_tokens":0,"tool_uses":0,"note":"..."}
```

- `wall_clock_min` — de `duration_ms` de la notificación del agente, dividido 60000.
- `lane` — el carril del cambio según `CLAUDE.md` (`process_lanes` en `openspec/config.yaml`).
- `note` — para qué sirvió la fase, no qué hizo. Lo que importa después es el rendimiento.

## Por qué JSONL y no una tabla markdown

Append-only sin conflictos: dos sesiones agregando filas no chocan en la misma línea. Y se agrega
con una consulta en vez de leerse.

## La consulta

Ojo con las lentes: **el 4R corre en paralelo**, así que el wall clock del bloque de review es el
**máximo** de las lentes, no la suma. Esta consulta lo ajusta; una suma ingenua infla el review
tres veces y hace parecer caro lo más barato del proceso.

```bash
cd "$(git rev-parse --show-toplevel)" && python -c "
import io, json, collections
rows=[json.loads(l) for l in io.open('openspec/metrics/sdd-cycle-times.jsonl',encoding='utf-8')]
by=collections.defaultdict(lambda: collections.defaultdict(float))
for r in rows: by[r['change']][r['phase']] += r['wall_clock_min']
for change, ph in by.items():
    lenses=[r['wall_clock_min'] for r in rows if r['change']==change and r['phase']=='review'
            and 'review-' in r['agent'] and 'validator' not in r['agent']]
    adj=dict(ph)
    if len(lenses)>1: adj['review'] = ph['review'] - (sum(lenses)-max(lenses))
    total=sum(adj.values())
    print(f'{change} -> {total:.0f} min ({total/60:.1f} h)')
    for p,m in sorted(adj.items(), key=lambda x:-x[1]):
        print(f'   {p:12} {m:6.1f} min {m/total*100:4.0f}%')
"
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
