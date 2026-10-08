# Runbook — re-ingesta de PDFs letra-espaciados

> **Qué se ejecutó y qué no.** El módulo se ejercitó con la suite de integración
> (`apps/backend/tests/integration/test_reingest_letter_spaced_pdfs.py`): Postgres real con
> todas las migraciones y RLS, rol `mobeats_app`; cola, storage y OpenSearch reemplazados por
> fakes (la cola reproduce las transacciones del worker real, incluido su camino de falla). Los
> comandos de abajo contra el cluster de `dev` **no se ejecutaron**: son los pasos manuales 5.1 y
> 5.2 del cambio `extraccion-pdf-letras-separadas`.

## Cuándo aplica

Antes del arreglo de `PDFParser` (spec `text-parsers` §pdf-parser), pypdf devolvía texto como
`y  r e a l i z o  e l  a n a l i s i s` para PDFs que posicionan cada glifo por separado
(plantillas de Canva, Engram #3099). Esos chunks quedaron guardados así y copan las fuentes de
consultas no relacionadas.

El arreglo solo corrige lo que se ingiere **de ahora en adelante**. Para lo ya ingerido no hay
otro camino: ningún endpoint re-ingiere una source existente y drive-sync saltea un archivo con el
mismo hash.

## Qué hace el módulo

`python -m mobeats_kb.infrastructure.ops.reingest_letter_spaced_pdfs`

| Flag | Default | Efecto |
|---|---|---|
| `--org-id <uuid>` | — (obligatorio, repetible) | Alcance. Sin él sale con exit 2 sin tocar nada: la tabla `orgs` tiene RLS y no se enumera |
| `--apply` | apagado | Sin él: **solo detecta y lista**, no escribe ni encola |
| `--limit N` | sin límite | Corta después de N sources a re-ingerir; avisa cuántas candidatas quedaron sin examinar |
| `--exclude-source-id <uuid>` | — (repetible) | Deja la source afuera de toda la corrida (p. ej. una que ya dio `FAILED`) |
| `--max-in-flight N` | 2 | Máximo de sources de la corrida en vuelo a la vez |
| `--poll-seconds S` | 5 | Cada cuánto mira el estado de lo encolado |
| `--timeout-seconds S` | 1800 | **Por source**: la que no termina en ese tiempo sale `TIMEOUT` y la corrida sigue con el resto |

Corre con el rol de la app (NOBYPASSRLS), una transacción por consulta con
`set_config('app.current_org_id', org, true)` y filtro `org_id` explícito — el mismo mecanismo que
`backfill_search_index`. No usa `mobeats_reconciler` ni necesita rol, grant o policy nuevos. Baja
los archivos con el mismo adaptador de storage y el mismo bucket raw que el worker de ingesta
(`STORAGE_*` de la configuración de la app): no necesita credenciales nuevas, pero **sí** acceso de
lectura al bucket raw desde el pod donde se corre.

### Cómo decide qué re-ingerir

1. **Candidatas**: sources PDF no borradas, en estado terminal, con algún chunk activo que tiene
   una corrida de más de 5 tokens de una letra seguidos. Es solo un filtro barato, y es lo que
   hace que volver a correr converja.
2. **Decisión**: de cada candidata se baja el archivo guardado, se re-extrae con la misma
   extracción del parser y se marca si el mismo arreglo lo cambia. Mirar solo los chunks no
   alcanza: un chunk guardado no tiene saltos de línea, y el texto letra-espaciado que es minoría
   de su chunk pasaba desapercibido.

| Veredicto | Qué significa |
|---|---|
| `FLAGGED` | El arreglo cambia su archivo: se re-ingiere con `--apply` |
| `UNCHANGED` | El arreglo no cambia su archivo; la corrida de letras de sus chunks es otra cosa. No se toca |
| `UNREADABLE` | Sin `storage_key`, o el archivo no se pudo bajar o leer (el `motivo` lo dice). No se re-ingiere; la corrida sigue |

`--apply` encola el job existente `ingest_source` con el payload de la fila guardada (`org_id`,
`project_ids=[collection_id]`, `source_id`, `source_type`, `config`, `storage_key`). El archivo ya
está en S3: no se re-sube, no se corre detección de duplicados y no se toca el estado de
drive-sync. La source conserva id, nombre y colección; los ids de chunk cambian, y los turnos de
conversación no se ven afectados porque guardan su propia copia de las fuentes.

## Pasos

0. **Precondición: el worker ya corre la imagen con el arreglo del parser.** Si no, la reingesta
   re-guarda el mismo texto y el reporte lo marca `STILL_SPACED` (paso 4).

1. **Dry-run** con las orgs afectadas, desde un pod que tenga la configuración de la app (base de
   datos y storage):

   ```bash
   python -m mobeats_kb.infrastructure.ops.reingest_letter_spaced_pdfs \
     --org-id <uuid-org-1> --org-id <uuid-org-2>
   ```

   La primera línea resume cuántas sources PDF se revisaron, cuántas se examinaron bajando su
   archivo y cuántas se van a re-ingerir. Después, una línea por source examinada con su
   veredicto y `chunks_con_corrida=<con corrida>/<activos>`.

2. **Revisar la lista.** Mirar los `UNREADABLE`: un `StorageKeyNotFoundError` es un archivo que ya
   no está en el bucket (re-subirlo a mano); un error de permisos dice que el pod no puede leer el
   bucket raw y hay que correr desde otro. Si la lista es larga, usar `--limit` para ir por tandas.

3. **Apply**, con un límite bajo para no saturar el worker:

   ```bash
   python -m mobeats_kb.infrastructure.ops.reingest_letter_spaced_pdfs \
     --org-id <uuid-org-1> --apply --max-in-flight 2
   ```

4. **Leer el reporte.** Por source re-ingerida: `resultado`, `pgvector` (chunks activos) y
   `opensearch` (documentos). Todo lo que no es `[OK]` ni `[BORRADA]` hace salir con exit 1:

   | Marca | Qué significa | Qué hacer |
   |---|---|---|
   | `[OK]` | Re-ingerida, sin letras sueltas en sus chunks nuevos, conteos iguales | Nada |
   | `[DISCREPANCIA]` | La escritura en OpenSearch es best-effort y quedó corta | Paso 5 |
   | `[STILL_SPACED]` | Terminó `completed` pero sus chunks nuevos siguen letra-espaciados | Casi siempre, el worker no tiene el arreglo: desplegarlo y volver a correr. Hay otras dos causas: ver "Limitaciones conocidas" |
   | `[FAILED]` | La ingesta falló (el worker escribió `failed`) | Ver `config.error` de la source; reintentar o excluirla |
   | `[TIMEOUT]` | No terminó en `--timeout-seconds`; su lugar se liberó y la corrida siguió | Revisar el worker; volver a correr |
   | `[BORRADA]` | El usuario la borró mientras estaba en vuelo | Nada |
   | `[ENCOLADO_FALLIDO]` | Redis rechazó el encolado | Volver a correr |

   Además se repiten las líneas `UNCHANGED` y `UNREADABLE` de la detección; un `UNREADABLE`
   también hace salir con exit 1.

5. **Si hay discrepancia de conteos**, correr el Job de
   `infrastructure/workers/backfill_search_index.py` para esas orgs
   (ver `opensearch-index-mapping-drift-runbook.md`).

6. **Volver a correr**, excluyendo lo que ya se sabe malo para que no vuelva a fallar:

   ```bash
   python -m mobeats_kb.infrastructure.ops.reingest_letter_spaced_pdfs \
     --org-id <uuid-org-1> --apply --exclude-source-id <uuid-source-failed>
   ```

## Recuperación

Volver a correr es seguro y converge: una source re-ingerida con el arreglo pierde la corrida de
letras en sus chunks, deja de ser candidata y su archivo no se vuelve a bajar. Una `FAILED`
conserva sus chunks viejos y vuelve a aparecer: excluirla con `--exclude-source-id` hasta resolver
la causa. Si la sesión se corta a mitad del `--apply`, los jobs ya encolados siguen en el worker;
correr otra vez el **dry-run** muestra lo que falta.

## Limitaciones conocidas

Un `[STILL_SPACED]` no siempre quiere decir que el worker no tiene el arreglo. Hay dos causas más,
aceptadas como limitaciones (review del cambio, filas `SCOPED-001` y `SCOPED-002` del ledger):

1. **Rótulo letra-espaciado seguido de palabras normales en la misma línea** (lo que queda de
   `SCOPED-001`). La corrida que usa el módulo (más de 5 tokens de una letra seguidos) no mira la
   proporción; el parser sí: re-une la línea si más del 70% de sus tokens son de una letra (la regla
   anterior, entera) **o** si más del 70% son de **un carácter** y tiene más de 5 letras.
   Una línea como `N o m b r e  Juan Pérez Gómez` tiene 6 de 9 tokens de un carácter (0,67): el
   parser no la reúne, pero conserva la corrida `N o m b r e`. Esa source sale `FLAGGED` y después
   `STILL_SPACED` en **cada** corrida, sin importar la imagen del worker.
   **Remedio**: excluirla con `--exclude-source-id`.
   Desde `predicado-letras-un-caracter` (2026-10-08) los dígitos y la puntuación cuentan como tokens
   de un carácter, así que las líneas letra-espaciadas con dígitos —`T e l é f o n o :  5 5 1 2 3 4 5 6 7 8`,
   o la cabecera `F e c h a :  A g o s t o  2 0 2 6` de las 14 sources que quedaron `STILL_SPACED`
   en dev— ya se reúnen y convergen a `OK`. Para que eso pase hay que volver a correr el módulo con la
   imagen nueva: esas sources salen `FLAGGED` de nuevo porque su archivo ahora sí cambia con el arreglo.
   Todo lo que el parser ya reunía se sigue reuniendo (por ejemplo los rótulos de 5 letras como
   `F e c h a :`). El costo aceptado es el contrario: líneas que **no** están letra-espaciadas pero
   alternan tokens de un carácter con más de 5 letras —una clave de respuestas `1 A 2 B 3 C 4 D 5 E 6 F`,
   una fórmula espaciada `x = a + b - c * d / e ^ f`, una enumeración `a ) b ) c ) d ) e ) f )`— ahora
   se indexan fusionadas (`1A2B3C4D5E6F`): pérdida de legibilidad de esas líneas en el texto indexado.
2. **Otro UPDATE a la source mientras espera en la cola** (`SCOPED-002`). Si algo actualiza la fila
   entre el encolado y el momento en que el worker la toma (por ejemplo, un renombre de drive-sync),
   `updated_at` avanza con el estado todavía en `completed`, y el módulo la da por terminada antes de
   tiempo: lee los chunks viejos y reporta `STILL_SPACED` con exit 1. Nunca produce un `[OK]` falso.
   **Remedio**: volver a correr; el job ya encolado termina igual y la siguiente corrida la ve bien.
