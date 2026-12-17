# Builds dist\InviaCedolini.exe, installer, portable zip and checksums.
# Requirements: Python 3.14 + Node 24.  First time:
#   uv venv --python 3.14 .venv ; uv pip install --python .venv\Scripts\python.exe -r requirements-dev.txt
# Native tools (npm, pyinstaller) write warnings to stderr: rely on $LASTEXITCODE, not on "Stop"
$ErrorActionPreference = "Continue"

& .\.venv\Scripts\python.exe -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Tests failed" }

Push-Location web
npm ci
if ($LASTEXITCODE -ne 0) { throw "npm ci failed" }
npm run build
if ($LASTEXITCODE -ne 0) { throw "UI build failed" }
Pop-Location

& .\.venv\Scripts\python.exe installer\make_version_file.py
if ($LASTEXITCODE -ne 0) { throw "Version file failed" }
& .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name InviaCedolini `
    --icon assets\icon.ico --version-file build\version_info.txt `
    --collect-submodules uvicorn --collect-all pypdfium2 --collect-submodules reportlab `
    --hidden-import keyring.backends.Windows `
    --add-data "web\dist;web\dist" `
    launcher.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
# Small console companion for scripts: runs InviaCedolini.exe --cli and relays output and exit code
& .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --console --name InviaCedolini-cli `
    --icon assets\icon.ico --version-file build\version_info.txt `
    --exclude-module tkinter --exclude-module unittest --exclude-module pydoc `
    cli_stub.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller (cli) failed" }

# Windowed exe: PowerShell does not wait for it, and its output goes to a log file
$checkDir = Join-Path $env:TEMP "ibp_selfcheck"
Remove-Item -Recurse -Force $checkDir -ErrorAction SilentlyContinue
$env:IBP_DATA_DIR = $checkDir
$check = Start-Process -FilePath .\dist\InviaCedolini.exe -ArgumentList "--selfcheck" -Wait -PassThru
Remove-Item Env:IBP_DATA_DIR
Get-Content (Join-Path $checkDir "InviaBustePaga.log")
if ($check.ExitCode -ne 0) { throw "Selfcheck failed: something is missing from the exe" }

# --- Release artifacts: installer (if Inno Setup is installed), portable zip, checksums ---
$version = (Select-String -Path server.py -Pattern '^VERSION = "(.+)"').Matches[0].Groups[1].Value
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if ($iscc) {
    & $iscc /Q "/DAppVersion=$version" installer\InviaCedolini.iss
    if ($LASTEXITCODE -ne 0) { throw "Installer build failed" }
} else {
    Write-Warning "Inno Setup non trovato: installer non creato (winget install JRSoftware.InnoSetup)"
}
$zip = "dist\InviaCedolini-v$version.zip"
Compress-Archive -Force -Path dist\InviaCedolini.exe, dist\InviaCedolini-cli.exe, ISTRUZIONI_USO.txt, LICENSE -DestinationPath $zip
# LF line endings so `sha256sum -c` works on Linux/macOS too
$sums = Get-ChildItem dist -File | Where-Object { $_.Name -like "InviaCedolini-*" -and $_.Name -ne "InviaCedolini-cli.exe" } | ForEach-Object {
    "{0}  {1}" -f (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower(), $_.Name
}
[IO.File]::WriteAllText((Join-Path (Resolve-Path dist) "SHA256SUMS.txt"), (($sums -join "`n") + "`n"))
Get-Content dist\SHA256SUMS.txt
