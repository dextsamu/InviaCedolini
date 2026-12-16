# Builds dist\InviaBustePaga.exe.
# Requirements: Python 3.14 + Node 24.  First time:
#   uv venv --python 3.14 .venv ; uv pip install --python .venv\Scripts\python.exe -r requirements-dev.txt
$ErrorActionPreference = "Stop"

& .\.venv\Scripts\python.exe -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Tests failed" }

Push-Location web
npm ci
if ($LASTEXITCODE -ne 0) { throw "npm ci failed" }
npm run build
if ($LASTEXITCODE -ne 0) { throw "UI build failed" }
Pop-Location

& .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --name InviaBustePaga `
    --icon NONE `
    --collect-submodules uvicorn --collect-all pypdfium2 --collect-submodules reportlab `
    --hidden-import keyring.backends.Windows `
    --add-data "web\dist;web\dist" `
    launcher.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

& .\dist\InviaBustePaga.exe --selfcheck
if ($LASTEXITCODE -ne 0) { throw "Selfcheck failed: something is missing from the exe" }
