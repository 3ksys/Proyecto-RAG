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

- **`conversation-domain-backend`** — ciclo COMPLETO, 440 min (7,3 h). Es la línea base contra la
  que se miden las palancas de velocidad. Apply 68%, corrección 14%, review 4%.
- **`figma-support-agent-migration`** — **PARCIAL**, solo 5 fases. Las anteriores son previas a que
  se empezara a registrar `duration_ms`, así que su total de 127 min **no es comparable** con un
  ciclo completo. No usarlo como base.

## Qué hacer con esto

Al cerrar cada ciclo, agregar las filas y correr la consulta. Lo que se busca:

1. **¿Bajó el porcentaje de apply?** Era 68%. Las palancas 1 a 3 apuntan ahí.
2. **¿Los carriles Chico y Medio están costando lo que deberían?** Un Chico que tarde como un
   Grande significa que el umbral está mal puesto, no que el carril no sirva.
3. **¿La corrección sigue siendo 14%?** Ese 14% es el precio de los hallazgos del review. Si crece
   mucho, el problema está antes: en el design o en el spec.
