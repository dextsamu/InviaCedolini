"""Scheduled sends: the batch is frozen to disk and Windows Task Scheduler (a systemd user timer on Linux)
launches the program at the chosen time.

The app does not need to be open; the PC must be on and the user logged in (the task starts as soon as
possible if the time was missed, e.g. PC turned on later).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import uuid
from datetime import datetime, timedelta

from modules.service import Batch

TASK_FOLDER = "\\InviaBustePaga\\"

_REGISTER_PS = r"""
$ErrorActionPreference = 'Stop'
$when = [datetime]::ParseExact($env:IBP_WHEN, 'yyyy-MM-ddTHH:mm:ss', [Globalization.CultureInfo]::InvariantCulture)
$action = New-ScheduledTaskAction -Execute $env:IBP_EXE -Argument $env:IBP_ARGS -WorkingDirectory $env:IBP_CWD
$trigger = New-ScheduledTaskTrigger -Once -At $when
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 4)
Register-ScheduledTask -TaskName $env:IBP_TASK -TaskPath $env:IBP_FOLDER -Action $action -Trigger $trigger -Settings $settings -Description 'Invio programmato buste paga' -Force | Out-Null
"""
_UNREGISTER_PS = r"""
Unregister-ScheduledTask -TaskName $env:IBP_TASK -TaskPath $env:IBP_FOLDER -Confirm:$false -ErrorAction SilentlyContinue
"""


class WindowsTaskRegistrar:
    """Registers one-shot tasks. Values travel in environment variables: no quoting/locale pitfalls."""

    def _run(self, script, env):
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                           env={**os.environ, **env, "IBP_FOLDER": TASK_FOLDER},
                           capture_output=True, text=True, creationflags=flags, timeout=60)
        if r.returncode != 0:
            raise RuntimeError(f"Utilità di pianificazione di Windows: {(r.stderr or r.stdout).strip()[:300]}")

    def register(self, name, when, exe, args, cwd):
        self._run(_REGISTER_PS, {"IBP_TASK": name, "IBP_WHEN": when.strftime("%Y-%m-%dT%H:%M:%S"),
                                 "IBP_EXE": exe, "IBP_ARGS": args, "IBP_CWD": cwd})

    def unregister(self, name):
        self._run(_UNREGISTER_PS, {"IBP_TASK": name})


class SystemdTimerRegistrar:
    """Linux: a one-shot systemd user timer. Persistent=true runs it at the next start if the PC was off."""

    def __init__(self, unit_dir=None, run=None):
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
        self.unit_dir = unit_dir or os.path.join(base, "systemd", "user")
        self.run = run or self._systemctl

    @staticmethod
    def _systemctl(*args):
        try:
            r = subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True, timeout=60)
        except OSError as e:
            raise RuntimeError(f"systemd non disponibile: {e}")
        if r.returncode != 0:
            raise RuntimeError(f"Pianificazione di systemd: {(r.stderr or r.stdout).strip()[:300]}")

    @staticmethod
    def unit(name):
        return "inviacedolini-" + re.sub(r"[^A-Za-z0-9_-]", "_", name)

    def _unit_path(self, unit, ext):
        """Path of a unit file, guaranteed to stay inside the unit folder."""
        root = os.path.normpath(self.unit_dir)
        path = os.path.normpath(os.path.join(root, unit + ext))
        if not path.startswith(root + os.sep):
            raise RuntimeError("Nome della pianificazione non valido.")
        return path

    def register(self, name, when, exe, args, cwd):
        if any(c in s for s in (exe, args, cwd) for c in "\n\r"):
            raise RuntimeError("Percorso non valido per la pianificazione.")

        def esc(s):  # systemd expands % specifiers and $VARIABLES
            return s.replace("%", "%%").replace("$", "$$")
        unit = self.unit(name)
        os.makedirs(self.unit_dir, exist_ok=True)
        with open(self._unit_path(unit, ".service"), "w", encoding="utf-8", newline="\n") as f:
            f.write("[Unit]\nDescription=Invio programmato buste paga\n\n[Service]\nType=oneshot\n"
                    f"WorkingDirectory={cwd.replace('%', '%%')}\n"
                    f'ExecStart="{esc(exe)}" {esc(args)}\nTimeoutStartSec=4h\n')
        with open(self._unit_path(unit, ".timer"), "w", encoding="utf-8", newline="\n") as f:
            f.write("[Unit]\nDescription=Invio programmato buste paga\n\n[Timer]\n"
                    f"OnCalendar={when.strftime('%Y-%m-%d %H:%M:%S')}\nPersistent=true\nAccuracySec=1s\n\n"
                    "[Install]\nWantedBy=timers.target\n")
        self.run("daemon-reload")
        self.run("enable", "--now", unit + ".timer")

    def unregister(self, name):
        unit = self.unit(name)
        try:
            self.run("disable", "--now", unit + ".timer")
        except RuntimeError:
            pass  # already gone
        for ext in (".timer", ".service"):
            try:
                os.remove(self._unit_path(unit, ext))
            except FileNotFoundError:
                pass
        self.run("daemon-reload")


def default_registrar():
    return WindowsTaskRegistrar() if sys.platform == "win32" else SystemdTimerRegistrar()


def launch_command():
    """(exe, argument prefix, cwd) that starts this program."""
    if getattr(sys, "frozen", False):
        exe = sys.executable
        return exe, "", os.path.dirname(exe)
    launcher = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "launcher.py")
    python = os.path.join(os.path.dirname(sys.executable), "python.exe") if sys.platform == "win32" else sys.executable
    return python, f'"{launcher}" ', os.path.dirname(launcher)


class Scheduler:
    def __init__(self, service, registrar=None):
        self.service = service
        self.registrar = registrar or default_registrar()
        self.root = os.path.join(service.store.data_dir, "programmati")

    def _meta_path(self, sid):
        return os.path.join(self.root, sid, "programmazione.json")

    def _read(self, sid):
        with open(self._meta_path(sid), encoding="utf-8") as f:
            return json.load(f)

    def _write(self, meta):
        with open(self._meta_path(meta["id"]), "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2, ensure_ascii=False)

    def task_name(self, sid):
        return f"{self.service.company_id or 'azienda'}-{sid}"

    def schedule(self, batch, when, now=None):
        now = now or datetime.now()
        if when < now + timedelta(minutes=2):
            raise ValueError("Scegli un orario almeno 2 minuti nel futuro.")
        if not self.service.is_configured():
            raise RuntimeError("Account email non configurato: vai in Impostazioni.")
        pending = [r for r in batch.results if r["email"] and r["stato"] != "OK"]
        if not pending:
            raise RuntimeError("Non ci sono buste da inviare.")
        sid = uuid.uuid4().hex[:10]
        folder = os.path.join(self.root, sid)
        os.makedirs(os.path.join(folder, "buste"))
        results = []
        for r in pending:
            dest = os.path.join(folder, "buste", os.path.basename(r["path"]))
            shutil.copy2(r["path"], dest)
            results.append({**{k: v for k, v in r.items() if k != "path"}, "stato": "", "errore": "",
                            "file": os.path.basename(dest)})
        extra = None
        if batch.extra_path:
            os.makedirs(os.path.join(folder, "extra"))
            extra = os.path.basename(batch.extra_path)
            shutil.copy2(batch.extra_path, os.path.join(folder, "extra", extra))
        meta = {"id": sid, "when": when.strftime("%Y-%m-%dT%H:%M:%S"), "created": now.strftime("%Y-%m-%dT%H:%M:%S"),
                "status": "programmato", "doc_type": batch.doc_type, "doc_label": batch.doc_label,
                "periodo": results[0]["periodo"], "count": len(results), "results": results, "extra": extra,
                "message": ""}
        self._write(meta)
        exe, prefix, cwd = launch_command()
        try:
            self.registrar.register(self.task_name(sid), when, exe,
                                    f'{prefix}--run-scheduled "{self.service.store.data_dir}" {sid}', cwd)
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        return meta

    def list(self):
        if not os.path.isdir(self.root):
            return []
        items = []
        for sid in os.listdir(self.root):
            try:
                meta = self._read(sid)
            except (OSError, ValueError):
                continue
            items.append({k: v for k, v in meta.items() if k != "results"})
        return sorted(items, key=lambda m: m["when"], reverse=True)

    def cancel(self, sid):
        meta = self._read(sid)
        if meta["status"] != "programmato":
            raise RuntimeError("Questo invio non è più modificabile.")
        self.registrar.unregister(self.task_name(sid))
        shutil.rmtree(os.path.join(self.root, sid), ignore_errors=True)

    def run(self, sid):
        """Called by the scheduled task (--run-scheduled). Sends and records the outcome."""
        meta = self._read(sid)
        if meta["status"] != "programmato":
            return meta
        folder = os.path.join(self.root, sid)
        results = [{**r, "path": os.path.join(folder, "buste", r["file"])} for r in meta["results"]]
        batch = Batch(sid, folder, results, meta["doc_type"], meta["doc_type"], [], meta.get("doc_label", ""))
        if meta.get("extra"):
            batch.extra_path = os.path.join(folder, "extra", meta["extra"])
        meta["status"] = "in corso"
        self._write(meta)
        try:
            self.service.send_sync(batch)
            sent = sum(1 for r in batch.results if r["stato"] == "OK")
            meta["status"] = "inviato" if sent == len(batch.results) else "con errori"
            meta["message"] = batch.job["message"] or f"{sent} di {len(batch.results)} inviate"
        except Exception as e:
            meta["status"] = "con errori"
            meta["message"] = str(e)
        meta["results"] = [{k: v for k, v in r.items() if k != "path"} for r in batch.results]
        meta["sent_at"] = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        self._write(meta)
        try:
            self.registrar.unregister(self.task_name(sid))
        except Exception:
            pass
        return meta
