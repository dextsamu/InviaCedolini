import hashlib
import io
import json
import os
import zipfile
from datetime import datetime, timedelta

import keyring
import pytest
from PIL import Image

from modules import oauth_ms, updater
from modules.scheduler import Scheduler
from tests.test_api import FakeSMTP, all_sent, attachment_cfs, client, configure, upload, wait_job  # noqa: F401
from tests.test_core import BIANCHI, ROSSI, header


# --- companies ---------------------------------------------------------------
def test_companies_are_isolated(client, tmp_path):
    configure(client)
    assert len(client.get("/api/employees").json()["rows"]) == 3
    cid = client.post("/api/companies", json={"name": "Seconda S.r.l."}).json()["id"]
    assert client.post(f"/api/companies/{cid}/activate").status_code == 200
    assert client.get("/api/session").json()["company"]["name"] == "Seconda S.r.l."
    assert client.get("/api/employees").json()["rows"] == []
    assert client.get("/api/settings").json()["sender_email"] == ""
    # active company cannot be deleted; others are moved aside, not destroyed
    assert client.delete(f"/api/companies/{cid}").status_code == 409
    client.post("/api/companies/principale/activate")
    assert client.delete(f"/api/companies/{cid}").status_code == 200
    assert any(n.startswith(cid) for n in os.listdir(tmp_path / "aziende" / "_eliminate"))


def test_cannot_switch_company_while_sending(client, tmp_path, monkeypatch):
    configure(client)
    b = upload(client, tmp_path, [header(ROSSI)])
    batch = client.app.state.companies.service().get(b["id"])
    batch.job["running"] = True
    cid = client.post("/api/companies", json={"name": "Altra"}).json()["id"]
    assert client.post(f"/api/companies/{cid}/activate").status_code == 409
    batch.job["running"] = False


# --- generic documents & branded email --------------------------------------
def test_generic_document_with_logo(client, tmp_path):
    configure(client, brand_color="#aa0000", email_footer="Ufficio personale\nTel. 000")
    img = io.BytesIO()
    Image.new("RGB", (1200, 300), "red").save(img, format="PNG")
    assert client.post("/api/logo", files={"file": ("logo.png", img.getvalue())}).json()["has_logo"]

    pdf = tmp_path / "doc.pdf"
    from tests.test_core import make_pdf
    make_pdf(pdf, [[f"C.F. {ROSSI}", "Comunicazione ferie"]])
    r = client.post("/api/batches", files={"file": ("d.pdf", pdf.read_bytes())},
                    data={"doc_type": "DOCUMENTO", "doc_label": "Comunicazione ferie"})
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["results"][0]["file"].startswith("Comunicazione_ferie_")

    preview = client.get("/api/email-preview", params={"batch_id": b["id"]}).json()
    assert preview["subject"] == "Comunicazione ferie" and "data:image/png;base64," in preview["html"]

    client.post(f"/api/batches/{b['id']}/send")
    wait_job(client, b["id"])
    msg = all_sent()[0]
    assert msg["Subject"] == "Comunicazione ferie"
    parts = list(msg.walk())
    assert any(p.get("Content-ID") == "<logo-azienda>" for p in parts)
    html = next(p for p in parts if p.get_content_type() == "text/html").get_payload(decode=True).decode()
    assert "cid:logo-azienda" in html and "#aa0000" in html and "Tel. 000" in html
    assert (tmp_path / "aziende" / "principale" / "output" / "Archivio" / str(datetime.now().year)
            / "Documenti" / "Comunicazione_ferie").is_dir()


def test_document_requires_name(client, tmp_path):
    pdf = tmp_path / "doc.pdf"
    from tests.test_core import make_pdf
    make_pdf(pdf, [[f"C.F. {ROSSI}"]])
    r = client.post("/api/batches", files={"file": ("d.pdf", pdf.read_bytes())}, data={"doc_type": "DOCUMENTO"})
    assert r.status_code == 400


def test_partial_settings_update_and_validation(client):
    configure(client)
    r = client.put("/api/settings", json={"brand_color": "#123456"})
    assert r.status_code == 200 and r.json()["sender_email"] == "me@example.com"
    assert client.put("/api/settings", json={"brand_color": "red"}).status_code == 422
    assert client.put("/api/settings", json={"smtp_auth": "magic"}).status_code == 422


# --- GDPR retention ------------------------------------------------------------
def test_retention(client, tmp_path):
    configure(client, retention_months=12)
    store = client.app.state.companies.service().store
    old = (datetime.now() - timedelta(days=500)).strftime("%Y-%m-%d %H:%M:%S")
    store.add_history({"data": old, "cf": ROSSI, "stato": "OK"})
    store.add_history({"data": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "cf": BIANCHI, "stato": "OK"})
    arch = tmp_path / "aziende" / "principale" / "output" / "Archivio" / "2024" / "Gennaio"
    arch.mkdir(parents=True)
    old_file = arch / "Busta_old.pdf"
    old_file.write_bytes(b"%PDF")
    t = (datetime.now() - timedelta(days=500)).timestamp()
    os.utime(old_file, (t, t))
    (arch / "Busta_new.pdf").write_bytes(b"%PDF")
    assert client.post("/api/retention/run").json() == {"entries": 1, "files": 1}
    assert [h["cf"] for h in client.get("/api/history").json()["rows"]] == [BIANCHI]
    assert not old_file.exists() and (arch / "Busta_new.pdf").exists()


# --- Microsoft 365 OAuth -------------------------------------------------------
def test_oauth_device_flow_and_xoauth2(client, tmp_path, monkeypatch):
    vault = client.vault
    monkeypatch.setattr(oauth_ms.keyring, "set_password", lambda s, u, p: vault.__setitem__((s, u), p))
    monkeypatch.setattr(oauth_ms.keyring, "get_password", lambda s, u: vault.get((s, u)))
    calls = []

    def fake_post(url, data, opener=None):
        calls.append((url, data))
        if url.endswith("/devicecode"):
            return {"device_code": "DEV", "user_code": "ABCD-1234", "verification_uri": "https://microsoft.com/devicelogin",
                    "interval": 0, "expires_in": 60}
        if data["grant_type"].endswith("device_code"):
            return {"access_token": "AT0", "refresh_token": "RT1", "expires_in": 3600}
        return {"access_token": "AT2", "refresh_token": "RT2", "expires_in": 3600}

    monkeypatch.setattr(oauth_ms, "_post", fake_post)
    monkeypatch.setattr(oauth_ms.start_device_flow, "__defaults__", (None, fake_post))
    monkeypatch.setattr(oauth_ms.poll_device_flow, "__defaults__", (fake_post,))
    monkeypatch.setattr(oauth_ms.refresh_access_token, "__defaults__", (fake_post,))
    monkeypatch.setattr(oauth_ms.TokenProvider.__init__, "__defaults__", (fake_post,))

    s = client.get("/api/settings").json()
    client.put("/api/settings", json={"sender_email": "me@contoso.com", "smtp_server": "smtp.office365.com",
                                      "smtp_port": 587, "smtp_auth": "oauth_microsoft",
                                      "ms_client_id": "11111111-2222-3333-4444-555555555555", "throttle_seconds": 0})
    r = client.post("/api/oauth/microsoft/start").json()
    assert r["user_code"] == "ABCD-1234"
    import time
    for _ in range(50):
        if client.get("/api/oauth/microsoft/status").json()["connected"]:
            break
        time.sleep(0.05)
    assert client.get("/api/settings").json()["ms_connected"]

    b = upload(client, tmp_path, [header(ROSSI)])
    client.post(f"/api/batches/{b['id']}/send")
    b = wait_job(client, b["id"])
    assert b["results"][0]["stato"] == "OK", b
    conn = FakeSMTP.instances[-1]
    assert conn.tls and conn.xoauth[0] == "XOAUTH2"
    assert conn.xoauth[1] == "user=me@contoso.com\x01auth=Bearer AT2\x01\x01"
    assert vault[(oauth_ms.KEYRING_SERVICE, "me@contoso.com")] == "RT2"  # rotated
    assert s["ms_connected"] is False


def test_oauth_errors_are_readable():
    assert "Consenti flussi client pubblici" in oauth_ms._describe({"error": "unauthorized_client"})
    with pytest.raises(oauth_ms.OAuthError):
        oauth_ms.start_device_flow("", None)


# --- scheduled sends -----------------------------------------------------------
class FakeRegistrar:
    def __init__(self):
        self.tasks = {}

    def register(self, name, when, exe, args, cwd):
        self.tasks[name] = (when, exe, args)

    def unregister(self, name):
        self.tasks.pop(name, None)


def test_schedule_then_run(client, tmp_path):
    configure(client)
    reg = FakeRegistrar()
    svc = client.app.state.companies.service()
    b = upload(client, tmp_path, [header(ROSSI), header(BIANCHI)])
    batch = svc.get(b["id"])
    sched = Scheduler(svc, reg)
    with pytest.raises(ValueError):
        sched.schedule(batch, datetime.now() + timedelta(seconds=30))
    meta = sched.schedule(batch, datetime.now() + timedelta(days=1))
    (name, (when, exe, args)), = reg.tasks.items()
    assert f"--run-scheduled" in args and meta["id"] in args
    assert sched.list()[0]["status"] == "programmato" and not all_sent()

    # the analysis folder can be wiped: the scheduled copy is self-contained
    client.post("/api/batches", files={"file": ("b.pdf", (tmp_path / "in.pdf").read_bytes())})
    done = Scheduler(svc, reg).run(meta["id"])
    assert done["status"] == "inviato"
    assert sorted(m["To"] for m in all_sent()) == ["bianchi@example.com", "rossi@example.com"]
    assert reg.tasks == {}
    assert [h["stato"] for h in client.get("/api/history").json()["rows"]] == ["OK", "OK"]


def test_schedule_cancel(client, tmp_path):
    configure(client)
    reg = FakeRegistrar()
    svc = client.app.state.companies.service()
    b = upload(client, tmp_path, [header(ROSSI)])
    sched = Scheduler(svc, reg)
    meta = sched.schedule(svc.get(b["id"]), datetime.now() + timedelta(hours=2))
    sched.cancel(meta["id"])
    assert sched.list() == [] and reg.tasks == {}


# --- updater -------------------------------------------------------------------
def test_update_check_and_download(tmp_path, monkeypatch):
    monkeypatch.setattr(updater.tempfile, "tempdir", str(tmp_path))  # keep downloads out of the real %TEMP%
    exe = b"MZ new exe"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("InviaCedolini.exe", exe)
    zbytes = buf.getvalue()
    sums = f"{hashlib.sha256(zbytes).hexdigest()}  InviaCedolini-v2.2.0.zip\n".encode()
    release = {"tag_name": "v2.2.0", "body": "novità", "html_url": "https://github.com/o/r/releases/v2.2.0",
               "assets": [{"name": "InviaCedolini-v2.2.0.zip", "browser_download_url": "zip"},
                          {"name": "SHA256SUMS.txt", "browser_download_url": "sums"}]}
    files = {"https://api.github.com/repos/o/r/releases/latest": json.dumps(release).encode(),
             "zip": zbytes, "sums": sums}
    info = updater.check("2.1.0", "o/r", fetch=files.__getitem__)
    assert info["available"] and info["latest"] == "2.2.0"
    assert not updater.check("2.2.0", "o/r", fetch=files.__getitem__)["available"]
    assert updater.check("2.1.0", "")["enabled"] is False
    path = updater.download_update(info, installed=False, fetch=files.__getitem__, windows=True)
    assert open(path, "rb").read() == zbytes
    files["sums"] = b"0" * 64 + b"  InviaCedolini-v2.2.0.zip\n"
    with pytest.raises(RuntimeError):
        updater.download_update(info, installed=False, fetch=files.__getitem__, windows=True)
    # The bad download is deleted; only the good one from before is left
    assert [p.name for p in tmp_path.glob("ibp-update-*")] == [os.path.basename(os.path.dirname(path))]


def test_portable_update_replaces_main_and_cli(tmp_path, monkeypatch):
    started = []
    monkeypatch.setattr(updater.subprocess, "Popen", lambda args, **kw: started.append(args))
    zpath = tmp_path / "InviaCedolini-v9.zip"
    with zipfile.ZipFile(zpath, "w") as z:
        z.writestr("InviaCedolini.exe", b"MZ main")
        z.writestr("InviaCedolini-cli.exe", b"MZ cli")
        z.writestr("LICENSE", b"MIT")
    app = tmp_path / "app"
    app.mkdir()
    exe = app / "InviaBustePaga.exe"  # an old portable copy may still have the old name
    updater.apply_update(str(zpath), installed=False, exe_path=str(exe), pid=4242, windows=True)
    assert (tmp_path / "InviaCedolini.new.exe").read_bytes() == b"MZ main"
    assert (tmp_path / "InviaCedolini-cli.new.exe").read_bytes() == b"MZ cli"
    script = (tmp_path / "aggiorna.cmd").read_text()
    assert f'"{tmp_path / "InviaCedolini.new.exe"}" "{exe}"' in script
    assert f'"{tmp_path / "InviaCedolini-cli.new.exe"}" "{app / "InviaCedolini-cli.exe"}"' in script
    assert script.index("copy") < script.index("start") and started == [["cmd", "/c", str(tmp_path / "aggiorna.cmd")]]
    # Older zips without the CLI still update the main exe
    with zipfile.ZipFile(zpath, "w") as z:
        z.writestr("InviaCedolini.exe", b"MZ main")
    updater.apply_update(str(zpath), installed=False, exe_path=str(exe), pid=4242, windows=True)
    assert "InviaCedolini-cli" not in (tmp_path / "aggiorna.cmd").read_text()
