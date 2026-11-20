# Fase D (B8) — Secrets + Migración · runbook

Crea las **K8s Secrets** desde AWS Secrets Manager (External Secrets) y corre la **migración**
de la base (`alembic upgrade head` → schema + `CREATE EXTENSION vector`) contra RDS.

| Campo | Valor |
|-------|-------|
| Cluster | `mobeats-kb-dev` (K8s 1.35, us-east-1, cuenta `828876761290`) |
| Namespace de la app | `mobeats-kb-dev` |
| Ejecución | **manual desde CloudShell** vía túnel SSM (el runner de CI no llega al endpoint privado) |
| Orden | RDS ✅ → **ExternalSecrets → migración** → (Fase E: app) |

Manifests de esta carpeta. **El orden de aplicación YA NO es el orden de los números** — el 40 va
antes del 30 desde la corrección del 4R (2026-08-25), porque el Job de migración necesita
`IDENTITY_DATABASE_URL`, que produce el 40. Los números quedan como estaban para no romper scripts
existentes; la columna de la izquierda es el orden real.

| Orden | Archivo | Qué crea |
|---|---------|----------|
| 1 | `00-namespace.yaml` | namespace `mobeats-kb-dev` |
| 2 | `10-cluster-secret-store.yaml` | `ClusterSecretStore` `aws-secrets-manager` (IRSA del controller) |
| 3 | `20-external-secret-postgres.yaml` | `mobeats-kb-postgres-secret` (username, password) ← RDS master |
| 4 | `21-external-secret-valkey.yaml` | `mobeats-kb-valkey-secret` (redis-password) ← `mobeats-kb/dev/valkey` |
| 5 | `40-external-secret-app.yaml` | `mobeats-kb-app-secret` (APP_DATABASE_URL, REDIS_URL, **IDENTITY_DATABASE_URL**). Requiere el secret `mobeats-kb/dev/identity` en Secrets Manager — ver §1 |
| 6 | `30-migration-job.yaml` | Job `mobeats-kb-migrate`: preflight de identidad → `alembic upgrade head` → `verify` |
| 7 | `60-bootstrap-admin.yaml` | Job `mobeats-kb-bootstrap-admin`: el PRIMER `org_admin`. Sin esto nadie puede entrar — ver §6 |
| — | `61-reset-idp-subject.yaml` | **Sólo al migrar de IdP.** Resetea `users.idp_subject` para que el primer login con el IdP nuevo reactive cada fila. Sin esto, toda persona ya activada da `invalid_token` — ver la cabecera del manifest |

---

## Prerequisitos

1. **Fase C aplicada**: los 3 add-ons Running, en particular **External Secrets Operator** con
   el SA `external-secrets` anotado con el IRSA (`mobeats-kb-dev-external-secrets-irsa`).
   ```bash
   kubectl -n external-secrets get pods           # controller + webhook + cert-controller Running
   kubectl get crd | grep external-secrets.io     # CRDs presentes
   ```
2. **Imagen `api` con el fix de `alembic.ini`** ya en ECR. El `Dockerfile` ahora hace
   `COPY alembic.ini ./alembic.ini` → hay que **re-correr `build:api`** (pipeline normal de CI,
   build a ECR por OIDC; NO necesita acceso al cluster) y usar ESE tag en el Job. Sin el fix,
   `alembic upgrade head` no encuentra el config y el Job falla.
3. **Red**: el SG de RDS debe permitir ingress en `5432` desde el SG de los nodos del EKS
   (mismo VPC). Si el Job queda colgado conectando, es esto.
4. **Pull de ECR**: el Job usa una imagen de ECR privado. Los nodos managed del EKS ya traen
   `AmazonEC2ContainerRegistryReadOnly` → el kubelet pullea sin `imagePullSecret`. Si ves
   `ImagePullBackOff`, revisá el rol del node group (no hace falta secret de pull).

---

## 1. Túnel SSM al API server privado (terminal A — dejar abierta)

Mismo procedimiento que la Fase C (ver [infra/addons/README.md](../addons/README.md) §Conectividad).
Resumen:
```bash
export CLUSTER=mobeats-kb-dev REGION=us-east-1
ENDPOINT=$(aws eks describe-cluster --name "$CLUSTER" --region "$REGION" --query 'cluster.endpoint' --output text | sed 's|https://||')
NODE=$(aws ec2 describe-instances --region "$REGION" \
  --filters "Name=tag:eks:cluster-name,Values=$CLUSTER" "Name=instance-state-name,Values=running" \
  --query 'Reservations[0].Instances[0].InstanceId' --output text)
aws ssm start-session --target "$NODE" --region "$REGION" \
  --document-name AWS-StartPortForwardingSessionToRemoteHost \
  --parameters "host=$ENDPOINT,portNumber=443,localPortNumber=6443"
```
En terminal B, apuntar el kubeconfig al túnel (cert real vía `--tls-server-name`):
```bash
export CLUSTER=mobeats-kb-dev REGION=us-east-1
ENDPOINT=$(aws eks describe-cluster --name "$CLUSTER" --region "$REGION" --query 'cluster.endpoint' --output text | sed 's|https://||')
aws eks update-kubeconfig --name "$CLUSTER" --region "$REGION"
CTX=$(kubectl config current-context)
CLUSTER_KEY=$(kubectl config view -o jsonpath="{.contexts[?(@.name=='$CTX')].context.cluster}")
kubectl config set-cluster "$CLUSTER_KEY" --server="https://localhost:6443" --tls-server-name="$ENDPOINT"
kubectl get nodes   # debe responder
```

---

## 2. Namespace + ClusterSecretStore

```bash
kubectl apply -f infra/secrets/00-namespace.yaml
kubectl apply -f infra/secrets/10-cluster-secret-store.yaml

# Verificar que el store quedó READY (auth IRSA OK):
kubectl get clustersecretstore aws-secrets-manager
#   NAME                  AGE   STATUS   CAPABILITIES   READY
#   aws-secrets-manager   ...   Valid    ReadWrite      True
```
> Si `READY=False`: revisar `kubectl describe clustersecretstore aws-secrets-manager`.
> Causa típica: el SA `external-secrets` sin la annotation de IRSA, o el rol sin permiso STS.

---

## 3. ExternalSecrets (Postgres + Valkey)

El ARN del secret master de RDS es **dinámico** → se inyecta con `sed` al aplicar:
```bash
RDS_SECRET_ARN=$(aws rds describe-db-instances --region us-east-1 \
  --db-instance-identifier mobeats-kb-dev-postgres \
  --query 'DBInstances[0].MasterUserSecret.SecretArn' --output text)
echo "RDS secret ARN: $RDS_SECRET_ARN"
test -n "$RDS_SECRET_ARN" && [ "$RDS_SECRET_ARN" != "None" ] || { echo "ABORT: RDS_SECRET_ARN vacío"; }   # NO apliques si está vacío

sed "s#REPLACE_RDS_SECRET_ARN#${RDS_SECRET_ARN}#" infra/secrets/20-external-secret-postgres.yaml | kubectl apply -f -
kubectl apply -f infra/secrets/21-external-secret-valkey.yaml
```
Verificar que **sincronizaron** (SecretSynced=True) y que se crearon las K8s Secrets:
```bash
kubectl -n mobeats-kb-dev get externalsecret
#   NAME                  STORE                 REFRESH   STATUS         READY
#   mobeats-kb-postgres   aws-secrets-manager   1h        SecretSynced   True
#   mobeats-kb-valkey     aws-secrets-manager   1h        SecretSynced   True

kubectl -n mobeats-kb-dev get secret mobeats-kb-postgres-secret mobeats-kb-valkey-secret
# Confirmar las KEYS (sin imprimir valores):
kubectl -n mobeats-kb-dev get secret mobeats-kb-postgres-secret -o jsonpath='{.data}' | tr ',' '\n'
#   debe listar "username" y "password"
kubectl -n mobeats-kb-dev get secret mobeats-kb-valkey-secret -o jsonpath='{.data}' | tr ',' '\n'
#   debe listar "redis-password"

# Esperar a que el ExternalSecret de postgres esté Ready ANTES de correr el Job (paso 4):
kubectl -n mobeats-kb-dev wait --for=condition=Ready externalsecret/mobeats-kb-postgres --timeout=120s
```
> Si `STATUS != SecretSynced`: `kubectl -n mobeats-kb-dev describe externalsecret mobeats-kb-postgres`.
> Causas típicas: ARN mal, el rol IRSA sin `GetSecretValue` sobre ese ARN, o el webhook no
> estaba listo (se instaló con `--wait` en Fase C, pero reintenta).

---

## 4. Migración (Job)

> **EL ORDEN CAMBIO (correccion del 4R, 2026-08-25): aplica el paso 40 ANTES que este.** Este Job
> ahora necesita `IDENTITY_DATABASE_URL`, que vive en `mobeats-kb-app-secret` — el Secret que
> produce el paso **40**. La numeracion de los archivos queda como registro del orden original;
> renumerarlos rompería cualquier script que alguien ya tenga.
>
> Por que lo necesita: `alembic/env.py` construye el `Settings` COMPLETO al importar, y la
> migracion `c0d1e2f3a4b5` le pone al rol `mobeats_identity` la password que sale de ese DSN. Sin
> la variable el Job muere antes de leer una sola revision. Con ella corre ademas el preflight de
> identidad ANTES de migrar y un `verify` despues, asi que un DSN equivocado aborta con el esquema
> INTACTO en vez de dejar la base adelantada al codigo — que es el estado del que no hay vuelta
> atras automatica.

Inyectar el tag de la imagen (la construida CON el fix del Dockerfile) y el host de RDS:
```bash
IMAGE_TAG=$(aws ecr describe-images --region us-east-1 --repository-name mobeats-kb-dev/api \
  --query 'sort_by(imageDetails,&imagePushedAt)[-1].imageTags[0]' --output text)
RDS_HOST=$(aws rds describe-db-instances --region us-east-1 \
  --db-instance-identifier mobeats-kb-dev-postgres \
  --query 'DBInstances[0].Endpoint.Address' --output text)
echo "image tag: $IMAGE_TAG | rds host: $RDS_HOST"
# NO apliques con variables vacías (quedaría el literal REPLACE_* y el Job falla obscuro):
test -n "$IMAGE_TAG" && [ "$IMAGE_TAG" != "None" ] || { echo "ABORT: IMAGE_TAG vacío"; }
test -n "$RDS_HOST"  && [ "$RDS_HOST"  != "None" ] || { echo "ABORT: RDS_HOST vacío"; }

sed -e "s#REPLACE_IMAGE_TAG#${IMAGE_TAG}#" -e "s#REPLACE_RDS_HOST#${RDS_HOST}#" \
  infra/secrets/30-migration-job.yaml | kubectl apply -f -
```
> Confirmá que `IMAGE_TAG` es realmente el build post-fix (mirá la fecha del push / el SHA del commit del Dockerfile).

Seguir el Job:
```bash
kubectl -n mobeats-kb-dev wait --for=condition=complete job/mobeats-kb-migrate --timeout=300s
kubectl -n mobeats-kb-dev logs job/mobeats-kb-migrate
#   se esperan los INFO de alembic aplicando las 3 revisiones (…a1b2c3d4e5f6 → …b3c4d5e6f7a8 → …c4d5e6f7a8b9)
```

Verificación final (schema + extensión + rol):
```bash
# Tabla de versión de alembic apuntando a la última revisión:
#   (desde un psql/cliente con acceso a RDS, o un pod efímero con la imagen api)
#   SELECT version_num FROM alembic_version;            -> c4d5e6f7a8b9
#   SELECT extname FROM pg_extension WHERE extname='vector';   -> vector
#   SELECT 1 FROM pg_roles WHERE rolname='mobeats_app';        -> 1
```

> **Re-correr**: alembic trackea el progreso en `alembic_version` y corre cada revisión en
> una transacción → en Postgres (DDL transaccional) un fallo a mitad hace **rollback** de esa
> revisión, así que reintentar es seguro. OJO: las tablas se crean con `CREATE TABLE` (sin
> `IF NOT EXISTS`); solo el rol (`DO $$ IF NOT EXISTS`) y la extensión (`CREATE EXTENSION IF
> NOT EXISTS`) son idempotentes a nivel SQL. Antes de re-correr, mirá los logs y, si dudás,
> `SELECT version_num FROM alembic_version;`. Para reintentar:
> `kubectl -n mobeats-kb-dev delete job mobeats-kb-migrate` y repetí el paso 4.

---

## Después del túnel

```bash
kubectl config set-cluster "$CLUSTER_KEY" --server="https://$ENDPOINT"   # revertir kubeconfig
# Ctrl-C en terminal A para cerrar el túnel SSM
```

---

---

# Fase E (B8) — Deploy de la app (Helm) · runbook

Orden: **terraform apply (Valkey URL-safe) → ExternalSecret app-secret → helm upgrade**.
SA backend, env vars de AWS y el toggle del frontend ya están en el chart (commits de Fase E).

## 0. Prerequisito: rotar el auth token de Valkey a URL-safe
El password de Valkey ahora se genera sin especiales (`special = false`) para que entre limpio en
`REDIS_URL` (`rediss://:<pass>@host`). Aplicá el cambio de infra ANTES del app-secret:
1. push+merge a `dev` → job **`apply:dev`** (rota el token; actualiza el secret `mobeats-kb/dev/valkey`).
2. Forzar el re-sync del ExternalSecret de Valkey (o esperar el refreshInterval de 1h):
   ```bash
   kubectl -n mobeats-kb-dev delete secret mobeats-kb-valkey-secret   # ESO lo recrea con el nuevo pass
   kubectl -n mobeats-kb-dev get externalsecret mobeats-kb-valkey      # SecretSynced=True
   ```
3. Confirmar que el password quedó URL-safe (alfanumérico); si no, el `REDIS_URL` se rompe:
   ```bash
   aws secretsmanager get-secret-value --secret-id mobeats-kb/dev/valkey --region us-east-1 \
     --query SecretString --output text \
     | python3 -c "import json,sys,re; p=json.load(sys.stdin)['redis-password']; print('OK URL-safe' if re.fullmatch(r'[A-Za-z0-9]+', p) else 'ABORT: el password trae especiales')"
   ```

## 1. ExternalSecret del app-secret (túnel SSM arriba)

> **Paso previo nuevo (corrección del 4R, 2026-08-25): la password de `mobeats_identity` en
> Secrets Manager.** NO va en git. La migración `c0d1e2f3a4b5` le pone al rol la password que sale
> de `IDENTITY_DATABASE_URL`, así que un literal en el manifiesto sería la misma credencial
> commiteada que esa corrección eliminó de la migración — movida de un archivo del repo a otro.
>
> ```bash
> # URL-safe OBLIGATORIO: un @ / : ? # rompe el DSN Y la creación del rol.
> # --exclude-punctuation es lo que lo garantiza, mismo cuidado que el auth token de valkey.
> IDENTITY_PASSWORD=$(aws secretsmanager get-random-password --region us-east-1 \
>   --password-length 32 --exclude-punctuation --require-each-included-type \
>   --query RandomPassword --output text)
>
> aws secretsmanager create-secret --region us-east-1 \
>   --name mobeats-kb/dev/identity \
>   --description "Password del rol Postgres mobeats_identity" \
>   --secret-string "{\"password\":\"${IDENTITY_PASSWORD}\"}"
>
> unset IDENTITY_PASSWORD   # que no quede en el historial del shell
> ```
>
> Si ya existe, `create-secret` falla con `ResourceExistsException` y eso es correcto. **No lo
> fuerces con `put-secret-value` salvo que estés rotando a propósito**: cambiar la password acá NO
> cambia la del rol en Postgres hasta que una migración vuelva a correr, así que el API quedaría
> afuera con un 401 en cada request hasta entonces.

```bash
RDS_HOST=$(aws rds describe-db-instances --region us-east-1 \
  --db-instance-identifier mobeats-kb-dev-postgres \
  --query 'DBInstances[0].Endpoint.Address' --output text)
ELASTICACHE_HOST=$(aws elasticache describe-replication-groups --region us-east-1 \
  --replication-group-id mobeats-kb-dev-valkey \
  --query 'ReplicationGroups[0].NodeGroups[0].PrimaryEndpoint.Address' --output text)
echo "rds=$RDS_HOST  valkey=$ELASTICACHE_HOST"   # NO sigas si alguno está vacío

sed -e "s#REPLACE_RDS_HOST#${RDS_HOST}#" -e "s#REPLACE_ELASTICACHE_HOST#${ELASTICACHE_HOST}#" \
  infra/secrets/40-external-secret-app.yaml | kubectl apply -f -

kubectl -n mobeats-kb-dev wait --for=condition=Ready externalsecret/mobeats-kb-app --timeout=120s
kubectl -n mobeats-kb-dev describe secret mobeats-kb-app-secret   # keys: APP_DATABASE_URL, REDIS_URL, IDENTITY_DATABASE_URL
```

## 2. helm upgrade (deploy de la app)

> ⚠️ **Preparar el chart en CloudShell (una vez).** El chart NO está en CloudShell y sus deps
> (`charts/mobeats-kb/charts/*.tgz`) están **gitignored** → hay que reconstruirlas:
> ```bash
> # helm (si no está en CloudShell):
> curl -fsSL https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash
> # clonar el repo (rama dev) si no lo tenés, y entrar:
> git clone <repo> && cd ai-knowledgebase && git checkout dev    # o git pull
> # repos de las deps + bajar los .tgz:
> helm repo add cloudnative-pg https://cloudnative-pg.github.io/charts
> helm repo add opensearch     https://opensearch-project.github.io/helm-charts
> helm repo add valkey         https://valkey.io/valkey-helm/
> helm repo add minio          https://charts.min.io/
> helm repo add signoz         https://charts.signoz.io
> helm dependency update charts/mobeats-kb        # crea charts/mobeats-kb/charts/*.tgz
> ```

```bash
IMAGE_TAG=$(aws ecr describe-images --region us-east-1 --repository-name mobeats-kb-dev/api \
  --query 'sort_by(imageDetails,&imagePushedAt)[-1].imageTags[0]' --output text)
# NO deployar sin tag real (el default 0.1.0-main-0000000 no existe en ECR → ImagePullBackOff):
test -n "$IMAGE_TAG" && [ "$IMAGE_TAG" != "None" ] || { echo "ABORT: IMAGE_TAG vacío"; }

# OJO: NO override --set serviceAccount.name — el rol IRSA confía en 'mobeats-kb-backend' (terraform).
helm upgrade --install mobeats-kb ./charts/mobeats-kb \
  -f charts/mobeats-kb/values-dev.yaml -n mobeats-kb-dev \
  --set image.tag="${IMAGE_TAG}" --wait --timeout 5m

kubectl -n mobeats-kb-dev get pods    # mobeats-kb-api + mobeats-kb-worker → Running
```

## 3. Verificar
```bash
kubectl -n mobeats-kb-dev rollout status deploy/mobeats-kb-api
kubectl -n mobeats-kb-dev logs deploy/mobeats-kb-api --tail=40   # startup OK (conecta a Redis al arrancar)
kubectl -n mobeats-kb-dev exec deploy/mobeats-kb-api -- wget -qO- localhost:8000/health   # {"status":"ok"}
```
> El startup del api conecta EAGER a Redis (pool de Arq) → si `REDIS_URL` está mal, el pod no
> arranca. La DB es lazy. Si un pod queda en CrashLoop, mirá `kubectl logs` + `describe`.
>
> **TLS de Redis (ElastiCache):** `rediss://` verifica el cert del servidor. ElastiCache usa certs
> de Amazon (CA estándar) y `python:3.12-slim` trae `ca-certificates` → debería validar sin config
> extra. Si el pod falla con `SSL: CERTIFICATE_VERIFY_FAILED` al conectar a Redis, el fix es agregar
> `?ssl_cert_reqs=none` al `REDIS_URL` del ExternalSecret.
>
> **Bedrock:** `POST /query` (Fase F) necesita el model access de `us.anthropic.claude-sonnet-4-6`
> habilitado en consola; sin él `InvokeModel` da `AccessDenied` — pero los pods arrancan igual (lazy).

## Fuera de alcance de la Fase E (va en Fase F)
- **Frontend**: `build:frontend` (depende del dominio de dev) + `frontend.enabled=true` en values-dev.
- **Ingress/ALB + Route53 + dominio** de dev (`api.ingress.enabled=true` + annotations ALB).
- **Reloader** (stakater) para la rotación de la password de RDS (7 días).
- **Model access de Claude en Bedrock** (consola) — sin él, `InvokeModel` da `AccessDenied`.
- **Securizar** el password de `mobeats_app` (hoy `mobeats_app_local`) + rotar el master de RDS.

---

## 6. Bootstrap del primer org_admin — DESPUÉS del deploy

**Sin este paso nadie puede entrar.** `identity-authz-and-areas` movió la autorización a la
base: un admin crea la fila y el grant de cada otro usuario, y al primero no lo crea nadie. Hasta
que exista, `GET /me` devuelve **401 "no user for this email"** para todo el mundo.

El login del IdP sigue funcionando — lo que rechaza es la **resolución de identidad**. En la UI se
ve como "No pudimos confirmar tu acceso a la plataforma", que es un mensaje genérico a propósito
(el frontend no puede distinguir este caso de una falla de red). La causa exacta sí está en el log:

```bash
kubectl -n mobeats-kb-dev logs -l app.kubernetes.io/component=api --tail=100   | grep "no user for this email"
```

### 6.1 Leer el `org_id` REAL de dev — sale de Cognito, NO de la base

El default de `bootstrap_admin.py` es el UUID fijo de `seed_tenant.py`, para el realm **local** de
Keycloak. El de dev se generó una vez al aplicar `50-seed-org-project.yaml`.

**Es un fallo silencioso si se equivoca**: la FK `users.org_id -> orgs(id)` se satisface con
CUALQUIER org, así que un UUID válido pero ajeno inserta sin chistar y la persona queda admin de
una organización que no es la suya. El síntoma sería "entro pero no veo ninguna collection", a
tres pasos de la causa. El Job imprime el **nombre** de la org antes de insertar y aborta si el id
no existe — leer esa línea es la defensa real.

> **Por qué NO se lee por SQL.** La primera versión de este paso pedía
> `SELECT DISTINCT org_id FROM projects` desde el pod. **No puede funcionar**: `orgs`, `users`,
> `projects` y `project_roles` tienen políticas `id = NULLIF(current_setting('app.current_org_id',
> true), '')::uuid`, así que sin el GUC seteado el predicado es `= NULL` y devuelve **cero filas**.
> Y `FORCE ROW LEVEL SECURITY` aplica **también al owner**, así que ni el master de RDS las ve. Es
> un huevo-gallina: la RLS oculta las orgs justamente a quien no sabe cuál org busca.
>
> (Ese primer intento además se corrió sin `-i` en `kubectl exec`, así que el heredoc nunca llegó
> al contenedor y el comando salió 0 **sin imprimir nada** — indistinguible de "no hay filas". Si
> alguna vez metés Python por stdin a un pod: `kubectl exec -i`.)

El valor sí está fuera de la base: cuando se sembró dev, el mismo UUID se puso en los custom
attributes de los usuarios de Cognito (ver el encabezado de `50-seed-org-project.yaml`).

```bash
aws cognito-idp list-users --user-pool-id us-east-1_D5LYBnwE9 --region us-east-1   --query 'Users[].{u:Username,org:Attributes[?Name==`custom:org_id`].Value|[0]}'   --output table
```

Todos los usuarios preexistentes deben mostrar el MISMO valor — D4 declara una sola org en este
ciclo. **Ignorá los usuarios creados con `provision_cognito_users.sh` sin `--org-id`**: ese script
usa como default el UUID del realm local, así que su atributo no sirve como fuente.

Nota de fondo: esos custom attributes ya **no** se usan para autorizar (la resolución los reemplaza
con lo que dice la base). Sobreviven solo como registro de qué org se sembró, y este paso es su
último consumidor.

### 6.2 Correr el Job

El email **debe ser el que el IdP pone en el token**. Si difiere —incluso en mayúsculas— el login
da 401. Y conviene que sea del dominio de Workspace desde el principio (`tekiio.com.ar`), para que
el email no tenga que cambiar cuando el IdP pase a Google.

```bash
ORG_ID=<el uuid del paso 6.1>
EMAIL=base.conocimiento@tekiio.com.ar
DISPLAY_NAME="Base de Conocimiento"
TAG=$(aws ecr describe-images --repository-name mobeats-kb-dev/api --region us-east-1       --query 'sort_by(imageDetails,&imagePushedAt)[-1].imageTags[0]' --output text)
RDS_HOST=$(aws rds describe-db-instances --region us-east-1       --db-instance-identifier mobeats-kb-dev-postgres       --query 'DBInstances[0].Endpoint.Address' --output text)
echo "tag=$TAG org=$ORG_ID rds=$RDS_HOST"   # NO sigas si alguno está vacío

sed -e "s#REPLACE_IMAGE_TAG#${TAG}#" -e "s#REPLACE_RDS_HOST#${RDS_HOST}#"     -e "s#REPLACE_ORG_ID#${ORG_ID}#" -e "s#REPLACE_EMAIL#${EMAIL}#"     -e "s#REPLACE_DISPLAY_NAME#${DISPLAY_NAME}#"     infra/secrets/60-bootstrap-admin.yaml | kubectl apply -f -

kubectl -n mobeats-kb-dev wait --for=condition=complete job/mobeats-kb-bootstrap-admin --timeout=180s
kubectl -n mobeats-kb-dev logs job/mobeats-kb-bootstrap-admin
```

Esperado en el log: el `id`/`name` de la org, `✓ usuario creado ... status=pending` y
`✓ grant creado: scope=org role=org_admin granted_by=NULL (bootstrap)`.

Es **idempotente**: re-correrlo con el mismo email informa que la fila ya existía y sale 0. Para
re-aplicar hay que borrar el Job primero (`kubectl -n mobeats-kb-dev delete job
mobeats-kb-bootstrap-admin`) — los Job tienen spec inmutable.

La fila queda en `status='pending'`. **El primer login la activa** y le graba el `idp_subject`.

### 6.3 El flip de IdP a Google — YA OCURRIÓ en `dev`; el paso de datos que casi nadie espera

**Esto ya pasó.** `values-dev.yaml` tiene `auth.issuer`/`jwksUri`/`audience`/`googleWorkspaceHd`
apuntando a Google (Cognito quedó comentado como rollback), y los dos `NEXT_PUBLIC_OIDC_*` de
`.gitlab/ci/build.yml` también. No queda ningún switch pendiente en `dev` hoy. Esta sección se
conserva como runbook del mecanismo — para la próxima vez que un entorno haga el mismo salto de
IdP (p. ej. un futuro `prod`) — y como registro de por qué el Job de reset existe.

La activación graba `idp_subject` con el `sub` del IdP, y la guarda de cada request exige que
coincida (es el CRITICAL de fail-open que el 4R encontró, funcionando). **El `sub` de Cognito y el
de Google son distintos**, así que todo usuario activado bajo Cognito queda afuera al voltear el
issuer — con un error sobre el sujeto, en el momento exacto en que hay diez cosas candidatas a
culpar.

Antes de repetir el switch de los cinco valores (`auth.issuer`/`jwksUri`/`audience`/`googleWorkspaceHd`
en `values-<env>.yaml` más los dos `NEXT_PUBLIC_OIDC_*` de `.gitlab/ci/build.yml`) en otro entorno:

**Usá el Job, no SQL a mano: `infra/secrets/61-reset-idp-subject.yaml`.** Ese Job existe
precisamente porque el `UPDATE` directo que esta sección prescribía **no funciona y no lo dice**.

La versión anterior de este bloque decía, sin `WHERE` y sin filtro de estado:

```sql
-- NO USAR. Se conserva para que quien lo recuerde entienda por qué está mal.
UPDATE users SET idp_subject = NULL, status = 'pending', activated_at = NULL;
```

Tiene dos salidas y las dos son malas:

1. **Como está, afecta CERO filas y no levanta ningún error.** `users` está bajo
   `ENABLE`+`FORCE ROW LEVEL SECURITY` y el master de RDS es `rds_superuser`, **no** un superuser
   real, así que sin `app.current_org_id` seteado la política no matchea nada. El operador ve un
   `UPDATE 0` que parece un no-op benigno y sigue adelante creyendo que el paso de datos corrió.
2. **Si se le agrega el GUC para que funcione** —que es lo que el propio header del Job enseña—
   entonces sí matchea, y sin `AND status <> 'inactive'` **baja a `pending` las filas revocadas a
   propósito**. `pending` no es un estado de rechazo: el primer login las reactiva. O sea que
   deshace toda revocación de la tabla, en silencio, y este mismo documento afirma en §7.3 que eso
   no pasa.

El Job hace las dos cosas bien: setea el GUC, excluye `inactive`, cuenta e imprime los salteos, y
verifica dentro de la transacción antes de commitear. Si aun así hace falta SQL a mano, tiene que
llevar las dos cláusulas:

```sql
SELECT set_config('app.current_org_id', '<org-uuid>', true);
UPDATE users
   SET idp_subject = NULL, status = 'pending', activated_at = NULL
 WHERE org_id = '<org-uuid>'
   AND idp_subject IS NOT NULL
   AND status <> 'inactive';   -- sin esto se deshacen las revocaciones
```

El primer login por Google reactiva a cada persona con su `sub` de Google — el mismo camino de D6.

## 7. `self-service-tekiio-provisioning` — kid, rotación de firma y auto-aprovisionamiento

**MUST antes de tocar cualquier valor de esta sección**: el grant `viewer`/`org` que el
aprovisionamiento self-service otorga es seguro **solo mientras ninguna collection tenga
contenido restringido** — hoy no existe un concepto de sensibilidad/área en el schema, así que
`viewer` en `scope_type='org'` expande dinámicamente a TODA collection que exista
(`identity_adapter.py:66-74`). El modelo de sensibilidad/áreas **tiene que estar en producción
ANTES** de ingerir el primer material restringido bajo esta estructura. Si el contenido llega
primero, cada usuario auto-aprovisionado lo lee desde su primer request, sin señal ni auditoría
que lo distinga (`proposal.md:18-20`, `design.md:391`). No es un paso operativo de este runbook —
es la condición que hace aceptable correr los pasos de abajo.

### 7.0 Antes de tocar nada: el chart YA está cableado, y dev sale ENCENDIDO

Verificado en el árbol que se embarca:

```bash
grep -rn selfServiceOrgId charts/mobeats-kb/
# charts/mobeats-kb/templates/configmaps.yaml:237: SELF_SERVICE_ORG_ID: {{ (.Values.auth).selfServiceOrgId | default "" | quote }}
# charts/mobeats-kb/values-dev.yaml:137:           selfServiceOrgId: "455de1e7-eca1-41a6-8467-9086e1dae138"
```

O sea: **el auto-aprovisionamiento self-service se enciende en dev con el próximo
`helm upgrade`**, sin ningún paso adicional. No es algo que el operador corra — es un estado que
llega con el deploy. El UUID es el de la org de dev, leído de la base durante el reset de
`idp_subject` del 2026-08-31; `values-dev.yaml:120-136` lleva la advertencia larga.

Ningún otro entorno queda encendido: `values.yaml` no define `auth.selfServiceOrgId`, el template
cae al default `""`, y vacío es el estado legal de "apagado" que reproduce exactamente el rechazo
`access_check_failed` de siempre.

**Lo que hay que decidir ANTES del `helm upgrade`, no después:**

1. ¿La condición de §7 —modelo de sensibilidad/áreas en producción antes de ingerir material
   restringido— se sostiene hoy en dev? Si no, poner `selfServiceOrgId: ""` en los values de ese
   entorno ANTES del upgrade. Es un cambio de values, sin cambio de imagen.
2. ¿Ese UUID nombra la org correcta del entorno al que se despliega? Un UUID bien formado que no
   nombra ninguna fila de `orgs` ya no se traga en silencio: el adapter deja propagar la violación
   de FK y escribe una línea de log que nombra `SELF_SERVICE_ORG_ID`. Antes de ese arreglo el
   síntoma era un `access_check_failed` indistinguible de la feature apagada.
3. El validador de arranque exige `GOOGLE_WORKSPACE_HD`, un `OIDC_ISSUER` de Google y el firmante
   de sesión completo. Con self-service encendido y alguno de esos ausente, el pod **no arranca**.
   Eso es el validador funcionando.

**§7.2 es un prerrequisito del deploy, no un paso opcional de esta sección.** La revisión anterior
de este bloque afirmaba que el gate era "inalcanzable desde el chart" y que "todo lo que sigue en
esta sección queda documentado pero inejecutable" — las dos afirmaciones eran falsas en el árbol
que se embarca, y su costo concreto era mandar al operador a saltear §7.2, cuya property faltante
no rompe una entrada sino la sincronización del target `mobeats-kb-app-secret` ENTERO, las tres
URLs de base incluidas.

La palanca de rollback de `design.md` ("limpiar `SELF_SERVICE_ORG_ID` en el ConfigMap") está viva y
es ejecutable hoy: es `selfServiceOrgId: ""` más un `helm upgrade`.

### 7.1 El primer deploy invalida TODAS las sesiones vivas — una vez, a propósito

Ningún token en circulación hoy trae `kid`: `issue()` firma sin `headers=` desde antes de este
cambio, así que `header.get("kid")` es `None` para toda sesión abierta. La verificación por `kid`
rechaza un `kid` ausente como **rechazo duro**, nunca como fallback a la clave actual (D6). El
resultado: en el momento exacto del deploy de este cambio, **cada sesión activa deja de
verificar y su dueño tiene que volver a loguearse una vez**.

**Esto es un paso planeado, no un incidente.** Declarar lo siguiente ANTES del deploy, para que
quien mire los logs esa tarde no lo lea como una caída:
- Es esperado que aparezcan rechazos `401` con `kid ausente` inmediatamente después del rollout.
- Un solo click de Google por persona restaura la sesión; no requiere ninguna acción de soporte.
- El momento es deliberado, y la ventana la cierra ESTE mismo upgrade: el self-service se enciende
  en el mismo `helm upgrade` (§7.0), así que la invalidación alcanza a la población de ANTES del
  deploy —un puñado de filas creadas a mano por un admin— y a partir de ahí la base crece sola.
  Una vez que el auto-aprovisionamiento self-service (§7.3) esté activo, la misma
  invalidación forzada alcanzaría a **todo** Tekiio en simultáneo — pagar este costo ahora, en su
  mínimo histórico, es la razón por la que D5 lo elige así (`design.md:230-246`).

### 7.2 La property `public-key-pem-previous` tiene que existir en Secrets Manager ANTES de aplicar el ExternalSecret — aunque sea vacía

**PRERREQUISITO DURO DEL DEPLOY. Correr esto ANTES del `helm upgrade`, no como parte del
troubleshooting.** Si la property falta, no falla esta entrada sola: falla la sincronización del
target `mobeats-kb-app-secret` COMPLETO, las tres URLs de base incluidas, y el api no arranca.
(Una revisión anterior de §7.0 declaraba esta sección "inejecutable", que es exactamente el
camino por el que un operador se saltea este paso.)

Ya está documentado inline en el propio manifiesto
(`infra/secrets/40-external-secret-app.yaml`, comentario sobre `sessionPreviousPublicKey`), pero
quedó sin actionar en el runbook — corregido acá:

```bash
# Verificar que la property existe (no hace falta que tenga valor):
aws secretsmanager get-secret-value --secret-id mobeats-kb/dev/session-token --region us-east-1 \
  --query SecretString --output text | python3 -c "import json,sys; d=json.load(sys.stdin); \
  print('OK' if 'public-key-pem-previous' in d else 'FALTA public-key-pem-previous')"

# Si falta, agregarla vacía (estado legal sin rotación en curso):
aws secretsmanager get-secret-value --secret-id mobeats-kb/dev/session-token --region us-east-1 \
  --query SecretString --output text > /tmp/session-token.json
python3 -c "import json; d=json.load(open('/tmp/session-token.json')); \
  d.setdefault('public-key-pem-previous', ''); json.dump(d, open('/tmp/session-token.json','w'))"
aws secretsmanager put-secret-value --secret-id mobeats-kb/dev/session-token --region us-east-1 \
  --secret-string file:///tmp/session-token.json
rm /tmp/session-token.json   # no dejar el material en disco
```

**Por qué esto importa más de lo que parece**: si la property falta, External Secrets no falla
solo esa entrada — falla la sincronización de **TODO el target** `mobeats-kb-app-secret`, incluidas
las tres URLs de base de datos. El síntoma en `kubectl describe externalsecret mobeats-kb-app`
apunta al ExternalSecret; la causa real es la property ausente en Secrets Manager. Es la misma
clase de fallo que la Fase D3 ya documenta para el ExternalSecret de Postgres (§3 de este mismo
archivo): el síntoma señala al recurso de Kubernetes, no a la causa en Secrets Manager.

### 7.3 El self-service cambia quién puede entrar — y quién lo desactiva

Hasta este cambio, entrar requería que un admin creara la fila y el grant de cada usuario
(`bootstrap_admin.py` / `POST /users`). Con `SELF_SERVICE_ORG_ID` configurado,
**cualquier cuenta de Google Workspace de CUALQUIERA de los dominios listados en
`googleWorkspaceHd` se auto-aprovisiona en su primer login** como `status='active'`, con un
grant `scope_type='org'` `role='viewer'` `granted_via='self_service'`.

`googleWorkspaceHd` es una **lista separada por comas** desde
`multi-domain-workspace-access`, y hoy en dev vale **`"tekiio.com.ar,tekiio.com,tekiio.com.uy"`**
(`charts/mobeats-kb/values-dev.yaml`), con self-service **encendido**
(`selfServiceOrgId` seteado en el mismo archivo). O sea que la población elegible son **dos
dominios de Workspace, no uno**. Esta sección es la que declara el radio de impacto del
auto-aprovisionamiento: leer el valor como un solo dominio subestima la población elegible en
un dominio entero. **El valor desplegado es la fuente de verdad, no este párrafo** — antes de
una revisión de accesos, leerlo de `values-dev.yaml` (o del log de arranque del api, que emite
la lista ya parseada) en vez de asumir el que figura acá.

Esto mueve el control de acceso: **desaprovisionar deja de ser un paso de este repo y pasa a ser
trabajo de Google Workspace** (deshabilitar la cuenta ahí saca a la persona en su próximo intento
de login) — o, si hace falta cortar el acceso sin tocar Workspace,
`UPDATE users SET status = 'inactive' WHERE email = '<email>'`.

**El mecanismo, dicho bien, porque es el documento que se lee bajo presión**: donde self-service
está encendido, el validador de arranque exige `session_auth_enabled` en true, así que el chequeo
por request es `resolve_by_user_id`, no `resolve()`. `resolve()` corre **una sola vez, en el
login**. `resolve_by_user_id` rechaza todo lo que no sea `active`, o sea que el `inactive` **corta
en el request siguiente** —no en el próximo login, y sin esperar la expiración del token (8 h)—.
Fijado por `test_deactivating_user_blocks_next_request_without_logout`.

**Y esa revocación sobrevive a un flip de IdP**: `61-reset-idp-subject.yaml` excluye a propósito
las filas `inactive` de su reset e imprime cuántas salteó. Sin esa exclusión el Job las bajaba a
`pending`, y `pending` no es un estado de rechazo: la persona revocada volvía a entrar en su
siguiente login, con sus grants originales.

### 7.4 Secuencia de rotación del par RS256 (D7)

TTL de sesión: 28800 s = 8 h. Leeway: 30 s.

| Momento | Acción |
|---|---|
| `t0` | UNA escritura atómica de los cinco valores juntos: `private=NUEVA`, `public=NUEVA`, `kid=NUEVO`, `public_previous=VIEJA`, `kid_previous=VIEJO` → un solo `helm upgrade` (API + ConfigMap + refresh del ExternalSecret) |
| `t0`+ | Rollout en curso: los pods nuevos firman con `kid=NUEVO`; los pods viejos siguen firmando con `kid=VIEJO` hasta que dejan de sivir tráfico |
| `t1` | Rollout **completo** (no el inicio) — el último pod viejo firma el último token con el `kid` viejo cuando termina de drenar |
| `t1` + 8 h + 30 s | Ventana mínima segura para retirar la clave anterior. Regla operativa: **9 horas** |
| `t2` | Retirar `public_previous` **y** `kid_previous` JUNTOS (validador D4 #5/#6 exige "los dos o ninguno") → segundo `helm upgrade` |

**La trampa que hay que declarar antes de tocar Secrets Manager**: el par actual tiene que
corresponderse (D4 #4), así que la clave privada nueva NUNCA se escribe sin la pública nueva en
la MISMA escritura. Un operador que actualiza Secrets Manager en dos pasos separados se encuentra
con el pod rechazando el arranque — eso es el validador funcionando, no un bug.

**Un `kid` ausente o desconocido es un RECHAZO, nunca un fallback a la clave actual.** No existe
una ruta de "probar todas las claves configuradas" — el `kid` decide, no la config.

**El solapamiento es una comodidad, nunca una extensión "por las dudas".** Mientras dure, una
clave anterior filtrada sigue firmando sesiones válidas. Ante sospecha de compromiso: saltar
`t1`-`t2`, retirar la clave anterior YA, y aceptar que cada sesión firmada con ella muere en el
acto — retirarla del mapa de verificación ES la revocación; no hay otra palanca para un revoke
por clave.

### 7.5 Rollback, por pieza — ninguna pieza necesita revertir una migración

| Pieza | Cómo revertir | ¿Rollback de migración? |
|---|---|---|
| Auto-aprovisionamiento | `selfServiceOrgId: ""` en los values → un `helm upgrade`, sin cambio de imagen. La palanca está VIVA hoy (§7.0). Vuelve al rechazo `CODE_UNKNOWN_USER` de siempre | **No.** Las filas ya creadas quedan como usuarios `active` ordinarios con un grant `viewer` ordinario; `granted_via='self_service'` las hace ubicables para un `status='inactive'` masivo si hay que re-cerrar el acceso — y ese `inactive` masivo lo respeta el Job de reset de `idp_subject`, que excluye esas filas y lo informa |
| `display_name` | Revertir el commit de API/adapter. El GRANT es aditivo y no molesta si se deja | No — `alembic downgrade` lo revoca vía `DROP OWNED BY mobeats_identity`, que barre TODOS los privilegios de ese rol, no solo este; downgradear más allá de esta revisión no es un revoke quirúrgico |
| Rotación (kid) | Sacar `kid_previous`/`public_previous`, revertir `issue()`/`verify_token()` JUNTO con los Settings — la #2 del validador (D4) exige el core "todo o nada", así que revertir a medias tira el pod a CrashLoopBackOff | No |

**Orden obligatorio para la pieza de auto-aprovisionamiento**: revertir el código ANTES de
dropear `granted_via`, nunca al revés. La columna es `NOT NULL` sin default en el INSERT del
código de aprovisionamiento — dropearla con el código todavía en pie tira el primer login de
cada usuario nuevo. La columna es segura de dejar para siempre.

**El revert de la pieza de rotación necesita probarse, no asumirse.** Un adapter de una sola
clave que recibe un token con un header `kid` está *esperado* a ignorarlo y verificar
normalmente (python-jose solo consulta `kid` para JWK sets, no para una clave PEM plana) —
esperado, no verificado. Un test lo fija
(`test_single_key_adapter_ignores_a_kid_header_and_verifies_normally`,
`test_session_token_adapter.py:746`); correrlo es parte de este rollback, no un supuesto.
