"""Update check and install from GitHub Releases.

Release assets expected (produced by .github/workflows/release.yml):
  InviaCedolini-Setup-<tag>.exe    installer (used when the app was installed)
  InviaCedolini-<tag>.zip          portable exe
  InviaCedolini-<tag>-linux-x86_64.tar.gz   Linux binary
  SHA256SUMS.txt                   checksums of the files above
"""
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

from modules.branding import APP_NAME, CLI_EXE_NAME, EXE_NAME, IS_WINDOWS, LINUX_EXE_NAME

# "owner/repository" on GitHub. Empty = update check disabled (set it when the repository is published).
UPDATE_REPO = "dextsamu/InviaCedolini"
USER_AGENT = f"{APP_NAME}-updater"


def parse_version(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3]) or (0,)


def _get(url, fetch=None):
    if fetch:
        return fetch(url)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def check(current, repo=UPDATE_REPO, fetch=None):
    if not repo:
        return {"enabled": False, "available": False, "current": current}
    try:
        data = json.loads(_get(f"https://api.github.com/repos/{repo}/releases/latest", fetch))
    except Exception as e:
        return {"enabled": True, "available": False, "current": current, "error": f"Controllo non riuscito: {e}"}
    latest = data.get("tag_name", "")
    assets = {a["name"]: a["browser_download_url"] for a in data.get("assets", [])}
    return {
        "enabled": True, "current": current, "latest": latest.lstrip("v"),
        "available": parse_version(latest) > parse_version(current),
        "notes": (data.get("body") or "")[:4000], "page": data.get("html_url", ""), "assets": assets,
    }


def _verify(path, name, sums_text):
    digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
    for line in sums_text.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == name:
            if parts[0].lower() != digest:
                raise RuntimeError("Il file scaricato non corrisponde al checksum: aggiornamento annullato.")
            return
    raise RuntimeError("Checksum non trovato nella release: aggiornamento annullato.")


def asset_name(tag, installed, windows=IS_WINDOWS):
    if not windows:
        return f"{APP_NAME}-{tag}-linux-x86_64.tar.gz"
    return f"{APP_NAME}-Setup-{tag}.exe" if installed else f"{APP_NAME}-{tag}.zip"


def download_update(info, installed, fetch=None, windows=IS_WINDOWS):
    """Downloads and verifies the right asset. Returns the local path."""
    tag = "v" + info["latest"]
    name = asset_name(tag, installed, windows)
    assets = info.get("assets", {})
    if name not in assets or "SHA256SUMS.txt" not in assets:
        raise RuntimeError(f"La release non contiene {name}: aggiorna manualmente dalla pagina del progetto.")
    folder = tempfile.mkdtemp(prefix="ibp-update-")
    path = os.path.join(folder, name)
    try:
        with open(path, "wb") as f:
            f.write(_get(assets[name], fetch))
        _verify(path, name, _get(assets["SHA256SUMS.txt"], fetch).decode())
    except BaseException:
        # A failed or tampered download must not stay on disk
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return path


def apply_update(path, installed, exe_path=None, pid=None, windows=IS_WINDOWS):
    """Starts the update and returns; the caller must then exit so the exe can be replaced."""
    if not windows:
        return _apply_linux(path, exe_path or sys.executable, pid or os.getpid())
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    if installed:
        subprocess.Popen([path, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/RELAUNCH"], creationflags=flags)
        return
    exe_path = exe_path or sys.executable
    pid = pid or os.getpid()
    folder = os.path.dirname(path)
    copies = []  # (new file, destination)
    with zipfile.ZipFile(path) as z:
        names = {os.path.basename(n).lower(): n for n in z.namelist()}
        # The main exe, plus the command line companion so it does not stay on an old version
        for exe in (EXE_NAME, CLI_EXE_NAME):
            member = names.get(exe.lower())
            if member is None:
                if exe == EXE_NAME:
                    raise RuntimeError(f"Lo zip non contiene {EXE_NAME}: aggiorna manualmente.")
                continue
            new_exe = os.path.join(folder, exe.replace(".exe", ".new.exe"))
            with z.open(member) as src, open(new_exe, "wb") as dst:
                dst.write(src.read())
            dst = exe_path if exe == EXE_NAME else os.path.join(os.path.dirname(exe_path), exe)
            copies.append((new_exe, dst))
    script = os.path.join(folder, "aggiorna.cmd")
    with open(script, "w", encoding="ascii", errors="ignore") as f:
        f.write(
            "@echo off\r\n"
            f":wait\r\ntasklist /FI \"PID eq {pid}\" | find \"{pid}\" >nul && (timeout /t 1 >nul & goto wait)\r\n"
            + "".join(f"copy /y \"{src}\" \"{dst}\" >nul\r\n" for src, dst in copies)
            + f"start \"\" \"{exe_path}\"\r\n"
        )
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(["cmd", "/c", script], creationflags=no_window)


def _apply_linux(path, exe_path, pid):
    """Extracts the new binary and starts a shell script that swaps it in once this process exits."""
    folder = os.path.dirname(path)
    new_exe = os.path.join(folder, LINUX_EXE_NAME + ".new")
    with tarfile.open(path) as t:
        member = next((m for m in t.getmembers() if m.isfile() and os.path.basename(m.name) == LINUX_EXE_NAME), None)
        if member is None:
            raise RuntimeError(f"L'archivio non contiene {LINUX_EXE_NAME}: aggiorna manualmente.")
        with t.extractfile(member) as src, open(new_exe, "wb") as dst:
            dst.write(src.read())
    os.chmod(new_exe, 0o755)
    q = shlex.quote
    script = os.path.join(folder, "aggiorna.sh")
    with open(script, "w", encoding="utf-8", newline="\n") as f:
        f.write(
            "#!/bin/sh\n"
            f"while kill -0 {int(pid)} 2>/dev/null; do sleep 1; done\n"
            f"cp -f {q(new_exe)} {q(exe_path)}.tmp && chmod 755 {q(exe_path)}.tmp && mv -f {q(exe_path)}.tmp {q(exe_path)}\n"
            f"nohup {q(exe_path)} >/dev/null 2>&1 &\n"
        )
    subprocess.Popen(["/bin/sh", script], start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
