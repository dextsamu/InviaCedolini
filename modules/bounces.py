"""Finds "undeliverable" replies in the sender's inbox (IMAP, read-only) for recently sent payslips."""
import email
import imaplib
import re
import ssl
from datetime import datetime
from email import policy
from email.utils import parsedate_to_datetime

_IMAP_HOSTS = {
    "smtp.gmail.com": "imap.gmail.com",
    "smtp.googlemail.com": "imap.gmail.com",
    "smtp.office365.com": "outlook.office365.com",
    "smtp-mail.outlook.com": "outlook.office365.com",
    "smtp.mail.yahoo.com": "imap.mail.yahoo.com",
}
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_MAX_MESSAGES = 300


def imap_host(smtp_server):
    """IMAP server matching the SMTP one: smtp.x -> imap.x, smtps.x -> imaps.x, plus known exceptions."""
    host = (smtp_server or "").strip().lower()
    if host in _IMAP_HOSTS:
        return _IMAP_HOSTS[host]
    return re.sub(r"^smtp", "imap", host)


def _is_bounce(msg):
    sender = str(msg.get("From", "")).lower()
    if "mailer-daemon" in sender or "postmaster" in sender:
        return True
    return msg.get_content_type() == "multipart/report" and msg.get_param("report-type") == "delivery-status"


def parse_bounce(msg, known):
    """[(recipient, reason)] for the known recipients this bounce reports as failed."""
    failed = []
    for part in msg.walk():
        if part.get_content_type() != "message/delivery-status":
            continue
        # Each per-recipient block is a header block inside the payload
        for block in part.get_payload():
            action = str(block.get("Action", "")).lower()
            rcpt = str(block.get("Final-Recipient", "") or block.get("Original-Recipient", ""))
            addr = rcpt.split(";")[-1].strip().lower()
            if addr in known and action.startswith("failed"):
                reason = " ".join(str(block.get("Diagnostic-Code", "")).split(";")[-1].split())
                failed.append((addr, reason[:200]))
    if failed:
        return failed
    # No machine-readable report: look for a known recipient in the readable text
    text = ""
    for part in msg.walk():
        if part.get_content_type() == "text/plain":
            try:
                text += part.get_content()
            except (LookupError, ValueError):
                continue
    found = []
    for addr in _EMAIL_RE.findall(text):
        addr = addr.lower()
        if addr in known and addr not in found:
            found.append(addr)
    return [(a, "") for a in found]


def fetch_bounces(host, user, password, since, known, imap_factory=None):
    """[(recipient, reason, date)] of failed deliveries since `since`, for recipients in `known`.

    The mailbox is opened read-only and messages are fetched with BODY.PEEK: nothing is
    marked as read, moved or deleted.
    """
    factory = imap_factory or (lambda h: imaplib.IMAP4_SSL(h, 993, ssl_context=ssl.create_default_context(),
                                                           timeout=30))
    conn = factory(host)
    try:
        conn.login(user, password)
        conn.select("INBOX", readonly=True)
        day = f"{since.day:02d}-{_MONTHS[since.month - 1]}-{since.year}"
        _, data = conn.search(None, f'(SINCE {day} OR FROM "mailer-daemon" FROM "postmaster")')
        ids = (data[0] or b"").split()[-_MAX_MESSAGES:]
        found = []
        for mid in ids:
            _, parts = conn.fetch(mid, "(BODY.PEEK[])")
            raw = next((p[1] for p in parts if isinstance(p, tuple)), None)
            if not raw:
                continue
            msg = email.message_from_bytes(raw, policy=policy.default)
            if not _is_bounce(msg):
                continue
            try:
                when = parsedate_to_datetime(msg["Date"]).astimezone().replace(tzinfo=None)
            except (TypeError, ValueError):
                when = datetime.now()
            found += [(addr, reason, when) for addr, reason in parse_bounce(msg, known)]
        return found
    finally:
        try:
            conn.logout()
        except Exception:
            pass
