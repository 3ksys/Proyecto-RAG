# Runbook — Service account de GCP contra una Unidad compartida de Drive

| | |
|---|---|
| **Versión** | 1.0.0 |
| **Fecha** | 14 de septiembre de 2026 |
| **Objetivo** | Crear, asignar y probar una service account que lea una Unidad compartida de Drive |
| **Contexto** | Opción A de [solicitud-acceso-drive-tekiio-2026-09-10.md](../planning/solicitud-acceso-drive-tekiio-2026-09-10.md), confirmada con Tekiio |
| **Clasificación** | Confidencial |

> **Qué resuelve este documento.** Los pasos concretos, en orden, para que la Knowledge Base pueda
> leer una Unidad compartida de Drive. Incluye la **prueba de viabilidad de la Fase 2**, que es un
> portón: si falla, nada de lo que sigue tiene sentido y hay que cambiar de opción.
>
> **Regla de secuencia:** no migrar documentación a unidades compartidas hasta pasar la Fase 2.
> Migrar es un trabajo de semanas y no conviene empezarlo sobre un supuesto sin verificar.

---

## Reparto

| Fase | Quién | Qué | Bloquea a |
|---|---|---|---|
| **0** | Tekiio | Verificar la política de compartido | Nada, pero anticipa el resultado de la Fase 2 |
| **1** | Tekiio | Crear proyecto, habilitar API, crear la service account | Fase 2 |
| **2** | Tekiio | **Prueba de viabilidad** — agregar la SA a una unidad descartable | **Todo** |
| **3** | Mobeats → Tekiio | Datos de AWS y configuración de la federación | Fase 4 |
| **4** | Mobeats | Prueba de lectura real por API | Fase 5 |
| **5** | Tekiio | Crear la unidad definitiva y migrar contenido | La sincronización |

**Todo lo de Google Cloud y Workspace lo ejecuta Tekiio**, dueño del producto y de las cuentas.
Mobeats solo aporta dos datos de AWS y corre la prueba de lectura.

---

## Fase 0 — Verificar la política de compartido *(Tekiio, 2 minutos)*

`Admin Console → Apps → Google Workspace → Drive and Docs → Sharing settings`

Anotar tres cosas:

| Qué mirar | Por qué |
|---|---|
| ¿Se permite compartir **fuera de** `tekiio.com.ar`? | La dirección de una service account es de otro dominio |
| ¿Está **restringido a dominios de confianza**? | `gserviceaccount.com` **no se puede agregar** a esa lista — Google lo declara incompatible |
| ¿Se permite el **acceso de usuarios externos a unidades compartidas**? | Es el setting exacto que gobierna la Fase 2 |

Si el compartido externo está bloqueado, la Fase 2 va a fallar. Conviene saberlo antes.

---

## Fase 1 — Crear la service account *(Tekiio, ~10 minutos)*

### 1.1 Elegir el proyecto de Google Cloud

**Recomendado: un proyecto separado** del que hoy aloja el OAuth client del inicio de sesión. Aísla
radios de impacto y deja intacto lo que ya funciona. Un proyecto compartido también sirve.

### 1.2 Habilitar las DOS APIs que hacen falta

```bash
gcloud services enable drive.googleapis.com iamcredentials.googleapis.com --project=PROJECT_ID
```

| API | Para qué | Si falta |
|---|---|---|
| `drive.googleapis.com` | Leer la unidad compartida | Toda llamada a Drive falla aunque los permisos estén bien |
| `iamcredentials.googleapis.com` | **Impersonar la SA por federación.** El segundo salto del intercambio llama a `generateAccessToken` de esta API | La Fase 4 falla en `[2/4]` con `Unable to acquire impersonated credentials` + `SERVICE_DISABLED` |

**La segunda no es obvia y se olvida** — medido el 2026-09-16: el primer intento real de la Fase 4 pasó
el intercambio AWS → Google y se cortó justo ahí. La consola también la muestra como *IAM Service
Account Credentials API*. Tras habilitarla, Google avisa que puede tardar **unos minutos** en
propagar; reintentar sin cambiar nada más.

### 1.3 Crear la cuenta

`IAM & Admin → Service Accounts → + Create service account`

```bash
gcloud iam service-accounts create kb-drive-reader \
  --display-name="KB Drive Reader" \
  --description="Lectura de Drive para la Knowledge Base" \
  --project=PROJECT_ID
```

> **Dos cosas que hay que NO hacer, y son las que todos hacen:**
>
> 1. **Saltear el paso 2 del asistente** (*"Grant this service account access to project"*). Esta
>    cuenta necesita **cero roles** en el proyecto: no accede a recursos de Google Cloud. Es una
>    identidad a la que después se le da acceso a **Drive**, que es otra cosa.
> 2. **No crear una clave JSON** (`Keys → Add key`). Es el reflejo natural y es exactamente lo que
>    este diseño evita. La autenticación va por federación (Fase 3).

### 1.4 Verificar que quedó limpia

```bash
# Debe existir
gcloud iam service-accounts describe kb-drive-reader@PROJECT_ID.iam.gserviceaccount.com

# Debe devolver VACÍO — si devuelve roles, no se salteó el paso 2 del asistente
gcloud projects get-iam-policy PROJECT_ID \
  --flatten="bindings[].members" \
  --filter="bindings.members:kb-drive-reader@PROJECT_ID.iam.gserviceaccount.com"

# Solo deben aparecer claves SYSTEM_MANAGED. Una USER_MANAGED significa que se creó una clave JSON
gcloud iam service-accounts keys list \
  --iam-account=kb-drive-reader@PROJECT_ID.iam.gserviceaccount.com
```

### 1.5 Registrar los tres datos

| Dato | Ejemplo | Para qué |
|---|---|---|
| Dirección de la SA | `kb-drive-reader@PROJECT_ID.iam.gserviceaccount.com` | Fase 2 y Fase 5 |
| `PROJECT_ID` | `tekiio-kb-drive` | Comandos |
| `PROJECT_NUMBER` | `123456789012` | El binding de la Fase 3 usa el **número**, no el ID |

---

## Fase 2 — Prueba de viabilidad *(Tekiio, 5 minutos)* ← **PORTÓN**

**La pregunta que contesta, y es la única que importa acá:** ¿deja Workspace agregar una dirección
`gserviceaccount.com` como miembro de una unidad compartida?

**No hace falta escribir código.**

1. Crear una **unidad compartida descartable**, por ejemplo `KB — prueba`.
2. Subir cualquier documento adentro.
3. `Manage members` → pegar la dirección de la SA → rol **Lector (Viewer)** → agregar.

| Resultado | Lectura | Qué hacer |
|---|---|---|
| Agrega **sin aviso** | 🟢 Viable, la política no interfiere | Seguir a Fase 3 |
| Agrega **con aviso** *"fuera de tu organización"* | 🟢 Viable, pero la SA cuenta como externa | Seguir. Avisar a seguridad: puede disparar alertas de DLP y esas unidades quedan marcadas como compartidas externamente |
| **Bloqueado** | 🔴 La Opción A no arranca | Cambiar el setting de la Fase 0, o pasar a otra opción del documento de solicitud |

> **No migrar contenido antes de pasar este portón.**

**Una distinción que evita un falso positivo:** que la interfaz deje agregar la cuenta **no prueba
que la API pueda leer**. Son dos cosas distintas. Pero el riesgo está concentrado acá —en la
política de compartido—, porque la federación con AWS es un camino trillado. Por eso esta fase
alcanza para decidir si se sigue, y la lectura real se confirma en la Fase 4.

---

## Fase 3 — Federación sin claves *(Mobeats → Tekiio, ~30 minutos la primera vez)*

### 3.1 Mobeats entrega dos datos *(ninguno es sensible)*

| Dato | Valor |
|---|---|
| Cuenta de AWS | `828876761290` |
| Rol que asumen los pods | `mobeats-kb-dev-backend-irsa` |

### 3.2 Tekiio configura el pool y el proveedor

Valores reales del proyecto de Tekiio, ya entregados:

| | |
|---|---|
| `PROJECT_ID` | `account-unidad-compartida` |
| `PROJECT_NUMBER` | `645833847673` |
| Service account | `kb-drive-reader@account-unidad-compartida.iam.gserviceaccount.com` |

```bash
# Pool
gcloud iam workload-identity-pools create mobeats-kb \
  --location="global" \
  --display-name="Mobeats Knowledge Base" \
  --project=account-unidad-compartida

# Proveedor de AWS — el mapping es el recomendado por Google, copiado textual de su documentación
gcloud iam workload-identity-pools providers create-aws mobeats-aws \
  --location="global" \
  --workload-identity-pool="mobeats-kb" \
  --account-id="828876761290" \
  --attribute-mapping="google.subject=assertion.arn,attribute.account=assertion.account,attribute.aws_role=assertion.arn.extract('assumed-role/{role_name}/')" \
  --project=account-unidad-compartida
```

> **Sobre el mapping.** El atributo `aws_role` **no es automático**: lo define la expresión
> `assertion.arn.extract('assumed-role/{role_name}/')`, que extrae **solo el nombre del rol** del
> ARN de la sesión asumida. Con la identidad del pod
> `arn:aws:sts::828876761290:assumed-role/mobeats-kb-dev-backend-irsa/<sesión>`, el atributo
> vale exactamente `mobeats-kb-dev-backend-irsa`. Ese es el valor que usa el binding de 3.3. Fuente:
> [documentación de Google sobre federación con otras nubes](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-other-clouds).

### 3.3 Autorizar al rol de AWS a impersonar la cuenta

```bash
gcloud iam service-accounts add-iam-policy-binding \
  kb-drive-reader@account-unidad-compartida.iam.gserviceaccount.com \
  --role="roles/iam.workloadIdentityUser" \
  --member="principalSet://iam.googleapis.com/projects/645833847673/locations/global/workloadIdentityPools/mobeats-kb/attribute.aws_role/mobeats-kb-dev-backend-irsa" \
  --project=account-unidad-compartida
```

**Dos detalles que hacen fallar este comando en silencio:**

- El `member` lleva el **número** de proyecto (`645833847673`), no el `PROJECT_ID` de texto.
- El valor final es **solo el nombre del rol** (`mobeats-kb-dev-backend-irsa`), no el ARN. Si se
  pega el ARN completo, el binding nunca matchea y el error del intercambio no dice por qué.

### 3.3-bis Verificar lo configurado *(solo lectura, sin efectos)*

Estos tres comandos muestran lo que **existe**, no lo que alguien recuerda haber configurado. Su
salida es lo que Mobeats necesita para correr la Fase 4 y diagnosticar si algo no matchea.

```bash
gcloud iam workload-identity-pools list --location="global" --project=account-unidad-compartida

gcloud iam workload-identity-pools providers describe mobeats-aws \
  --workload-identity-pool="mobeats-kb" --location="global" --project=account-unidad-compartida

gcloud iam service-accounts get-iam-policy \
  kb-drive-reader@account-unidad-compartida.iam.gserviceaccount.com \
  --project=account-unidad-compartida
```

El segundo debe mostrar `attributeMapping` con `attribute.aws_role` y `aws.accountId: '828876761290'`;
el tercero, un binding `roles/iam.workloadIdentityUser` cuyo `member` termina en
`/attribute.aws_role/mobeats-kb-dev-backend-irsa`.

### 3.4 Generar el archivo de configuración de credencial

```bash
gcloud iam workload-identity-pools create-cred-config \
  projects/PROJECT_NUMBER/locations/global/workloadIdentityPools/mobeats-kb/providers/mobeats-aws \
  --service-account=kb-drive-reader@PROJECT_ID.iam.gserviceaccount.com \
  --aws \
  --output-file=cred-config.json
```

**Este archivo NO es un secreto**: no contiene claves, solo describe cómo intercambiar la identidad
de AWS por una de Google. Igual conviene confirmar el juego exacto de flags contra la documentación
al momento de ejecutarlo.

---

## Fase 4 — Prueba de lectura real *(Mobeats, 15 minutos)*

Es la prueba definitiva: que el proceso, con su identidad de AWS y sin ninguna clave, lea de verdad
la unidad de prueba. El script está en el repo:
[`apps/backend/scripts/drive_read_probe.py`](../../apps/backend/scripts/drive_read_probe.py).

**Debe correr desde un pod del clúster**, no desde una laptop: la credencial se deriva del rol de
IRSA que solo existe ahí. El camino establecido es AWS CloudShell (cuenta `828876761290`) con el
túnel SSM de `kubectl-dev.sh`:

```bash
apps/backend/scripts/kubectl-dev.sh exec -i -n mobeats-kb-dev deploy/mobeats-kb-api -c api -- \
  env WIF_POOL=mobeats-kb WIF_PROVIDER=mobeats-aws DRIVE_ID=0AF-PV7h2uHOtUk9PVA python - \
  < apps/backend/scripts/drive_read_probe.py
```

**El `-n mobeats-kb-dev` no es opcional.** `kubectl-dev.sh` arma un KUBECONFIG aislado cuyo namespace
por defecto es `default`, así que sin el flag kubectl responde
`deployments.apps "mobeats-kb-api" not found` — un error que parece de nombre y es de namespace.
Medido el 2026-09-16 en el primer intento.

Valores confirmados por Tekiio el 2026-09-16 con la salida de 3.3-bis: pool `mobeats-kb` (ACTIVE),
proveedor `mobeats-aws` con el mapping recomendado y `accountId 828876761290`, binding
`roles/iam.workloadIdentityUser` con member terminado en `/attribute.aws_role/mobeats-kb-dev-backend-irsa`,
y `0AF-PV7h2uHOtUk9PVA` como id de la unidad de prueba. El número de proyecto y la dirección de la SA
ya vienen por defecto en el script.

> **Por qué NO alcanza con `GOOGLE_APPLICATION_CREDENTIALS=cred-config.json` en el pod.** El
> proveedor AWS nativo de `google-auth` toma credenciales de variables estáticas
> (`AWS_ACCESS_KEY_ID`…) o del IMDS de EC2. En un pod con IRSA no hay ninguna de las dos: hay
> `AWS_WEB_IDENTITY_TOKEN_FILE` + `AWS_ROLE_ARN`, que `google-auth` no intercambia solo. El script
> hace que `boto3` —que sí resuelve IRSA— le provea las credenciales a `google-auth` mediante un
> `AwsSecurityCredentialsSupplier`. Sin dependencias nuevas: `boto3`, `google-auth 2.53.0`,
> `requests` y `httpx` ya están en la imagen (verificado contra `uv.lock`, y la construcción de la
> credencial validada por instanciación contra esa versión).

El script imprime en el paso `[1/4]` la identidad AWS real del pod y, derivado de ella, **el
`member` exacto que el binding de 3.3 tiene que contener**. Si el intercambio falla, comparar ese
string con lo que Tekiio configuró resuelve el 90 % de los casos.

| Salida | Qué significa |
|---|---|
| `OK — cadena completa funcionando` | 🟢 Fase 4 en verde |
| `[2/4] FALLÓ … Unable to acquire impersonated credentials` + `SERVICE_DISABLED` / `iamcredentials.googleapis.com` | **El intercambio AWS → Google ya funcionó** (pool, proveedor y mapping probados). Falta habilitar la IAM Service Account Credentials API (1.2). Esperar unos minutos tras habilitarla y reintentar |
| `[2/4] FALLÓ … Unable to acquire impersonated credentials` + `PERMISSION_DENIED` sin `SERVICE_DISABLED` | El binding de 3.3 no matchea el `member` impreso en `[1/4]` — comparar con la salida de 3.3-bis |
| `[2/4] FALLÓ` sin mención a `iamcredentials` | El primer salto falló: número de proyecto, pool o provider mal, o el mapping no define `attribute.aws_role` |

### Resultado en dev — VERIFICADO el 2026-09-16

Tres intentos desde CloudShell, y los dos fallos fueron **del runbook**, no de Tekiio:

| Intento | Resultado | Causa |
|---|---|---|
| 1 | `deployments.apps "mobeats-kb-api" not found` | Faltaba `-n mobeats-kb-dev` en el comando |
| 2 | `[1/4]` OK, `[2/4]` `SERVICE_DISABLED` sobre `iamcredentials.googleapis.com` | La Fase 1.2 no pedía habilitar esa API |
| 3 | **`[1/4]` → `[4/4]` OK** | — |

Salida del tercero: identidad `assumed-role/mobeats-kb-dev-backend-irsa`, token de Google
impersonando `kb-drive-reader@account-unidad-compartida.iam.gserviceaccount.com`, unidad
`KB - prueba` visible, **3 ítems listados** (dos `.docx`, un `.pdf`). Cero claves en ningún lado.

**Lo que esta corrida NO ejercitó:** la unidad de prueba no tenía archivos nativos de Google
(Docs/Sheets/Slides). Esos no se descargan crudos ni tienen `md5Checksum` — van por `files.export`
— y ese camino sigue sin probar. Conviene que Tekiio suba un Google Doc a la unidad de prueba antes
de que el adapter real lo necesite.
| `[3/4] drives.get → HTTP 404` | `DRIVE_ID` incorrecto, o la SA no ve esa unidad (Drive devuelve 404 también por no-acceso) |
| `[3/4] drives.get → HTTP 403` + `accessNotConfigured` | Falta habilitar la Drive API (1.2) |
| `[3/4] drives.get → HTTP 403` | La SA no es miembro de la unidad (Fase 2) o falta el scope `drive.readonly` |

---

## Fase 5 — Unidad definitiva *(Tekiio)*

Recién con la Fase 4 en verde conviene armar la estructura real y migrar contenido.

**Una Unidad compartida por Área**, con las tres carpetas de sensibilidad como **primer nivel**:

```
Unidad compartida: "KB — Comercial Sur"
├── Público interno/
├── Restringido/
└── Confidencial/
```

**Las tres carpetas tienen que ser el primer nivel, y no es una cuestión estética.** La ruta
relativa de todo documento empieza por el nombre de la carpeta de sensibilidad, y la plataforma
recorta ese primer segmento al mostrar la cita para no filtrar la clasificación. Una carpeta
intermedia rompe ese recorte.

Por cada unidad: agregar la SA como **Lector** y entregar a Mobeats el **ID de la unidad** y el link
de cada carpeta de sensibilidad.

**Por qué una unidad por Área y no una sola para todo:** la membresía de una unidad compartida es un
**piso**, no un techo — quien es miembro ve todo lo que hay adentro, y el compartido por carpeta
solo puede ampliar el acceso, nunca reducirlo. Con una sola unidad, o todos en Tekiio ven todas las
Áreas y todas las sensibilidades, o nadie es miembro y hay que compartir carpeta por carpeta, lo que
anula el sentido de la unidad compartida.

---
## Fase 6 — Encender el sync en la plataforma *(Mobeats)*

Las fases anteriores dejan a la service account **pudiendo leer**. Esta fase es la que hace que la
plataforma efectivamente lea, y son **dos palancas distintas más un paso que no es del chart**.

### 6.1 El paso que NO está en ningún chart: el rol nace `NOLOGIN`

La migración `20260916_0001_..._drive_sync_state` crea el rol `mobeats_drive_sync`
**`NOLOGIN` y sin password**, a propósito: publicar una credencial que funciona para un rol que
todavía nadie consume es todo el riesgo y ninguno de los beneficios.

**Mientras no se corra esto, cablear el DSN sólo produce un error de autenticación:**

```sql
-- contra la base, con un rol que pueda hacer ALTER ROLE (el owner de la migración)
ALTER ROLE mobeats_drive_sync LOGIN PASSWORD '<password del secrets manager>';
```

El rol es `NOBYPASSRLS` y su única policy le deja **leer** `drive_sync_cursor` entre tenants (D20).
No escribe nada: el `LOGIN` no le agrega alcance, sólo le permite conectarse.

### 6.2 Las tres settings de D25 — una por propósito, y no son intercambiables

| Setting | Qué es | Dónde vive | Default |
|---|---|---|---|
| `DRIVE_SYNC_ENABLED` | **Política.** Gatea los **dos** disparadores: el cron y el encolado que hace el `PUT` del link | ConfigMap `mobeats-kb-app-config` (`appConfig.driveSyncEnabled`) | `false` |
| `DRIVE_LINK_VALIDATION_ENFORCED` | Si la verificación del link **bloquea** el guardado o sólo advierte | ConfigMap `mobeats-kb-app-config` (`appConfig.driveLinkValidationEnforced`) | `true` |
| `DRIVE_SYNC_DATABASE_URL` | **Capacidad**, y de una sola cosa: el barrido cross-tenant de cursores que el cron hace al empezar cada tick | Secret `mobeats-kb-app-secret` (`secrets.driveSync.databaseUrl`, o External Secrets en AWS) | `""` |

**`DRIVE_SYNC_ENABLED` es la palanca de rollback, y el DSN NO lo es.** Vaciar el DSN deja el cron
inerte pero el `PUT` del link **sigue encolando**, porque encola por Redis y no consulta ningún DSN
de Postgres. Usar la ausencia del DSN como rollback fue exactamente el medio flag que D20 corrigió.

Con el DSN vacío el cron devuelve `{"status": "disabled"}` y **no falla**: un entorno sin cablear es
el estado esperado, no un incidente. El precedente es `RECONCILER_DATABASE_URL`, que se comporta
igual por el mismo motivo (su rol también nace `NOLOGIN`).

Además de esas tres, el chart cablea los techos del motor
(`DRIVE_SYNC_MAX_IN_FLIGHT`, `DRIVE_SYNC_MAX_ANCESTOR_HOPS`, `DRIVE_SYNC_LOCK_RETRIES`) y la
identidad de la federación (`DRIVE_WIF_PROJECT_NUMBER`, `DRIVE_WIF_POOL_ID`,
`DRIVE_WIF_PROVIDER_ID`, `DRIVE_SERVICE_ACCOUNT_EMAIL`). **Ninguno de esos cuatro últimos es
material de clave** — son identificadores públicos de la federación — y por eso viven en el
ConfigMap. Si alguna vez aparece algo con forma de clave privada de Drive en el chart, el test
`test_drive_credentials_never_accept_a_service_account_private_key` se pone rojo.

### 6.3 Orden de magnitud del ritmo — una carpeta grande tarda horas, y está bien

Esto es **aritmética declarada, no una medición**. Sirve para fijar expectativa, no para prometer
un tiempo.

- El cron corre **cada 15 minutos** (minutos `{5,20,35,50}`, desfasado del janitor).
- Cada tick despacha a lo sumo `DRIVE_SYNC_MAX_IN_FLIGHT` (hoy **20**) menos lo que ya esté en vuelo.
- Techo aritmético: **~80 documentos por hora encolados**, y sólo *si el worker drena la cola*.

**El limitante real no es ese techo, es `max_jobs = 1`**: el worker ingiere de a **un** documento
por vez, para que cada ingesta tenga la CPU entera. El ritmo efectivo es entonces
`3600 / (segundos por documento)`, y **ese número no está medido** — la tarea 4.6 cerró sin
medirlo, porque el p95 por documento lo domina el *embedding*, no el sync, y medirlo exige un
corpus representativo y un servicio de embeddings real.

**Consecuencia operativa: una carpeta de cientos de documentos tarda horas en aparecer completa, y
eso es el comportamiento correcto, no un cuelgue.** El indicador de la columna *Sincronización*
muestra `pendiente` mientras tanto. Antes de escalar un "no sincroniza", comparar la cantidad de
documentos ya sincronizados entre dos ticks: si sube, está drenando.

El **20** también está sin medición. Lo único fijado por test es la invariante contra
`reconcile_stale_after_seconds` (`tests/unit/test_drive_sync_ceiling_invariant.py`), calculada sobre
un p95 **supuesto** de 60 s con margen 2×. Cuando exista la medición real se reemplaza ese supuesto
y el test dice si el 20 sigue siendo legal.

---


## Anexo — Qué NO hacer

| | Por qué |
|---|---|
| Asignarle **roles de GCP** a la service account | No accede a recursos de Google Cloud. Cualquier rol es permiso regalado |
| Crear una **clave JSON** | Es un secreto permanente. La federación existe para no tenerlo |
| **Migrar contenido** antes de la Fase 2 | Semanas de trabajo sobre un supuesto sin verificar |
| Agregar `gserviceaccount.com` a la **lista de dominios de confianza** | Google declara esos dominios incompatibles con esa función. No es una solución posible |
| Dar a la SA rol de **Gestor o Colaborador** en la unidad | Solo necesita **Lector**. Con más rol podría modificar contenido de Tekiio |

**Blindaje opcional**: con la política de organización
`constraints/iam.disableServiceAccountKeyCreation` activa, nadie puede generar una clave de esa
cuenta ni por error.

---

## Anexo — Revocación

Tekiio corta el acceso **en cualquier momento y sin coordinar con Mobeats**, por cualquiera de estas
vías:

1. Quitar la SA de los miembros de la unidad compartida — la más quirúrgica.
2. Borrar el binding de `roles/iam.workloadIdentityUser`.
3. Deshabilitar o borrar la service account.

En los tres casos el efecto es inmediato. El contenido ya incorporado a la Knowledge Base sigue
disponible para consulta; se detiene la sincronización y la pantalla del Área muestra el error.
