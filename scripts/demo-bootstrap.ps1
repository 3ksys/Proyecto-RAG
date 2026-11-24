# demo-bootstrap.ps1 - Instalacion completa de la demo local (un comando, re-ejecutable).
#
# Pensado para Docker Desktop con Kubernetes habilitado, limpio o ya instalado: cada paso es
# idempotente, asi que volver a correrlo no rompe nada (no recrea Postgres ni duplica datos).
#
#   1. build de las imagenes api:local y frontend:local (el chart las usa con pullPolicy Never,
#      asi que sin este build una maquina nueva no tiene imagen del api)
#   2. repos de Helm + deploy two-phase (webhook race de CloudNativePG), SigNoz/observability OFF,
#      issuer=localhost. La fase 1 se SALTEA si el Cluster de Postgres ya existe.
#   3. espera a que Postgres quede Ready
#   4. desde el host, contra Postgres port-forwardeado (usa apps/backend/.env):
#        alembic upgrade head -> seed_tenant (org) -> seed_access_matrix (areas, niveles,
#        carpetas clasificadas y accesos) -> bootstrap_admin (analyst-local@mobeats.test = Admin)
#   5. password de mobeats_app alineada con el Secret del chart
#   6. app-pods a 1 + rollout restart (toman las imagenes :local nuevas)
#   7. port-forwards del browser (frontend:3000 api:8000 keycloak:8080)
#
# Uso:  task demo:bootstrap   (o)   powershell -ExecutionPolicy Bypass -File scripts/demo-bootstrap.ps1
# Despues: task demo:ingest   (carga los documentos de apps/backend/demo-docs)
# Acceso: http://localhost:3000  -> login analyst-local / analyst-local-dev

$ErrorActionPreference = 'Stop'
$ns       = 'mobeats-kb-local'
$rel      = 'mobeats-kb'
$repo     = Split-Path -Parent $PSScriptRoot
$chart    = Join-Path $repo 'charts/mobeats-kb'
$values   = Join-Path $chart 'values-local.yaml'
$backend  = Join-Path $repo 'apps/backend'
$registry = 'git.mobeats.com.ar:5050/mobeatsproducts/ai-knowledgebase'
$adminEmail = 'analyst-local@mobeats.test'
# --set comunes a las dos fases del deploy (SigNoz off = no cuelga el hook; observability off =
# el api no se degrada exportando a un collector inexistente; issuer localhost = matchea el token)
$sets = @(
  '--set','signoz.enabled=false',
  '--set','observability.enabled=false',
  '--set','auth.issuer=http://localhost:8080/realms/mobeats',
  '--set','ollama.persistence.size=2Gi'
)

# Ejecuta un comando nativo y corta si sale con codigo != 0 (PowerShell 5.1 no lo hace solo).
function Invoke-Native([string]$what, [scriptblock]$cmd) {
  & $cmd
  if ($LASTEXITCODE -ne 0) { throw "FALLO: $what (exit $LASTEXITCODE)" }
}

function Stop-PgForward {
  Get-CimInstance Win32_Process |
    Where-Object { $_.CommandLine -match 'port-forward.*postgres-rw' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}

Write-Host "[0/7] Chequeos previos..." -ForegroundColor Cyan
foreach ($tool in 'docker', 'kubectl', 'helm', 'uv') {
  if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { throw "Falta '$tool' en el PATH." }
}
$ctx = ''
try { $ctx = (kubectl config current-context 2>$null) } catch { }
if ($ctx -ne 'docker-desktop') {
  Write-Host "  AVISO: el contexto de kubectl es '$ctx', no 'docker-desktop'." -ForegroundColor Yellow
}
if (-not (Test-Path (Join-Path $backend '.env'))) {
  if (-not (Test-Path (Join-Path $backend '.env.example'))) {
    throw "Falta apps/backend/.env (y no hay .env.example para copiar). Ver README, seccion Prerequisitos."
  }
  Copy-Item (Join-Path $backend '.env.example') (Join-Path $backend '.env')
  Write-Host "  apps/backend/.env no existia: se creo desde .env.example." -ForegroundColor Yellow
}

Write-Host "[1/7] Build de las imagenes api:local y frontend:local..." -ForegroundColor Cyan
Invoke-Native 'docker build api' { docker build -t "$registry/api:local" (Join-Path $repo 'apps/backend') }
Invoke-Native 'docker build frontend' {
  docker build -t "$registry/frontend:local" `
    --build-arg NEXT_PUBLIC_OIDC_ISSUER=http://localhost:8080/realms/mobeats `
    --build-arg NEXT_PUBLIC_API_URL=http://localhost:8000 `
    --build-arg NEXT_PUBLIC_OIDC_REDIRECT_URI=http://localhost:3000/auth/callback `
    --build-arg NEXT_PUBLIC_OIDC_CLIENT_ID=mobeats-frontend `
    (Join-Path $repo 'apps/frontend')
}

Write-Host "[2/7] Repos de Helm + dependencias + deploy..." -ForegroundColor Cyan
$helmRepos = [ordered]@{
  'cnpg'       = 'https://cloudnative-pg.github.io/charts'
  'opensearch' = 'https://opensearch-project.github.io/helm-charts'
  'valkey'     = 'https://valkey.io/valkey-helm/'
  'minio'      = 'https://charts.min.io/'
  'signoz'     = 'https://charts.signoz.io'
}
foreach ($name in $helmRepos.Keys) {
  Invoke-Native "helm repo add $name" { helm repo add $name $helmRepos[$name] --force-update | Out-Null }
}
Invoke-Native 'helm dependency update' { helm dependency update $chart }
if (-not (kubectl get namespace $ns --ignore-not-found -o name)) {
  Invoke-Native 'create namespace' { kubectl create namespace $ns }
}
# En una maquina nueva el CRD de CNPG todavia no existe y kubectl escribe en stderr: eso es 'no hay Cluster'.
$pgCluster = $null
try { $pgCluster = kubectl get clusters.postgresql.cnpg.io mobeats-kb-postgres -n $ns --ignore-not-found -o name 2>$null } catch { $pgCluster = $null }
if (-not $pgCluster) {
  # Fase 1 - operador + servicios SIN el Cluster CR (evita el webhook race de CNPG)
  Invoke-Native 'helm fase 1' { helm upgrade --install $rel $chart -n $ns -f $values --set cloudnative-pg.cluster.enabled=false @sets }
  Invoke-Native 'operador CNPG' { kubectl rollout status deployment -n $ns -l app.kubernetes.io/name=cloudnative-pg --timeout=180s }
} else {
  Write-Host "  El Cluster de Postgres ya existe: se saltea la fase 1 (no se recrea la base)." -ForegroundColor Yellow
}
# Fase 2 - con el Cluster CR habilitado (postgres)
Invoke-Native 'helm fase 2' { helm upgrade --install $rel $chart -n $ns -f $values @sets }

Write-Host "[3/7] Esperando Postgres Ready..." -ForegroundColor Cyan
for ($i = 0; $i -lt 60; $i++) {
  if (kubectl get pod mobeats-kb-postgres-1 -n $ns --ignore-not-found -o name) { break }
  Start-Sleep -Seconds 5
}
Invoke-Native 'postgres Ready' { kubectl wait --for=condition=ready pod mobeats-kb-postgres-1 -n $ns --timeout=300s }

Write-Host "[4/7] Migraciones + siembra (tenant, matriz de accesos, admin)..." -ForegroundColor Cyan
Stop-PgForward
Start-Process kubectl -ArgumentList 'port-forward','svc/mobeats-kb-postgres-rw','5432:5432','-n',$ns -WindowStyle Hidden
Start-Sleep -Seconds 6
Push-Location $backend
try {
  Invoke-Native 'alembic upgrade head' { uv run --env-file .env alembic upgrade head }
  Invoke-Native 'seed_tenant' { uv run --env-file .env python scripts/seed_tenant.py }
  Invoke-Native 'seed_access_matrix' { uv run --env-file .env python scripts/seed_access_matrix.py }
  Invoke-Native 'bootstrap_admin' { uv run --env-file .env python scripts/bootstrap_admin.py --email $adminEmail }
} finally {
  Pop-Location
  Stop-PgForward
}

# La migracion crea mobeats_app con 'mobeats_app_local', que es tambien lo que el Secret
# mobeats-kb-app-secret del chart usa (APP_DATABASE_URL). Se re-afirma por si una base vieja
# quedo con otra password (versiones anteriores de este script ponian 'n_dev').
Write-Host "[5/7] Password de mobeats_app alineada con el chart..." -ForegroundColor Cyan
Invoke-Native 'alter role mobeats_app' { kubectl exec -n $ns mobeats-kb-postgres-1 -c postgres -- psql -U postgres -c "ALTER ROLE mobeats_app WITH PASSWORD 'mobeats_app_local';" }

Write-Host "[6/7] App-pods: scale + rollout restart..." -ForegroundColor Cyan
Invoke-Native 'scale' { kubectl scale deployment mobeats-kb-api mobeats-kb-worker mobeats-kb-frontend --replicas=1 -n $ns }
Invoke-Native 'rollout restart' { kubectl rollout restart deployment mobeats-kb-api mobeats-kb-worker mobeats-kb-frontend -n $ns }
Invoke-Native 'rollout api' { kubectl rollout status deployment/mobeats-kb-api -n $ns --timeout=300s }
Invoke-Native 'rollout frontend' { kubectl rollout status deployment/mobeats-kb-frontend -n $ns --timeout=300s }

Write-Host "[7/7] Port-forwards del browser (frontend:3000 api:8000 keycloak:8080)..." -ForegroundColor Cyan
& "$PSScriptRoot/pathb.ps1" pf

Write-Host ""
Write-Host "==================================================================" -ForegroundColor Green
Write-Host " DEMO LISTA. Abrir http://localhost:3000" -ForegroundColor Green
Write-Host " Login: analyst-local / analyst-local-dev  (Admin)" -ForegroundColor Green
Write-Host " Siguiente paso: task demo:ingest   (carga apps/backend/demo-docs)" -ForegroundColor Green
Write-Host "==================================================================" -ForegroundColor Green
