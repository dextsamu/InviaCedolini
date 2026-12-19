"""HTTP API + static UI for InviaCedolini. Listens on 127.0.0.1 only (see launcher.py)."""
import base64
import io
import os
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from datetime import datetime
from typing import Literal, Optional

from fastapi import Body, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from modules import emailstyle, oauth_ms, signature, support, updater
from modules.branding import APP_NAME
from modules.companies import CompanyManager
from modules.mailer import SECURITY_MODES, EmailSender
from modules.scheduler import Scheduler
from modules.splitter import DOC_TYPES
from modules.store import merge_employees, parse_employee_file

VERSION = "2.5.0"
MAX_PDF_BYTES = 200 * 1024 * 1024


class SettingsIn(BaseModel):
    """Partial update: only the fields sent are changed."""
    email_subject: Optional[str] = Field(default=None, max_length=300)
    email_body: Optional[str] = Field(default=None, max_length=10000)
    doc_subject: Optional[str] = Field(default=None, max_length=300)
    doc_body: Optional[str] = Field(default=None, max_length=10000)
    smtp_server: Optional[str] = Field(default=None, max_length=255)
    smtp_port: Optional[int] = Field(default=None, ge=1, le=65535)
    smtp_security: Optional[Literal["auto", "ssl", "starttls"]] = None
    smtp_auth: Optional[Literal["password", "oauth_microsoft"]] = None
    ms_client_id: Optional[str] = Field(default=None, max_length=100, pattern=r"^[0-9a-fA-F-]*$")
    ms_tenant: Optional[str] = Field(default=None, max_length=100, pattern=r"^[\w.-]*$")
    sender_email: Optional[str] = Field(default=None, max_length=255)
    sender_name: Optional[str] = Field(default=None, max_length=255)
    protect_pdf: Optional[bool] = None
    throttle_seconds: Optional[float] = Field(default=None, ge=0, le=60)
    archive: Optional[bool] = None
    email_style: Optional[Literal["html", "text"]] = None
    brand_color: Optional[str] = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    email_footer: Optional[str] = Field(default=None, max_length=2000)
    retention_months: Optional[int] = Field(default=None, ge=0, le=240)
    password: Optional[str] = Field(default=None, max_length=500)


class Employee(BaseModel):
    CODICEFISCALE: str = Field(default="", max_length=32)
    EMAIL: str = Field(default="", max_length=255)
    NOME: str = Field(default="", max_length=100)
    COGNOME: str = Field(default="", max_length=100)


class EmployeesIn(BaseModel):
    rows: list[Employee]


class BatchEmployee(BaseModel):
    cf: str = Field(max_length=32)
    email: str = Field(max_length=255)
    nome: str = Field(default="", max_length=100)
    cognome: str = Field(default="", max_length=100)


class BatchEmployeesIn(BaseModel):
    rows: list[BatchEmployee] = Field(min_length=1, max_length=5000)


class CompanyIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class OutlookSignatureIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class ScheduleIn(BaseModel):
    when: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?$")


def create_app(data_dir, static_dir=None, token=None, allowed_hosts=None, registrar=None, installed=False,
               update_repo=None):
    companies = CompanyManager(data_dir)
    token = token or secrets.token_urlsafe(32)
    oauth_state = {}  # company id -> {"status", "message"}
    update_state = {"info": None}
    app = FastAPI(title=APP_NAME, version=VERSION, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.companies, app.state.token = companies, token

    def service():
        return companies.service()

    def store():
        return companies.service().store

    def scheduler():
        return Scheduler(service(), registrar)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        # Host check defeats DNS rebinding; the token (header, or ?t= for <img>/downloads)
        # stops other websites open in the browser from driving the local API.
        host = (request.headers.get("host") or "").split(":")[0]
        if allowed_hosts is not None and host not in allowed_hosts:
            return JSONResponse({"detail": "Host non consentito"}, status_code=403)
        path = request.url.path
        if path.startswith("/api/") and path != "/api/session":
            supplied = request.headers.get("x-app-token") or request.query_params.get("t") or ""
            if not secrets.compare_digest(supplied, token):
                return JSONResponse({"detail": "Token non valido"}, status_code=401)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = response.headers.get("Cache-Control", "no-store")
        return response

    def fail(e, status=400):
        raise HTTPException(status_code=status, detail=str(e))

    # --- session / companies --------------------------------------------
    @app.get("/api/session")
    def session(request: Request):
        # Readable only by same-origin pages: no CORS headers are ever sent
        active = next(c for c in companies.list() if c["active"])
        return {"token": token, "app_name": APP_NAME, "version": VERSION, "doc_types": DOC_TYPES, "data_dir": data_dir,
                "security_modes": list(SECURITY_MODES), "installed": installed, "company": active}

    @app.get("/api/companies")
    def list_companies():
        return {"rows": companies.list()}

    @app.post("/api/companies")
    def create_company(body: CompanyIn):
        try:
            cid = companies.create(body.name)
        except ValueError as e:
            fail(e)
        return {"id": cid, "rows": companies.list()}

    @app.put("/api/companies/{cid}")
    def rename_company(cid: str, body: CompanyIn):
        try:
            companies.rename(cid, body.name)
        except KeyError as e:
            fail(e, 404)
        except ValueError as e:
            fail(e)
        return {"rows": companies.list()}

    @app.post("/api/companies/{cid}/activate")
    def activate_company(cid: str):
        try:
            companies.activate(cid)
        except KeyError as e:
            fail(e, 404)
        except RuntimeError as e:
            fail(e, 409)
        return {"rows": companies.list()}

    @app.delete("/api/companies/{cid}")
    def delete_company(cid: str):
        try:
            companies.delete(cid)
        except KeyError as e:
            fail(e, 404)
        except RuntimeError as e:
            fail(e, 409)
        return {"rows": companies.list()}

    # --- settings -------------------------------------------------------
    @app.get("/api/settings")
    def get_settings():
        s = store().get_settings()
        return {**s, "has_password": bool(store().get_password()),
                "ms_connected": oauth_ms.is_connected(s["sender_email"]),
                "has_logo": bool(emailstyle.logo_path(store().company_dir))}

    @app.put("/api/settings")
    def put_settings(body: SettingsIn):
        data = body.model_dump(exclude_unset=True, exclude_none=True)
        password = data.pop("password", None)
        try:
            store().update_settings(data, password=password)
        except RuntimeError as e:
            fail(e)
        return get_settings()

    @app.post("/api/settings/test-connection")
    def test_connection():
        try:
            sender, _ = service()._mailer()
        except RuntimeError as e:
            return {"ok": False, "message": str(e)}
        ok, message = sender.test_connection()
        return {"ok": ok, "message": message}

    # --- Microsoft 365 sign-in ------------------------------------------
    @app.post("/api/oauth/microsoft/start")
    def oauth_start():
        s = store().get_settings()
        if not s["sender_email"]:
            fail("Inserisci e salva prima l'email mittente.")
        try:
            flow = oauth_ms.start_device_flow(s["ms_client_id"], s["ms_tenant"])
        except oauth_ms.OAuthError as e:
            fail(e)
        cid = service().company_id
        oauth_state[cid] = {"status": "pending", "message": ""}

        def poll():
            while time.time() < flow["expires_at"]:
                time.sleep(flow["interval"])
                try:
                    tokens = oauth_ms.poll_device_flow(s["ms_client_id"], s["ms_tenant"], flow["device_code"])
                except oauth_ms.OAuthError as e:
                    oauth_state[cid] = {"status": "error", "message": str(e)}
                    return
                if tokens:
                    try:
                        oauth_ms.save_refresh_token(s["sender_email"], tokens)
                    except RuntimeError as e:
                        oauth_state[cid] = {"status": "error", "message": str(e)}
                        return
                    oauth_state[cid] = {"status": "connected", "message": "Account Microsoft collegato."}
                    return
            oauth_state[cid] = {"status": "error", "message": "Il codice è scaduto: ripeti l'accesso."}

        threading.Thread(target=poll, daemon=True).start()
        return {"user_code": flow["user_code"], "verification_uri": flow["verification_uri"],
                "expires_in": int(flow["expires_at"] - time.time())}

    @app.get("/api/oauth/microsoft/status")
    def oauth_status():
        s = store().get_settings()
        state = oauth_state.get(service().company_id, {"status": "idle", "message": ""})
        return {**state, "connected": oauth_ms.is_connected(s["sender_email"])}

    @app.post("/api/oauth/microsoft/disconnect")
    def oauth_disconnect():
        oauth_ms.disconnect(store().get_settings()["sender_email"])
        oauth_state.pop(service().company_id, None)
        return {"ok": True}

    # --- branding -------------------------------------------------------
    @app.get("/api/logo")
    def get_logo():
        path = emailstyle.logo_path(store().company_dir)
        if not path:
            fail("Nessun logo", 404)
        return FileResponse(path, media_type="image/png")

    @app.post("/api/logo")
    async def put_logo(file: UploadFile = File(...)):
        data = await file.read()
        if len(data) > 5 * 1024 * 1024:
            fail("Immagine troppo grande (max 5 MB).")
        fd, tmp = tempfile.mkstemp()
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            emailstyle.save_logo(tmp, os.path.join(store().company_dir, "logo.png"))
        except Exception:
            fail("Immagine non valida: usa PNG o JPG.")
        finally:
            os.remove(tmp)
        return get_settings()

    @app.delete("/api/logo")
    def delete_logo():
        path = emailstyle.logo_path(store().company_dir)
        if path:
            os.remove(path)
        return get_settings()

    # --- signature --------------------------------------------------------
    def signature_state():
        html_sig, _ = signature.load(store().company_dir, data_uri=True)
        return {"has_signature": bool(html_sig), "html": html_sig, "outlook": signature.outlook_signatures()}

    @app.get("/api/signature")
    def get_signature():
        return signature_state()

    @app.post("/api/signature")
    async def put_signature(file: UploadFile = File(...)):
        data = await file.read(2 * 1024 * 1024 + 1)
        try:
            signature.save(store().company_dir, data, file.filename or "")
        except ValueError as e:
            fail(str(e))
        return signature_state()

    @app.post("/api/signature/outlook")
    def import_outlook_signature(body: OutlookSignatureIn):
        try:
            signature.import_outlook(store().company_dir, body.name)
        except ValueError as e:
            fail(str(e))
        return signature_state()

    @app.delete("/api/signature")
    def delete_signature():
        signature.delete(store().company_dir)
        return signature_state()

    @app.get("/api/email-preview")
    def email_preview(batch_id: str = "", cf: str = "", doc_type: str = ""):
        """Rendered email for the preview pane; the logo is inlined as data: URI."""
        sample = {"cf": "RSSMRA80A01H501U", "nome": "Mario", "cognome": "Rossi", "periodo": "GENNAIO 2025",
                  "tipo": "DOCUMENTO" if doc_type == "DOCUMENTO" else "MENSILE", "file": "Busta_esempio.pdf",
                  "path": ""}
        if doc_type == "DOCUMENTO":
            sample["periodo"] = "Comunicazione ferie"
        res = sample
        if batch_id:
            try:
                batch = service().get(batch_id)
                res = service().result(batch, cf) if cf else batch.results[0]
            except (KeyError, IndexError):
                pass
        logo = emailstyle.logo_path(store().company_dir)
        logo_src = ("data:image/png;base64," + base64.b64encode(open(logo, "rb").read()).decode()) if logo else None
        subject, html_body, _, _ = service().compose(res, store().get_settings(), None, None, logo_src=logo_src, preview=True)
        return {"subject": subject, "html": html_body}

    # --- GDPR retention -------------------------------------------------
    @app.post("/api/retention/run")
    def run_retention():
        entries, files = store().apply_retention()
        return {"entries": entries, "files": files}

    # --- employees ------------------------------------------------------
    def with_problems(rows):
        return [{**r, "problems": store().validate_employee(r)} for r in rows]

    @app.get("/api/employees")
    def get_employees():
        return {"rows": with_problems(store().get_employees())}

    @app.put("/api/employees")
    def put_employees(body: EmployeesIn):
        return {"rows": with_problems(store().save_employees([r.model_dump() for r in body.rows]))}

    @app.post("/api/employees/import")
    async def import_employees(file: UploadFile = File(...), mode: str = Form("merge")):
        suffix = os.path.splitext(file.filename or "")[1].lower()
        if suffix not in (".xlsx", ".xlsm", ".xls", ".csv", ".txt"):
            fail("Formato non supportato: usa Excel (.xlsx) o CSV.")
        fd, tmp = tempfile.mkstemp(suffix=suffix)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(await file.read())
            incoming = parse_employee_file(tmp)
        except ValueError as e:
            fail(e)
        except Exception as e:
            fail(f"File non leggibile: {e}")
        finally:
            os.remove(tmp)
        rows = incoming if mode == "replace" else merge_employees(store().get_employees(), incoming)
        return {"rows": with_problems(rows), "imported": len(incoming)}

    # --- batches --------------------------------------------------------
    @app.post("/api/batches")
    async def create_batch(file: UploadFile = File(...), doc_type: str = Form(""), doc_label: str = Form("")):
        data = await file.read()
        if not data.startswith(b"%PDF"):
            fail("Il file caricato non è un PDF.")
        if len(data) > MAX_PDF_BYTES:
            fail("PDF troppo grande (max 200 MB).")
        try:
            batch = service().analyze(data, doc_type if doc_type in DOC_TYPES else None, doc_label[:80])
        except RuntimeError as e:
            fail(e, 409)
        except ValueError as e:
            fail(e)
        except Exception as e:
            fail(f"Errore durante l'analisi: {e}")
        return batch.public()

    def batch_or_404(batch_id):
        try:
            return service().get(batch_id)
        except KeyError as e:
            fail(e, 404)

    def result_or_404(batch, cf):
        try:
            return service().result(batch, cf)
        except KeyError as e:
            fail(e, 404)

    @app.get("/api/batches/{batch_id}")
    def get_batch(batch_id: str):
        return batch_or_404(batch_id).public()

    @app.post("/api/batches/{batch_id}/extra")
    async def set_extra(batch_id: str, file: Optional[UploadFile] = File(None)):
        batch_or_404(batch_id)
        if file is None:
            service().set_extra(batch_id, None, None)
        else:
            data = await file.read()
            if len(data) > 20 * 1024 * 1024:
                fail("Allegato troppo grande (max 20 MB).")
            service().set_extra(batch_id, file.filename, data)
        return service().get(batch_id).public()

    @app.post("/api/batches/{batch_id}/employees")
    def add_batch_employees(batch_id: str, body: BatchEmployeesIn):
        batch_or_404(batch_id)
        try:
            return service().add_employees(batch_id, [r.model_dump() for r in body.rows]).public()
        except KeyError as e:
            fail(e, 404)
        except RuntimeError as e:
            fail(e, 409)
        except ValueError as e:
            fail(e)

    @app.get("/api/batches/{batch_id}/preview/{cf}")
    def preview(batch_id: str, cf: str, page: int = 0):
        import pypdfium2 as pdfium
        res = result_or_404(batch_or_404(batch_id), cf)
        pdf = pdfium.PdfDocument(res["path"])
        try:
            page = max(0, min(page, len(pdf) - 1))
            bitmap = pdf[page].render(scale=1.6)
            image = bitmap.to_pil()
            bitmap.close()
        finally:
            pdf.close()
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        return Response(buf.getvalue(), media_type="image/png")

    @app.get("/api/batches/{batch_id}/pdf/{cf}")
    def payslip_pdf(batch_id: str, cf: str):
        res = result_or_404(batch_or_404(batch_id), cf)
        return FileResponse(res["path"], media_type="application/pdf", headers={"Content-Disposition": "inline"})

    @app.post("/api/batches/{batch_id}/test")
    def send_test(batch_id: str, body: dict = Body(default={})):
        batch_or_404(batch_id)
        try:
            to = service().send_test(batch_id, body.get("cf"))
        except (RuntimeError, KeyError) as e:
            fail(e)
        return {"ok": True, "message": f"Mail di prova inviata a {to}"}

    @app.post("/api/batches/{batch_id}/send")
    def send(batch_id: str):
        batch_or_404(batch_id)
        try:
            return service().start_send(batch_id).public()
        except RuntimeError as e:
            fail(e, 409)

    @app.post("/api/batches/{batch_id}/cancel")
    def cancel(batch_id: str):
        batch_or_404(batch_id)
        service().cancel_send(batch_id)
        return service().get(batch_id).public()

    @app.get("/api/batches/{batch_id}/report")
    def report(batch_id: str):
        batch = batch_or_404(batch_id)
        if not (batch.report_path and os.path.exists(batch.report_path)):
            fail("Report non ancora disponibile", 404)
        return FileResponse(batch.report_path, media_type="application/pdf",
                            filename=os.path.basename(batch.report_path))

    # --- scheduled sends ------------------------------------------------
    @app.post("/api/batches/{batch_id}/schedule")
    def schedule(batch_id: str, body: ScheduleIn):
        batch = batch_or_404(batch_id)
        when = datetime.fromisoformat(body.when)
        try:
            return scheduler().schedule(batch, when)
        except (ValueError, RuntimeError) as e:
            fail(e)

    @app.get("/api/scheduled")
    def list_scheduled():
        return {"rows": scheduler().list()}

    @app.delete("/api/scheduled/{sid}")
    def cancel_scheduled(sid: str):
        if not sid.isalnum():
            fail("Identificativo non valido")
        try:
            scheduler().cancel(sid)
        except FileNotFoundError:
            fail("Invio programmato non trovato", 404)
        except RuntimeError as e:
            fail(e, 409)
        return {"rows": scheduler().list()}

    # --- history --------------------------------------------------------
    @app.get("/api/history")
    def history():
        rows = store().get_history()
        for h in rows:
            h["file_available"] = bool(h.get("file")) and os.path.exists(service().file_path(h))
            h.pop("file", None)
        return {"rows": list(reversed(rows))}

    @app.post("/api/history/check-bounces")
    def check_bounces():
        try:
            return {"bounced": service().check_bounces()}
        except RuntimeError as e:
            fail(e)

    @app.post("/api/history/{entry_id}/resend")
    def resend(entry_id: str, body: dict = Body(default={})):
        try:
            to = service().resend(entry_id, body.get("email") or None)
        except KeyError as e:
            fail(e, 404)
        except RuntimeError as e:
            fail(e)
        return {"ok": True, "message": f"Documento reinviato a {to}"}

    @app.delete("/api/history")
    def clear_history():
        store().clear_history()
        return {"ok": True}

    @app.post("/api/open-output")
    def open_output():
        os.makedirs(store().output_dir, exist_ok=True)
        if hasattr(os, "startfile"):
            os.startfile(store().output_dir)  # noqa: S606 - local desktop app, fixed path
        elif shutil.which("xdg-open"):
            subprocess.Popen(["xdg-open", store().output_dir],  # noqa: S603 - fixed program and path
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"ok": True}

    # --- support --------------------------------------------------------
    @app.get("/api/diagnostics")
    def get_diagnostics():
        return {"text": support.diagnostics(data_dir, VERSION, installed, companies.list(), store())}

    @app.get("/api/backup")
    def export_backup():
        name = f"{APP_NAME}-impostazioni-{service().company_id}-{datetime.now():%Y%m%d}.zip"
        return Response(support.export_backup(store(), VERSION), media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.post("/api/backup")
    async def import_backup(file: UploadFile = File(...)):
        if companies.is_busy():
            fail("Un invio è in corso: attendi la fine.", 409)
        try:
            restored = support.import_backup(store(), await file.read())
        except ValueError as e:
            fail(e)
        return {"restored": restored}

    # --- updates --------------------------------------------------------
    repo = updater.UPDATE_REPO if update_repo is None else update_repo

    @app.get("/api/update/check")
    def update_check():
        info = updater.check(VERSION, repo)
        update_state["info"] = info
        return {k: v for k, v in info.items() if k != "assets"}

    @app.post("/api/update/apply")
    def update_apply():
        info = update_state["info"]
        if not (info and info.get("available")):
            fail("Nessun aggiornamento disponibile.")
        if companies.is_busy():
            fail("Un invio è in corso: aggiorna al termine.", 409)
        try:
            path = updater.download_update(info, installed)
            updater.apply_update(path, installed)
        except Exception as e:
            fail(f"Aggiornamento non riuscito: {e}")
        # Exit shortly so the updater can replace the exe
        threading.Timer(1.5, lambda: os._exit(0)).start()
        return {"ok": True, "message": "Aggiornamento in corso: il programma si riaprirà da solo."}

    # --- static UI ------------------------------------------------------
    if static_dir and os.path.isdir(static_dir):
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="ui")

    return app
