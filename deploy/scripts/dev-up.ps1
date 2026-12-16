param(
    [switch]$SkipBuild
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$Compose = Join-Path $Root "deploy\docker-compose.yml"
$EnvFile = Join-Path $Root ".env"

Write-Host "Starting email-agent-harness development stack..."
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker is required. On Windows install Docker Desktop with WSL2 enabled."
}

$composeArgs = @("compose")
if (Test-Path $EnvFile) { $composeArgs += @("--env-file", $EnvFile) }
$composeArgs += @("-f", $Compose)

$argsList = $composeArgs + @("up", "-d")
if (-not $SkipBuild) { $argsList += "--build" }
& docker @argsList
if ($LASTEXITCODE -ne 0) { throw "docker compose up failed" }

Write-Host "Waiting for backend health..."
$ok = $false
for ($i = 0; $i -lt 60; $i++) {
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri "http://localhost:8000/healthz" -TimeoutSec 2
        if ($response.StatusCode -eq 200) { $ok = $true; break }
    } catch {
        Start-Sleep -Seconds 2
    }
}
if (-not $ok) { throw "Backend did not become healthy in time. Check: docker compose -f deploy/docker-compose.yml logs backend" }

Write-Host "Checking administrator bootstrap..."
$status = (& docker @composeArgs exec -T backend python -m app.cli bootstrap-status 2>$null | Out-String).Trim()
if ($status -ne "completed") {
    Write-Host "Bootstrapping initial administrator (one-time password will be printed once):"
    & docker @composeArgs exec -T backend python -m app.cli bootstrap-admin
}

Write-Host ""
Write-Host "Stack is ready:"
Write-Host "  Backend API:  http://localhost:8000/docs"
Write-Host "  User web:     http://localhost:3000"
Write-Host "  Admin web:    http://localhost:3001"
Write-Host "  MinIO console: http://localhost:9001"
