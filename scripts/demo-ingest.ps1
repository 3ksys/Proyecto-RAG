# demo-ingest.ps1 — Ingesta de documentos al RAG de la demo local (Path B: worker en cluster).
#
# El RAG necesita un flujo de 2 fases. En Path B el worker es un POD siempre corriendo,
# asi que el "worker OFF" se traduce a escalar el deployment a 0 y luego a 1.
#
#   1. worker OFF  -> chicken-and-egg: el source_id se conoce DESPUES del POST pero el job se
#                     encola al instante; si el worker corre, agarra el job antes de que el
#                     archivo este en MinIO -> StorageError -> Source 'failed'.
#   2. seed_source -> alta (POST /sources, encola en Valkey) + upload del raw a MinIO.
#   3. worker ON   -> procesa la cola: parse -> chunk -> embed (bge-m3) -> index (OpenSearch+pgvector).
#                     Crea el indice 'mobeats-kb-chunks' si no existe.
#   4. sync pass   -> la migracion crea mobeats_app con la password del .env del host, que puede
#                     diferir de n_dev (app-secret). Idempotente; evita el 500 del query path.
#
# Requisitos: la demo ya levantada (task demo:up | demo:bootstrap | demo:resume) + apps/backend con uv.
# Las credenciales de MinIO se leen del secret del cluster (NO del .env, no se imprimen).
#
# Uso:
#   task demo:ingest -- ./apps/backend/sample-docs/*.docx ./otro.pdf
#   powershell -ExecutionPolicy Bypass -File scripts/demo-ingest.ps1 ./doc1.txt ./doc2.pdf
# Tipos soportados: .txt .md .pdf .docx

param(
  [Parameter(ValueFromRemainingArguments = $true)]
  [string[]]$Files
)
$ErrorActionPreference = 'Stop'
$ns = 'mobeats-kb-local'

if (-not $Files -or $Files.Count -eq 0) {
  Write-Host "Uso: task demo:ingest -- <archivos/globs>  (.txt .md .pdf .docx)" -ForegroundColor Yellow
  Write-Host "Ej:  task demo:ingest -- ./apps/backend/sample-docs/*.docx ./apps/backend/sample-docs/*.pdf" -ForegroundColor Yellow
  exit 1
}

# Expandir globs -> rutas reales de archivos
$paths = @()
foreach ($f in $Files) {
  $resolved = Get-ChildItem -Path $f -File -ErrorAction SilentlyContinue
  if ($resolved) { $paths += $resolved.FullName }
}
if ($paths.Count -eq 0) { Write-Host "ERROR: no se encontraron archivos para: $Files" -ForegroundColor Red; exit 1 }
Write-Host "Documentos a ingestar ($($paths.Count)):" -ForegroundColor Cyan
$paths | ForEach-Object { Write-Host "  $_" }

function Stop-MinioForward {
  Get-CimInstance Win32_Process |
    Where-Object { $_.CommandLine -match 'port-forward.*mobeats-kb-minio' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}

# Credenciales MinIO del cluster (del secret; nunca se imprimen)
$U = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl get secret mobeats-kb-minio-secret -n $ns -o jsonpath='{.data.rootUser}')))
$P = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl get secret mobeats-kb-minio-secret -n $ns -o jsonpath='{.data.rootPassword}')))

# Asegura los port-forwards que necesita el seed: keycloak:8080 (token) + api:8000 (POST /sources)
Write-Host "[0/4] Asegurando port-forwards del browser (keycloak:8080, api:8000)..." -ForegroundColor Cyan
& "$PSScriptRoot/pathb.ps1" pf | Out-Null
Start-Sleep -Seconds 4

Write-Host "[1/4] worker OFF (chicken-and-egg)..." -ForegroundColor Cyan
kubectl scale deployment mobeats-kb-worker -n $ns --replicas=0 | Out-Null
for ($i = 0; $i -lt 60; $i++) {
  $w = kubectl get pods -n $ns -o name 2>$null | Select-String 'worker'
  if (-not $w) { break }
  Start-Sleep -Seconds 2
}

Write-Host "[2/4] port-forward MinIO (9000) + alta/upload..." -ForegroundColor Cyan
Stop-MinioForward
Start-Process kubectl -ArgumentList 'port-forward', 'svc/mobeats-kb-minio', '9000:9000', '-n', $ns -WindowStyle Hidden
Start-Sleep -Seconds 6

Push-Location apps/backend
try {
  $env:STORAGE_ENDPOINT_URL = 'http://localhost:9000'
  $env:STORAGE_ACCESS_KEY = $U
  $env:STORAGE_SECRET_KEY = $P
  # seed_source NO usa --env-file: pasamos las env vars explicitas (no tocamos apps/backend/.env)
  uv run python scripts/seed_source.py $paths
}
finally {
  Pop-Location
  Stop-MinioForward
  Remove-Item Env:\STORAGE_ACCESS_KEY, Env:\STORAGE_SECRET_KEY -ErrorAction SilentlyContinue
}

Write-Host "[3/4] worker ON (procesa la cola)..." -ForegroundColor Cyan
kubectl scale deployment mobeats-kb-worker -n $ns --replicas=1 | Out-Null

Write-Host "[4/4] sync password mobeats_app (idempotente)..." -ForegroundColor Cyan
kubectl exec -n $ns mobeats-kb-postgres-1 -c postgres -- psql -U postgres -c "ALTER ROLE mobeats_app WITH PASSWORD 'n_dev';"

Write-Host ""
Write-Host "==================================================================" -ForegroundColor Green
Write-Host " Ingesta encolada. El worker procesa de a uno (max_jobs=1)." -ForegroundColor Green
Write-Host " Embedding en CPU: ~5-9 min por .docx/.pdf grande; <15s los .txt/.md." -ForegroundColor Green
Write-Host " Segui el progreso:" -ForegroundColor Green
Write-Host "   kubectl logs deployment/mobeats-kb-worker -n $ns -f" -ForegroundColor Green
Write-Host "   (un '<- ... ingest_source' por cada doc completado)" -ForegroundColor Green
Write-Host "==================================================================" -ForegroundColor Green
