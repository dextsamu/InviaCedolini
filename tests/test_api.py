import io
import json
import smtplib
import time

import keyring
import openpyxl
import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from modules import mailer as mailer_mod
from modules.splitter import find_cfs
from server import create_app
from tests.test_core import BIANCHI, EMPLOYER, OMOCODE, ROSSI, header, make_pdf


class FakeSMTP:
    """Stands in for smtplib.SMTP / SMTP_SSL and records what would be sent."""
    instances = []
    fail_for = set()

    def __init__(self, host, port, timeout=None, context=None):
        self.host, self.port, self.tls, self.sent = host, port, False, []
        self.ssl = context is not None and type(self).__name__ == "FakeSSL"
        FakeSMTP.instances.append(self)

    def starttls(self, context=None):
        self.tls = True

    def ehlo(self):
        pass

    def auth(self, mechanism, authobject, initial_response_ok=True):
        self.xoauth = (mechanism, authobject())

    def login(self, user, password):
        if password != "pw":
            raise smtplib.SMTPAuthenticationError(535, b"bad")

    def send_message(self, msg):
        if msg["To"] in FakeSMTP.fail_for:
            FakeSMTP.fail_for.discard(msg["To"])
            raise smtplib.SMTPRecipientsRefused({msg["To"]: (550, b"no")})
        self.sent.append(msg)

    def quit(self):
        pass


class FakeSSL(FakeSMTP):
    pass


def all_sent():
    return [m for s in FakeSMTP.instances for m in s.sent]


def attachment_cfs(msg):
    for part in msg.walk():
        if part.get_filename() and part.get_filename().endswith(".pdf"):
            reader = PdfReader(io.BytesIO(part.get_payload(decode=True)))
            if reader.is_encrypted:
                return "ENCRYPTED", reader
            return set().union(*(set(find_cfs(p.extract_text())) for p in reader.pages)) - {EMPLOYER}, reader
    return None, None


@pytest.fixture
def client(tmp_path, monkeypatch):
    vault = {}
    monkeypatch.setattr(keyring, "set_password", lambda s, u, p: vault.__setitem__((s, u), p))
    monkeypatch.setattr(keyring, "get_password", lambda s, u: vault.get((s, u)))
    monkeypatch.setattr(mailer_mod.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(mailer_mod.smtplib, "SMTP_SSL", FakeSSL)
    FakeSMTP.instances, FakeSMTP.fail_for = [], set()
    (tmp_path / "dipendenti.csv").write_text(
        "CODICEFISCALE,EMAIL,NOME,COGNOME\n"
        f"{ROSSI},rossi@example.com,Mario,Rossi\n"
        f"{BIANCHI},bianchi@example.com,Luigia,Bianchi & C\n"
        f"{OMOCODE},verdi@example.com,Giuseppe,Verdi\n", encoding="utf-8")
    app = create_app(str(tmp_path), allowed_hosts={"testserver"})
    c = TestClient(app)
    c.headers["X-App-Token"] = c.get("/api/session").json()["token"]
    c.data_dir = tmp_path
    c.vault = vault
    return c


def configure(c, **extra):
    s = c.get("/api/settings").json()
    s.pop("has_password")
    s.update(sender_email="me@example.com", password="pw", throttle_seconds=0, **extra)
    r = c.put("/api/settings", json=s)
    assert r.status_code == 200, r.text
    return r.json()


def upload(c, tmp_path, pages, doc_type=""):
    pdf = tmp_path / "in.pdf"
    make_pdf(pdf, pages)
    r = c.post("/api/batches", files={"file": ("b.pdf", pdf.read_bytes(), "application/pdf")},
               data={"doc_type": doc_type})
    assert r.status_code == 200, r.text
    return r.json()


def wait_job(c, batch_id):
    for _ in range(200):
        b = c.get(f"/api/batches/{batch_id}").json()
        if not b["job"]["running"]:
            return b
        time.sleep(0.05)
    raise AssertionError("send job did not finish")


def test_security_guards(tmp_path):
    app = create_app(str(tmp_path), allowed_hosts={"127.0.0.1"})
    c = TestClient(app, base_url="http://127.0.0.1")
    assert c.get("/api/settings").status_code == 401
    assert c.get("/api/settings", params={"t": "wrong"}).status_code == 401
    token = c.get("/api/session").json()["token"]
    assert c.get("/api/settings", headers={"X-App-Token": token}).status_code == 200
    evil = TestClient(app, base_url="http://evil.example")
    assert evil.get("/api/session").status_code == 403  # DNS rebinding


def test_password_never_returned_and_kept(client):
    s = configure(client)
    assert "password" not in s and s["has_password"]
    s.pop("has_password")
    client.put("/api/settings", json={**s, "password": ""})
    assert client.vault[("InviaBustePaga", "me@example.com")] == "pw"


def test_full_flow_retry_archive_resend(client, tmp_path):
    configure(client)
    b = upload(client, tmp_path, [header(ROSSI), header(BIANCHI), header(OMOCODE)])
    assert [r["cf"] for r in b["results"]] == [ROSSI, BIANCHI, OMOCODE]
    assert "path" not in b["results"][0]

    assert client.get(f"/api/batches/{b['id']}/preview/{ROSSI}", params={"page": 0}).headers["content-type"] == "image/png"

    r = client.post(f"/api/batches/{b['id']}/test", json={"cf": ROSSI})
    assert r.status_code == 200, r.text
    assert all_sent()[0]["Subject"] == "[PROVA] Busta Paga GENNAIO 2025" and all_sent()[0]["To"] == "me@example.com"

    FakeSMTP.fail_for = {"bianchi@example.com"}
    assert client.post(f"/api/batches/{b['id']}/send").status_code == 200
    b = wait_job(client, b["id"])
    status = {r["cf"]: r["stato"] for r in b["results"]}
    assert status == {ROSSI: "OK", BIANCHI: "ERRORE", OMOCODE: "OK"}
    # one SMTP connection for the whole batch (+1 for the test mail)
    assert len(FakeSMTP.instances) == 2

    client.post(f"/api/batches/{b['id']}/send")
    b = wait_job(client, b["id"])
    assert all(r["stato"] == "OK" for r in b["results"])
    real = [m for m in all_sent() if not m["Subject"].startswith("[PROVA]")]
    assert [m["To"] for m in real] == ["rossi@example.com", "verdi@example.com", "bianchi@example.com"]
    for m, cf in zip(real, [ROSSI, OMOCODE, BIANCHI]):
        assert attachment_cfs(m)[0] == {cf}
    assert "Bianchi &amp; C" in real[2].get_payload()[0].get_payload(decode=True).decode()

    archive = tmp_path / "aziende" / "principale" / "output" / "Archivio" / "2025" / "Gennaio"
    assert len(list(archive.glob("Busta_*.pdf"))) == 3
    assert client.get(f"/api/batches/{b['id']}/report").headers["content-type"] == "application/pdf"

    hist = client.get("/api/history").json()["rows"]
    assert [h["stato"] for h in reversed(hist)] == ["OK", "ERROR", "OK", "OK"]
    ok_rossi = next(h for h in hist if h["cf"] == ROSSI and h["stato"] == "OK")
    assert ok_rossi["file_available"]
    r = client.post(f"/api/history/{ok_rossi['id']}/resend", json={"email": "nuova@example.com"})
    assert r.status_code == 200, r.text
    assert all_sent()[-1]["To"] == "nuova@example.com" and attachment_cfs(all_sent()[-1])[0] == {ROSSI}


def test_protected_pdf_and_starttls(client, tmp_path):
    configure(client, protect_pdf=True, smtp_port=587, smtp_security="auto")
    b = upload(client, tmp_path, [header(ROSSI)])
    client.post(f"/api/batches/{b['id']}/send")
    wait_job(client, b["id"])
    conn = FakeSMTP.instances[-1]
    assert type(conn) is FakeSMTP and conn.tls  # 587 -> STARTTLS
    kind, reader = attachment_cfs(conn.sent[0])
    assert kind == "ENCRYPTED" and reader.decrypt(ROSSI)
    assert ROSSI in reader.pages[0].extract_text()
    assert "codice fiscale" in conn.sent[0].get_payload()[0].get_payload(decode=True).decode()


def test_extra_attachment_keeps_name(client, tmp_path):
    configure(client)
    b = upload(client, tmp_path, [header(ROSSI)])
    client.post(f"/api/batches/{b['id']}/extra", files={"file": ("Circolare ferie.pdf", b"%PDF-1.4 x", "application/pdf")})
    client.post(f"/api/batches/{b['id']}/send")
    wait_job(client, b["id"])
    names = [p.get_filename() for p in all_sent()[0].walk() if p.get_filename()]
    assert "Circolare ferie.pdf" in names


def test_thirteenth_override_and_no_overwrite(client, tmp_path):
    configure(client)
    b = upload(client, tmp_path, [header(ROSSI)], doc_type="TREDICESIMA")
    assert b["doc_type"] == "TREDICESIMA" and b["results"][0]["periodo"] == "TREDICESIMA 2025"
    client.post(f"/api/batches/{b['id']}/send")
    wait_job(client, b["id"])
    assert all_sent()[0]["Subject"] == "Busta Paga TREDICESIMA 2025"
    assert (tmp_path / "aziende" / "principale" / "output" / "Archivio" / "2025" / "Tredicesima").is_dir()


def test_bad_auth_error_reported(client, tmp_path):
    s = configure(client)
    s.pop("has_password")
    client.put("/api/settings", json={**s, "password": "wrong"})
    b = upload(client, tmp_path, [header(ROSSI)])
    client.post(f"/api/batches/{b['id']}/send")
    b = wait_job(client, b["id"])
    # Stops before sending: no per-mail login retries that could lock the account
    assert b["job"]["failed"] and "Autenticazione" in b["job"]["message"]
    assert b["results"][0]["stato"] == "" and not all_sent()
    assert client.get("/api/history").json()["rows"] == []
    assert "Autenticazione" in client.post("/api/settings/test-connection").json()["message"]


def test_unreachable_server_message(client, tmp_path, monkeypatch):
    configure(client)

    def refuse(*a, **k):
        raise ConnectionRefusedError(10061, "refused")
    monkeypatch.setattr(mailer_mod.smtplib, "SMTP_SSL", refuse)
    r = client.post("/api/settings/test-connection").json()
    assert not r["ok"] and "non raggiungibile" in r["message"]


def test_rejects_non_pdf(client):
    r = client.post("/api/batches", files={"file": ("x.pdf", b"hello", "application/pdf")})
    assert r.status_code == 400


def test_employee_import_excel(client, tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Cognome", "Nome", "Codice Fiscale", "E-mail"])
    ws.append(["Rossi", "Mario", ROSSI.lower(), "mario.nuovo@example.com"])
    ws.append(["Neri", "Anna", "XXXXXX00X00X000X", "anna@"])
    buf = io.BytesIO()
    wb.save(buf)
    r = client.post("/api/employees/import", files={"file": ("a.xlsx", buf.getvalue())}, data={"mode": "merge"})
    assert r.status_code == 200, r.text
    rows = {x["CODICEFISCALE"]: x for x in r.json()["rows"]}
    assert rows[ROSSI]["EMAIL"] == "mario.nuovo@example.com" and len(rows) == 4
    assert set(rows["XXXXXX00X00X000X"]["problems"]) == {"Codice fiscale non valido", "Email non valida"}
    # not saved until PUT
    assert len(client.get("/api/employees").json()["rows"]) == 3
    client.put("/api/employees", json={"rows": [{k: v for k, v in x.items() if k != "problems"} for x in rows.values()]})
    assert len(client.get("/api/employees").json()["rows"]) == 4


def test_legacy_env_migrated(tmp_path, monkeypatch):
    vault = {}
    monkeypatch.setattr(keyring, "set_password", lambda s, u, p: vault.__setitem__((s, u), p))
    monkeypatch.setattr(keyring, "get_password", lambda s, u: vault.get((s, u)))
    (tmp_path / ".env").write_text("SMTP_SERVER=smtps.aruba.it\nSMTP_PORT=465\nSENDER_EMAIL=a@b.it\nSENDER_PASSWORD=secret\n")
    c = TestClient(create_app(str(tmp_path)))
    c.headers["X-App-Token"] = c.get("/api/session").json()["token"]
    s = c.get("/api/settings").json()
    assert s["smtp_server"] == "smtps.aruba.it" and s["sender_email"] == "a@b.it" and s["has_password"]
    assert not (tmp_path / ".env").exists() and not (tmp_path / "aziende" / "principale" / ".env").exists()
    assert "secret" not in (tmp_path / "aziende" / "principale" / ".env.migrato").read_text()
    assert "secret" not in json.dumps(json.loads((tmp_path / "aziende" / "principale" / "settings.json").read_text()))
