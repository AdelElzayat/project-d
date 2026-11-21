<#
Starts the backend for local website testing with no Docker daemon required.

The root .env uses Docker service names (`redis`, `postgres`). When those values
are exported into PowerShell they override backend/.env and break a native
uvicorn process. This launcher clears them for this process only, uses a local
SQLite database, applies migrations, seeds the demo admin, and starts uvicorn.
#>

$ErrorActionPreference = 'Stop'
Set-Location -Path $PSScriptRoot

$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    $python = 'python'
}

# Native development defaults. These process environment variables win over
# both backend/.env and any Docker-oriented variables inherited from the shell.
$env:ENVIRONMENT = 'development'
$env:DATABASE_URL = 'sqlite:///' + (Join-Path $PSScriptRoot 'local.db').Replace('\', '/')
$env:REDIS_URL = ''
$env:POSTGRES_HOST = ''
$env:POSTGRES_PORT = ''
$env:POSTGRES_USER = ''
$env:POSTGRES_PASSWORD = ''
$env:POSTGRES_DB = ''

if (-not $env:SECRET_KEY) {
    $env:SECRET_KEY = 'dev-insecure-change-me'
}

& $python -c "import os; from cryptography.fernet import Fernet; Fernet(os.environ.get('CREDENTIAL_KEY', ''))" 2>$null
if ($LASTEXITCODE -ne 0) {
    $env:CREDENTIAL_KEY = & $python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
    Write-Host 'Generated a local CREDENTIAL_KEY for this session.' -ForegroundColor Yellow
}

Write-Host 'Applying database migrations...' -ForegroundColor Cyan
& $python -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host 'Seeding demo admin/camera/zone...' -ForegroundColor Cyan
& $python -m app.db.seed
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host 'Backend ready at http://localhost:8000 (docs: /docs)' -ForegroundColor Green
Write-Host 'Login: use the admin password printed by app.db.seed above (or set SEED_ADMIN_PASSWORD).' -ForegroundColor Green
& $python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
