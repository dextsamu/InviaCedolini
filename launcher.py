"""Entry point of InviaBustePaga.exe: starts the local server and opens the app window.

- the server listens on 127.0.0.1 only and checks the Host header and a per-run token;
- if the app is already running, a second launch just opens a new window;
- --no-window starts only the server (development), --selfcheck verifies the bundle.
"""
import os
import socket
import subprocess
import shutil
import sys
import threading
import time
import urllib.request

HOST = "127.0.0.1"
PORT = 8765
URL = f"http://{HOST}:{PORT}"


def resource_dirs():
    """(bundle dir, data dir, installed). Installed copies keep data in %APPDATA%; portable ones next to the exe."""
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        if os.path.exists(os.path.join(exe_dir, "installed.flag")):
            appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
            return sys._MEIPASS, os.path.join(appdata, "InviaBustePaga"), True
        return sys._MEIPASS, exe_dir, False
    here = os.path.dirname(os.path.abspath(__file__))
    return here, here, False


def run_scheduled(company_dir, sid):
    """Entry point of a Windows scheduled task: sends a frozen batch, logs to its folder."""
    import traceback
    from modules.scheduler import Scheduler
    from modules.service import Service
    from modules.store import Store
    log = os.path.join(company_dir, "programmati", sid, "esecuzione.log")
    try:
        service = Service(Store(company_dir), company_id=os.path.basename(company_dir.rstrip("/\\")))
        meta = Scheduler(service).run(sid)
        with open(log, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {meta['status']}: {meta.get('message', '')}\n")
        return 0
    except Exception:
        with open(log, "a", encoding="utf-8") as f:
            f.write(traceback.format_exc())
        return 1


def open_edge_app_mode():
    """Opens Edge in App Mode, falling back to the default browser."""
    edge_paths = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    edge_exe = shutil.which("msedge") or next((p for p in edge_paths if os.path.exists(p)), None)
    if edge_exe:
        try:
            subprocess.Popen([edge_exe, f"--app={URL}", "--window-size=1280,860"])
            return
        except Exception as e:
            print(f"Errore avvio Edge: {e}")
    import webbrowser
    webbrowser.open(URL)


def server_ready():
    try:
        with urllib.request.urlopen(f"{URL}/api/session", timeout=2) as r:
            return r.status == 200
    except OSError:
        return False


def open_window_when_ready(timeout=120):
    """Opens the window only once the server answers: Edge does not retry a refused page."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if server_ready():
            print("Apertura finestra applicazione...", flush=True)
            open_edge_app_mode()
            return
        time.sleep(0.3)
    print("Il server non risponde: prova a chiudere e riaprire il programma.", flush=True)


def port_in_use():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex((HOST, PORT)) == 0


def selfcheck(bundle_dir):
    """Imports every module the app uses and checks the UI build is bundled."""
    import importlib
    missing = []
    for name in ["server", "modules.service", "modules.store", "modules.splitter", "modules.mailer",
                 "modules.companies", "modules.scheduler", "modules.updater", "modules.oauth_ms", "modules.emailstyle",
                 "PIL.Image",
                 "modules.reporter", "modules.checker", "modules.data_manager", "pypdfium2", "openpyxl",
                 "keyring.backends.Windows", "cryptography", "multipart", "uvicorn.protocols.http.h11_impl"]:
        try:
            importlib.import_module(name)
        except Exception as e:
            missing.append(f"{name}: {e}")
    if not os.path.exists(os.path.join(bundle_dir, "web", "dist", "index.html")):
        missing.append("web/dist/index.html non incluso")
    print("SELFCHECK", "OK" if not missing else "FAIL")
    for m in missing:
        print("  ", m)
    return 1 if missing else 0


def main():
    bundle_dir, data_dir, installed = resource_dirs()
    data_dir = os.environ.get("IBP_DATA_DIR") or data_dir  # development: keep test data elsewhere
    if "--selfcheck" in sys.argv:
        sys.exit(selfcheck(bundle_dir))
    if "--run-scheduled" in sys.argv:
        i = sys.argv.index("--run-scheduled")
        sys.exit(run_scheduled(sys.argv[i + 1], sys.argv[i + 2]))
    os.makedirs(data_dir, exist_ok=True)

    if port_in_use():
        if server_ready():
            print("Programma già aperto: apro una nuova finestra.")
            open_edge_app_mode()
            return
        print(f"ERRORE: la porta {PORT} è occupata da un altro programma.")
        input("Premi INVIO per uscire...")
        sys.exit(1)

    import uvicorn
    from server import create_app

    print("--- INVIA BUSTE PAGA ---")
    print(f"Cartella dati: {data_dir}")
    print("Non chiudere questa finestra finché usi il programma.", flush=True)

    app = create_app(data_dir, static_dir=os.path.join(bundle_dir, "web", "dist"),
                     allowed_hosts={HOST, "localhost"}, installed=installed)
    if "--no-window" not in sys.argv:
        threading.Thread(target=open_window_when_ready, daemon=True).start()
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
