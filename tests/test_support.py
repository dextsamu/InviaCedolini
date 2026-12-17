"""Diagnostics without personal data, settings backup and restore."""
import io
import json
import zipfile

from modules import support
from tests.test_api import client, configure  # noqa: F401 - fixture
from tests.test_core import ROSSI


def test_redact_removes_personal_data():
    text = f"Invio a mario.rossi@example.com fallito ({ROSSI}) file Busta_Mario_Rossi_{ROSSI}_GENNAIO_2025.pdf"
    out = support.redact(text)
    assert "example.com" not in out and ROSSI not in out and "Mario" not in out
    assert "<email>" in out and "<file>" in out


def test_diagnostics_has_no_personal_data(client):
    configure(client, sender_name="Ufficio Personale")
    (client.data_dir / support.LOG_NAME).write_text(f"errore per {ROSSI} me@example.com\n", encoding="utf-8")
    text = client.get("/api/diagnostics").json()["text"]
    assert "smtp_server=" in text and "password salvata: sì" in text
    assert "me@example.com" not in text and ROSSI not in text and "Ufficio Personale" not in text


def test_backup_roundtrip(client):
    configure(client, email_footer="ACME S.r.l.")
    client.post("/api/signature", files={"file": ("firma.txt", "Laura Bianchi".encode(), "text/plain")})
    data = client.get("/api/backup").content
    names = set(zipfile.ZipFile(io.BytesIO(data)).namelist())
    assert {"manifest.json", "settings.json", "dipendenti.csv", "firma.html"} <= names
    assert "pw" not in zipfile.ZipFile(io.BytesIO(data)).read("settings.json").decode()

    # Wipe and restore
    client.put("/api/employees", json={"rows": []})
    client.put("/api/settings", json={"email_footer": ""})
    client.delete("/api/signature")
    r = client.post("/api/backup", files={"file": ("b.zip", data, "application/zip")})
    assert r.status_code == 200, r.text
    assert set(r.json()["restored"]) == {"impostazioni", "dipendenti", "firma"}
    assert client.get("/api/settings").json()["email_footer"] == "ACME S.r.l."
    assert len(client.get("/api/employees").json()["rows"]) == 3
    assert "Laura Bianchi" in client.get("/api/signature").json()["html"]


def test_backup_rejects_other_files(client, tmp_path):
    assert client.post("/api/backup", files={"file": ("x.zip", b"not a zip", "application/zip")}).status_code == 400
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("manifest.json", json.dumps({"kind": "altro"}))
    assert client.post("/api/backup", files={"file": ("x.zip", buf.getvalue(), "application/zip")}).status_code == 400
    # Paths outside firma_files/ are never extracted
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("manifest.json", json.dumps({"kind": "impostazioni"}))
        z.writestr("firma.html", "<p>ciao</p>")
        z.writestr("firma_files/../../evil.png", b"x")
    r = client.post("/api/backup", files={"file": ("x.zip", buf.getvalue(), "application/zip")})
    assert r.status_code == 200 and not (tmp_path.parent / "evil.png").exists()
