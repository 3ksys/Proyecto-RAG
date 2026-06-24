# pathb.ps1 — Path B local (app-pods en Docker Desktop K8s): ciclo levantar/bajar.
#
# Path A = backend/worker como procesos locales (uvicorn/arq).
# Path B = api/worker/frontend corren DENTRO del cluster (este script).
#
# Uso (directo o vía Taskfile):
#   .\scripts\pathb.ps1 deploy   # helm upgrade — instala/actualiza el chart (1ra vez o tras cambios)
#   .\scripts\pathb.ps1 up       # escala app-pods a 1 + levanta port-forwards (uso diario)
#   .\scripts\pathb.ps1 down     # baja port-forwards + escala app-pods a 0 (libera RAM, datos intactos)
#   .\scripts\pathb.ps1 pf       # solo (re)levanta los port-forwards
#   .\scripts\pathb.ps1 stop-pf  # solo baja los port-forwards
#   .\scripts\pathb.ps1 status   # estado de pods + port-forwards activos
#
# NO borra datos. Para liberar TODA la RAM del cluster: apagar Docker Desktop (los PVCs sobreviven).

param(
  [Parameter(Mandatory = $true)]
  [ValidateSet('deploy', 'up', 'down', 'pf', 'stop-pf', 'status')]
  [string]$Command
)

$ErrorActionPreference = 'Stop'
$ns = 'mobeats-kb-local'
$chart = './charts/mobeats-kb'
$values = "$chart/values-local.yaml"
$apps = @('mobeats-kb-api', 'mobeats-kb-worker', 'mobeats-kb-frontend')

# Port-forwards que necesita el BROWSER (los pods hablan entre sí por service-name in-cluster).
$forwards = @(
  @{ svc = 'svc/mobeats-kb-frontend'; map = '3000:3000' },
  @{ svc = 'svc/mobeats-kb-api';      map = '8000:8000' },
  @{ svc = 'svc/mobeats-kb-keycloak'; map = '8080:8080' }
)

function Stop-Forwards {
  Get-CimInstance Win32_Process |
    Where-Object { $_.CommandLine -match 'port-forward.*mobeats-kb-(api|frontend|keycloak)' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}

function Start-Forwards {
  Stop-Forwards   # idempotente: limpia PF previos antes de relanzar
  foreach ($f in $forwards) {
    Start-Process -FilePath 'kubectl' `
      -ArgumentList @('port-forward', $f.svc, $f.map, '-n', $ns) `
      -WindowStyle Hidden
  }
  Write-Host "Port-forwards: frontend->localhost:3000  api->localhost:8000  keycloak->localhost:8080"
}

function Scale-Apps([int]$n) {
  kubectl scale deployment $apps --replicas=$n -n $ns
}

switch ($Command) {
  'deploy' {
    helm upgrade --install mobeats-kb $chart -n $ns -f $values `
      --set signoz.enabled=false --set ollama.persistence.size=2Gi
    Write-Host "`nDeploy aplicado. Levantá el acceso con: .\scripts\pathb.ps1 up"
  }
  'up' {
    Scale-Apps 1
    Write-Host "Esperando a que los app-pods esten Ready..."
    kubectl rollout status deployment/mobeats-kb-api -n $ns --timeout=120s
    Start-Forwards
    kubectl get pods -n $ns | Select-String -Pattern 'api|worker|frontend'
    Write-Host "`nListo. Abri http://localhost:3000"
  }
  'down' {
    Stop-Forwards
    Scale-Apps 0
    Write-Host "`nApp-pods a 0 replicas + port-forwards bajados. Datos y data-services INTACTOS."
    Write-Host "Para liberar TODA la RAM del cluster: apaga Docker Desktop (los PVCs sobreviven)."
  }
  'pf'      { Start-Forwards }
  'stop-pf' { Stop-Forwards; Write-Host "Port-forwards bajados." }
  'status'  {
    Write-Host "=== Pods ==="
    kubectl get pods -n $ns | Select-String -Pattern 'api|worker|frontend|postgres|valkey|opensearch|minio|keycloak|ollama'
    Write-Host "=== Port-forwards activos ==="
    $pf = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'port-forward.*mobeats-kb-(api|frontend|keycloak)' }
    if ($pf) { $pf | ForEach-Object { Write-Host "  pid $($_.ProcessId): $($_.CommandLine -replace '.*port-forward','port-forward')" } }
    else { Write-Host "  (ninguno)" }
  }
}
