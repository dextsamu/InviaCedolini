import json
import sys

import keyring
from pypdf import PdfReader
from streamlit.testing.v1 import AppTest

from modules.mailer import EmailSender
from modules.splitter import find_cfs
from tests.test_core import BIANCHI, EMPLOYER, OMOCODE, ROSSI, header, make_pdf


def _button(at, prefix):
    return next(b for b in at.button if b.label.startswith(prefix))


def test_full_send_flow_with_retry(tmp_path, monkeypatch):
    (tmp_path / "dipendenti.csv").write_text(
        "CODICEFISCALE,EMAIL,NOME,COGNOME\n"
        f"{ROSSI},rossi@example.com,Mario,Rossi\n"
        f"{BIANCHI},bianchi@example.com,Luigia,Bianchi & C\n"
        f"{OMOCODE},verdi@example.com,Giuseppe,Verdi\n",
        encoding="utf-8",
    )
    (tmp_path / ".env").write_text("SENDER_EMAIL=me@example.com\nSENDER_PASSWORD=legacy\n", encoding="utf-8")
    vault = {}
    monkeypatch.setattr(keyring, "set_password", lambda s, u, p: vault.__setitem__((s, u), p))
    monkeypatch.setattr(keyring, "get_password", lambda s, u: vault.get((s, u)))

    sent = []
    fail_once = {BIANCHI}

    def fake_send(self, to, subject, body, attachments):
        cfs = set()
        for page in PdfReader(attachments[0]).pages:
            cfs |= set(find_cfs(page.extract_text())) - {EMPLOYER}
        if cfs & fail_once:
            fail_once.clear()
            return False
        sent.append((to, cfs, subject, body))
        return True

    monkeypatch.setattr(EmailSender, "send_email", fake_send)

    pdf = tmp_path / "in.pdf"
    make_pdf(pdf, [header(ROSSI), header(BIANCHI), header(OMOCODE)])
    monkeypatch.setattr(sys, "argv", ["app.py", "--data-dir", str(tmp_path)])

    at = AppTest.from_file("../app.py", default_timeout=120).run()
    # Legacy plaintext password migrated out of .env
    assert "SENDER_PASSWORD" not in (tmp_path / ".env").read_text()
    assert vault[("InviaBustePaga", "me@example.com")] == "legacy"

    at.file_uploader[0].set_value(("buste.pdf", pdf.read_bytes(), "application/pdf")).run()
    _button(at, "🔍 Analizza").click().run()
    assert not at.exception

    _button(at, "📤 Invia").click().run()
    assert not at.exception
    assert [s[0] for s in sent] == ["rossi@example.com", "verdi@example.com"]
    # Each recipient got only their own payslip
    assert sent[0][1] == {ROSSI} and sent[1][1] == {OMOCODE}
    assert sent[0][2] == "Busta Paga GENNAIO 2025"

    # Retry sends only the failed one
    assert _button(at, "📤 Invia").label.endswith("(1 da inviare)")
    _button(at, "📤 Invia").click().run()
    assert [s[0] for s in sent] == ["rossi@example.com", "verdi@example.com", "bianchi@example.com"]
    assert "Bianchi &amp; C" in sent[2][3]  # HTML-escaped
    assert not any(b.label.startswith("📤 Invia") for b in at.button)

    archive = tmp_path / "output" / "Archivio" / "2025" / "Gennaio"
    assert len(list(archive.glob("Busta_*.pdf"))) == 3
    assert len(list(archive.glob("Report_Invio_*.pdf"))) >= 1
    history = json.loads((tmp_path / "history.json").read_text(encoding="utf-8"))
    assert [h["stato"] for h in history] == ["OK", "ERROR", "OK", "OK"]
