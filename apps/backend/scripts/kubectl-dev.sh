#!/usr/bin/env bash
# kubectl-dev.sh — abre un túnel SSM al EKS PRIVADO (mobeats-kb-dev) y ejecuta kubectl
#   con los argumentos que le pases. Túnel efímero: se cierra solo al terminar (trap EXIT).
#   Mismo mecanismo que scale-worker.sh: SSM port-forward a través de un NODO del cluster
#   (no hay bastión), kubectl valida el cert con --tls-server-name (NUNCA --insecure),
#   KUBECONFIG aislado en /tmp (no toca tu ~/.kube/config).
#
# Correr desde AWS CloudShell (cuenta 828876761290, us-east-1).
#
# Toda la salida del script va a STDERR → stdout queda limpio para capturar/pipear kubectl.
#
# Ejemplos:
#   ./kubectl-dev.sh get pods -n mobeats-kb-dev
#   ./kubectl-dev.sh logs -n mobeats-kb-dev deploy/mobeats-kb-worker -f --tail=120
#   ./kubectl-dev.sh scale deploy/mobeats-kb-worker --replicas=0 -n mobeats-kb-dev
#   ./kubectl-dev.sh exec -i deploy/mobeats-kb-api -c api -- python - <<'PY'
#   ...script python por stdin...
#   PY
#
# Si tu identidad NO es admin del cluster (403 Unauthorized), exportá ROLE_ARN al rol admin:
#   ROLE_ARN=arn:aws:iam::828876761290:role/... ./kubectl-dev.sh get pods -n mobeats-kb-dev
set -euo pipefail

[ "$#" -gt 0 ] || { echo "uso: $0 <args de kubectl>   ej: $0 get pods -n mobeats-kb-dev" >&2; exit 2; }

export CLUSTER="${CLUSTER:-mobeats-kb-dev}"
export REGION="${REGION:-us-east-1}"
export AWS_DEFAULT_REGION="$REGION"
LOCAL_PORT="${LOCAL_PORT:-6443}"
ROLE_ARN="${ROLE_ARN:-}"
export KUBECONFIG="/tmp/kubeconfig-${CLUSTER}-tunnel"

log() { echo "[kubectl-dev] $*" >&2; }

if [ -n "$ROLE_ARN" ]; then
  log "assume-role $ROLE_ARN"
  CREDS="$(aws sts assume-role --role-arn "$ROLE_ARN" --role-session-name cloudshell-kubectl-dev \
    --query 'Credentials.[AccessKeyId,SecretAccessKey,SessionToken]' --output text)"
  AWS_ACCESS_KEY_ID="$(echo "$CREDS"  | awk '{print $1}')";  export AWS_ACCESS_KEY_ID
  AWS_SECRET_ACCESS_KEY="$(echo "$CREDS" | awk '{print $2}')"; export AWS_SECRET_ACCESS_KEY
  AWS_SESSION_TOKEN="$(echo "$CREDS"  | awk '{print $3}')";  export AWS_SESSION_TOKEN
fi

# CloudShell es x86_64 → amd64 / linux_64bit (NO arm64, que es lo que usa el runner del CI).
command -v session-manager-plugin >/dev/null 2>&1 || {
  log "instalando session-manager-plugin"
  curl -s https://s3.amazonaws.com/session-manager-downloads/plugin/latest/linux_64bit/session-manager-plugin.rpm -o /tmp/smp.rpm
  sudo yum install -y /tmp/smp.rpm >&2
}
command -v kubectl >/dev/null 2>&1 || {
  log "instalando kubectl 1.34"
  curl -sLO "https://dl.k8s.io/release/$(curl -sL https://dl.k8s.io/release/stable-1.34.txt)/bin/linux/amd64/kubectl"
  chmod +x kubectl && sudo mv kubectl /usr/local/bin/kubectl
}

log "resolviendo endpoint privado + nodo jump host"
EKS_EP="$(aws eks describe-cluster --name "$CLUSTER" --region "$REGION" --query 'cluster.endpoint' --output text)"
EKS_HOST="${EKS_EP#https://}"
CLUSTER_ARN="$(aws eks describe-cluster --name "$CLUSTER" --region "$REGION" --query 'cluster.arn' --output text)"

NODE_IDS="$(aws ec2 describe-instances --region "$REGION" \
  --filters "Name=tag:eks:cluster-name,Values=$CLUSTER" "Name=instance-state-name,Values=running" \
  --query 'Reservations[].Instances[].InstanceId' --output text)"
[ -n "$NODE_IDS" ] || { log "ERROR: no hay nodos EC2 del cluster ($CLUSTER)"; exit 1; }
TARGET=""
for id in $NODE_IDS; do
  st="$(aws ssm describe-instance-information --region "$REGION" \
    --filters "Key=InstanceIds,Values=$id" --query 'InstanceInformationList[0].PingStatus' --output text 2>/dev/null || true)"
  [ "$st" = "Online" ] && { TARGET="$id"; break; }
done
[ -n "$TARGET" ] || { log "ERROR: ningún nodo del cluster está Online en SSM"; exit 1; }
log "jump host=$TARGET  endpoint=$EKS_HOST"

# </dev/null en la sesión de fondo: NO le robamos el stdin al script (clave para
# `exec -i ... -- python -` con heredoc, que se lee por stdin del propio kubectl).
aws ssm start-session --region "$REGION" --target "$TARGET" \
  --document-name AWS-StartPortForwardingSessionToRemoteHost \
  --parameters "{\"host\":[\"$EKS_HOST\"],\"portNumber\":[\"443\"],\"localPortNumber\":[\"$LOCAL_PORT\"]}" \
  </dev/null >/tmp/ssm-kdev.log 2>&1 &
SSM_PID=$!
SID=""
for _ in $(seq 1 10); do
  SID="$(grep -oE 'SessionId: [^ ]+' /tmp/ssm-kdev.log 2>/dev/null | head -1 | cut -d' ' -f2 || true)"
  [ -n "$SID" ] && break
  sleep 1
done
cleanup() {
  log "cerrando túnel SSM"
  kill "$SSM_PID" 2>/dev/null || true
  [ -n "${SID:-}" ] && aws ssm terminate-session --region "$REGION" --session-id "$SID" >/dev/null 2>&1 || true
}
trap cleanup EXIT

log "esperando el túnel (máx 60s)"
READY=""
for _ in $(seq 1 30); do
  curl -sk --max-time 3 "https://localhost:${LOCAL_PORT}/livez" -o /dev/null && { READY=1; break; }
  kill -0 "$SSM_PID" 2>/dev/null || { log "ERROR: la sesión SSM murió"; cat /tmp/ssm-kdev.log >&2; exit 1; }
  sleep 2
done
[ -n "$READY" ] || { log "ERROR: el túnel no respondió en 60s"; cat /tmp/ssm-kdev.log >&2; exit 1; }

aws eks update-kubeconfig --name "$CLUSTER" --region "$REGION" >/dev/null
kubectl config set-cluster "$CLUSTER_ARN" --server="https://localhost:${LOCAL_PORT}" --tls-server-name="$EKS_HOST" >/dev/null
log "kubectl $*"

kubectl "$@"
