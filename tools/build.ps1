# Builds dist\CouchArcade.exe: one file, no console window, with the web pages and prompts inside.
# Run from anywhere:  powershell -ExecutionPolicy Bypass -File tools\build.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { throw "No .venv found. Run: python -m venv .venv ; .venv\Scripts\python -m pip install -r requirements.txt" }

powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "test.ps1")
if ($LASTEXITCODE -ne 0) { throw "Tests failed, not building." }

& $python -m PyInstaller --noconfirm --clean --onefile --noconsole --name CouchArcade `
    --add-data "$root\web;web" --add-data "$root\content;content" `
    --distpath "$root\dist" --workpath "$root\build" --specpath "$root\build" `
    (Join-Path $root "run.py")
if ($LASTEXITCODE -ne 0) { throw "Build failed." }

$exe = Join-Path $root "dist\CouchArcade.exe"
$size = [math]::Round((Get-Item $exe).Length / 1MB, 1)
Write-Output "Built $exe ($size MB)"
