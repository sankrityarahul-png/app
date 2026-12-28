$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $MyInvocation.MyCommand.Path)
Write-Host "Starting Luna Video Studio at http://127.0.0.1:8000 ..." -ForegroundColor Cyan
python -m uvicorn app:app --host 127.0.0.1 --port 8000 --reload
