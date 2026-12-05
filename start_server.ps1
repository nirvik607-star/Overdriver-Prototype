# Launch Overdriver FastAPI + Cloudflare Tunnel in one command
Set-Location $PSScriptRoot

Write-Host "Starting Overdriver FastAPI on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PSScriptRoot'; .\.venv\Scripts\uvicorn.exe backend.main:app --host 127.0.0.1 --port 8000"

Start-Sleep -Seconds 2
Write-Host "Starting Cloudflare Tunnel (copy the https://*.trycloudflare.com URL)..." -ForegroundColor Green
& "C:\Program Files (x86)\cloudflared\cloudflared.exe" tunnel --url http://127.0.0.1:8000
