#!/usr/bin/env bash
# scale-worker.sh — abre un túnel SSM al EKS PRIVADO (mobeats-kb-dev) desde CloudShell
#   y escala el deployment del worker. Mismo mecanismo que .gitlab/ci/deploy.yml:
#   SSM port-forward a través de un NODO del cluster (NO hay bastión), y kubectl valida
#   el cert con --tls-server-name contra el FQDN privado real (NUNCA --insecure).
#
# Sirve para el flujo de ingesta (apps/backend/scripts/ingest_aws.py): hay que apagar el
# worker ANTES de encolar+subir a S3 (evita la race NoSuchKey: el job se toma antes de que
# el archivo esté en S3), y prenderlo DESPUÉS para procesar la cola.
#
# Uso (desde AWS CloudShell en la cuenta 828876761290, us-east-1):
#   ./scale-worker.sh 0      # apagar el worker (antes de ingestar)
#   ./scale-worker.sh 1      # volver a prender (después de ingestar)
#
# El túnel se abre, se hace el scale y se CIERRA automáticamente al terminar (trap EXIT).
# Usa un KUBECONFIG aislado en /tmp para NO tocar tu ~/.kube/config.
#
# Si tu identidad de CloudShell NO es admin del cluster (403 Unauthorized en el paso 6),
# exportá ROLE_ARN al rol admin antes de correr, p.ej.:
#   ROLE_ARN=arn:aws:iam::828876761290:role/TerraformGitMobeatsRole ./scale-worker.sh 0
set -euo pipefail

# ---- parámetros (overridables por env) ----
REPLICAS="${1:?uso: $0 <replicas>   (ej: 0 para apagar, 1 para prender)}"
export CLUSTER="${CLUSTER:-mobeats-kb-dev}"
export REGION="${REGION:-us-east-1}"
export AWS_DEFAULT_REGION="$REGION"
NS="${NS:-mobeats-kb-dev}"
DEPLOY="${DEPLOY:-mobeats-kb-worker}"
LOCAL_PORT="${LOCAL_PORT:-6443}"
ROLE_ARN="${ROLE_ARN:-}"   # vacío = usar la identidad actual; si da 403, poné el rol admin
# KUBECONFIG aislado: el script apunta el server a localhost, no queremos romper el default.
export KUBECONFIG="/tmp/kubeconfig-${CLUSTER}-tunnel"

echo "== 0/7 == (opcional) assume-role al admin del cluster"
if [ -n "$ROLE_ARN" ]; then
  CREDS="$(aws sts assume-role --role-arn "$ROLE_ARN" \
    --role-session-name cloudshell-scale-worker \
    --query 'Credentials.[AccessKeyId,SecretAccessKey,SessionToken]' --output text)"
  AWS_ACCESS_KEY_ID="$(echo "$CREDS"  | awk '{print $1}')";  export AWS_ACCESS_KEY_ID
  AWS_SECRET_ACCESS_KEY="$(echo "$CREDS" | awk '{print $2}')"; export AWS_SECRET_ACCESS_KEY
  AWS_SESSION_TOKEN="$(echo "$CREDS"  | awk '{print $3}')";  export AWS_SESSION_TOKEN
  echo "asumido: $ROLE_ARN"
fi

echo "== 1/7 == herramientas (CloudShell es x86_64: amd64 / linux_64bit, NO arm64)"
command -v session-manager-plugin >/dev/null 2>&1 || {
  curl -s https://s3.amazonaws.com/session-manager-downloads/plugin/latest/linux_64bit/session-manager-plugin.rpm -o /tmp/smp.rpm
  sudo yum install -y /tmp/smp.rpm
}
command -v kubectl >/dev/null 2>&1 || {
  curl -sLO "https://dl.k8s.io/release/$(curl -sL https://dl.k8s.io/release/stable-1.34.txt)/bin/linux/amd64/kubectl"
  chmod +x kubectl && sudo mv kubectl /usr/local/bin/kubectl
}

echo "== 2/7 == resolver endpoint privado + ARN del cluster"
EKS_EP="$(aws eks describe-cluster --name "$CLUSTER" --region "$REGION" --query 'cluster.endpoint' --output text)"
EKS_HOST="${EKS_EP#https://}"
CLUSTER_ARN="$(aws eks describe-cluster --name "$CLUSTER" --region "$REGION" --query 'cluster.arn' --output text)"
echo "endpoint=$EKS_HOST"

echo "== 3/7 == jump host: un NODO del cluster Online en SSM (rota; NO se hardcodea)"
NODE_IDS="$(aws ec2 describe-instances --region "$REGION" \
  --filters "Name=tag:eks:cluster-name,Values=$CLUSTER" "Name=instance-state-name,Values=running" \
  --query 'Reservations[].Instances[].InstanceId' --output text)"
[ -n "$NODE_IDS" ] || { echo "ERROR: no hay nodos EC2 del cluster (tag eks:cluster-name=$CLUSTER)"; exit 1; }
TARGET=""
for id in $NODE_IDS; do
  st="$(aws ssm describe-instance-information --region "$REGION" \
    --filters "Key=InstanceIds,Values=$id" \
    --query 'InstanceInformationList[0].PingStatus' --output text 2>/dev/null || true)"
  if [ "$st" = "Online" ]; then TARGET="$id"; break; fi
done
[ -n "$TARGET" ] || { echo "ERROR: ningún nodo del cluster está Online en SSM (¿AmazonSSMManagedInstanceCore en el node group?)"; exit 1; }
echo "jump host=$TARGET"

echo "== 4/7 == abrir túnel SSM ($TARGET -> $EKS_HOST:443 -> localhost:$LOCAL_PORT)"
aws ssm start-session --region "$REGION" --target "$TARGET" \
  --document-name AWS-StartPortForwardingSessionToRemoteHost \
  --parameters "{\"host\":[\"$EKS_HOST\"],\"portNumber\":[\"443\"],\"localPortNumber\":[\"$LOCAL_PORT\"]}" \
  > /tmp/ssm.log 2>&1 &
SSM_PID=$!
SID=""
for _ in $(seq 1 10); do
  SID="$(grep -oE 'SessionId: [^ ]+' /tmp/ssm.log 2>/dev/null | head -1 | cut -d' ' -f2 || true)"
  [ -n "$SID" ] && break
  sleep 1
done
cleanup() {
  echo "== teardown == cerrando túnel SSM"
  kill "$SSM_PID" 2>/dev/null || true
  [ -n "${SID:-}" ] && aws ssm terminate-session --region "$REGION" --session-id "$SID" >/dev/null 2>&1 || true
}
trap cleanup EXIT

echo "== 5/7 == esperar a que el túnel responda (máx 60s)"
READY=""
for _ in $(seq 1 30); do
  if curl -sk --max-time 3 "https://localhost:${LOCAL_PORT}/livez" -o /dev/null; then READY=1; break; fi
  kill -0 "$SSM_PID" 2>/dev/null || { echo "ERROR: la sesión SSM murió"; cat /tmp/ssm.log; exit 1; }
  sleep 2
done
[ -n "$READY" ] || { echo "ERROR: el túnel no respondió en 60s"; cat /tmp/ssm.log; exit 1; }
echo "túnel OK"

echo "== 6/7 == apuntar kubectl al túnel (cert validado contra el FQDN real, NO insecure)"
aws eks update-kubeconfig --name "$CLUSTER" --region "$REGION" >/dev/null
kubectl config set-cluster "$CLUSTER_ARN" --server="https://localhost:${LOCAL_PORT}" --tls-server-name="$EKS_HOST"
# Pre-check de RBAC: si esto da 'Unauthorized', tu identidad no tiene access entry en el EKS
# → corré con ROLE_ARN=arn:aws:iam::828876761290:role/TerraformGitMobeatsRole (ver header).
kubectl -n "$NS" get deploy "$DEPLOY" >/dev/null

echo "== 7/7 == kubectl scale deploy/$DEPLOY --replicas=$REPLICAS -n $NS"
kubectl scale "deploy/$DEPLOY" --replicas="$REPLICAS" -n "$NS"
kubectl -n "$NS" rollout status "deploy/$DEPLOY" --timeout=120s || true
kubectl -n "$NS" get deploy "$DEPLOY"
echo "listo — worker escalado a $REPLICAS. El túnel se cierra al salir (trap)."
