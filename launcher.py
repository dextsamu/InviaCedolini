"""Entry point of InviaCedolini.exe: starts the local server and opens the app window.

- the server listens on 127.0.0.1 only and checks the Host header and a per-run token;
- if the app is already running, a second launch just opens a new window;
- the window is Edge in app mode with its own profile: when the last window is closed the
  program exits by itself (never during a send); the exe has no console window;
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

from modules.branding import APP_NAME, IS_WINDOWS

HOST = "127.0.0.1"
PORT = int(os.environ.get("IBP_PORT") or 8765)  # override for development only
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
    """Entry point of a scheduled task (Windows Task Scheduler or systemd timer): sends a frozen batch, logs to its folder."""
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


def edge_profile_dir():
    if IS_WINDOWS:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(base, "InviaBustePaga", "edge")
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "InviaBustePaga", "browser")


# Chromium-based browsers that support --app on Linux, in order of preference
LINUX_BROWSERS = ["microsoft-edge", "microsoft-edge-stable", "google-chrome", "google-chrome-stable",
                  "chromium", "chromium-browser", "brave-browser"]


def find_app_browser():
    if IS_WINDOWS:
        edge_paths = [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        ]
        return shutil.which("msedge") or next((p for p in edge_paths if os.path.exists(p)), None)
    for name in LINUX_BROWSERS:
        path = shutil.which(name)
        # Snap packages cannot use a profile in a hidden folder of the home directory
        if path and "/snap/" not in os.path.realpath(path):
            return path
    return None


def open_edge_app_mode():
    """Opens Edge (Chrome/Chromium on Linux) in App Mode with a dedicated profile. Returns True if used."""
    edge_exe = find_app_browser()
    if edge_exe:
        try:
            proc = subprocess.Popen([edge_exe, f"--app={URL}", "--window-size=1280,860",
                                     f"--user-data-dir={edge_profile_dir()}",
                                     "--no-first-run", "--no-default-browser-check"])
            if not IS_WINDOWS:
                # Reap the browser when it exits: a zombie child still "exists" for the lock check
                threading.Thread(target=proc.wait, daemon=True).start()
            return True
        except Exception as e:
            print(f"Errore avvio Edge: {e}")
    import webbrowser
    webbrowser.open(URL)
    return False


def edge_window_open():
    """Edge keeps <profile>/lockfile open (not shareable) while any of its windows is open.
    On Linux Chromium keeps a SingletonLock symlink pointing to "<host>-<pid>" instead."""
    if not IS_WINDOWS:
        try:
            pid = int(os.readlink(os.path.join(edge_profile_dir(), "SingletonLock")).rsplit("-", 1)[1])
            os.kill(pid, 0)
            return True
        except PermissionError:
            return True  # the process exists
        except (OSError, ValueError, IndexError):
            return False  # no lock, or left over by a crashed browser
    try:
        with open(os.path.join(edge_profile_dir(), "lockfile"), "a"):
            return False
    except PermissionError:
        return True
    except OSError:
        return False


def exit_when_closed(server, is_busy):
    """Stops the server once the app window is closed and no send is running."""
    deadline = time.time() + 90
    while not edge_window_open():  # wait for the window to appear
        if time.time() > deadline:
            return  # no Edge window to follow: keep running (the next launch reopens a window)
        time.sleep(1)
    while edge_window_open() or is_busy():
        time.sleep(2)
    print("Finestra chiusa: programma terminato.", flush=True)
    server.should_exit = True


def message_box(text, error=True):
    """The exe has no console: problems are shown in a Windows dialog (zenity/kdialog on Linux)."""
    print(text, flush=True)
    if not IS_WINDOWS:
        tool = shutil.which("zenity") or shutil.which("kdialog")
        if tool:
            if "zenity" in tool:
                args = [tool, "--error" if error else "--info", f"--text={text}", f"--title={APP_NAME}"]
            else:
                args = [tool, "--title", APP_NAME, "--error" if error else "--msgbox", text]
            try:
                subprocess.run(args, timeout=600)
            except Exception:
                pass
        return
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, APP_NAME, 0x10 if error else 0x40)
    except Exception:
        pass


def redirect_output(data_dir, force=False):
    """Windowed exe: stdout/stderr are None, so print() and uvicorn logs go to a file.
    On Linux the window mode also logs to the file unless started from a terminal."""
    if not force and sys.stdout is not None and sys.stderr is not None:
        return
    os.makedirs(data_dir, exist_ok=True)
    path = os.path.join(data_dir, "InviaBustePaga.log")
    mode = "a" if os.path.exists(path) and os.path.getsize(path) < 1_000_000 else "w"
    log = open(path, mode, encoding="utf-8", buffering=1)
    log.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} {' '.join(sys.argv[1:])}\n")
    sys.stdout = sys.stderr = log


def server_ready():
    try:
        with urllib.request.urlopen(f"{URL}/api/session", timeout=2) as r:
            return r.status == 200
    except OSError:
        return False


def open_window_when_ready(server=None, is_busy=None, timeout=120):
    """Opens the window only once the server answers: Edge does not retry a refused page."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if server_ready():
            print("Apertura finestra applicazione...", flush=True)
            if open_edge_app_mode() and server is not None:
                exit_when_closed(server, is_busy)
            return
        time.sleep(0.3)
    message_box("Il programma non riesce ad avviarsi: prova a chiuderlo e riaprirlo.")


def port_in_use():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex((HOST, PORT)) == 0


def selfcheck(bundle_dir):
    """Imports every module the app uses and checks the UI build is bundled."""
    import importlib
    missing = []
    for name in ["server", "modules.service", "modules.store", "modules.splitter", "modules.mailer",
                 "modules.companies", "modules.cli", "modules.pdf_diagnosis", "modules.scheduler", "modules.updater", "modules.oauth_ms", "modules.emailstyle", "modules.signature",
                 "PIL.Image",
                 "modules.reporter", "modules.checker", "modules.data_manager", "pypdfium2", "openpyxl",
                 "keyring.backends.Windows" if IS_WINDOWS else "keyring.backends.SecretService", "cryptography", "multipart", "uvicorn.protocols.http.h11_impl"]:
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
    if sys.argv[1:2] == ["--cli"]:  # started by InviaCedolini-cli.exe, output on its pipes
        from modules import cli
        from server import VERSION
        redirect_output(data_dir)
        sys.exit(cli.main(sys.argv[2:], data_dir, VERSION))
    redirect_output(data_dir, force=not IS_WINDOWS and not (sys.stdout and sys.stdout.isatty()))
    if "--selfcheck" in sys.argv:
        sys.exit(selfcheck(bundle_dir))
    if "--run-scheduled" in sys.argv:
        i = sys.argv.index("--run-scheduled")
        sys.exit(run_scheduled(sys.argv[i + 1], sys.argv[i + 2]))
    os.makedirs(data_dir, exist_ok=True)

    if port_in_use():
        if server_ready():
            print("Programma già aperto: apro una nuova finestra.")
            if "--no-window" not in sys.argv:
                open_edge_app_mode()
            return
        message_box(f"La porta {PORT} è occupata da un altro programma: {APP_NAME} non può partire.")
        sys.exit(1)

    import uvicorn
    from server import create_app

    print(f"--- {APP_NAME} ---")
    print(f"Cartella dati: {data_dir}", flush=True)

    app = create_app(data_dir, static_dir=os.path.join(bundle_dir, "web", "dist"),
                     allowed_hosts={HOST, "localhost"}, installed=installed)
    server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=PORT, log_level="warning"))
    if "--no-window" not in sys.argv:
        threading.Thread(target=open_window_when_ready, args=(server, app.state.companies.is_busy),
                         daemon=True).start()
    server.run()


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        import traceback
        traceback.print_exc()
        message_box("Errore imprevisto all'avvio. Dettagli nel file InviaBustePaga.log nella cartella dei dati.")
        sys.exit(1)
