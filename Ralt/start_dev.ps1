# Starts RALT Hiring Backend API (:8000) and Frontend (:5500) cleanly for local dev.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Py = Join-Path (Split-Path -Parent $Root) ".venv\Scripts\python.exe"

if (-not (Test-Path $Py)) {
    $Py = "python"
}

Write-Host "Starting RALT Hiring API on http://127.0.0.1:8000 (SQLite dev + auto-cache)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList @(
    "-NoExit",
    "-Command",
    "Set-Location '$Root\backend'; `$env:DJANGO_SETTINGS_MODULE='hirehub.settings.dev'; `$env:USE_SQLITE_DEV='True'; `$env:USE_LOCAL_CACHE='True'; & '$Py' manage.py runserver 127.0.0.1:8000"
)

Write-Host "Starting RALT Hiring Frontend on http://127.0.0.1:5500 ..." -ForegroundColor Green
Start-Process powershell -ArgumentList @(
    "-NoExit",
    "-Command",
    "Set-Location '$Root\frontend'; & '$Py' -m http.server 5500 --bind 127.0.0.1"
)

Start-Sleep -Seconds 2
Write-Host ""
Write-Host "Portal URLs:" -ForegroundColor Yellow
Write-Host "  Home        : http://127.0.0.1:5500/user/index.html"
Write-Host "  Jobs        : http://127.0.0.1:5500/user/jobs.html"
Write-Host "  Assessments : http://127.0.0.1:5500/user/assessments.html"
Write-Host "  Privacy Ctr : http://127.0.0.1:5500/user/privacy-center.html"
Write-Host "  Admin Panel : http://127.0.0.1:5500/admin/dashboard.html"
Write-Host "  API Ready   : http://127.0.0.1:8000/api/v1/ready/"
Write-Host "  Swagger UI  : http://127.0.0.1:8000/api/docs/"
