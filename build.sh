#!/usr/bin/env bash
# Builds dist/InviaCedolini (Linux x86_64), the release archive and its checksum.
# Requirements: Python 3.14 + Node 24.  First time:
#   python3.14 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
# SKIP_WEB=1 reuses an existing web/dist.
set -euo pipefail
cd "$(dirname "$0")"
PY=.venv/bin/python

"$PY" -m pytest -q

if [ "${SKIP_WEB:-}" != "1" ]; then
  (cd web && npm ci && npm run build)
fi

"$PY" -m PyInstaller --noconfirm --clean --onefile --name InviaCedolini \
  --collect-submodules uvicorn --collect-all pypdfium2 --collect-submodules reportlab \
  --hidden-import keyring.backends.SecretService \
  --add-data "web/dist:web/dist" \
  launcher.py

# Not started from a terminal: the selfcheck writes to the log in the data folder
check_dir=$(mktemp -d)
status=0
IBP_DATA_DIR="$check_dir" ./dist/InviaCedolini --selfcheck </dev/null >/dev/null 2>&1 || status=$?
cat "$check_dir/InviaBustePaga.log"
rm -rf "$check_dir"
[ "$status" -eq 0 ] || { echo "Selfcheck failed: something is missing from the binary" >&2; exit 1; }

version=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' server.py)
name="InviaCedolini-v$version"
stage=$(mktemp -d)
mkdir "$stage/$name"
cp dist/InviaCedolini LICENSE installer/LEGGIMI-LINUX.txt "$stage/$name/"
chmod 755 "$stage/$name/InviaCedolini"
tar -czf "dist/$name-linux-x86_64.tar.gz" -C "$stage" "$name"
rm -rf "$stage"
(cd dist && sha256sum "$name-linux-x86_64.tar.gz" > SHA256SUMS-linux.txt && cat SHA256SUMS-linux.txt)
