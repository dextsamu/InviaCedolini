"""Application logic shared by the HTTP API: analysis batches, sending jobs, history resend."""
import html
import json
import os
import shutil
import tempfile
import threading
import time
import uuid
from datetime import datetime

from pypdf import PdfReader, PdfWriter

from modules.checker import AnomalyDetector
from modules.data_manager import DataManager
from modules.mailer import EmailSender, describe_error
from modules.reporter import generate_report
from modules.splitter import PDFSplitter, archive_folder

PROTECTED_NOTE = ("Il PDF allegato è protetto: per aprirlo usa come password il tuo codice fiscale "
                  "(16 caratteri, in maiuscolo).")


def render_template(template, res):
    return (template.replace("{NOME}", res.get("nome", ""))
                    .replace("{COGNOME}", res.get("cognome", ""))
                    .replace("{MESE}", res.get("periodo", ""))
                    .replace("{TIPO}", (res.get("tipo") or "").capitalize())
                    .replace("{FILE}", os.path.basename(res.get("file", ""))))


def body_to_html(text, protected=False):
    if protected:
        text = f"{text}\n\n{PROTECTED_NOTE}"
    return f"<html><body><p>{html.escape(text).replace(chr(10), '<br>')}</p></body></html>"


def protect_pdf(src, password, dest_dir):
    """Writes an AES-256 encrypted copy of src in dest_dir (same file name)."""
    writer = PdfWriter(clone_from=PdfReader(src))
    writer.encrypt(user_password=password, algorithm="AES-256")
    dest = os.path.join(dest_dir, os.path.basename(src))
    with open(dest, "wb") as f:
        writer.write(f)
    return dest


class Batch:
    def __init__(self, batch_id, work_dir, results, doc_type, detected_type, warnings):
        self.id = batch_id
        self.work_dir = work_dir
        self.results = results
        self.doc_type = doc_type
        self.detected_type = detected_type
        self.warnings = warnings
        self.extra_path = None
        self.report_path = None
        self.job = {"running": False, "done": 0, "total": 0, "current": "", "cancel": False,
                    "finished_at": None, "message": "", "failed": False}

    def anomalies(self):
        return [f"Documento: {w}" for w in self.warnings] + AnomalyDetector().check(self.results)

    def public(self):
        return {
            "id": self.id,
            "doc_type": self.doc_type,
            "detected_type": self.detected_type,
            "results": [{k: v for k, v in r.items() if k != "path"} for r in self.results],
            "anomalies": [a.replace("**", "") for a in self.anomalies()],
            "job": {k: v for k, v in self.job.items() if k != "cancel"},
            "has_report": bool(self.report_path and os.path.exists(self.report_path)),
            "extra_file": os.path.basename(self.extra_path) if self.extra_path else None,
        }


class Service:
    def __init__(self, store):
        self.store = store
        self.work_root = os.path.join(store.output_dir, "_in_lavorazione")
        self.batches = {}
        self._lock = threading.Lock()

    # --- analysis -------------------------------------------------------
    def analyze(self, pdf_bytes, doc_type=None):
        dm = DataManager(self.store.csv_path)
        if os.path.exists(self.store.csv_path):
            dm.load_data()
        else:
            dm.data["CODICEFISCALE"] = []

        # Only one batch at a time: drop previous work files (they are regenerable)
        if any(b.job["running"] for b in self.batches.values()):
            raise RuntimeError("Un invio è in corso: attendi la fine prima di analizzare un nuovo PDF.")
        self.batches.clear()
        shutil.rmtree(self.work_root, ignore_errors=True)

        batch_id = uuid.uuid4().hex[:12]
        work_dir = os.path.join(self.work_root, batch_id)
        os.makedirs(work_dir)
        fd, tmp_path = tempfile.mkstemp(suffix=".pdf")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(pdf_bytes)
            splitter = PDFSplitter(tmp_path)
            results = splitter.split_by_cf(os.path.join(work_dir, "buste"), dm, doc_type=doc_type)
        finally:
            # The uploaded PDF contains every payslip: never leave it in %TEMP%
            os.remove(tmp_path)

        warnings = list(splitter.global_warnings)
        if dm.duplicates:
            warnings.append(f"Codici fiscali duplicati in anagrafica (viene usata la prima riga): {dm.duplicates}")
        for r in results:
            r["stato"] = "" if r["email"] else "NO EMAIL"
            r["errore"] = ""
        used = doc_type if doc_type else splitter.detected_type
        batch = Batch(batch_id, work_dir, results, used, splitter.detected_type, warnings)
        self.batches[batch_id] = batch
        return batch

    def get(self, batch_id):
        batch = self.batches.get(batch_id)
        if batch is None:
            raise KeyError("Analisi non trovata: ricarica il PDF.")
        return batch

    def set_extra(self, batch_id, filename, data):
        batch = self.get(batch_id)
        extra_dir = os.path.join(batch.work_dir, "extra")
        shutil.rmtree(extra_dir, ignore_errors=True)
        batch.extra_path = None
        if filename:
            os.makedirs(extra_dir)
            batch.extra_path = os.path.join(extra_dir, os.path.basename(filename))
            with open(batch.extra_path, "wb") as f:
                f.write(data)

    def result(self, batch, cf):
        for r in batch.results:
            if r["cf"] == cf:
                return r
        raise KeyError("Busta non trovata.")

    # --- sending --------------------------------------------------------
    def _mailer(self):
        s = self.store.get_settings()
        password = self.store.get_password()
        if not (s["sender_email"] and password):
            raise RuntimeError("Email mittente non configurata: vai in Impostazioni.")
        return EmailSender(s["smtp_server"], s["smtp_port"], s["sender_email"], password,
                           security=s["smtp_security"], sender_name=s["sender_name"]), s

    def _compose(self, res, settings, tmp_dir, extra_path):
        subject = render_template(settings["email_subject"], res)
        body = body_to_html(render_template(settings["email_body"], res), settings["protect_pdf"])
        attachment = res["path"]
        if settings["protect_pdf"] and os.path.exists(attachment):
            attachment = protect_pdf(attachment, res["cf"], tmp_dir)
        return subject, body, [attachment] + ([extra_path] if extra_path else [])

    def send_test(self, batch_id, cf=None):
        """Sends one payslip to the sender's own address, subject prefixed with [PROVA]."""
        batch = self.get(batch_id)
        res = self.result(batch, cf) if cf else next((r for r in batch.results), None)
        if res is None:
            raise KeyError("Nessuna busta da provare.")
        mailer, settings = self._mailer()
        tmp_dir = tempfile.mkdtemp()
        try:
            subject, body, attachments = self._compose(res, settings, tmp_dir, batch.extra_path)
            ok = mailer.send_email(settings["sender_email"], f"[PROVA] {subject}", body, attachments)
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        if not ok:
            raise RuntimeError(mailer.last_error)
        return settings["sender_email"]

    def start_send(self, batch_id):
        batch = self.get(batch_id)
        with self._lock:
            if batch.job["running"]:
                raise RuntimeError("Invio già in corso.")
            # Only what has not been delivered yet: a retry never re-sends a delivered payslip
            pending = [r for r in batch.results if r["email"] and r["stato"] != "OK"]
            if not pending:
                raise RuntimeError("Non ci sono buste da inviare.")
            mailer, settings = self._mailer()
            batch.job.update(running=True, done=0, total=len(pending), current="", cancel=False,
                             finished_at=None, message="", failed=False)
        thread = threading.Thread(target=self._run_send, args=(batch, pending, mailer, settings), daemon=True)
        thread.start()
        return batch

    def cancel_send(self, batch_id):
        self.get(batch_id).job["cancel"] = True

    def _log(self, res, status, error=""):
        return self.store.add_history({
            "data": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "destinatario": f"{res['nome']} {res['cognome']}".strip(),
            "email": res["email"],
            "cf": res["cf"],
            "stato": status,
            "periodo": res.get("periodo", "N/D"),
            "tipo": res.get("tipo", "MENSILE"),
            "file": self._rel(res.get("path", "")),
            "errore": error,
        })

    def _run_send(self, batch, pending, mailer, settings):
        tmp_dir = tempfile.mkdtemp()
        entries = {}
        try:
            try:
                mailer.connect()
            except Exception as e:
                # Wrong password / unreachable server would fail every mail (and repeated failed
                # logins can lock the account): stop before sending anything
                message, _ = describe_error(e)
                batch.job["message"] = f"Invio non partito: {message}"
                batch.job["failed"] = True
                return
            for idx, res in enumerate(pending):
                if batch.job["cancel"]:
                    batch.job["message"] = "Invio interrotto: ripremi Invia per continuare."
                    break
                batch.job["current"] = f"{res['nome']} {res['cognome']}".strip() or res["cf"]
                try:
                    subject, body, attachments = self._compose(res, settings, tmp_dir, batch.extra_path)
                    ok = mailer.send_email(res["email"], subject, body, attachments)
                    error = "" if ok else mailer.last_error
                except Exception as e:
                    ok, error = False, f"{type(e).__name__}: {e}"
                res["stato"] = "OK" if ok else "ERRORE"
                res["errore"] = error
                entries[res["cf"]] = self._log(res, "OK" if ok else "ERROR", error)
                batch.job["done"] = idx + 1
                if not ok and mailer.last_fatal:
                    batch.job["message"] = f"Invio interrotto: {error} Le buste non inviate restano da inviare."
                    break
                if idx + 1 < len(pending) and settings["throttle_seconds"]:
                    time.sleep(float(settings["throttle_seconds"]))
        finally:
            mailer.close()
            shutil.rmtree(tmp_dir, ignore_errors=True)
            try:
                if entries:  # nothing attempted -> no report, nothing to archive
                    self._finish(batch, settings, entries)
            except Exception as e:
                batch.job["message"] = f"Invio concluso, ma report/archivio non riusciti: {e}"
            batch.job.update(running=False, current="", finished_at=datetime.now().strftime("%H:%M:%S"))

    def _finish(self, batch, settings, entries):
        now = datetime.now()
        log = [{
            "cf": f"{r['cf']} ({r['nome']} {r['cognome']})",
            "email": r["email"] or "-",
            "status": {"OK": "OK", "ERRORE": "ERRORE", "NO EMAIL": "NO EMAIL"}.get(r["stato"], "NON INVIATA"),
            "timestamp": now.strftime("%H:%M:%S"),
        } for r in batch.results]
        os.makedirs(self.store.output_dir, exist_ok=True)
        report_name = f"Report_Invio_{now.strftime('%Y%m%d_%H%M%S_%f')}.pdf"
        report_path = os.path.join(self.store.output_dir, report_name)
        generate_report(log, report_path)
        batch.report_path = report_path

        if not settings["archive"]:
            return
        # Only delivered payslips are moved; failed ones stay for a retry
        label = batch.results[0]["periodo"] if batch.results else None
        dest = archive_folder(label, self.store.output_dir)
        os.makedirs(dest, exist_ok=True)
        moved = 0
        for r in batch.results:
            if r["stato"] == "OK" and os.path.exists(r["path"]) and os.path.dirname(r["path"]) != dest:
                new_path = _unique_path(os.path.join(dest, os.path.basename(r["path"])))
                shutil.move(r["path"], new_path)
                r["path"] = new_path
                moved += 1
                entry = entries.get(r["cf"])
                if entry:
                    self._update_history_file(entry["id"], new_path)
        batch.report_path = shutil.move(report_path, _unique_path(os.path.join(dest, report_name)))
        batch.job["message"] = batch.job["message"] or \
            f"{moved} buste archiviate in {os.path.relpath(dest, self.store.output_dir)}"

    def _update_history_file(self, entry_id, path):
        with self.store._lock:
            history = self.store.get_history()
            for h in history:
                if h["id"] == entry_id:
                    h["file"] = self._rel(path)
            with open(self.store.history_file, "w", encoding="utf-8") as f:
                json.dump(history, f, indent=2, ensure_ascii=False)

    # --- history --------------------------------------------------------
    def _rel(self, path):
        """History keeps paths relative to the data folder, so moving the folder keeps resend working."""
        if not path:
            return ""
        rel = os.path.relpath(path, self.store.data_dir)
        return path if rel.startswith("..") else rel

    def file_path(self, entry):
        path = entry.get("file") or ""
        return path if not path or os.path.isabs(path) else os.path.join(self.store.data_dir, path)

    def resend(self, entry_id, email=None):
        entry = next((h for h in self.store.get_history() if h["id"] == entry_id), None)
        if entry is None:
            raise KeyError("Voce di storico non trovata.")
        path = self.file_path(entry)
        if not os.path.exists(path):
            raise RuntimeError("Il file della busta non è più disponibile (non era stato archiviato).")
        name = entry.get("destinatario", "").split(" ", 1)
        res = {"cf": entry["cf"], "nome": name[0] if name else "", "cognome": name[1] if len(name) > 1 else "",
               "periodo": entry.get("periodo", ""), "tipo": entry.get("tipo", "MENSILE"),
               "file": os.path.basename(path), "path": path, "email": email or entry.get("email")}
        if not res["email"]:
            raise RuntimeError("Nessuna email per questo dipendente.")
        mailer, settings = self._mailer()
        tmp_dir = tempfile.mkdtemp()
        try:
            subject, body, attachments = self._compose(res, settings, tmp_dir, None)
            ok = mailer.send_email(res["email"], subject, body, attachments)
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        self._log(res, "OK" if ok else "ERROR", "" if ok else mailer.last_error)
        if not ok:
            raise RuntimeError(mailer.last_error)
        return res["email"]


def _unique_path(path):
    """Never overwrite an archived file: add _2, _3... when the name is taken."""
    base, ext = os.path.splitext(path)
    n, candidate = 2, path
    while os.path.exists(candidate):
        candidate = f"{base}_{n}{ext}"
        n += 1
    return candidate
