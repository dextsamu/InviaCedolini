"""HTTP API + static UI for InviaBustePaga. Listens on 127.0.0.1 only (see launcher.py)."""
import os
import secrets
import tempfile
from typing import Optional

from fastapi import Body, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from modules.mailer import SECURITY_MODES, EmailSender
from modules.service import Service
from modules.splitter import DOC_TYPES
from modules.store import Store, merge_employees, parse_employee_file

VERSION = "2.0.0"
MAX_PDF_BYTES = 200 * 1024 * 1024


class SettingsIn(BaseModel):
    email_subject: str = Field(max_length=300)
    email_body: str = Field(max_length=10000)
    smtp_server: str = Field(max_length=255)
    smtp_port: int = Field(ge=1, le=65535)
    smtp_security: str
    sender_email: str = Field(max_length=255)
    sender_name: str = Field(default="", max_length=255)
    protect_pdf: bool = False
    throttle_seconds: float = Field(default=1.0, ge=0, le=60)
    archive: bool = True
    password: Optional[str] = Field(default=None, max_length=500)


class Employee(BaseModel):
    CODICEFISCALE: str = Field(default="", max_length=32)
    EMAIL: str = Field(default="", max_length=255)
    NOME: str = Field(default="", max_length=100)
    COGNOME: str = Field(default="", max_length=100)


class EmployeesIn(BaseModel):
    rows: list[Employee]


def create_app(data_dir, static_dir=None, token=None, allowed_hosts=None):
    store = Store(data_dir)
    service = Service(store)
    token = token or secrets.token_urlsafe(32)
    app = FastAPI(title="InviaBustePaga", version=VERSION, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.store, app.state.service, app.state.token = store, service, token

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

    # --- session / settings ---------------------------------------------
    @app.get("/api/session")
    def session(request: Request):
        # Readable only by same-origin pages: no CORS headers are ever sent
        return {"token": token, "version": VERSION, "doc_types": DOC_TYPES,
                "data_dir": data_dir, "security_modes": list(SECURITY_MODES)}

    @app.get("/api/settings")
    def get_settings():
        return {**store.get_settings(), "has_password": bool(store.get_password())}

    @app.put("/api/settings")
    def put_settings(body: SettingsIn):
        if body.smtp_security not in SECURITY_MODES:
            fail("Modalità di sicurezza non valida")
        data = body.model_dump()
        password = data.pop("password")
        store.update_settings(data, password=password)
        return get_settings()

    @app.post("/api/settings/test-connection")
    def test_connection():
        s = store.get_settings()
        sender = EmailSender(s["smtp_server"], s["smtp_port"], s["sender_email"], store.get_password(),
                             security=s["smtp_security"])
        ok, message = sender.test_connection()
        return {"ok": ok, "message": message}

    # --- employees ------------------------------------------------------
    def with_problems(rows):
        return [{**r, "problems": store.validate_employee(r)} for r in rows]

    @app.get("/api/employees")
    def get_employees():
        return {"rows": with_problems(store.get_employees())}

    @app.put("/api/employees")
    def put_employees(body: EmployeesIn):
        return {"rows": with_problems(store.save_employees([r.model_dump() for r in body.rows]))}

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
        rows = incoming if mode == "replace" else merge_employees(store.get_employees(), incoming)
        return {"rows": with_problems(rows), "imported": len(incoming)}

    # --- batches --------------------------------------------------------
    @app.post("/api/batches")
    async def create_batch(file: UploadFile = File(...), doc_type: str = Form("")):
        data = await file.read()
        if not data.startswith(b"%PDF"):
            fail("Il file caricato non è un PDF.")
        if len(data) > MAX_PDF_BYTES:
            fail("PDF troppo grande (max 200 MB).")
        try:
            batch = service.analyze(data, doc_type if doc_type in DOC_TYPES else None)
        except RuntimeError as e:
            fail(e, 409)
        except Exception as e:
            fail(f"Errore durante l'analisi: {e}")
        return batch.public()

    def batch_or_404(batch_id):
        try:
            return service.get(batch_id)
        except KeyError as e:
            fail(e, 404)

    @app.get("/api/batches/{batch_id}")
    def get_batch(batch_id: str):
        return batch_or_404(batch_id).public()

    @app.post("/api/batches/{batch_id}/extra")
    async def set_extra(batch_id: str, file: Optional[UploadFile] = File(None)):
        batch_or_404(batch_id)
        if file is None:
            service.set_extra(batch_id, None, None)
        else:
            data = await file.read()
            if len(data) > 20 * 1024 * 1024:
                fail("Allegato troppo grande (max 20 MB).")
            service.set_extra(batch_id, file.filename, data)
        return service.get(batch_id).public()

    @app.get("/api/batches/{batch_id}/preview/{cf}")
    def preview(batch_id: str, cf: str, page: int = 0):
        import pypdfium2 as pdfium
        batch = batch_or_404(batch_id)
        try:
            res = service.result(batch, cf)
        except KeyError as e:
            fail(e, 404)
        pdf = pdfium.PdfDocument(res["path"])
        try:
            page = max(0, min(page, len(pdf) - 1))
            bitmap = pdf[page].render(scale=1.6)
            image = bitmap.to_pil()
            bitmap.close()
        finally:
            pdf.close()
        import io
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        return Response(buf.getvalue(), media_type="image/png")

    @app.get("/api/batches/{batch_id}/pdf/{cf}")
    def payslip_pdf(batch_id: str, cf: str):
        batch = batch_or_404(batch_id)
        try:
            res = service.result(batch, cf)
        except KeyError as e:
            fail(e, 404)
        return FileResponse(res["path"], media_type="application/pdf",
                            headers={"Content-Disposition": "inline"})

    @app.post("/api/batches/{batch_id}/test")
    def send_test(batch_id: str, body: dict = Body(default={})):
        batch_or_404(batch_id)
        try:
            to = service.send_test(batch_id, body.get("cf"))
        except (RuntimeError, KeyError) as e:
            fail(e)
        return {"ok": True, "message": f"Mail di prova inviata a {to}"}

    @app.post("/api/batches/{batch_id}/send")
    def send(batch_id: str):
        batch_or_404(batch_id)
        try:
            return service.start_send(batch_id).public()
        except RuntimeError as e:
            fail(e, 409)

    @app.post("/api/batches/{batch_id}/cancel")
    def cancel(batch_id: str):
        batch_or_404(batch_id)
        service.cancel_send(batch_id)
        return service.get(batch_id).public()

    @app.get("/api/batches/{batch_id}/report")
    def report(batch_id: str):
        batch = batch_or_404(batch_id)
        if not (batch.report_path and os.path.exists(batch.report_path)):
            fail("Report non ancora disponibile", 404)
        return FileResponse(batch.report_path, media_type="application/pdf",
                            filename=os.path.basename(batch.report_path))

    # --- history --------------------------------------------------------
    @app.get("/api/history")
    def history():
        rows = store.get_history()
        for h in rows:
            h["file_available"] = bool(h.get("file")) and os.path.exists(service.file_path(h))
            h.pop("file", None)
        return {"rows": list(reversed(rows))}

    @app.post("/api/history/{entry_id}/resend")
    def resend(entry_id: str, body: dict = Body(default={})):
        try:
            to = service.resend(entry_id, body.get("email") or None)
        except KeyError as e:
            fail(e, 404)
        except RuntimeError as e:
            fail(e)
        return {"ok": True, "message": f"Busta reinviata a {to}"}

    @app.delete("/api/history")
    def clear_history():
        store.clear_history()
        return {"ok": True}

    @app.post("/api/open-output")
    def open_output():
        os.makedirs(store.output_dir, exist_ok=True)
        if hasattr(os, "startfile"):
            os.startfile(store.output_dir)  # noqa: S606 - local desktop app, fixed path
        return {"ok": True}

    # --- static UI ------------------------------------------------------
    if static_dir and os.path.isdir(static_dir):
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="ui")

    return app
