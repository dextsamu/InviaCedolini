"""Entry point of InviaBustePaga.exe: starts Streamlit locally and opens the app window.

Reconstructed from the bytecode of the original exe. Differences from the original:
- the server listens on 127.0.0.1 only (before: every network interface, so anyone
  on the LAN could open the app with payslips and SMTP settings);
- Streamlit runs in the main thread (it installs signal handlers), the window opens
  from a background thread;
- Streamlit usage telemetry is disabled.
"""
import os
import sys
import shutil
import subprocess
import threading
import time
import urllib.request

from streamlit.web import cli as stcli

PORT = 8501
URL = f"http://127.0.0.1:{PORT}"

# Imported here only so PyInstaller bundles their dependencies (stdlib included):
# app.py is shipped as data and is not analysed.
import argparse, html, json, tempfile  # noqa: F401,E401
import pypdfium2, dotenv, keyring  # noqa: F401,E401
import modules.splitter, modules.data_manager, modules.mailer, modules.checker, modules.reporter  # noqa: F401,E401


def open_edge_app_mode():
    """Opens Edge in App Mode pointing to localhost, falling back to the default browser."""
    edge_paths = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    edge_exe = shutil.which("msedge") or next((p for p in edge_paths if os.path.exists(p)), None)
    if edge_exe:
        print(f"Avvio Edge App Mode: {edge_exe}")
        try:
            subprocess.Popen([edge_exe, f"--app={URL}"])
            return
        except Exception as e:
            print(f"Errore avvio Edge: {e}")
    else:
        print("Edge non trovato. Apro il browser predefinito.")
    import webbrowser
    webbrowser.open(URL)


def open_window_when_ready(timeout=120):
    """Opens the window only once the server answers: Edge does not retry a refused page."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{URL}/_stcore/health", timeout=2) as r:
                if r.status == 200:
                    break
        except OSError:
            pass
        time.sleep(0.5)
    else:
        print("Il server non risponde: prova a chiudere e riaprire il programma.")
        return
    print("Apertura finestra applicazione...")
    open_edge_app_mode()


def selfcheck(bundle_dir):
    """Imports every module used by app.py and modules/: catches what PyInstaller missed."""
    import ast
    import glob
    import importlib

    files = [os.path.join(bundle_dir, "app.py")] + glob.glob(os.path.join(bundle_dir, "modules", "*.py"))
    names = set()
    for path in files:
        with open(path, encoding="utf-8") as f:
            for node in ast.walk(ast.parse(f.read())):
                if isinstance(node, ast.Import):
                    names.update(a.name for a in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                    names.add(node.module)
    sys.path.insert(0, bundle_dir)
    missing = []
    for name in sorted(names):
        try:
            importlib.import_module(name)
        except Exception as e:
            missing.append(f"{name}: {e}")
    print("SELFCHECK", "OK" if not missing else "FAIL", f"({len(names)} moduli)")
    for m in missing:
        print("  ", m)
    return 1 if missing else 0


def main():
    if getattr(sys, "frozen", False):
        bundle_dir = sys._MEIPASS
        data_dir = os.path.dirname(os.path.abspath(sys.executable))
    else:
        bundle_dir = os.path.dirname(os.path.abspath(__file__))
        data_dir = bundle_dir

    app_path = os.path.join(bundle_dir, "app.py")
    if not os.path.exists(app_path):
        print(f"ERRORE CRITICO: File app.py non trovato in: {bundle_dir}")
        input("Premi INVIO per uscire...")
        sys.exit(1)

    if "--selfcheck" in sys.argv:
        sys.exit(selfcheck(bundle_dir))

    print("--- BUSTE PAGA AUTOMATOR ---")
    print(f"App Path: {app_path}")
    print(f"Data Dir: {data_dir}")
    print("Avvio server Streamlit... (non chiudere questa finestra)")

    threading.Thread(target=open_window_when_ready, daemon=True).start()

    sys.argv = [
        "streamlit", "run", app_path,
        "--global.developmentMode=false",
        "--server.headless=true",
        "--server.address=127.0.0.1",
        f"--server.port={PORT}",
        "--browser.gatherUsageStats=false",
        "--client.toolbarMode=minimal",
        "--", "--data-dir", data_dir,
    ]
    sys.exit(stcli.main())


if __name__ == "__main__":
    main()
