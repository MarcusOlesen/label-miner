# Builds Label Miner for Windows:
#   dist\Label-Miner\ -> build\installer\Label-Miner-Setup.exe
#
# Run from anywhere:  powershell -File packaging\build.ps1
# One-time setup:     pip install -e .[ocr,gui,build] -c requirements.txt
#                     winget install --id JRSoftware.InnoSetup -e
#
# The manual is built on its own, when the program has changed (it takes
# screenshots):      python docs\manual\make_manual.py

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$version = python -c "import sys; sys.path.insert(0, 'src'); import label_miner; print(label_miner.__version__)"
if ($LASTEXITCODE -ne 0) { throw "Could not read the version" }

Write-Host "1/2  PyInstaller ($version)..." -ForegroundColor Cyan
python -m PyInstaller packaging\Label-Miner.spec --noconfirm --clean --workpath build\pyinstaller
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

Write-Host "2/2  Inno Setup..." -ForegroundColor Cyan
$iscc = "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 is not installed" }
& $iscc /Qp "/DMyAppVersion=$version" packaging\installer.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed" }

Write-Host "Done: build\installer\Label-Miner-Setup.exe" -ForegroundColor Green
