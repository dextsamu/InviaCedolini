"""Persistent data kept next to the exe: settings, SMTP password, employee list, send history."""
import json
import os
import re
import threading
import uuid
from datetime import datetime

import keyring
import keyring.errors
import pandas as pd
from dotenv import dotenv_values

from modules.splitter import find_cfs

KEYRING_SERVICE = "InviaBustePaga"
KEYRING_MISSING = ("Archivio delle password del sistema non disponibile: su Linux serve "
                   "GNOME Portachiavi (gnome-keyring) o KWallet attivo.")


def save_secret(service, user, secret):
    try:
        keyring.set_password(service, user, secret)
    except keyring.errors.KeyringError as e:
        raise RuntimeError(KEYRING_MISSING) from e


def read_secret(service, user):
    try:
        return keyring.get_password(service, user)
    except keyring.errors.KeyringError:
        return None
EMPLOYEE_COLUMNS = ["CODICEFISCALE", "EMAIL", "NOME", "COGNOME"]
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")

DEFAULT_SETTINGS = {
    "email_subject": "Busta Paga {MESE}",
    "email_body": "Gentile {NOME} {COGNOME},\n\nIn allegato la tua busta paga di {MESE}.\n\nCordiali saluti,\nL'amministrazione",
    "smtp_server": "smtp.gmail.com",
    "smtp_port": 465,
    "smtp_security": "auto",
    "sender_email": "",
    "sender_name": "",
    "protect_pdf": False,
    "throttle_seconds": 1.0,
    "archive": True,
    # Microsoft 365 sign-in instead of a password (each company registers its own Entra app)
    "smtp_auth": "password",
    "ms_client_id": "",
    "ms_tenant": "organizations",
    # Branded HTML email
    "email_style": "html",
    "brand_color": "#1f4e79",
    "email_footer": "",
    # Templates for generic documents ({TIPO} = document name)
    "doc_subject": "{TIPO}",
    "doc_body": "Gentile {NOME} {COGNOME},\n\nin allegato il documento \"{TIPO}\".\n\nCordiali saluti,\nL'amministrazione",
    # GDPR: delete history entries and archived files older than N months (0 = keep)
    "retention_months": 0,
}


class Store:
    def __init__(self, data_dir):
        self.data_dir = data_dir
        self.settings_file = os.path.join(data_dir, "settings.json")
        self.history_file = os.path.join(data_dir, "history.json")
        self.csv_path = os.path.join(data_dir, "dipendenti.csv")
        self.env_file = os.path.join(data_dir, ".env")
        self.output_dir = os.path.join(data_dir, "output")
        self._lock = threading.Lock()
        os.makedirs(data_dir, exist_ok=True)
        self._migrate_env()

    # --- settings -------------------------------------------------------
    def _migrate_env(self):
        """Older versions kept SMTP settings (and the password, in clear) in .env."""
        if not os.path.exists(self.env_file):
            return
        env = dotenv_values(self.env_file)
        settings = self._read_settings()
        if env.get("SENDER_EMAIL") and not settings.get("sender_email"):
            settings["sender_email"] = env["SENDER_EMAIL"]
            settings["smtp_server"] = env.get("SMTP_SERVER") or settings.get("smtp_server")
            if (env.get("SMTP_PORT") or "").isdigit():
                settings["smtp_port"] = int(env["SMTP_PORT"])
            self._write_settings(settings)
        if env.get("SENDER_PASSWORD") and env.get("SENDER_EMAIL"):
            keyring.set_password(KEYRING_SERVICE, env["SENDER_EMAIL"], env["SENDER_PASSWORD"])
        os.replace(self.env_file, self.env_file + ".migrato")
        # The renamed copy must not keep the password in clear
        with open(self.env_file + ".migrato", "w", encoding="utf-8") as f:
            f.write("# Impostazioni migrate in settings.json; password in Gestione Credenziali di Windows\n")

    def _read_settings(self):
        if os.path.exists(self.settings_file):
            try:
                with open(self.settings_file, encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _write_settings(self, data):
        with open(self.settings_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def get_settings(self):
        return {**DEFAULT_SETTINGS, **{k: v for k, v in self._read_settings().items() if k in DEFAULT_SETTINGS}}

    def update_settings(self, changes, password=None):
        old = self.get_settings()
        new = {**old, **{k: v for k, v in changes.items() if k in DEFAULT_SETTINGS}}
        self._write_settings(new)
        # Empty password = keep the stored one, carried over if the sender changed
        password = password or self.get_password(old["sender_email"])
        if password and new["sender_email"]:
            save_secret(KEYRING_SERVICE, new["sender_email"], password)
        return new

    def get_password(self, email=None):
        email = email if email is not None else self.get_settings()["sender_email"]
        return (read_secret(KEYRING_SERVICE, email) if email else None) or ""

    # --- employees ------------------------------------------------------
    def get_employees(self):
        if not os.path.exists(self.csv_path):
            return []
        df = pd.read_csv(self.csv_path, dtype=str, keep_default_na=False)
        df.columns = [c.strip().upper() for c in df.columns]
        for col in EMPLOYEE_COLUMNS:
            if col not in df.columns:
                df[col] = ""
        return [{c: str(r[c]).strip() for c in EMPLOYEE_COLUMNS} for _, r in df.iterrows()]

    def save_employees(self, rows):
        clean = []
        for r in rows:
            row = {c: str(r.get(c, "") or "").strip() for c in EMPLOYEE_COLUMNS}
            row["CODICEFISCALE"] = row["CODICEFISCALE"].upper()
            if any(row.values()):
                clean.append(row)
        pd.DataFrame(clean, columns=EMPLOYEE_COLUMNS).to_csv(self.csv_path, index=False)
        return clean

    @staticmethod
    def validate_employee(row):
        """Returns a list of problems for one employee row (empty if fine)."""
        problems = []
        cf = (row.get("CODICEFISCALE") or "").upper()
        if not cf:
            problems.append("Codice fiscale mancante")
        elif find_cfs(cf) != [cf]:
            problems.append("Codice fiscale non valido")
        email = row.get("EMAIL") or ""
        if not email:
            problems.append("Email mancante")
        elif not EMAIL_RE.fullmatch(email):
            problems.append("Email non valida")
        return problems

    # --- history --------------------------------------------------------
    def get_history(self):
        if not os.path.exists(self.history_file):
            return []
        try:
            with open(self.history_file, encoding="utf-8") as f:
                history = json.load(f)
        except Exception:
            return []
        for i, h in enumerate(history):
            h.setdefault("id", f"legacy-{i}")
        return history

    def add_history(self, entry):
        with self._lock:
            history = self.get_history()
            entry = {"id": uuid.uuid4().hex, **entry}
            history.append(entry)
            with open(self.history_file, "w", encoding="utf-8") as f:
                json.dump(history, f, indent=2, ensure_ascii=False)
            return entry

    def apply_retention(self, months=None, now=None):
        """Deletes history entries and archived files older than `months`. Returns (entries, files) removed."""
        months = self.get_settings()["retention_months"] if months is None else int(months)
        if months <= 0:
            return 0, 0
        now = now or datetime.now()
        y, m = now.year, now.month - months
        while m <= 0:
            y, m = y - 1, m + 12
        cutoff = now.replace(year=y, month=m, day=min(now.day, 28))
        removed_entries = 0
        with self._lock:
            history = self.get_history()
            keep = [h for h in history if _parse_date(h.get("data")) is None or _parse_date(h["data"]) >= cutoff]
            removed_entries = len(history) - len(keep)
            if removed_entries:
                with open(self.history_file, "w", encoding="utf-8") as f:
                    json.dump(keep, f, indent=2, ensure_ascii=False)
        removed_files = 0
        for folder in (os.path.join(self.output_dir, "Archivio"), self.output_dir):
            if not os.path.isdir(folder):
                continue
            walker = os.walk(folder) if folder.endswith("Archivio") else [(folder, [], os.listdir(folder))]
            for dirpath, _, files in walker:
                for name in files:
                    path = os.path.join(dirpath, name)
                    if (name.lower().endswith(".pdf") and os.path.isfile(path)
                            and datetime.fromtimestamp(os.path.getmtime(path)) < cutoff):
                        os.remove(path)
                        removed_files += 1
        return removed_entries, removed_files

    @property
    def company_dir(self):
        return self.data_dir

    def clear_history(self):
        with self._lock:
            if os.path.exists(self.history_file):
                os.remove(self.history_file)


def _parse_date(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return None


_HEADER_ALIASES = {
    "CODICEFISCALE": ("codicefiscale", "cf", "codfiscale", "codfisc", "fiscale"),
    "EMAIL": ("email", "mail", "emailaddress", "indirizzoemail", "postaelettronica", "pec"),
    "NOME": ("nome", "firstname"),
    "COGNOME": ("cognome", "lastname", "surname"),
}


def parse_employee_file(path):
    """Reads an employee list from Excel or CSV, mapping common header names. Returns rows."""
    if path.lower().endswith((".xlsx", ".xlsm", ".xls")):
        df = pd.read_excel(path, dtype=str).fillna("")
    else:
        df = pd.read_csv(path, dtype=str, keep_default_na=False, sep=None, engine="python", encoding="utf-8-sig")
    mapping = {}
    for col in df.columns:
        key = re.sub(r"[^a-z]", "", str(col).lower())
        for target, aliases in _HEADER_ALIASES.items():
            if target not in mapping.values() and (key in aliases or (target == "EMAIL" and "mail" in key)
                                                   or (target == "CODICEFISCALE" and "fiscale" in key)):
                mapping[col] = target
                break
    if "CODICEFISCALE" not in mapping.values():
        raise ValueError("Colonna del codice fiscale non trovata (es. 'Codice Fiscale' o 'CF').")
    out = []
    for _, r in df.iterrows():
        row = {target: str(r[col]).strip() for col, target in mapping.items()}
        row = {c: row.get(c, "") for c in EMPLOYEE_COLUMNS}
        row["CODICEFISCALE"] = row["CODICEFISCALE"].upper()
        if row["CODICEFISCALE"]:
            out.append(row)
    return out


def merge_employees(current, incoming):
    """Updates existing employees by CF and appends new ones; empty incoming cells keep old values."""
    by_cf = {r["CODICEFISCALE"]: dict(r) for r in current}
    order = [r["CODICEFISCALE"] for r in current]
    for r in incoming:
        cf = r["CODICEFISCALE"]
        if cf in by_cf:
            by_cf[cf].update({k: v for k, v in r.items() if v})
        else:
            by_cf[cf] = dict(r)
            order.append(cf)
    return [by_cf[cf] for cf in order]
