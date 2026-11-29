# =============================================================
# MedSecure automated test entry (Test Environment Isolation)
#
# Usage (PowerShell, from the project root):
#   .\scripts\test.ps1
#
# Steps:
#   1. Clean up any leftover test stack (project: medsecure-test)
#   2. Build the test-runner image (reuses existing Dockerfile, cached)
#   3. Start isolated db-test (MySQL 8 + database/init.sql), wait healthy
#   4. Run python -m pytest tests/ inside test-runner
#   5. Whether tests pass or fail, destroy the test stack
#      (containers + isolated test volume)
#   6. Return the original pytest exit code
#
# Safety:
#   - Only operates on docker-compose.test.yml with project medsecure-test
#   - Never touches the dev/demo stack from `docker compose up`
#     or its mysql_data volume
# =============================================================

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Split-Path -Parent $root
Set-Location -LiteralPath $root

$compose = @('-f', 'docker-compose.test.yml', '-p', 'medsecure-test')

Write-Host '[test] Cleaning up leftover test stack...' -ForegroundColor Cyan
docker compose @compose down -v --remove-orphans 2>&1 | Out-Null

$pytestCode = 1
try {
    Write-Host '[test] Building test-runner image...' -ForegroundColor Cyan
    docker compose @compose build
    if ($LASTEXITCODE -ne 0) {
        # Container builds fail whenever the container network cannot reach PyPI
        # (local proxy blocks TLS). Reuse an existing local image and say so
        # loudly, including its build time, so nobody mistakes it for fresh.
        docker image inspect medsecure-test-runner:latest *> $null
        if ($LASTEXITCODE -ne 0) {
            throw 'test-runner image build failed and no local image to fall back to'
        }
        $created = docker image inspect --format '{{.Created}}' medsecure-test-runner:latest
        Write-Host "[test] WARNING: build failed (container cannot reach PyPI). Reusing local image medsecure-test-runner:latest, created $created." -ForegroundColor Yellow
        Write-Host '[test] WARNING: reused image may differ from the working tree; rebuild when the network is back.' -ForegroundColor Yellow
    }

    Write-Host '[test] Starting isolated db-test and waiting for init...' -ForegroundColor Cyan
    docker compose @compose up -d db-test 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'db-test failed to start' }

    $healthy = $false
    for ($i = 0; $i -lt 90; $i++) {
        $status = docker inspect --format '{{.State.Health.Status}}' medsecure-test-db 2>$null
        if ($status -eq 'healthy') { $healthy = $true; break }
        if ($status -eq 'unhealthy') { break }
        Start-Sleep -Seconds 2
    }
    if (-not $healthy) { throw 'db-test did not become healthy in time' }

    Write-Host '[test] Running pytest against the isolated test database...' -ForegroundColor Cyan
    docker compose @compose run --rm --no-deps test-runner
    $pytestCode = $LASTEXITCODE
}
finally {
    Write-Host '[test] Tearing down test stack (test-runner / db-test / test volume)...' -ForegroundColor Cyan
    docker compose @compose down -v --remove-orphans 2>&1 | Out-Null
}

if ($pytestCode -eq 0) {
    Write-Host '[test] Result: ALL PASSED.' -ForegroundColor Green
}
else {
    Write-Host "[test] Result: tests FAILED (exit code $pytestCode)." -ForegroundColor Red
}
exit $pytestCode
