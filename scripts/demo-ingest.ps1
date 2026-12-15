# demo-ingest.ps1 - Ingesta de documentos al RAG de la demo local (Path B: api y worker en el cluster).
#
# Usa la API publica de upload (POST /collections/{id}/sources/upload) via scripts/seed_source.py:
# la API guarda el archivo en MinIO, crea la fuente y encola el job, en ese orden. Por eso el
# worker puede quedar PRENDIDO y no hace falta port-forward a MinIO.
#
#   1. port-forwards keycloak:8080 (token) + api:8000 (upload)
#   2. seed_source -> elige la coleccion destino, valida extensiones contra /sources/formats y sube
#   3. el worker procesa la cola: parse -> chunk -> embed (bge-m3) -> index (OpenSearch + pgvector)
#
# Requisitos: la demo ya levantada (task demo:bootstrap | demo:up | demo:resume) + uv.
# El usuario analyst-local debe ser Admin (demo:bootstrap lo deja asi).
#
# Uso:
#   task demo:ingest                                        # ingesta apps/backend/demo-docs/*
#   task demo:ingest -- ./ruta/doc1.pdf ./ruta/*.docx
#   task demo:ingest -- -CollectionId <uuid> ./doc.md       # coleccion explicita
# Sin -CollectionId se usa la primera coleccion visible por nombre (seed_source la imprime).
# Formatos: los que lista GET /collections/{id}/sources/formats (pdf, docx, txt, md, json, xlsx, ...).

param(
  [string]$CollectionId = '',
  [Parameter(ValueFromRemainingArguments = $true)]
  [string[]]$Files
)
$ErrorActionPreference = 'Stop'
$ns = 'mobeats-kb-local'
$repo = Split-Path -Parent $PSScriptRoot

if (-not $Files -or $Files.Count -eq 0) {
  $Files = @(Join-Path $repo 'apps/backend/demo-docs/*')
  Write-Host "Sin archivos: se ingesta el set de demo (apps/backend/demo-docs)." -ForegroundColor Yellow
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

Write-Host "[1/2] Asegurando port-forwards (keycloak:8080, api:8000)..." -ForegroundColor Cyan
& "$PSScriptRoot/pathb.ps1" pf | Out-Null
Start-Sleep -Seconds 4

Write-Host "[2/2] Upload via la API (seed_source.py)..." -ForegroundColor Cyan
$seedArgs = @()
if ($CollectionId) { $seedArgs += @('--collection-id', $CollectionId) }
$seedArgs += $paths
Push-Location (Join-Path $repo 'apps/backend')
try {
  uv run python scripts/seed_source.py @seedArgs
  if ($LASTEXITCODE -ne 0) { throw "seed_source.py fallo (exit $LASTEXITCODE)" }
}
finally {
  Pop-Location
}

Write-Host ""
Write-Host "==================================================================" -ForegroundColor Green
Write-Host " Ingesta encolada. El worker procesa de a un documento." -ForegroundColor Green
Write-Host " Embedding en CPU: segundos para .txt/.md; varios minutos para .pdf/.docx grandes." -ForegroundColor Green
Write-Host " Progreso:" -ForegroundColor Green
Write-Host "   kubectl logs deployment/mobeats-kb-worker -n $ns -f" -ForegroundColor Green
Write-Host "==================================================================" -ForegroundColor Green
