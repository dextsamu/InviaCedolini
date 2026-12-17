"""Several employers in one installation: each company has its own folder, settings, employees and archive."""
import json
import os
import re
import shutil
import threading
from datetime import datetime

from modules.service import Service
from modules.store import Store

# Files that older single-company versions kept directly in the data folder
LEGACY_ITEMS = ["dipendenti.csv", "settings.json", "history.json", "output", ".env", ".env.migrato", "logo.png"]


def slugify(name):
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:40] or "azienda"


class CompanyManager:
    def __init__(self, data_dir):
        self.data_dir = data_dir
        self.root = os.path.join(data_dir, "aziende")
        self.registry_file = os.path.join(data_dir, "aziende.json")
        self._lock = threading.Lock()
        self._services = {}
        os.makedirs(self.root, exist_ok=True)
        self._migrate_legacy()
        if not self._read()["companies"]:
            self.create("Azienda principale")

    # --- registry -------------------------------------------------------
    def _read(self):
        if os.path.exists(self.registry_file):
            with open(self.registry_file, encoding="utf-8") as f:
                data = json.load(f)
        else:
            data = {}
        data.setdefault("companies", [])
        data.setdefault("active", data["companies"][0]["id"] if data["companies"] else None)
        return data

    def _write(self, data):
        with open(self.registry_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def _migrate_legacy(self):
        """Moves single-company data (v1/v2.0) into aziende/principale."""
        present = [i for i in LEGACY_ITEMS if os.path.exists(os.path.join(self.data_dir, i))]
        if not present or self._read()["companies"]:
            return
        dest = os.path.join(self.root, "principale")
        os.makedirs(dest, exist_ok=True)
        for item in present:
            shutil.move(os.path.join(self.data_dir, item), os.path.join(dest, item))
        self._write({"active": "principale", "companies": [{"id": "principale", "name": "Azienda principale"}]})

    def list(self):
        data = self._read()
        return [{**c, "active": c["id"] == data["active"]} for c in data["companies"]]

    def create(self, name):
        name = (name or "").strip()[:80]
        if not name:
            raise ValueError("Inserisci il nome dell'azienda.")
        with self._lock:
            data = self._read()
            ids = {c["id"] for c in data["companies"]}
            base = slugify(name)
            cid, n = base, 2
            while cid in ids or os.path.exists(os.path.join(self.root, cid)):
                cid, n = f"{base}-{n}", n + 1
            os.makedirs(os.path.join(self.root, cid))
            data["companies"].append({"id": cid, "name": name})
            data["active"] = data["active"] or cid
            self._write(data)
        return cid

    def rename(self, cid, name):
        name = (name or "").strip()[:80]
        if not name:
            raise ValueError("Inserisci il nome dell'azienda.")
        with self._lock:
            data = self._read()
            company = self._find(data, cid)
            company["name"] = name
            self._write(data)

    def activate(self, cid):
        with self._lock:
            data = self._read()
            self._find(data, cid)
            if cid != data["active"] and self.is_busy():
                raise RuntimeError("Un invio è in corso: attendi la fine prima di cambiare azienda.")
            data["active"] = cid
            self._write(data)

    def delete(self, cid):
        """Never deletes data: the folder is moved to aziende/_eliminate/ (recoverable)."""
        with self._lock:
            data = self._read()
            self._find(data, cid)
            if cid == data["active"]:
                raise RuntimeError("Non puoi eliminare l'azienda attiva: passa prima a un'altra.")
            trash = os.path.join(self.root, "_eliminate")
            os.makedirs(trash, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            shutil.move(os.path.join(self.root, cid), os.path.join(trash, f"{cid}_{stamp}"))
            data["companies"] = [c for c in data["companies"] if c["id"] != cid]
            self._write(data)
            self._services.pop(cid, None)

    @staticmethod
    def _find(data, cid):
        for c in data["companies"]:
            if c["id"] == cid:
                return c
        raise KeyError("Azienda non trovata.")

    # --- per-company objects ----------------------------------------------
    def service(self, cid=None):
        cid = cid or self._read()["active"]
        if cid not in self._services:
            data = self._read()
            self._find(data, cid)
            store = Store(os.path.join(self.root, cid))
            try:
                store.apply_retention()  # GDPR retention, checked whenever a company is opened
            except Exception:
                pass
            self._services[cid] = Service(store, company_id=cid)
        return self._services[cid]

    def active_name(self):
        data = self._read()
        return self._find(data, data["active"])["name"]

    def is_busy(self):
        return any(b.job["running"] for s in self._services.values() for b in s.batches.values())
