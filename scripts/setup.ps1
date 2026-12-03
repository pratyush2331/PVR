param([string]$PythonPath)
$ErrorActionPreference = 'Stop'
$project = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$pythonExe = Join-Path $project '.venv\Scripts\python.exe'
function Check-Exit { if ($LASTEXITCODE -ne 0) { throw "Setup command failed ($LASTEXITCODE)." } }
if (-not (Test-Path -LiteralPath $pythonExe)) {
    if ($PythonPath) { & $PythonPath -m venv (Join-Path $project '.venv') }
    elseif (Test-Path "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe") { & "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe" -m venv (Join-Path $project '.venv') }
    else { py -3 -m venv (Join-Path $project '.venv') }
    Check-Exit
}
Push-Location (Join-Path $project 'backend')
try {
    & $pythonExe -m pip install -r requirements.txt
    Check-Exit
    & $pythonExe -m alembic upgrade head
    Check-Exit
    & $pythonExe -m app.seed
    Check-Exit
} finally { Pop-Location }
Push-Location (Join-Path $project 'frontend')
try { npm.cmd ci --no-audit --no-fund; Check-Exit } finally { Pop-Location }

