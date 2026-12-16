param(
    [Parameter(Mandatory = $true)][string]$BackupPath,
    [switch]$Yes
)

$ErrorActionPreference = "Stop"
if (-not $Yes) {
    throw "Restore is destructive. Re-run with -Yes to confirm."
}
if (-not (Test-Path (Join-Path $BackupPath "postgres.sql"))) {
    throw "Backup directory is missing postgres.sql: $BackupPath"
}

$Root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$Compose = Join-Path $Root "deploy\docker-compose.yml"
$EnvFile = Join-Path $Root ".env"
$composeArgs = @("compose")
if (Test-Path $EnvFile) { $composeArgs += @("--env-file", $EnvFile) }
$composeArgs += @("-f", $Compose)

$PgUser = "harness"
$PgDb = "harness"
if (Test-Path $EnvFile) {
    foreach ($line in Get-Content -LiteralPath $EnvFile) {
        if ($line -match '^POSTGRES_USER=(.+)$') { $PgUser = $Matches[1].Trim() }
        if ($line -match '^POSTGRES_DB=(.+)$') { $PgDb = $Matches[1].Trim() }
    }
}

$tmpTombs = Join-Path $env:TEMP "harness-tombstones-$([guid]::NewGuid().ToString('N')).csv"
try {
    Write-Host "[restore] Preserving current tombstones..."
    $tomb = & docker @composeArgs exec -T postgres psql -U $PgUser -d $PgDb -c "COPY data_tombstones TO STDOUT WITH CSV HEADER"
    if ($LASTEXITCODE -eq 0) { $tomb | Out-File -FilePath $tmpTombs -Encoding utf8 }
} catch {
    Write-Host "[restore] warning: current tombstones could not be exported"
}

Write-Host "[restore] Stopping application services..."
& docker @composeArgs stop backend user-web admin-web | Out-Null

Write-Host "[restore] Recreating database schema..."
& docker @composeArgs exec -T postgres psql -U $PgUser -d $PgDb -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;" | Out-Null

Write-Host "[restore] Restoring PostgreSQL dump..."
Get-Content -Raw -LiteralPath (Join-Path $BackupPath "postgres.sql") | & docker @composeArgs exec -T postgres psql -U $PgUser -d $PgDb -v ON_ERROR_STOP=1 -f - | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Database restore failed" }

if ((Test-Path $tmpTombs) -and ((Get-Item $tmpTombs).Length -gt 1)) {
    Write-Host "[restore] Re-applying newer tombstones..."
    $pgContainer = (& docker @composeArgs ps -q postgres | Out-String).Trim()
    if ($pgContainer) {
        & docker cp $tmpTombs "${pgContainer}:/tmp/harness-tombstones.csv" | Out-Null
        & docker @composeArgs exec -T postgres psql -U $PgUser -d $PgDb -c "CREATE TEMP TABLE _tombs (id text, target_type text, target_id text, reason text, deleted_at timestamptz); COPY _tombs FROM '/tmp/harness-tombstones.csv' WITH CSV HEADER; INSERT INTO data_tombstones (id, target_type, target_id, reason, deleted_at) SELECT id, target_type, target_id, reason, deleted_at FROM _tombs ON CONFLICT (target_type, target_id) DO UPDATE SET deleted_at = EXCLUDED.deleted_at;" | Out-Null
    }
}
if (Test-Path $tmpTombs) { Remove-Item -Force $tmpTombs -ErrorAction SilentlyContinue }

if ((Test-Path (Join-Path $BackupPath "minio-data.tar.gz")) -and ($env:SKIP_MINIO -ne "1")) {
    Write-Host "[restore] Restoring MinIO data..."
    $vol = if ($env:MINIO_VOLUME) { $env:MINIO_VOLUME } else { "email-agent-harness_minio-data" }
    $sourcePath = (Resolve-Path $BackupPath).Path
    & docker run --rm -v "${vol}:/data" -v "${sourcePath}:/backup:ro" pgvector/pgvector:pg16 sh -c 'rm -rf /data/* && tar xzf /backup/minio-data.tar.gz -C /data'
}

Write-Host "[restore] Starting backend and applying deletion tombstones..."
& docker @composeArgs up -d postgres minio redis backend | Out-Null
Start-Sleep -Seconds 3
& docker @composeArgs exec -T backend python -m app.cli apply-tombstones
& docker @composeArgs up -d user-web admin-web | Out-Null
Write-Host "[restore] Done."
