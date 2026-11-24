# demo-resume.ps1 — Re-levanta la demo tras PRENDER Docker Desktop (o tras un demo:down).
#
# Los datos (docs ingestados: chunks en Postgres/pgvector + indice OpenSearch + raw en MinIO)
# PERSISTEN en los PVCs (hostpath, viven en la VM de Docker Desktop y sobreviven a apagar/prender
# Docker o la maquina). Al prender Docker, los pods vuelven solos, PERO:
#   - mueren los port-forwards del browser  -> hay que re-levantarlos.
#   - si se hizo demo:down, los app-pods quedaron en replicas=0 -> hay que escalarlos a 1.
#   - re-aseguramos la password de mobeats_app = la del Secret del chart (mobeats_app_local).
#
# Este script NO re-ingesta: los documentos ya estan en los PVCs. Solo re-conecta el acceso.
#
# Uso:  task demo:resume   (o)  powershell -ExecutionPolicy Bypass -File scripts/demo-resume.ps1

$ErrorActionPreference = 'Stop'
$ns = 'mobeats-kb-local'

Write-Host "[1/4] Esperando a que Postgres este Ready (los data-services vuelven solos al iniciar Docker)..." -ForegroundColor Cyan
kubectl wait --for=condition=ready pod mobeats-kb-postgres-1 -n $ns --timeout=300s

Write-Host "[2/4] Re-sync password de mobeats_app (idempotente)..." -ForegroundColor Cyan
kubectl exec -n $ns mobeats-kb-postgres-1 -c postgres -- psql -U postgres -c "ALTER ROLE mobeats_app WITH PASSWORD 'mobeats_app_local';"

Write-Host "[3/4] Escalando app-pods a 1 y esperando Ready..." -ForegroundColor Cyan
kubectl scale deployment mobeats-kb-api mobeats-kb-worker mobeats-kb-frontend --replicas=1 -n $ns | Out-Null
kubectl rollout status deployment/mobeats-kb-api -n $ns --timeout=240s
kubectl rollout status deployment/mobeats-kb-frontend -n $ns --timeout=120s

Write-Host "[4/4] Levantando port-forwards del browser (frontend:3000 api:8000 keycloak:8080)..." -ForegroundColor Cyan
& "$PSScriptRoot/pathb.ps1" pf

Write-Host ""
Write-Host "==================================================================" -ForegroundColor Green
Write-Host " Demo lista (datos intactos, sin re-ingestar). Abri http://localhost:3000" -ForegroundColor Green
Write-Host " Login: analyst-local / analyst-local-dev" -ForegroundColor Green
Write-Host "==================================================================" -ForegroundColor Green
