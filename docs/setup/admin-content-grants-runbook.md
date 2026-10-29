# Runbook — áreas sin filas del Admin (grants de contenido después del deploy)

> Todos los comandos de este documento fueron **ejecutados**, no redactados, el 2026-09-23:
> un `pgvector/pgvector:pg16` descartable con `alembic upgrade head`, y un rol `LOGIN
> NOSUPERUSER NOBYPASSRLS` dueño de todas las tablas, que es la forma del master de RDS en
> `dev`. Los Jobs de Kubernetes se renderizaron con `helm template` sobre `values-dev.yaml`,
> se validaron con `kubectl apply --dry-run=client`, y el script de cada contenedor se corrió
> localmente con las mismas variables `PG_*` contra esa base. Lo que NO se ejecutó es el
> `kubectl apply` real contra el EKS privado.

## Cuándo aplica

La revisión `e4f5a6b7c8d9` (`backfill_admin_area_grants`) completa, una sola vez, las filas
`subject_kind = 'admin'` de `level_area_access` para cada área × sensibilidad. Desde este
mismo cambio `POST /areas` siembra esas filas al crear el área. **Una imagen anterior no lo
hace**, y el completado no vuelve a correr: Alembic no reaplica una revisión ya aplicada.

Un área creada por código viejo **después** de la migración queda fuera del conjunto
resuelto del Admin: no aparece en `GET /collections`, ni en la bitácora, ni en el chat. No
hay error ni señal en los logs; el Admin simplemente no la ve.

Correr la detección:

1. **Después de cada deploy que incluya `e4f5a6b7c8d9`.** La ventana normal es corta: los
   pods viejos siguen sirviendo mientras corre el rolling update del `helm upgrade`
   (`design.md` D11).
2. **Sobre todo si `helm upgrade --atomic` hizo rollback.** En `deploy:dev`
   (`.gitlab/ci/deploy.yml`, paso 10/10) el Job de migración commitea **antes** del
   `helm upgrade --atomic`. Si Helm falla y revierte, la imagen vieja queda sirviendo contra
   la base ya migrada, y **la ventana no se cierra sola**: dura hasta el próximo deploy
   exitoso, y cada área creada mientras tanto queda sin filas del Admin. En ese caso la
   detección se corre **después del deploy que finalmente deja la imagen nueva arriba**; si
   se corre antes, el código viejo puede seguir abriendo huecos detrás de la reparación.

## Paso 1 — detectar

### La consulta

Derivada de `_COUNT_MISSING_SQL` de la migración, pero listando las filas en vez de
contarlas:

```sql
SELECT a.org_id, a.id, a.name, s.sensitivity
  FROM areas a
 CROSS JOIN (VALUES ('publico_interno'), ('restringido'), ('confidencial')) AS s(sensitivity)
 WHERE NOT EXISTS (
       SELECT 1 FROM level_area_access laa
        WHERE laa.subject_kind = 'admin' AND laa.org_id = a.org_id
          AND laa.area_id = a.id AND laa.sensitivity = s.sensitivity)
 ORDER BY a.org_id, a.name, s.sensitivity;
```

### Con qué rol y bajo qué visibilidad — medido, no supuesto

`areas`, `level_area_access` y `orgs` tienen `FORCE ROW LEVEL SECURITY`. El master de RDS es
dueño de las tablas pero **no** superusuario ni `BYPASSRLS`, así que la RLS lo filtra. Las
tres formas de correr la consulta como ese rol, medidas:

| Forma | Resultado medido |
|---|---|
| Sin GUC y sin nada más | **0 áreas, y exit limpio.** Es la falla silenciosa: "no falta nada" porque no ve nada |
| `SET LOCAL row_security = off` solo | `ERROR: query would be affected by row-level security policy for table "areas"`. Ruidoso, pero no sirve |
| `SET LOCAL app.current_org_id = '<org>'` | Correcto **para esa org**. Pero enumerar las orgs choca con la misma RLS (`orgs` filtra por `id = GUC`): sirve solo si ya sabés qué org mirar |
| `ALTER TABLE areas / level_area_access NO FORCE ROW LEVEL SECURITY` + `SET LOCAL row_security = off`, dentro de una transacción que termina en `ROLLBACK` | **Correcto para todas las orgs.** El `ROLLBACK` restaura `FORCE` (verificado en `pg_class.relforcerowsecurity`) |

La última es la que usa la migración (D8) y la que usa el script de abajo. Dos costos que
hay que conocer:

- `ALTER TABLE` toma `ACCESS EXCLUSIVE` sobre las dos tablas hasta el `ROLLBACK`: bloquea las
  lecturas de la app durante lo que tarda la consulta. Son milisegundos, pero no es gratis.
- El script imprime `areas visibles: N`. **Si N es 0 en una base con datos, la detección no
  vio nada y su "0 faltantes" no significa nada.**

`design.md` decía "corrida como dueño con `row_security = off`": esa forma, sola, es la del
`ERROR` de la tabla.

### En `dev` — un Job con la imagen del backend y el DSN del dueño

El API server del EKS es privado y ningún workload tiene el DSN del dueño salvo el Job de
migración (`charts/mobeats-kb/templates/migration-job.yaml`). Por eso la detección corre
como un Job **derivado de ese mismo template**: misma imagen, mismo Secret, mismo armado del
DSN con percent-encoding. La transformación conserva el script del contenedor hasta la
línea `PREFLIGHT=` —todo el armado del DSN— y reemplaza el resto (el preflight de identidad
y el `alembic upgrade head`) por la detección o la reparación. Le cambia el nombre para no
chocar con el Job de migración del mismo tag, que queda vivo una hora.

Desde AWS CloudShell, con el repo clonado y en la raíz:

```bash
IMAGE_TAG=dev-<sha-del-deploy-que-dejó-la-imagen-nueva>

TRANSFORM="$(cat <<'PY'
import sys, time, yaml

DETECT = r'''
python - <<'SQL'
import asyncio, os, sys
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine

MISSING = """
SELECT a.org_id, a.id, a.name, s.sensitivity
  FROM areas a
 CROSS JOIN (VALUES ('publico_interno'), ('restringido'), ('confidencial')) AS s(sensitivity)
 WHERE NOT EXISTS (
       SELECT 1 FROM level_area_access laa
        WHERE laa.subject_kind = 'admin' AND laa.org_id = a.org_id
          AND laa.area_id = a.id AND laa.sensitivity = s.sensitivity)
 ORDER BY a.org_id, a.name, s.sensitivity
"""

async def main() -> int:
    engine = create_async_engine(os.environ["DATABASE_URL"])
    async with engine.connect() as conn:
        # El mismo levantamiento que la migracion (D8), dentro de UNA transaccion que se
        # revierte: el ROLLBACK restaura FORCE. Solo, `row_security = off` no alcanza.
        for table in ("areas", "level_area_access"):
            await conn.execute(sa.text(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY"))
        await conn.execute(sa.text("SET LOCAL row_security = off"))
        areas = (await conn.execute(sa.text("SELECT count(*) FROM areas"))).scalar_one()
        rows = (await conn.execute(sa.text(MISSING))).fetchall()
        await conn.rollback()
    await engine.dispose()
    print(f"areas visibles: {areas}")
    for org_id, area_id, name, sensitivity in rows:
        print(f"FALTA org={org_id} area={area_id} ({name}) sensibilidad={sensitivity}")
    print(f"filas Admin faltantes: {len(rows)}")
    return 1 if rows else 0

sys.exit(asyncio.run(main()))
SQL
'''

REPAIR = r'''
CURRENT="$(alembic current 2>/dev/null | awk 'NF {print $1}' | tail -1)"
if [ "$CURRENT" != "e4f5a6b7c8d9" ]; then
  echo "ABORTO: la base esta en '${CURRENT}', no en e4f5a6b7c8d9."
  echo "Bajar a d3e4f5a6b7c8 revertiria tambien las revisiones posteriores. Usar PUT /admin/content-access."
  exit 1
fi
alembic downgrade d3e4f5a6b7c8
alembic upgrade e4f5a6b7c8d9
echo "reparacion OK"
'''

mode = sys.argv[1]
job = yaml.safe_load(sys.stdin.buffer)
job["metadata"]["name"] = f"kb-admgr-{mode}-{int(time.time())}"
container = job["spec"]["template"]["spec"]["containers"][0]
head, sep, _ = container["args"][0].partition("PREFLIGHT=")
assert sep, "migration-job.yaml cambio: no hay linea PREFLIGHT= donde cortar"
container["args"][0] = head + {"detect": DETECT, "repair": REPAIR}[mode]
yaml.safe_dump(job, sys.stdout, sort_keys=False)
PY
)"

admin_grants_job() {  # uso: admin_grants_job detect|repair
  helm template mobeats-kb charts/mobeats-kb \
    -f charts/mobeats-kb/values-dev.yaml -n mobeats-kb-dev \
    --set migrationJob.enabled=true --set image.tag="$IMAGE_TAG" \
    -s templates/migration-job.yaml \
  | python3 -c "$TRANSFORM" "$1" \
  | apps/backend/scripts/kubectl-dev.sh apply -n mobeats-kb-dev -f - -o name
}

admin_grants_job detect     # imprime job.batch/kb-admgr-detect-<epoch>
apps/backend/scripts/kubectl-dev.sh logs -n mobeats-kb-dev job/kb-admgr-detect-<epoch>
```

- Necesita `helm` y `python3` con PyYAML en CloudShell.
- El Job termina **Complete** si no falta nada y **Failed** (`exit 1`, `backoffLimit: 0`) si
  falta alguna fila: el estado del Job ES la respuesta, y el log lista las filas.
- El `-n mobeats-kb-dev` no es opcional con `kubectl-dev.sh` (ver
  `service-account-drive-unidad-compartida.md`).

Salida real, sobre una base con dos orgs donde a `Ventas` le faltaban las tres filas:

```
areas visibles: 2
FALTA org=00000000-0000-0000-0000-0000000000a1 area=00000000-0000-0000-0000-00000000a001 (Ventas) sensibilidad=confidencial
FALTA org=00000000-0000-0000-0000-0000000000a1 area=00000000-0000-0000-0000-00000000a001 (Ventas) sensibilidad=publico_interno
FALTA org=00000000-0000-0000-0000-0000000000a1 area=00000000-0000-0000-0000-00000000a001 (Ventas) sensibilidad=restringido
filas Admin faltantes: 3
```

### En local

El usuario de la base local es superusuario y bypassea la RLS, así que la consulta de
arriba corre tal cual en `psql`. El bloque `python - <<'SQL' … SQL` del script también
corre sin cambios con `cd apps/backend && uv run --env-file .env python -`.

## Paso 2 — reparar

### Caso puntual: una o dos celdas

`PUT /admin/content-access/{area_id}/{P|R|C}` con body `{"granted": true}`, como un Admin
con permiso para configurar roles (es la celda del Admin en la pantalla de Roles). Inserta
con `uuid4`, así que esa fila **sobrevive** a un `downgrade` posterior de la migración.

### Caso general: re-correr el completado

```bash
admin_grants_job repair
apps/backend/scripts/kubectl-dev.sh logs -n mobeats-kb-dev job/kb-admgr-repair-<epoch>
```

Corre `alembic downgrade d3e4f5a6b7c8` y `alembic upgrade e4f5a6b7c8d9` como el dueño. Es
idempotente, medido: el `downgrade` borra **solo** los ids `uuid5` del completado (las filas
sembradas por `POST /areas` o re-tildadas por `PUT` usan `uuid4` y quedan), y el `upgrade`
completa todo lo que falte. Dos corridas seguidas sobre la misma base dejaron el mismo
conjunto de filas, byte a byte (mismo `md5` de `id‖sensitivity`).

Lo que hay que saber antes de correrlo:

- **Solo vale mientras `e4f5a6b7c8d9` sea el head.** Con una revisión posterior aplicada,
  `downgrade d3e4f5a6b7c8` revertiría también esa. El script lo chequea con
  `alembic current` y aborta (medido: `ABORTO: la base esta en 'd3e4f5a6b7c8'…`, exit 1);
  pasado ese punto, el camino es el `PUT` por celda.
- **Tiene que correr con una imagen que contenga la revisión.** Por eso `IMAGE_TAG` es el
  del deploy nuevo, no el de la imagen vieja que dejó un rollback: esa no conoce
  `e4f5a6b7c8d9` y Alembic falla con `Can't locate revision`.
- **Entre el `downgrade` y el `upgrade` hay dos commits separados.** Durante esos segundos el
  Admin pierde las filas del completado. Es fail-closed: ve menos, nunca más.
- **Re-concede lo que el Admin haya destildado** de una celda completada (costo aceptado en
  D1: el modelo no distingue *destildada* de *nunca sembrada*).

## Verificación

Volver a correr `admin_grants_job detect`: el Job tiene que terminar **Complete**, con
`areas visibles` mayor que cero y `filas Admin faltantes: 0`. Y el control funcional: el
Admin tiene que ver el área en el selector de colección del chat y en `GET /collections`.

## Reporte de accesos (quién ve qué)

Herramienta de solo lectura para validar con el cliente la configuración Área + Nivel. Contesta
"quién puede ver qué" con la MISMA resolución que usa producción (`resolve_access`, filas del
Nivel o filas Admin, solo colecciones clasificadas). Spec: `access-report`.

```bash
apps/backend/scripts/kubectl-dev.sh exec -n mobeats-kb-dev deploy/mobeats-kb-api --   python -m mobeats_kb.infrastructure.ops.access_report --org-id <uuid-org>
# o, con el túnel ya abierto:
kubectl exec -n mobeats-kb-dev deploy/mobeats-kb-api --   python -m mobeats_kb.infrastructure.ops.access_report --org-id <uuid-org> --format json
```

- Usa el `APP_DATABASE_URL` que el pod ya tiene (rol `mobeats_app`, con RLS) y setea solo
  `app.current_org_id`: las seis tablas que lee se aíslan por organización, no por usuario.
- Abre una transacción `READ ONLY` que siempre termina en `rollback`: no puede escribir.
- `--format text` (default) es para leer; `--format json` trae el detalle completo sin compactar.
- Exit `1` si la organización no tiene áreas (o el UUID no existe: bajo RLS se ve igual); exit `2`
  si el `--org-id` no es un UUID.
- No imprime emails (ni siquiera los lee); sí imprime `display_name`. Tratarlo igual como dato
  interno: compartir con el cliente por su canal, no en issues ni chats.

Qué significa cada sección:

1. **Colecciones**: área, sensibilidad (`P` Público interno, `R` Restringido, `C` Confidencial),
   fuentes activas (no borradas) e indexadas (`status = 'completed'`).
2. **Matriz configurada**: cada Área + Nivel (con su alias) y una fila `ADMIN` (todos los Admin),
   con las carpetas habilitadas por área y `docs` = documentos indexados que alcanza. Si un sujeto
   tiene `P` en TODAS las áreas se muestra una vez como "P en todas las áreas", seguido solo de las
   áreas donde tiene más que `P`.
3. **Usuarios**: nombre, estado y sujeto (`ADMIN`, `ADMIN + Área N#`, `Área N#` o
   `sin área/nivel`), con lo que alcanza.

**Observaciones** lista solo hechos objetivos, sin juzgar qué debería querer el cliente:

- *sin clasificar: nadie la ve* — colección sin sensibilidad o sin área; ningún grant la alcanza.
- *salto de sensibilidad* — en un área, un sujeto tiene `R` o `C` sin `P`.
- *sin área/nivel* — usuario que no es Admin y no tiene Nivel: no ve nada.
- *fuentes sin indexar* — colección con fuentes activas que todavía no terminaron de indexarse.
