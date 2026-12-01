# AI Failover Gateway - Windows installer (PowerShell)    -- UOBI TECHNOLOGY
# Run:  powershell -ExecutionPolicy Bypass -File .\install.ps1
$ErrorActionPreference = "Stop"
Write-Host "== AI Failover Gateway installer =="

function Has($c) { return [bool](Get-Command $c -ErrorAction SilentlyContinue) }

if (-not (Has "python") -and -not (Has "py")) {
    if (Has "winget") {
        Write-Host "-> Installing Python via winget ..."
        winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
        Write-Host "Python installed. Close this window, open a NEW PowerShell, and run this script again."
        exit 0
    } else {
        Write-Host "Install Python 3.9+ from https://www.python.org/downloads/ (tick 'Add Python to PATH'), then run again."
        exit 1
    }
}

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "-> Created .env (add your API keys in it)"
} else {
    Write-Host "-> .env already exists, keeping it"
}

$py = if (Has "python") { "python" } else { "py" }
Write-Host ""
Write-Host "Done! Next steps:"
Write-Host "  1. Edit your keys :  notepad .env"
Write-Host "  2. Test them      :  $py -m ai_failover check"
Write-Host "  3. Start chatting :  $py -m ai_failover chat"
Write-Host "  4. Local server   :  $py -m ai_failover"
