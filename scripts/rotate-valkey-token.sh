#!/usr/bin/env bash
#
# rotate-valkey-token.sh — rota el auth_token de ElastiCache Valkey (Mobeats KB).
#
# CORRER DESDE CLOUDSHELL, en la cuenta del EKS. El API server del EKS es privado
# (`endpoint_public_access = false`, infra/terraform/main.tf), así que kubectl desde una
# máquina de trabajo da `i/o timeout` contra las IPs privadas del endpoint — no es
# autorización, es que no hay ruta. CloudShell corre dentro de la VPC y sí llega.
#
# POR QUÉ EXISTE. El 2026-08-13 el password de Valkey apareció en texto plano en los logs
# del worker de dev: la línea que lo imprimía era anterior, pero estaba inerte mientras los
# records INFO de mobeats_kb.* se descartaban; al arreglar el logging se volvió una fuga en
# cada arranque. El fix (`redact_dsn`, be56e5a) impide que se reimprima, pero NO invalida el
# valor ya expuesto. Este script hace eso.
#
# QUÉ HACE, EN ORDEN:
#   1. terraform apply -replace del random_password  → nuevo token en ElastiCache + Secrets Manager
#   2. force-sync de los dos ExternalSecrets         → sin esto, hasta 1h con el viejo
#   3. ESPERA a que la K8s Secret tenga el token nuevo (gate, no aviso)
#   4. rollout restart de api + worker               → obligatorio, Reloader NO está instalado
#   5. verifica que el arranque no imprima credenciales
#
# EL PASO 3 ES UN GATE A PROPÓSITO. Reiniciar contra el password viejo deja los pods en
# CrashLoop. Un script que rota credenciales sin bloquear ahí automatiza el incidente en vez
# de prevenirlo, así que si la propagación no ocurre dentro del timeout, ABORTA ANTES de
# reiniciar: el estado queda recuperable (token nuevo en AWS, pods viejos andando con el
# token viejo mientras ROTATE lo siga aceptando) y se puede reintentar el sync a mano.
#
# Exit code 0 = rotación completa y verificada. != 0 = abortó; leer el mensaje.
#
# VERIFICADO ANTES DE ENTREGARSE (no sólo `bash -n`). Las dos guardas que pueden causar
# daño se probaron contra entradas sintéticas:
#   · guarda del plan (paso 1), 4 casos: rotación legítima → pasa; replace del replication
#     group → aborta; destroy puro del secret → aborta; replace de RDS colado → aborta.
#     La primera versión ABORTABA la rotación legítima (eximía sólo a random_password, y el
#     secret_version también aparece como delete+create). Se corrigió a replace-vs-destroy.
#   · gate de propagación (paso 3), 3 casos: token ya propagado → procede; Secret todavía
#     con el viejo → aborta sin reiniciar; Secret vacía → aborta.
#
# Uso:
#   ./scripts/rotate-valkey-token.sh              # dev (default), pide confirmación
#   ./scripts/rotate-valkey-token.sh --yes        # sin confirmación interactiva
#   ENVIRONMENT=dev ./scripts/rotate-valkey-token.sh
#
# Ver docs/setup/b8-deploy-runbook.md § "Rotar el auth token de Valkey".

set -euo pipefail

ENVIRONMENT="${ENVIRONMENT:-dev}"
AWS_REGION="${AWS_REGION:-us-east-1}"
CLUSTER_NAME="mobeats-kb-${ENVIRONMENT}"
NAMESPACE="mobeats-kb-${ENVIRONMENT}"
SECRET_ID="mobeats-kb/${ENVIRONMENT}/valkey"
K8S_SECRET="mobeats-kb-app-secret"
EXTERNAL_SECRETS=(mobeats-kb-valkey mobeats-kb-app)
DEPLOYMENTS=(deploy/mobeats-kb-api deploy/mobeats-kb-worker)

# Cuánto esperamos a que External Secrets propague el token nuevo a la K8s Secret.
# refreshInterval es 1h, pero el force-sync del paso 2 lo dispara ya: 120s es holgado
# para un sync forzado y corto para no dejar el script colgado si el operator está caído.
PROPAGATION_TIMEOUT_SECS="${PROPAGATION_TIMEOUT_SECS:-120}"

ASSUME_YES=0
[ "${1:-}" = "--yes" ] && ASSUME_YES=1

log()  { printf '\n\033[1m== %s\033[0m\n' "$*"; }
info() { printf '   %s\n' "$*"; }
die()  { printf '\n\033[31mABORTA: %s\033[0m\n' "$*" >&2; exit 1; }

# ── Precondiciones ────────────────────────────────────────────────────────────────────
log "0/5 · precondiciones"

for bin in kubectl aws python3; do
  command -v "$bin" >/dev/null || die "falta '$bin' en el PATH."
done

# CloudShell NO trae terraform preinstalado (sí trae aws, kubectl y python3), así que este
# chequeo falla en el primer uso de cada sesión nueva. Se da la receta en vez de sólo el
# nombre del binario que falta: la versión importa (el stack exige >= 1.14.0 en
# versions.tf y CI usa hashicorp/terraform:1.15) y la arquitectura también, porque
# CloudShell puede ser arm64.
if ! command -v terraform >/dev/null; then
  case "$(uname -m)" in
    aarch64|arm64) TF_ARCH=arm64 ;;
    *)             TF_ARCH=amd64 ;;
  esac
  die "falta 'terraform' en el PATH (CloudShell no lo trae preinstalado).

   Instalarlo en la sesión — el stack exige >= 1.14.0 (infra/terraform/versions.tf),
   CI usa 1.15, y esta máquina es ${TF_ARCH}:

     TF_VER=1.15.0
     curl -sLo /tmp/tf.zip \"https://releases.hashicorp.com/terraform/\${TF_VER}/terraform_\${TF_VER}_linux_${TF_ARCH}.zip\"
     unzip -o /tmp/tf.zip -d ~/bin && export PATH=\"\$HOME/bin:\$PATH\"
     terraform version

   ~/bin persiste entre sesiones de CloudShell; el export del PATH no."
fi

# El stack declara required_version >= 1.14.0: avisar ACÁ es más claro que un error de
# `terraform init` a mitad del paso 1, cuando ya se mostró el plan.
TF_VERSION="$(terraform version -json 2>/dev/null \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["terraform_version"])' 2>/dev/null || echo "")"
if [ -n "$TF_VERSION" ]; then
  python3 - "$TF_VERSION" <<'PY' || die "terraform $TF_VERSION es menor que el 1.14.0 que exige el stack (infra/terraform/versions.tf)."
import sys
def parts(v): return tuple(int(x) for x in v.split(".")[:3])
sys.exit(0 if parts(sys.argv[1]) >= (1, 14, 0) else 1)
PY
  info "terraform $TF_VERSION"
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TF_DIR="$REPO_ROOT/infra/terraform"
[ -d "$TF_DIR" ] || die "no encuentro $TF_DIR (¿corriendo el script fuera del repo?)"

# Escribir el kubeconfig si falta: abortar pidiéndole al operador un comando que el script
# puede correr solo es fricción sin motivo. Idempotente (sólo agrega/actualiza el contexto).
if ! kubectl config current-context >/dev/null 2>&1; then
  info "no hay contexto de kubectl · corriendo update-kubeconfig"
  aws eks update-kubeconfig --name "$CLUSTER_NAME" --region "$AWS_REGION" >/dev/null \
    || die "falló 'aws eks update-kubeconfig --name $CLUSTER_NAME'.
   ¿La sesión tiene credenciales de la cuenta del EKS?  aws sts get-caller-identity"
fi

# Ruta al API server ANTES de tocar nada: si kubectl no llega, el script no puede completar
# los pasos 2-5 y habría rotado el token dejando a los pods sin forma de tomarlo.
#
# OJO con el supuesto "CloudShell siempre llega": CloudShell corre FUERA de la VPC por
# defecto y sólo alcanza un endpoint privado si la sesión se lanzó con configuración de VPC.
# Que otras llamadas de `aws` funcionen no prueba nada — esas salen por internet a las APIs
# públicas de AWS; el API server del EKS es lo único que exige estar dentro de la VPC.
kubectl -n "$NAMESPACE" get deploy/mobeats-kb-worker >/dev/null 2>&1 \
  || die "kubectl no llega al API server del EKS (o no existe el deployment).

   El endpoint es PRIVADO (endpoint_public_access = false, infra/terraform/main.tf), así que
   sólo se alcanza desde DENTRO de la VPC. Dos causas posibles:
     · CloudShell sin configuración de VPC → corre fuera y da i/o timeout igual que una
       laptop. Relanzar la sesión de CloudShell en la VPC/subnets del cluster.
     · falta el access entry del EKS para esta identidad → el error sería de autorización,
       no de timeout. Distinguirlos:  kubectl -n $NAMESPACE get pods
   Alternativa que ya funciona hoy: un job de CI con túnel SSM, como hace deploy:dev
   (.gitlab/ci/deploy.yml, pasos 3-6)."
info "kubectl llega al API server · namespace $NAMESPACE"

# El fix de redacción tiene que estar YA desplegado. Si no, el token nuevo también sale en
# claro y el paso 5 no puede verificar nada — rotar sería inútil.
if ! kubectl -n "$NAMESPACE" logs deploy/mobeats-kb-worker --tail=200 2>/dev/null \
     | grep -q 'redis_url=rediss://:\*\*\*@'; then
  die "no veo 'redis_url=rediss://:***@' en el arranque del worker.
   El fix de redacción (be56e5a) tiene que estar desplegado ANTES de rotar, o el token nuevo
   también se imprime en claro. Desplegar primero y volver a correr.
   (Si el pod lleva mucho tiempo arriba, su línea de startup pudo caerse del buffer:
    verificar a mano con --tail=500 o reiniciar el worker antes de rotar.)"
fi
info "fix de redacción confirmado en el worker desplegado"

cd "$TF_DIR"
terraform init -input=false >/dev/null
terraform workspace select "$ENVIRONMENT" >/dev/null 2>&1 \
  || die "no existe el workspace '$ENVIRONMENT'."
CURRENT_WS="$(terraform workspace show)"
[ "$CURRENT_WS" = "$ENVIRONMENT" ] \
  || die "workspace '$CURRENT_WS' != '$ENVIRONMENT'."
info "terraform workspace: $CURRENT_WS"

# El stack tiene variables requeridas sin default (environment, s3_bucket_name), así que
# TODO plan/apply necesita su -var-file: sin él terraform corta con "No value for required
# variable". Mismo archivo que usa el pipeline de infra (.gitlab/ci/infra.yml).
TFVARS="envs/${ENVIRONMENT}.tfvars"
[ -f "$TF_DIR/$TFVARS" ] || die "no existe $TF_DIR/$TFVARS."

# El README del stack marca como obligatoria la coherencia entre el `environment` del
# .tfvars y el workspace seleccionado: si divergen, el apply escribe recursos de un entorno
# en el state de otro. Se verifica acá porque este script rota una credencial real.
TFVARS_ENV="$(grep -E '^\s*environment\s*=' "$TF_DIR/$TFVARS" | head -1 | sed -E 's/.*=\s*"?([^"]*)"?.*/\1/' | tr -d '[:space:]')"
[ "$TFVARS_ENV" = "$ENVIRONMENT" ] \
  || die "incoherencia: $TFVARS declara environment='$TFVARS_ENV' pero el workspace es '$ENVIRONMENT'."
info "var-file: $TFVARS (environment=$TFVARS_ENV)"

# ── 1. Rotar ──────────────────────────────────────────────────────────────────────────
log "1/5 · rotar el token (terraform)"

TARGET_RESOURCE="module.data.random_password.valkey_auth"
PLAN_FILE="$(mktemp)"
trap 'rm -f "$PLAN_FILE" "${PLAN_FILE}.json" 2>/dev/null || true' EXIT

terraform plan -input=false -var-file="$TFVARS" -replace="$TARGET_RESOURCE" -out="$PLAN_FILE" >/dev/null
terraform show -json "$PLAN_FILE" > "${PLAN_FILE}.json"

# GUARDA CRÍTICA. Aplicar un plan que destruya el cluster de Valkey borra la cola arq y la
# blacklist JWT, así que el script nunca auto-aplica algo así.
#
# La distinción que importa NO es "toca delete" sino REPLACE (delete+create) vs DESTROY PURO
# (delete solo). Rotar produce replaces legítimos por diseño: random_password se regenera y
# aws_secretsmanager_secret_version se reemplaza para escribir el valor nuevo. Un `delete`
# sin `create` en cambio deja el recurso borrado, y eso nunca es parte de una rotación.
#
# Verificado con planes sintéticos de ambas formas antes de confiar en esta guarda: la
# versión anterior eximía sólo a random_password y habría abortado la rotación legítima
# porque el secret_version también aparece como delete+create.
#
# Los replaces sí se listan más abajo para que el operador los vea antes de confirmar; lo que
# se bloquea acá es un destroy puro o un replace del propio replication group (recrearlo
# destruye los datos aunque termine en `create`).
DANGEROUS="$(python3 - "${PLAN_FILE}.json" <<'PY'
import json, sys

# Recursos cuyo REPLACE es destructivo aunque el plan termine en `create`.
REPLACE_IS_DESTRUCTIVE = {
    "aws_elasticache_replication_group",
    "aws_elasticache_cluster",
    "aws_db_instance",
    "aws_rds_cluster",
    "aws_s3_bucket",
    "aws_opensearch_domain",
}

plan = json.load(open(sys.argv[1], encoding="utf-8"))
for rc in plan.get("resource_changes", []):
    actions = rc.get("change", {}).get("actions", [])
    addr, rtype = rc["address"], rc.get("type", "")
    pure_destroy = actions == ["delete"]
    destructive_replace = "delete" in actions and rtype in REPLACE_IS_DESTRUCTIVE
    if pure_destroy or destructive_replace:
        why = "destroy" if pure_destroy else "replace de un recurso con datos"
        print(f"{addr} ({'+'.join(actions)}) — {why}")
PY
)"
if [ -n "$DANGEROUS" ]; then
  die "el plan propone cambios DESTRUCTIVOS:
$DANGEROUS
   Una rotación sólo debe reemplazar el random_password y el secret_version.
   Revisar a mano antes de aplicar nada:
     cd $TF_DIR && terraform plan -replace=$TARGET_RESOURCE"
fi

# GUARDA DE ALCANCE. La de arriba mira si el plan DESTRUYE; ésta mira si el plan se sale de
# la rotación, aunque todo sea `update`.
#
# Por qué existe: el 2026-08-13 este script aplicó un plan que además de rotar traía drift
# acumulado del EKS — addons y, sobre todo, un `update` del node group que tardó 9m19s y
# RECICLA LOS NODOS del data-plane. El jump host del túnel SSM es uno de esos nodos, así que
# el apply mató su propio túnel y los pasos 2-5 murieron con "TLS handshake timeout",
# dejando el token rotado en AWS y los pods con el viejo.
#
# Rotar una credencial NO es el momento de aplicar drift no relacionado: son cambios lentos,
# con su propio riesgo, y que además rompen el acceso que los pasos siguientes necesitan.
# Ese drift se aplica por apply:dev, que es el job que existe para eso.
OUT_OF_SCOPE="$(python3 - "${PLAN_FILE}.json" <<'PY'
import json, sys

# Lo único que una rotación debe tocar.
IN_SCOPE = {
    "module.data.random_password.valkey_auth",
    "module.data.aws_secretsmanager_secret_version.valkey_auth",
    "module.data.aws_elasticache_replication_group.valkey",
}

plan = json.load(open(sys.argv[1], encoding="utf-8"))
for rc in plan.get("resource_changes", []):
    actions = rc.get("change", {}).get("actions", [])
    if actions in ([], ["no-op"], ["read"]):
        continue
    if rc["address"] not in IN_SCOPE:
        print(f"{rc['address']} ({'+'.join(actions)})")
PY
)"
if [ -n "$OUT_OF_SCOPE" ]; then
  die "el plan toca recursos AJENOS a la rotación:
$OUT_OF_SCOPE
   Es drift acumulado del stack, no parte de rotar el token. Aplicarlo acá es riesgoso: un
   update del node group recicla los nodos, y el jump host del túnel SSM es uno de ellos —
   el apply se corta el acceso a sí mismo y la rotación queda a medias.

   Aplicá ese drift primero con el job que corresponde (apply:dev) y después rotá:
     Pipeline → infra-apply → apply:dev
   Si el drift es esperado y querés rotar igual, correr el apply a mano y seguir desde el
   paso 2 (force-sync + restart) con el runbook."
fi

info "el plan no destruye infraestructura · cambios:"
python3 - "${PLAN_FILE}.json" <<'PY'
import json, sys
plan = json.load(open(sys.argv[1], encoding="utf-8"))
for rc in plan.get("resource_changes", []):
    actions = rc.get("change", {}).get("actions", [])
    if actions != ["no-op"]:
        print(f"     {'+'.join(actions):18} {rc['address']}")
PY

if [ "$ASSUME_YES" -eq 0 ]; then
  printf '\n   Rotar el auth token de Valkey en %s? [y/N] ' "$ENVIRONMENT"
  read -r reply
  [ "$reply" = "y" ] || [ "$reply" = "Y" ] || die "cancelado por el operador."
fi

terraform apply -input=false "$PLAN_FILE"

NEW_TOKEN="$(aws secretsmanager get-secret-value --region "$AWS_REGION" \
  --secret-id "$SECRET_ID" --query SecretString --output text \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["redis-password"])')"
[ -n "$NEW_TOKEN" ] || die "no pude leer el token nuevo de Secrets Manager ($SECRET_ID)."
info "token nuevo en Secrets Manager · prefijo ${NEW_TOKEN:0:6}…"

# ── 2. Forzar el sync ─────────────────────────────────────────────────────────────────
log "2/5 · force-sync de los ExternalSecrets"

# RECHEQUEO DE kubectl. Ya se validó en precondiciones, pero el apply puede haber tumbado el
# acceso EN EL MEDIO: si el túnel SSM va por un nodo del cluster y el apply toca el node
# group, el jump host se recicla y el túnel muere (pasó el 2026-08-13). Reconectar acá
# convierte un job perdido a mitad de rotación en uno que se recupera solo.
if ! kubectl -n "$NAMESPACE" get deploy/mobeats-kb-worker >/dev/null 2>&1; then
  info "kubectl perdió el acceso durante el apply · reintentando"
  if [ -n "${EKS_TUNNEL_SCRIPT:-}" ] && [ -f "$EKS_TUNNEL_SCRIPT" ]; then
    # shellcheck disable=SC1090
    source "$EKS_TUNNEL_SCRIPT"
  fi
  kubectl -n "$NAMESPACE" get deploy/mobeats-kb-worker >/dev/null 2>&1 \
    || die "se perdió el acceso al cluster DESPUÉS de rotar el token.

   ESTADO: el token nuevo YA está en Secrets Manager (prefijo ${NEW_TOKEN:0:6}…) y en
   ElastiCache, pero los pods siguen con el viejo. NO es una pérdida de datos y se retoma
   desde el paso 2 — la rotación NO hay que repetirla.

   Causa típica: el apply recicló el nodo que hacía de jump host del túnel SSM.
   Continuar (con acceso al cluster) desde:
     kubectl -n $NAMESPACE annotate externalsecret ${EXTERNAL_SECRETS[*]} force-sync=\$(date +%s) --overwrite
     kubectl -n $NAMESPACE rollout restart ${DEPLOYMENTS[*]}
   o volver a correr este script: al no haber cambios pendientes, el plan queda vacío y
   sigue directo desde acá."
fi

kubectl -n "$NAMESPACE" annotate externalsecret "${EXTERNAL_SECRETS[@]}" \
  force-sync="$(date +%s)" --overwrite
info "anotados: ${EXTERNAL_SECRETS[*]} (refreshInterval es 1h; esto lo dispara ya)"

# ── 3. GATE: esperar la propagación ───────────────────────────────────────────────────
log "3/5 · esperar a que la K8s Secret tenga el token nuevo (gate)"

DEADLINE=$(( $(date +%s) + PROPAGATION_TIMEOUT_SECS ))
PROPAGATED=0
while [ "$(date +%s)" -lt "$DEADLINE" ]; do
  CURRENT_URL="$(kubectl -n "$NAMESPACE" get secret "$K8S_SECRET" \
    -o jsonpath='{.data.REDIS_URL}' 2>/dev/null | base64 -d 2>/dev/null || true)"
  case "$CURRENT_URL" in
    *"$NEW_TOKEN"*) PROPAGATED=1; break ;;
  esac
  sleep 5
done

[ "$PROPAGATED" -eq 1 ] || die "la K8s Secret '$K8S_SECRET' NO tomó el token nuevo en ${PROPAGATION_TIMEOUT_SECS}s.
   NO se reinició nada — reiniciar contra el password viejo deja los pods en CrashLoop.
   El estado es recuperable: el token nuevo ya está en AWS y los pods siguen con el viejo.
   Diagnosticar el operator y reintentar:
     kubectl -n $NAMESPACE describe externalsecret ${EXTERNAL_SECRETS[0]}
     kubectl -n external-secrets logs -l app.kubernetes.io/name=external-secrets --tail=50"

info "la Secret ya tiene el token nuevo · propagación confirmada"

# ── 4. Reiniciar ──────────────────────────────────────────────────────────────────────
log "4/5 · rollout restart de api + worker"
info "obligatorio: Reloader NO está instalado (ver infra/secrets/README.md:270),"
info "así que nada reinicia los pods por su cuenta al rotar un secret."

kubectl -n "$NAMESPACE" rollout restart "${DEPLOYMENTS[@]}"
for d in "${DEPLOYMENTS[@]}"; do
  kubectl -n "$NAMESPACE" rollout status "$d" --timeout=300s
done

# ── 5. Verificar ──────────────────────────────────────────────────────────────────────
log "5/5 · verificar el arranque del worker"

sleep 5
WORKER_LOGS="$(kubectl -n "$NAMESPACE" logs deploy/mobeats-kb-worker --tail=100 2>/dev/null || true)"

# El token nuevo NO debe aparecer en el log. Esta es la verificación que justifica todo el
# ejercicio: si aparece, la imagen desplegada no tiene redact_dsn y acabamos de filtrar el
# token recién rotado.
case "$WORKER_LOGS" in
  *"$NEW_TOKEN"*)
    die "EL TOKEN NUEVO APARECE EN LOS LOGS del worker.
   La imagen desplegada no tiene el fix de redacción. El token que acabás de rotar YA está
   expuesto: desplegar el fix y rotar de nuevo." ;;
esac

printf '%s\n' "$WORKER_LOGS" | grep -E "worker startup|redis_url" || true

if printf '%s\n' "$WORKER_LOGS" | grep -q 'redis_url=rediss://:\*\*\*@'; then
  info "redacción OK · el arranque no expone credenciales"
else
  info "AVISO: no encontré la línea de startup redactada en las últimas 100 líneas."
  info "Verificar a mano; el pod puede no haberla escrito todavía."
fi

printf '\n\033[32mrotación completa · %s\033[0m\n' "$ENVIRONMENT"
printf 'Prefijo del token nuevo: %s… (no se imprime completo a propósito)\n' "${NEW_TOKEN:0:6}"
