# B8 — Runbook de deploy (AWS, entorno dev)

| Campo | Valor |
|-------|-------|
| Entorno | **dev** (cuenta de infra `828876761290`, región `us-east-1`) |
| Modelo | Infra por **CI** (Terraform/OIDC) · app por **Helm** |
| Prerequisito | **Cerrar Gate 1 y 2** del [checklist](b8-pre-deploy-checklist.md) con Fede ANTES de empezar |
| Fecha | 2026-06-24 |

> Orden mental: **A** Terraform crea la infra → **B** imágenes a ECR → **C** cluster + add-ons →
> **D** SAs + secrets + migración → **E** Helm despliega la app → **F** DNS + smoke.
> La **A** es un botón; **B–F** es el laburo fino. Ver el flujo completo abajo.

---

## 🅐 Fase A — Infra (Terraform, por CI) · ~20-25 min

Prerequisitos: trust del rol ampliado a `mobeatsproducts/ai-knowledgebase/*` + variable CI `AWS_OIDC_ROLE_ARN` (checklist #1, #2).

1. `git push` a la rama **`develop`** (tocando `infra/terraform/**`, o disparar el pipeline manual).
2. En GitLab → pipeline → job **`apply:dev`** (aparece en pausa, `when: manual`) → clickear **▶️**.
3. El job: OIDC → asume `TerraformGitMobeatsRole` → `init` → `workspace dev` → `plan` → `apply`.
4. Crea (Terraform resuelve el orden): ECR · IAM/IRSA · EKS (~12 min) · RDS+pgvector (~10 min) · ElastiCache · OpenSearch (~15 min) · Cognito · S3.
5. Guardar los **outputs** (de los logs del job o `terraform output`):

| Output | Para qué |
|--------|----------|
| `ecr_image_repository_prefix` | `image.repository` del chart (Fase B/E) |
| `eks_cluster_name` | `update-kubeconfig` (Fase C) |
| `data_rds_host` / `data_elasticache_endpoint` / `data_opensearch_endpoint` / `data_s3_bucket` | endpoints para `values-dev` (Fase E) |
| `cognito_issuer` / `cognito_jwks_uri` / `cognito_audience` | **RETIRADO del bloque `auth` de Fase E** (ver nota abajo) — Terraform sigue creando el user pool (rollback), pero el chart ya no lo consume |
| `iam_backend_role_arn` / `iam_external_secrets_role_arn` | anotar los SA (Fase D) |

> **Corrección (2026-09-02, ADR-038): el IdP de `auth` YA NO es Cognito, es Google
> Workspace.** Terraform sigue provisionando el user pool de Cognito (línea de arriba) —
> se conserva como plan de rollback, ver el bloque comentado en `values-dev.yaml` — pero
> el bloque `auth` de la Fase E se puebla con los valores de Google (`accounts.google.com`
> + `GOOGLE_WORKSPACE_HD`), no con `cognito_*`. Ver `docs/setup/auth-access.md`.

> ⚠️ Si el `check` de "2 AZ distintas" aborta el plan → las subnets de `vpcs` no están en 2 AZ (volver a Fede, checklist #7).

## 🅑 Fase B — Imágenes a ECR

```bash
aws ecr get-login-password --region us-east-1 \
  | docker login --username AWS --password-stdin <ecr_image_repository_prefix>

# por cada imagen (api, frontend):
docker build -t <ecr_image_repository_prefix>/api:<tag> -f apps/backend/Dockerfile .
docker push  <ecr_image_repository_prefix>/api:<tag>
# idem frontend
```
> Puede ir por el **stage `build` del CI** apuntado a ECR. NO usar `:latest` (ADR-011/016/018) — tag versionado.

## 🅒 Fase C — Conectar al cluster + add-ons

```bash
aws eks update-kubeconfig --name mobeats-kb-dev --region us-east-1
kubectl get nodes   # solo el node group app (el de Ollama se eliminó en B8)
```
> ⚠️ **Decisión de acceso**: el admin del cluster es el rol de CI (creator). Para correr `kubectl`/`helm` con tu identidad necesitás un **access entry** en el EKS — o hacer el deploy de Helm **también por CI** (job que asume el rol). Definir antes de la Fase C.

Add-ons (Helm), en este orden:
- [ ] **AWS Load Balancer Controller** (chart `eks/aws-load-balancer-controller`) + su IRSA → crea el ALB desde el Ingress.
- [ ] **External Secrets Operator** (chart `external-secrets/external-secrets`) + su IRSA (anotar su SA con `iam_external_secrets_role_arn`).
- [ ] **aws-ebs-csi-driver** + su IRSA → PVCs. *(Difierido de `iam/` a propósito: instalar acá, no antes.)*

## 🅓 Fase D — ServiceAccounts + Secrets + Migración

1. **ServiceAccount del backend** (chart): `mobeats-kb-backend` anotado con
   `eks.amazonaws.com/role-arn: <iam_backend_role_arn>`. Los deployments api/worker/rag lo referencian.
2. **ExternalSecret CRs** → apuntan a Secrets Manager (`mobeats-kb/dev/valkey` + el secret dinámico de RDS) → ESO crea las K8s Secrets (`mobeats-kb-valkey-secret`, `mobeats-kb-postgres-secret`).
3. **Migración** — **YA NO ES UN PASO MANUAL desde 2026-08-23.** La corre `deploy:dev`
   (paso 8/9) antes del `helm upgrade` de la app, con el mismo orden que esta fase fija.
   Este item queda como referencia para un deploy sin CI, o para desbloquear a mano.

   > Por qué se automatizó: `migrationJob.enabled` es `false` por default y ni
   > `values-dev.yaml` ni el CI lo prendían, así que en dev nunca corrió. Anduvo mientras
   > las migraciones se hacían a mano acá; la primera que llegó sólo por CI no se aplicó y
   > rompió `/conversations` y `/query` con `relation "conversations" does not exist`.

   (job/pod con la imagen del backend):
   ```bash
   alembic upgrade head   # crea el schema + CREATE EXTENSION vector (pgvector)
   ```
   > Orden obligatorio: RDS listo (Fase A) → migración → app (Fase E).

4. **Migración del índice de OpenSearch — NO la cubre `alembic`.** Un cambio de mapping
   **nunca** se aplica a un índice que ya existe: `ensure_index` usa
   `indices.create(..., ignore=400)`, que sobre un índice existente es un no-op silencioso.
   Si el release cambió el mapping (el rename `project_id` → `collection_id` de
   `areas-niveles-proyectos-mvp1` PR3 es el primer caso), hay que reindexar **antes** de
   servir tráfico, siguiendo
   [opensearch-index-mapping-drift-runbook.md](opensearch-index-mapping-drift-runbook.md).

   > Por qué es su propio ítem y no una nota al pie: saltearlo no rompe nada visible. La
   > rama léxica del RAG devuelve 0 hits contra un campo no mapeado —HTTP 200, sin
   > excepción— así que el deploy queda verde, el smoke test de la Fase F contesta, y lo
   > único que pasa es que las respuestas empeoran de forma difusa.

5. **Colecciones sin clasificar — tampoco las cubre `alembic`.** `collections.sensitivity`
   se agrega `NULL` y **sin backfill** a propósito, y el resolver descarta toda colección que
   no tenga `area_id` **y** `sensitivity`. En un entorno que ya tenía colecciones y fuentes,
   ese corpus queda invisible para todo el mundo. Correr, después de la migración y **antes**
   de la Fase F:

   ```bash
   cd apps/backend
   uv run --env-file .env python scripts/classify_collection.py --org-id <uuid> --report
   ```

   Sale con código **1** si queda alguna colección sin clasificar con contenido. El
   procedimiento completo —incluido el caso en que el área ya tiene su carpeta y clasificar
   deja de ser posible— está en
   [unclassified-collections-runbook.md](unclassified-collections-runbook.md).

   > Por qué es su propio ítem, igual que el de OpenSearch: saltearlo no rompe nada visible.
   > `GET /me` devuelve un perfil de acceso sano, `POST /query` responde **200 con 0 chunks**
   > y la tasa de error no se mueve. El deploy queda verde y lo único que pasa es que el
   > corpus previo dejó de existir.

6. **Áreas sin filas del Admin — después del deploy que incluya `e4f5a6b7c8d9`.** Esa
   revisión completa una sola vez los grants de contenido del Admin; un área creada por la
   imagen vieja después de migrar queda fuera de su conjunto y el completado no vuelve a
   correr. Es **obligatorio si `helm upgrade --atomic` hizo rollback** después de que la
   migración commiteó: la imagen vieja sigue creando áreas sin esas filas hasta el próximo
   deploy exitoso. Detección y reparación (un Job derivado del de migración) en
   [admin-content-grants-runbook.md](admin-content-grants-runbook.md).

## 🅔 Fase E — Deploy de la app (Helm)

Crear **`values-dev.yaml`** con los outputs de la Fase A:

| Clave del chart | Valor |
|-----------------|-------|
| `externalPostgres.host` / `.port` / `.database` | `<data_rds_host>` / `5432` / `mobeats_kb` |
| `externalRedis.host` / `.port` | `<data_elasticache_endpoint>` / `6379` |
| `externalOpenSearch.host` + `OPENSEARCH_USE_SSL=true` / `OPENSEARCH_AUTH_MODE=sigv4` / `OPENSEARCH_AWS_REGION=us-east-1` | `<data_opensearch_endpoint>` |
| `externalS3.bucket` (**OMITIR** `STORAGE_ACCESS_KEY/SECRET` → IRSA) | `<data_s3_bucket>` |
| `auth.issuer` / `.jwksUri` / `.audience` / `.googleWorkspaceHd` | `https://accounts.google.com` / `https://www.googleapis.com/oauth2/v3/certs` / Client ID de Google / dominios Workspace aceptados (CSV) — **NO** `cognito_*` (retirado, ADR-038) |
| `image.repository` | `<ecr_image_repository_prefix>` |
| `LLM_PROVIDER` + `BEDROCK_MODEL_ID` | `bedrock` + el model id |
| `EMBEDDING_PROVIDER` + `bedrock_embedding_model` | `bedrock` + `cohere.embed-multilingual-v3` (embeddings por Bedrock a demanda) |
| `keycloak.enabled` | `false` (en AWS el IdP es **Google Workspace**; Keycloak es solo local) |

```bash
helm upgrade --install mobeats-kb ./charts/mobeats-kb -f charts/mobeats-kb/values-dev.yaml -n mobeats-kb-dev
kubectl get pods -n mobeats-kb-dev   # api/worker/rag/frontend → Running
```
> El Ingress + el LB Controller crean el **ALB** y **su propio SG** (default, aislado). Requiere
> los tags k8s en subnets (checklist #6). DECISIÓN: NO se reutiliza el `web_security_group_id`
> de `vpcs` (no hay política de SG compartido en Tekiio) → no agregar la annotation
> `alb.ingress.kubernetes.io/security-groups`; el controller lo gestiona solo.

## 🅕 Fase F — DNS + verificación

1. **Route53**: registro (A/ALIAS) apuntando al hostname del ALB (`kubectl get ingress -n mobeats-kb-dev`).
2. **Reloader** (stakater): instalar para que la rotación de password de RDS (cada 7 días) reinicie los pods → sin conexiones rotas.
3. **Smoke test**:
   ```bash
   curl https://<dominio-dev>/health           # 200
   curl -X POST https://<dominio-dev>/query ... # respuesta del RAG end-to-end
   ```

---

## 🔑 Rotar el auth token de Valkey

Procedimiento de rotación del `auth_token` de ElastiCache. **No es parte del deploy**: se
corre cuando hay que invalidar el token, por ejemplo si se filtró.

**Por qué existe esta sección.** El 2026-08-13 el password de Valkey apareció en texto
plano en los logs del worker de dev: la línea que lo imprimía era anterior, pero estaba
inerte mientras los records `INFO` de `mobeats_kb.*` se descartaban; al arreglar el
logging se volvió una fuga en cada arranque. El fix (`redact_dsn`, commit `be56e5a`)
impide que se vuelva a imprimir, pero **no invalida el valor ya expuesto** — para eso es
esta rotación.

**Precondición 1.** `random_password.valkey_auth` no tiene `keepers`: Terraform lo trata
como inmutable y un apply normal NO lo regenera. Rotar es un acto explícito.

**Precondición 2 — el fix de redacción tiene que estar desplegado ANTES de rotar.** Si se
rota primero, el token nuevo también sale en claro y el paso 5 no puede verificar nada.
Validado en dev el 2026-08-13 (imagen `dev-aa45fe36`): el arranque del worker imprime
`redis_url=rediss://:***@master.mobeats-kb-dev-valkey...`.

**Dónde se corre: el job `rotate:valkey-dev` del pipeline.** El API server del EKS es
privado (`endpoint_public_access = false`, `infra/terraform/main.tf`), así que sólo se
alcanza desde dentro de la VPC. **CloudShell tampoco llega**: verificado el 2026-08-13,
`kubectl` desde CloudShell da el mismo `i/o timeout` contra las IPs privadas del endpoint
que una laptop. Que otras llamadas de `aws` funcionen desde ahí no prueba lo contrario —
ésas salen por internet a las APIs públicas de AWS; el API server es lo único que exige
estar dentro de la VPC. (Una sesión de CloudShell lanzada *con* configuración de VPC sí
llegaría, pero no es como está hoy.)

El único acceso que funciona hoy es el **túnel SSM** que ya usa `deploy:dev`:
`scripts/eks-ssm-tunnel.sh` (jump host = un nodo del cluster Online en SSM).

```
Pipeline → stage deploy-staging → rotate:valkey-dev  ▶ (manual, rama dev)
```

El `when: manual` **es** la confirmación: rotar invalida el token viejo, así que no puede
dispararse por un push. El job aporta el entorno (OIDC + binarios + túnel) y delega la
lógica a [`scripts/rotate-valkey-token.sh`](../../scripts/rotate-valkey-token.sh), que
también sirve para correr a mano desde cualquier lugar que tenga ruta al cluster.

El script hace los 5 pasos con dos **gates que abortan** (no avisos):

| Paso | Qué hace | Gate |
|---|---|---|
| 0 | precondiciones | aborta si `kubectl` no llega al cluster, si el workspace ≠ entorno, o si **el fix de redacción no está desplegado** (rotar sin él expone el token nuevo) |
| 1 | `terraform apply -replace` del `random_password` | muestra el plan y **aborta ante cualquier cambio destructivo** — un replace del replication group destruiría la cola arq (la blacklist JWT que vivía acá quedó retirada, ADR-038 — ver `docs/setup/auth-access.md`) |
| 2 | `force-sync` de los dos ExternalSecrets | — |
| 3 | espera a que la K8s Secret tenga el token nuevo | **aborta sin reiniciar** si no propaga en 120s: reiniciar contra el password viejo deja los pods en CrashLoop |
| 4 | `rollout restart` de api + worker | obligatorio (Reloader no instalado) |
| 5 | verifica el arranque | aborta si el token nuevo aparece en los logs |

Las dos guardas se probaron contra entradas sintéticas antes de entregarse (4 casos la del
plan, 3 la de propagación) — ver el encabezado del script. La primera versión de la guarda
del plan **abortaba la rotación legítima**, porque `aws_secretsmanager_secret_version`
aparece como `delete+create` igual que el `random_password`; el criterio correcto es
replace-vs-destroy, no "toca delete".

Si hay que hacerlo a mano (el script no arranca, o se está diagnosticando), el orden es el
mismo: `terraform workspace select dev` → `apply -replace=module.data.random_password.valkey_auth`
→ `annotate externalsecret … force-sync` → **confirmar que la Secret cambió** →
`rollout restart` → revisar el log del worker.

**El paso 4 no es opcional.** El restart manual es obligatorio porque **Reloader no está
instalado** — figura como pendiente en la Fase F y en `infra/secrets/README.md:270`, pero
el chart no tiene ninguna anotación de Reloader, así que nada reinicia los pods solo.
Corolario que va más allá de esta rotación: la rotación de password de RDS cada 7 días que
esos mismos docs le atribuyen a Reloader **tampoco** reinicia pods hoy. Revisar aparte.

**Sobre la ventana de error.** `auth_token_update_strategy = "ROTATE"` (ver
`modules/data/elasticache.tf`) es lo que AWS aplicaba por default antes del provider v6.
No asumir que mantiene el token anterior válido durante la rotación: la doc del provider
sólo describe ese comportamiento para un cluster que ANTES no tenía password. Por eso los
pasos 2-4 van inmediatamente después del apply y no se confía en una ventana de gracia.
Mientras dure, lo afectado en dev es la cola arq (la revocación de JWT ya no depende de
Valkey — ADR-038 — así que no hay blacklist que se vea afectada).

---

## Las 2 decisiones grandes (resolver antes del deploy)

1. **Acceso al cluster** — ¿`kubectl`/`helm` local (con access entry para tu identidad) o todo por CI (job que asume el rol)? Recomendado: por CI, coherente con el modelo.
2. **`values-dev.yaml`** — es el corazón del Gate 3. Se arma con los `terraform output` (tabla de la Fase E). Hoy hay `values-aws.yaml` como referencia; `values-dev` es el específico de este entorno.

## Referencias
- [b8-pre-deploy-checklist.md](b8-pre-deploy-checklist.md) — gates 1/2 (cerrar ANTES) + responsables
- [infra/terraform/README.md](../../infra/terraform/README.md) — operar el stack (workspace/plan/apply)
- [ADR-037](../adr/ADR-037-iac-terraform-stack-strategy.md) · [b8-network-design.md](../architecture/b8-network-design.md)
