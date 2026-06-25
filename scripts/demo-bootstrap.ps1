# demo-bootstrap.ps1 — Instalación FRESCA completa de la demo local (un comando).
#
# Pensado para correr sobre un Docker Desktop K8s RECIÉN REINICIADO/limpio (o tras un reset).
# Hace, en orden y de una sola pasada (evita el churn que degrada el cluster):
#   1. build de la imagen del frontend con NEXT_PUBLIC_* en localhost (build-time)
#   2. deploy two-phase del chart (webhook race de CloudNativePG) con SigNoz/observability OFF
#      e issuer=localhost (el api valida iss=localhost; jwksUri queda en el DNS interno)
#   3. espera a que postgres quede Ready
#   4. migraciones (alembic) + seed del tenant — crean el rol mobeats_app, las tablas/RLS y
#      el proyecto. Corren DESDE EL HOST contra postgres port-forwardeado (necesita apps/backend/.env)
#   5. escala los app-pods + rollout restart (toman la imagen :local y el ConfigMap nuevos)
#   6. levanta los 3 port-forwards del browser (frontend:3000 api:8000 keycloak:8080)
#
# Uso:  task demo:bootstrap   (o)   powershell -ExecutionPolicy Bypass -File scripts/demo-bootstrap.ps1
# Acceso final: http://localhost:3000  → login analyst-local / analyst-local-dev

$ErrorActionPreference = 'Stop'
$ns     = 'mobeats-kb-local'
$rel    = 'mobeats-kb'
$chart  = './charts/mobeats-kb'
$values = "$chart/values-local.yaml"
$img    = 'git.mobeats.com.ar:5050/mobeatsproducts/ai-knowledgebase/frontend:local'
# --set comunes a las dos fases del deploy (SigNoz off = no cuelga el hook; observability off =
# el api no se degrada exportando a un collector inexistente; issuer localhost = matchea el token)
$sets = @(
  '--set','signoz.enabled=false',
  '--set','observability.enabled=false',
  '--set','auth.issuer=http://localhost:8080/realms/mobeats',
  '--set','ollama.persistence.size=2Gi'
)

function Stop-PgForward {
  Get-CimInstance Win32_Process |
    Where-Object { $_.CommandLine -match 'port-forward.*postgres-rw' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}

Write-Host "[1/6] Build del frontend con URLs localhost (horneadas en build-time)..." -ForegroundColor Cyan
docker build -t $img `
  --build-arg NEXT_PUBLIC_OIDC_ISSUER=http://localhost:8080/realms/mobeats `
  --build-arg NEXT_PUBLIC_API_URL=http://localhost:8000 `
  --build-arg NEXT_PUBLIC_OIDC_REDIRECT_URI=http://localhost:3000/auth/callback `
  --build-arg NEXT_PUBLIC_OIDC_CLIENT_ID=mobeats-frontend `
  apps/frontend

Write-Host "[2/6] helm dependency update + deploy two-phase..." -ForegroundColor Cyan
helm dependency update $chart
kubectl get namespace $ns 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) { kubectl create namespace $ns }
# Fase 1 — operador + servicios SIN el Cluster CR (evita el webhook race de CNPG)
helm upgrade --install $rel $chart -n $ns -f $values --set cloudnative-pg.cluster.enabled=false @sets
kubectl rollout status deployment -n $ns -l app.kubernetes.io/name=cloudnative-pg --timeout=180s
# Fase 2 — con el Cluster CR habilitado (postgres)
helm upgrade --install $rel $chart -n $ns -f $values @sets

Write-Host "[3/6] Esperando postgres Ready (bootstrap)..." -ForegroundColor Cyan
kubectl wait --for=condition=ready pod mobeats-kb-postgres-1 -n $ns --timeout=300s

Write-Host "[4/6] Migraciones (alembic) + seed del tenant (via port-forward a postgres)..." -ForegroundColor Cyan
Stop-PgForward
Start-Process kubectl -ArgumentList 'port-forward','svc/mobeats-kb-postgres-rw','5432:5432','-n',$ns -WindowStyle Hidden
Start-Sleep 6
Push-Location apps/backend
try {
  uv run --env-file .env alembic upgrade head
  uv run --env-file .env python scripts/seed_tenant.py
} finally {
  Pop-Location
  Stop-PgForward
}

# 4b) Sincronizar la password del rol mobeats_app con la del app-secret (n_dev).
# La migración B2 crea mobeats_app con la password del apps/backend/.env (host), que puede
# diferir de n_dev (APP_DATABASE_URL del chart, lo que el api usa en el cluster). Sin este
# sync el api da 500: "password authentication failed for user mobeats_app". n_dev es la
# credencial dev/throwaway del chart (charts/mobeats-kb/templates/secrets.yaml).
Write-Host "[4b] Sincronizando password de mobeats_app con el app-secret (n_dev)..." -ForegroundColor Cyan
kubectl exec -n $ns mobeats-kb-postgres-1 -c postgres -- psql -U postgres -c "ALTER ROLE mobeats_app WITH PASSWORD 'n_dev';"

Write-Host "[5/6] App-pods: scale + rollout restart (toman imagen :local + ConfigMap OIDC nuevos)..." -ForegroundColor Cyan
kubectl scale deployment mobeats-kb-api mobeats-kb-worker mobeats-kb-frontend --replicas=1 -n $ns
kubectl rollout restart deployment mobeats-kb-api mobeats-kb-worker mobeats-kb-frontend -n $ns
kubectl rollout status deployment/mobeats-kb-frontend -n $ns --timeout=180s
kubectl rollout status deployment/mobeats-kb-api -n $ns --timeout=180s

Write-Host "[6/6] Port-forwards del browser (frontend:3000 api:8000 keycloak:8080)..." -ForegroundColor Cyan
& "$PSScriptRoot/pathb.ps1" pf

Write-Host ""
Write-Host "==================================================================" -ForegroundColor Green
Write-Host " DEMO LISTA. Abri http://localhost:3000" -ForegroundColor Green
Write-Host " Login: analyst-local / analyst-local-dev" -ForegroundColor Green
Write-Host " (para ingestar docs de demo: task backend:seed:source -- ./archivo.txt)" -ForegroundColor Green
Write-Host "==================================================================" -ForegroundColor Green
