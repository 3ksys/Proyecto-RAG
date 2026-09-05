#!/usr/bin/env bash
#
# k8s-job-evidence.sh — imprime POR QUE un Job de Kubernetes termino como termino.
#
# POR QUE EXISTE. `.gitlab/ci/deploy.yml` decia "logs SIEMPRE, antes de decidir" y hacia
#
#     kubectl -n "$NS" logs "job/$JOB" --tail=200 || true
#
# Eso funciona SOLO si el pod llego a correr. El 2026-09-05, `reset:dev-wipe` fallo en
# ADMISION —el Job no pudo ni crear el pod porque le faltaba el ServiceAccount— y ese
# `|| true` se comio el unico error que habia. El operador se quedo con
# "estado: timeout | exit code: desconocido" y CERO informacion, mientras el evento que
# explicaba todo estaba en el Job desde el primer intento:
#
#     Warning FailedCreate ... error looking up service account
#     mobeats-kb-dev/mobeats-kb-reset: serviceaccount "mobeats-kb-reset" not found
#
# Un fallo de diagnostico justo cuando hace falta el diagnostico. Este script cierra ese
# agujero: si no hay logs, CAE a `describe job`, `describe pod` y los eventos del Job, que
# es donde vive la causa de todo lo que pasa ANTES del primer byte de stdout
# (admision, scheduling, image pull, montaje de volumenes, OOM del init).
#
# Uso:
#     bash scripts/k8s-job-evidence.sh <namespace> <job-name>
#
# SIEMPRE sale 0: esto imprime EVIDENCIA, no decide. Quien llama decide (y ya lo hace,
# leyendo el exit code del contenedor). Un recolector de evidencia que aborta el script
# se lleva puesta la decision que venia despues.

set -u

NS="${1:-}"
JOB="${2:-}"

if [ -z "$NS" ] || [ -z "$JOB" ]; then
  echo "k8s-job-evidence.sh: uso: $0 <namespace> <job-name>" >&2
  exit 0
fi

_hr() { printf -- '---- %s ----\n' "$*"; }

LOGS_FILE="$(mktemp)"
LOGS_RC=0
kubectl -n "$NS" logs "job/$JOB" --tail=200 >"$LOGS_FILE" 2>&1 || LOGS_RC=$?

if [ "$LOGS_RC" -eq 0 ] && [ -s "$LOGS_FILE" ]; then
  _hr "logs de job/$JOB (ultimas 200 lineas)"
  cat "$LOGS_FILE"
  rm -f "$LOGS_FILE"
  exit 0
fi

# Sin logs utiles. NO es "no paso nada": es que el contenedor nunca escribio, y la causa
# esta en el plano de control, no en stdout.
echo "SIN LOGS UTILES para job/$JOB (kubectl logs rc=$LOGS_RC). Lo que dijo kubectl:"
sed 's/^/    /' "$LOGS_FILE"
rm -f "$LOGS_FILE"
echo ""
echo "Un pod que nunca arranco no tiene logs. La causa esta abajo — mira primero los"
echo "eventos: 'FailedCreate' es admision (RBAC/ServiceAccount/quota), 'FailedScheduling'"
echo "es capacidad, 'ErrImagePull'/'CreateContainerConfigError' es imagen o Secret."
echo ""

_hr "describe job/$JOB"
kubectl -n "$NS" describe job "$JOB" 2>&1 || true
echo ""

_hr "pods del Job"
kubectl -n "$NS" get pods -l "job-name=$JOB" -o wide 2>&1 || true
echo ""

PODS="$(kubectl -n "$NS" get pods -l "job-name=$JOB" -o name 2>/dev/null || true)"
if [ -n "$PODS" ]; then
  for pod in $PODS; do
    _hr "describe $pod"
    kubectl -n "$NS" describe "$pod" 2>&1 || true
    echo ""
  done
else
  echo "(el Job no tiene NINGUN pod: no fallo el vaciado, fallo la creacion del pod)"
  echo ""
fi

# Los eventos del Job son los que explican un FailedCreate: el involvedObject de ese
# evento es el JOB, no el pod — por eso no alcanza con mirar los pods.
_hr "eventos del Job (involvedObject.name=$JOB)"
kubectl -n "$NS" get events \
  --field-selector "involvedObject.name=$JOB" \
  --sort-by=.lastTimestamp 2>&1 || true
echo ""

exit 0
