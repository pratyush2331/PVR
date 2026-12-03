$ErrorActionPreference = 'Stop'
$project = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$backend = Join-Path $project 'backend'
$frontend = Join-Path $project 'frontend'
$pythonExe = Join-Path $project '.venv\Scripts\python.exe'
$dataDir = Join-Path $project 'data'
$null = New-Item -ItemType Directory -Force -Path $dataDir
function Test-LocalHttp([string]$Url) {
    try { return (Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3).StatusCode -eq 200 }
    catch { return $false }
}
if (-not (Test-Path -LiteralPath $pythonExe)) { throw 'Run scripts\setup.ps1 first.' }
if (-not (Test-LocalHttp 'http://127.0.0.1:8000/api/v1/health')) {
    $apiProcess = Start-Process -FilePath $pythonExe -ArgumentList '-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8000' -WorkingDirectory $backend -WindowStyle Hidden -RedirectStandardOutput (Join-Path $dataDir 'api.stdout.log') -RedirectStandardError (Join-Path $dataDir 'api.stderr.log') -PassThru
    Write-Output "API process $($apiProcess.Id)"
}
if (-not (Test-LocalHttp 'http://127.0.0.1:5173/')) {
    $nodeExe = (Get-Command node.exe).Source
    $uiProcess = Start-Process -FilePath $nodeExe -ArgumentList 'node_modules/vite/bin/vite.js','--host','127.0.0.1','--strictPort' -WorkingDirectory $frontend -WindowStyle Hidden -RedirectStandardOutput (Join-Path $dataDir 'ui.stdout.log') -RedirectStandardError (Join-Path $dataDir 'ui.stderr.log') -PassThru
    Write-Output "UI process $($uiProcess.Id)"
}
for ($attempt = 0; $attempt -lt 35; $attempt++) {
    if ((Test-LocalHttp 'http://127.0.0.1:5173/') -and (Test-LocalHttp 'http://127.0.0.1:5173/api/v1/health')) {
        Write-Output 'Workspace ready at http://127.0.0.1:5173/'
        return
    }
    Start-Sleep -Seconds 1
}
throw 'Startup verification failed. Inspect data\ui.stderr.log and data\api.stderr.log.'

