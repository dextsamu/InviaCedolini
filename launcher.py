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

from streamlit.web import cli as stcli

PORT = 8501
URL = f"http://localhost:{PORT}"

# Imported here only so PyInstaller bundles them: app.py is shipped as data
# and is not analysed for dependencies.
import pandas, pypdf, pypdfium2, reportlab.platypus, dotenv, keyring  # noqa: F401,E401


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


def open_window_later():
    time.sleep(3)
    print("Apertura finestra applicazione...")
    open_edge_app_mode()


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

    print("--- BUSTE PAGA AUTOMATOR ---")
    print(f"App Path: {app_path}")
    print(f"Data Dir: {data_dir}")
    print("Avvio server Streamlit... (non chiudere questa finestra)")

    threading.Thread(target=open_window_later, daemon=True).start()

    sys.argv = [
        "streamlit", "run", app_path,
        "--global.developmentMode=false",
        "--server.headless=true",
        "--server.address=127.0.0.1",
        f"--server.port={PORT}",
        "--browser.gatherUsageStats=false",
        "--", "--data-dir", data_dir,
    ]
    sys.exit(stcli.main())


if __name__ == "__main__":
    main()
