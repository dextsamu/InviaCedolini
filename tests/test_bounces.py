"""Undeliverable replies found in the inbox mark the history entry as bounced."""
import imaplib
from datetime import datetime, timedelta

from modules import bounces
from tests.test_api import client, configure, upload, wait_job  # noqa: F401 - fixture
from tests.test_core import ROSSI, BIANCHI, header


def dsn(recipient, action="failed", diag="smtp; 550 5.1.1 User unknown"):
    """A standard delivery status notification (RFC 3464), as sent by mailer-daemon."""
    date = (datetime.now() + timedelta(minutes=1)).astimezone().strftime("%a, %d %b %Y %H:%M:%S %z")
    raw = f"""From: Mail Delivery Subsystem <mailer-daemon@googlemail.com>
Subject: Delivery Status Notification (Failure)
Date: {date}
MIME-Version: 1.0
Content-Type: multipart/report; report-type=delivery-status; boundary="B"

--B
Content-Type: text/plain; charset=utf-8

Il messaggio non e' stato consegnato.
--B
Content-Type: message/delivery-status

Reporting-MTA: dns; googlemail.com

Final-Recipient: rfc822; {recipient}
Action: {action}
Status: 5.1.1
Diagnostic-Code: {diag}

--B--
"""
    return raw.replace("\n", "\r\n").encode()


class FakeIMAP:
    def __init__(self, messages, password="pw"):
        self.messages, self.password, self.readonly, self.fetched = messages, password, None, []

    def login(self, user, password):
        if password != self.password:
            raise imaplib.IMAP4.error("AUTHENTICATIONFAILED")

    def select(self, box, readonly=False):
        self.readonly = readonly

    def search(self, charset, criteria):
        return "OK", [" ".join(str(i + 1) for i in range(len(self.messages))).encode()]

    def fetch(self, mid, what):
        self.fetched.append(what)
        return "OK", [(b"1 (BODY[] {n}", self.messages[int(mid) - 1]), b")"]

    def logout(self):
        pass


def test_imap_host():
    assert bounces.imap_host("smtp.gmail.com") == "imap.gmail.com"
    assert bounces.imap_host("smtps.aruba.it") == "imaps.aruba.it"
    assert bounces.imap_host("smtp.office365.com") == "outlook.office365.com"


def test_fetch_reads_only_failed_known_recipients():
    fake = FakeIMAP([dsn("rossi@example.com"), dsn("altro@example.com"), dsn("bianchi@example.com", "delayed")])
    found = bounces.fetch_bounces("imap.x", "me@example.com", "pw", datetime.now() - timedelta(days=1),
                                  {"rossi@example.com", "bianchi@example.com"}, imap_factory=lambda h: fake)
    assert [(a, r) for a, r, _ in found] == [("rossi@example.com", "550 5.1.1 User unknown")]
    assert fake.readonly is True and all("PEEK" in w for w in fake.fetched)


def test_check_bounces_marks_history(client, tmp_path, monkeypatch):
    configure(client)
    b = upload(client, tmp_path, [header(ROSSI), header(BIANCHI)])
    client.post(f"/api/batches/{b['id']}/send")
    wait_job(client, b["id"])
    fake = FakeIMAP([dsn("rossi@example.com")])
    monkeypatch.setattr(bounces.imaplib, "IMAP4_SSL", lambda *a, **k: fake)

    r = client.post("/api/history/check-bounces")
    assert r.status_code == 200, r.text
    assert [x["email"] for x in r.json()["bounced"]] == ["rossi@example.com"]
    rows = {h["email"]: h for h in client.get("/api/history").json()["rows"]}
    assert rows["rossi@example.com"]["stato"] == "RIFIUTATA" and "User unknown" in rows["rossi@example.com"]["errore"]
    assert rows["bianchi@example.com"]["stato"] == "OK"
    # Second check: already marked, nothing new
    assert client.post("/api/history/check-bounces").json()["bounced"] == []


def test_check_bounces_imap_login_error(client, tmp_path, monkeypatch):
    configure(client)
    b = upload(client, tmp_path, [header(ROSSI)])
    client.post(f"/api/batches/{b['id']}/send")
    wait_job(client, b["id"])
    monkeypatch.setattr(bounces.imaplib, "IMAP4_SSL", lambda *a, **k: FakeIMAP([], password="other"))
    r = client.post("/api/history/check-bounces")
    assert r.status_code == 400 and "IMAP" in r.json()["detail"]


def test_check_bounces_not_for_oauth(client):
    configure(client, smtp_auth="oauth_microsoft", ms_client_id="00000000-0000-0000-0000-000000000000")
    r = client.post("/api/history/check-bounces")
    assert r.status_code == 400 and "Microsoft 365" in r.json()["detail"]
