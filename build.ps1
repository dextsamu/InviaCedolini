# Builds InviaBustePaga.exe into dist\. Requires: uv venv --python 3.14 .venv ; uv pip install -r requirements-dev.txt
$ErrorActionPreference = "Stop"
& .\.venv\Scripts\python.exe -m pytest -q
& .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --name InviaBustePaga `
    --collect-all streamlit --copy-metadata streamlit `
    --collect-all pypdfium2 --collect-submodules reportlab `
    --hidden-import keyring.backends.Windows `
    --add-data "app.py;." --add-data "modules\*.py;modules" `
    launcher.py
& .\dist\InviaBustePaga.exe --selfcheck
if ($LASTEXITCODE -ne 0) { throw "Selfcheck failed: modules missing from the exe" }
