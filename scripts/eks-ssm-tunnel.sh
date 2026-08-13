#!/usr/bin/env bash
#
# eks-ssm-tunnel.sh — abre un túnel SSM al API server PRIVADO del EKS y apunta kubectl ahí.
#
# POR QUÉ EXISTE. El API server del EKS es privado (`endpoint_public_access = false`,
# infra/terraform/main.tf), así que sólo se alcanza desde dentro de la VPC:
#   · una laptop da `i/o timeout` contra las IPs privadas del endpoint;
#   · CloudShell TAMBIÉN, salvo que la sesión se haya lanzado con configuración de VPC
#     (verificado el 2026-08-13: CloudShell sin VPC da el mismo timeout que una laptop —
#     que otras llamadas de `aws` funcionen no prueba nada, ésas salen por internet a las
#     APIs públicas de AWS);
#   · el runner de GitLab corre en otra cuenta/VPC y tampoco tiene ruta.
# La solución que ya funciona en este repo es un port-forward por SSM a través de un NODO
# del EKS como jump host. Este script es esa mecánica, extraída para que cualquier job o
# sesión pueda reusarla en vez de duplicar ~60 líneas frágiles.
#
# Uso — SOURCEARLO, no ejecutarlo (necesita exportar KUBECONFIG y dejar el túnel vivo):
#     source scripts/eks-ssm-tunnel.sh
#     kubectl get nodes
#
# El túnel se cierra solo al terminar el shell (trap EXIT). Requiere: aws, kubectl,
# session-manager-plugin, y un rol con ssm:StartSession + ec2:DescribeInstances.
#
# Variables (con defaults): AWS_REGION, CLUSTER_NAME, LOCAL_PORT, KUBECONFIG.

AWS_REGION="${AWS_REGION:-us-east-1}"
CLUSTER_NAME="${CLUSTER_NAME:-mobeats-kb-dev}"
LOCAL_PORT="${LOCAL_PORT:-6443}"

_tun_die() { printf '\n\033[31mtúnel SSM: %s\033[0m\n' "$*" >&2; return 1; }

echo "== túnel 1/4 == kubeconfig + FQDN del endpoint privado"
aws eks update-kubeconfig --name "$CLUSTER_NAME" --region "$AWS_REGION" >/dev/null \
  || _tun_die "falló update-kubeconfig (¿credenciales de la cuenta del EKS?)" || return 1
CLUSTER_ARN="$(aws eks describe-cluster --name "$CLUSTER_NAME" --region "$AWS_REGION" \
  --query 'cluster.arn' --output text)"
EKS_EP="$(aws eks describe-cluster --name "$CLUSTER_NAME" --region "$AWS_REGION" \
  --query 'cluster.endpoint' --output text)"
EKS_HOST="${EKS_EP#https://}"
echo "   cluster: $CLUSTER_ARN"

# El jump host tiene que ser un NODO DEL CLUSTER (tiene ruta al API server por el SG), no
# cualquier instancia con SSM. Se filtra por el tag que pone EKS y se exige PingStatus=Online:
# una instancia sin el agente reportando acepta StartSession y después el túnel no responde.
echo "== túnel 2/4 == jump host: un nodo del EKS Online en SSM"
NODE_IDS="$(aws ec2 describe-instances --region "$AWS_REGION" \
  --filters "Name=tag:eks:cluster-name,Values=$CLUSTER_NAME" \
            "Name=instance-state-name,Values=running" \
  --query 'Reservations[].Instances[].InstanceId' --output text)"
[ -n "$NODE_IDS" ] || { _tun_die "no hay nodos EC2 del cluster (tag eks:cluster-name=$CLUSTER_NAME)"; return 1; }

TUNNEL_TARGET=""
for _id in $NODE_IDS; do
  _st="$(aws ssm describe-instance-information --region "$AWS_REGION" \
    --filters "Key=InstanceIds,Values=$_id" \
    --query 'InstanceInformationList[0].PingStatus' --output text 2>/dev/null || true)"
  if [ "$_st" = "Online" ]; then TUNNEL_TARGET="$_id"; break; fi
done
[ -n "$TUNNEL_TARGET" ] || { _tun_die "ningún nodo del cluster está Online en SSM"; return 1; }
echo "   jump host: $TUNNEL_TARGET"

echo "== túnel 3/4 == abrir port-forward (nodo -> ${EKS_HOST}:443 -> localhost:${LOCAL_PORT})"
aws ssm start-session --region "$AWS_REGION" --target "$TUNNEL_TARGET" \
  --document-name AWS-StartPortForwardingSessionToRemoteHost \
  --parameters "{\"host\":[\"$EKS_HOST\"],\"portNumber\":[\"443\"],\"localPortNumber\":[\"$LOCAL_PORT\"]}" \
  > /tmp/ssm-tunnel.log 2>&1 &
TUNNEL_PID=$!

TUNNEL_SID=""
for _ in $(seq 1 10); do
  TUNNEL_SID="$(grep -oE 'SessionId: [^ ]+' /tmp/ssm-tunnel.log 2>/dev/null | head -1 | cut -d' ' -f2 || true)"
  [ -n "$TUNNEL_SID" ] && break
  sleep 1
done

# Cerrar la sesión de SSM además de matar el proceso: si sólo se mata el local, la sesión
# queda abierta del lado de AWS y cuenta contra los límites de sesiones concurrentes.
tunnel_cleanup() {
  kill "$TUNNEL_PID" 2>/dev/null || true
  [ -n "${TUNNEL_SID:-}" ] && \
    aws ssm terminate-session --region "$AWS_REGION" --session-id "$TUNNEL_SID" >/dev/null 2>&1 || true
}
trap tunnel_cleanup EXIT

echo "== túnel 4/4 == esperar a que responda (máx 60s) y apuntar kubectl"
_ready=""
for _ in $(seq 1 30); do
  if curl -sk --max-time 3 "https://localhost:${LOCAL_PORT}/livez" -o /dev/null; then _ready=1; break; fi
  kill -0 "$TUNNEL_PID" 2>/dev/null || { cat /tmp/ssm-tunnel.log; _tun_die "la sesión SSM murió"; return 1; }
  sleep 2
done
[ -n "$_ready" ] || { cat /tmp/ssm-tunnel.log; _tun_die "el túnel no respondió en 60s"; return 1; }

# --tls-server-name: el certificado del API server es para el FQDN real, no para localhost.
# Sin esto la verificación TLS falla y la única salida sería --insecure-skip-tls-verify,
# que anula la autenticación del servidor. Esto mantiene el cert validado.
kubectl config set-cluster "$CLUSTER_ARN" \
  --server="https://localhost:${LOCAL_PORT}" --tls-server-name="$EKS_HOST" >/dev/null
kubectl version -o yaml --request-timeout=20s >/dev/null \
  || { _tun_die "kubectl no habla con el API server por el túnel"; return 1; }

echo "   túnel OK · kubectl apuntado a localhost:${LOCAL_PORT} (cert validado contra $EKS_HOST)"
