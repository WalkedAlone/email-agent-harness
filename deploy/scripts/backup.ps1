param(
    [string]$BackupRoot = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$Compose = Join-Path $Root "deploy\docker-compose.yml"
$EnvFile = Join-Path $Root ".env"
if (-not $BackupRoot) { $BackupRoot = Join-Path $Root "backups" }
$Timestamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
$Target = Join-Path $BackupRoot $Timestamp
New-Item -ItemType Directory -Force -Path $Target | Out-Null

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

Write-Host "[backup] Dumping PostgreSQL..."
$dump = & docker @composeArgs exec -T postgres pg_dump -U $PgUser -d $PgDb --format=plain --no-owner
if ($LASTEXITCODE -ne 0) { throw "pg_dump failed" }
$dump | Out-File -FilePath (Join-Path $Target "postgres.sql") -Encoding utf8

Write-Host "[backup] Exporting tombstones..."
$tomb = & docker @composeArgs exec -T postgres psql -U $PgUser -d $PgDb -c "COPY data_tombstones TO STDOUT WITH CSV HEADER"
if ($LASTEXITCODE -eq 0) {
    $tomb | Out-File -FilePath (Join-Path $Target "tombstones.csv") -Encoding utf8
} else {
    Write-Host "[backup] warning: tombstone export skipped"
}

if ($env:SKIP_MINIO -ne "1") {
    Write-Host "[backup] Archiving MinIO data volume..."
    $vol = if ($env:MINIO_VOLUME) { $env:MINIO_VOLUME } else { "email-agent-harness_minio-data" }
    $targetPath = (Resolve-Path $Target).Path
    & docker run --rm -v "${vol}:/data:ro" -v "${targetPath}:/backup" pgvector/pgvector:pg16 tar czf /backup/minio-data.tar.gz -C /data .
}

@{
    created_at = $Timestamp
    files = @("postgres.sql", "tombstones.csv", "minio-data.tar.gz")
} | ConvertTo-Json | Out-File -FilePath (Join-Path $Target "manifest.json") -Encoding utf8

Write-Host "[backup] Done: $Target"
