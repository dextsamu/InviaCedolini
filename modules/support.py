"""Support tools: diagnostics without personal data, and settings backup / restore."""
import io
import json
import os
import platform
import re
import sys
import tempfile
import zipfile

from modules import emailstyle, signature
from modules.branding import APP_NAME
from modules.splitter import CF_REGEX
from modules.store import parse_employee_file

LOG_NAME = "InviaBustePaga.log"
BACKUP_KIND = "impostazioni"
MAX_BACKUP_BYTES = 20 * 1024 * 1024
# Settings that describe the setup without identifying anyone
SAFE_SETTINGS = ("smtp_server", "smtp_port", "smtp_security", "smtp_auth", "ms_tenant", "email_style",
                 "protect_pdf", "throttle_seconds", "archive", "retention_months")

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_FILE_RE = re.compile(r"\b(Busta|CU|Documento)_\S+?\.pdf\b", re.IGNORECASE)


def redact(text):
    """Removes emails, fiscal codes, payslip file names and the Windows user name."""
    text = _FILE_RE.sub("<file>", text)  # first: file names contain name and CF
    text = _EMAIL_RE.sub("<email>", text)
    text = CF_REGEX.sub("<codice fiscale>", text)
    home = os.path.expanduser("~")
    if len(home) > 3:
        text = re.sub(re.escape(home), "%USERPROFILE%", text, flags=re.IGNORECASE)
    return text


def _log_tail(data_dir, lines=80):
    path = os.path.join(data_dir, LOG_NAME)
    if not os.path.exists(path):
        return "(nessun log)"
    with open(path, encoding="utf-8", errors="replace") as f:
        return "".join(f.readlines()[-lines:]).rstrip()


def diagnostics(data_dir, version, installed, companies, store):
    s = store.get_settings()
    info = [
        f"{APP_NAME} {version} ({'installato' if installed else 'portatile'})",
        f"Windows {platform.release()} {platform.version()} · Python {sys.version.split()[0]}",
        f"Aziende: {len(companies)} · dipendenti nell'azienda attiva: {len(store.get_employees())}",
        f"Account configurato: {'sì' if s['sender_email'] else 'no'} · password salvata: "
        f"{'sì' if store.get_password() else 'no'}",
        "Impostazioni: " + ", ".join(f"{k}={s[k]}" for k in SAFE_SETTINGS),
        f"Logo: {'sì' if emailstyle.logo_path(store.company_dir) else 'no'} · "
        f"firma: {'sì' if signature.exists(store.company_dir) else 'no'}",
        "",
        "Ultime righe del log:",
        _log_tail(data_dir),
    ]
    return redact("\n".join(info))


# --- backup ---------------------------------------------------------------
def export_backup(store, version):
    """Zip with settings, employee list, logo and signature of one company (no password, no payslips)."""
    company_dir = store.company_dir
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps({"app": APP_NAME, "kind": BACKUP_KIND, "version": version}))
        z.writestr("settings.json", json.dumps(store.get_settings(), indent=2, ensure_ascii=False))
        for name in ("dipendenti.csv", "logo.png", signature.SIG_FILE):
            path = os.path.join(company_dir, name)
            if os.path.exists(path):
                z.write(path, name)
        sig_dir = os.path.join(company_dir, signature.SIG_DIR)
        if os.path.isdir(sig_dir):
            for name in sorted(os.listdir(sig_dir)):
                z.write(os.path.join(sig_dir, name), f"{signature.SIG_DIR}/{name}")
    return buf.getvalue()


def import_backup(store, data):
    """Restores a backup into the active company. Every file goes through the normal validation."""
    if len(data) > MAX_BACKUP_BYTES:
        raise ValueError("File troppo grande per essere un backup delle impostazioni.")
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        manifest = json.loads(z.read("manifest.json"))
    except (zipfile.BadZipFile, KeyError, ValueError):
        raise ValueError(f"Non è un file di impostazioni di {APP_NAME}.") from None
    if manifest.get("kind") != BACKUP_KIND:
        raise ValueError(f"Non è un file di impostazioni di {APP_NAME}.")
    names = set(z.namelist())
    restored = []
    with tempfile.TemporaryDirectory() as tmp:
        if "settings.json" in names:
            store.update_settings(json.loads(z.read("settings.json")))
            restored.append("impostazioni")
        if "dipendenti.csv" in names:
            path = os.path.join(tmp, "dipendenti.csv")
            with open(path, "wb") as f:
                f.write(z.read("dipendenti.csv"))
            store.save_employees(parse_employee_file(path))
            restored.append("dipendenti")
        if "logo.png" in names:
            path = os.path.join(tmp, "logo.png")
            with open(path, "wb") as f:
                f.write(z.read("logo.png"))
            emailstyle.save_logo(path, os.path.join(store.company_dir, "logo.png"))
            restored.append("logo")
        if signature.SIG_FILE in names:
            # Only plain image names from firma_files/ are extracted; save() re-cleans the HTML
            img_dir = os.path.join(tmp, signature.SIG_DIR)
            os.makedirs(img_dir)
            for name in names:
                base = name.removeprefix(signature.SIG_DIR + "/")
                if base != name and re.fullmatch(r"[\w-]+\.(png|jpe?g|gif)", base, re.IGNORECASE):
                    with open(os.path.join(img_dir, base), "wb") as f:
                        f.write(z.read(name))
            signature.save(store.company_dir, z.read(signature.SIG_FILE), signature.SIG_FILE, base_dir=tmp)
            restored.append("firma")
    return restored

