# Runbook — colecciones sin clasificar (corpus invisible tras el eje de sensibilidad)

> Todos los comandos y salidas de este documento fueron **ejecutados**, no redactados.
> El entorno de prueba fue un `pgvector/pgvector:pg16` descartable con `alembic upgrade head`.

## El síntoma: no hay síntoma

`collections.sensitivity` se agregó **`NULL` y sin backfill** (migración
`20260903_0002_b5c6d7e8f9a0`) y el resolver de accesos descarta toda colección que no tenga
`area_id` **y** `sensitivity`:

```sql
-- identity_adapter._CLASSIFIED_COLLECTIONS_SQL
SELECT id, area_id, sensitivity FROM collections
 WHERE org_id = :org AND sensitivity IS NOT NULL AND area_id IS NOT NULL
```

Entonces, en un entorno que ya tenía colecciones y fuentes cuando se aplicó la migración:

- `GET /me` devuelve un perfil de acceso **sano** — el gate del frontend deja entrar y la UI
  se ve normal;
- `POST /query` responde **200 con 0 chunks**;
- el span emite `rag.chunks_retrieved=0` y `rag.collection_scope_size` con el tamaño del
  conjunto autorizado — que es exactamente lo mismo que emite una pregunta sin respuesta;
- la tasa de error **no se mueve**.

Todo el corpus previo desaparece y el sistema responde igual que si la pregunta no tuviera
respuesta. **Por eso este runbook es un paso del deploy y no una reacción a una alerta.**

## Paso 1 — detectar (post-migración, antes de servir tráfico)

```bash
cd apps/backend
uv run --env-file .env python scripts/classify_collection.py \
    --org-id <uuid-de-la-org> --report
```

Sale con **código 1** si queda alguna colección sin clasificar **con contenido**, así que
sirve como gate: `|| exit 1` en el paso de deploy es suficiente.

Salida real sobre una org con tres colecciones heredadas:

```
Colecciones que el resolver DESCARTA en org=00000000-0000-0000-0000-0000000000a1 (3):

id                                      fuentes  área                                   sensibilidad   nombre
00000000-0000-0000-0000-00000000c001          2  — (sin área)                           — (sin clasificar) Corpus historico grande
00000000-0000-0000-0000-00000000c002          1  — (sin área)                           — (sin clasificar) Corpus historico chico
00000000-0000-0000-0000-00000000c003          0  — (sin área)                           — (sin clasificar) Corpus vacio

2 de ellas tienen contenido y hoy son INVISIBLES para todo el mundo.
Clasificá cada una con --collection-id/--area-id/--sensitivity.
```

El orden es por cantidad de fuentes descendente: la primera fila es la que más daño está
haciendo mientras siga invisible.

## Paso 2 — decidir

**No hay modo "clasificar todo", y no es una omisión.** No existe ningún dato del que se
pueda derivar si un corpus es `Confidencial`: adivinarlo es exactamente el fail-open que la
migración evitó al no ponerle un `DEFAULT` a la columna. Cada fila del reporte es una
decisión humana sobre **quién va a ver ese contenido**.

## Paso 3 — clasificar, una por una

```bash
uv run --env-file .env python scripts/classify_collection.py \
    --org-id 00000000-0000-0000-0000-0000000000a1 \
    --collection-id 00000000-0000-0000-0000-00000000c001 \
    --area-id 00000000-0000-0000-0000-00000000a001 \
    --sensitivity C
```

```
✓ «Corpus historico grande» quedó en el área 00000000-0000-0000-0000-00000000a001 como «confidencial».
  A partir de ahora la ve TODO sujeto con esa sensibilidad concedida en esa área.
  Verificalo con --report y con el `/me` de alguien que NO deba verla.
```

`--sensitivity` acepta los dos vocabularios: `P`/`R`/`C` (el de la matriz) y los literales
del DDL (`publico_interno`, `restringido`, `confidencial`). Cualquier otra cosa muere en
Python, antes de tocar la base:

```
ERROR: sensibilidad desconocida: 'X'. Valores aceptados: P, R, C, publico_interno, restringido, confidencial.
```

## Los dos rechazos, y por qué son correctos

### a) La colección ya está clasificada

```
RECHAZADO: «Corpus historico grande» ya está clasificada como «confidencial» en el área ...
  Reclasificar NO se puede por este camino, y es deliberado: bajar una
  carpeta de Confidencial a Público interno le publica el corpus a toda la
  organización, y `areas-folders-levels` declara fijas las 3 carpetas.
```

El `UPDATE` lleva `sensitivity IS NULL` en su `WHERE`. Si no lo llevara, "no hay endpoint
que cambie la sensibilidad" sería una propiedad de la superficie HTTP y no del sistema:
bastaría correr este script para degradar una carpeta y publicarle el corpus a la
organización entera.

### b) El área ya tiene esa carpeta — **el límite estructural**

```
RECHAZADO: el área ... ya tiene su carpeta «confidencial».
  Las 3 carpetas de un área son fijas y el par (área, sensibilidad) es
  único, así que esta colección no puede ADOPTAR una carpeta que ya
  existe. ...
  NO dropees `collections_area_sensitivity_uq` para esquivarlo: ese
  índice es lo que hace biyectivo (área, sensibilidad), que es la
  premisa del modelo de acceso entero.
```

`collections_area_sensitivity_uq` es `UNIQUE (org_id, area_id, sensitivity) WHERE
sensitivity IS NOT NULL`, y `seed_access_matrix.py` crea las 3 carpetas de cada área. En un
área **ya sembrada** el par está tomado, así que clasificar en el lugar es imposible.

**Ahí la remediación deja de ser clasificar y pasa a ser MOVER contenido** —re-apuntar
`sources` y `chunks` a la carpeta canónica— a través de una frontera de autorización.
**Ese movimiento no tiene herramienta y es deliberado**: cambia quién ve qué, no es
reversible con el mismo comando, y hoy no hay ningún requirement que lo gobierne. Si te
topás con este rechazo, **frená y escaláselo al dueño del contenido**; no lo resuelvas con
un `UPDATE` a mano.

> Trampa conocida, del mismo tipo que el `put_mapping` del runbook de OpenSearch: dropear
> el índice único hace desaparecer el rechazo y deja el sistema **peor** que antes —dos
> filas compitiendo por la misma carpeta, y el resolver eligiendo cualquiera de las dos.

## Verificación

```bash
uv run --env-file .env python scripts/classify_collection.py --org-id <uuid> --report
```

Debe salir con código 0 (o listar solo colecciones con `0` fuentes). Y el control que
importa de verdad: pedir `/me` con la cuenta de alguien que **no** deba ver ese corpus y
confirmar que la colección **no** aparece en su conjunto.

## Señal relacionada en los logs

`empty_corpus_cause=org_has_no_classified_collections` (nivel `ERROR`) se emite cuando un
sujeto **con** grants de contenido resuelve **cero** colecciones y la organización no tiene
ni una clasificada. Nombra este script y cuenta cuántas colecciones sin clasificar hay.

Su hermana `empty_corpus_cause=granted_areas_have_no_classified_collections` va a `DEBUG` a
propósito: un conjunto vacío es una **configuración legal**
(`general-query-scope §general-con-conjunto-vacio-degrada-a-cero-chunks-sin-error`), no un
incidente.

**Lo que esas dos señales NO cubren**, y por eso el paso 1 es parte del deploy: una
organización cuyas 27 carpetas sembradas están clasificadas *y* que además arrastra
colecciones heredadas con contenido. Ahí cada sujeto resuelve un conjunto no vacío —las
carpetas sembradas, todas vacías— así que ninguna señal por-sujeto se dispara, y el corpus
heredado sigue invisible. Ese estado solo lo ve `--report`.
