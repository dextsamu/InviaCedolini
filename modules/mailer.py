import os
import smtplib
import ssl
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, make_msgid

SECURITY_MODES = ("auto", "ssl", "starttls")


class EmailSender:
    """
    SMTP sender that keeps one connection open for a whole batch.

    security: "ssl" (implicit TLS, usually port 465), "starttls" (usually 587),
    or "auto" (ssl on 465, starttls otherwise).
    Use as a context manager, or call send_email() directly for a one-off mail.
    """

    def __init__(self, smtp_server, smtp_port, sender_email, password, security="auto", sender_name="", timeout=30):
        self.smtp_server = smtp_server
        self.smtp_port = int(smtp_port)
        self.sender_email = sender_email
        self.password = password
        self.sender_name = sender_name
        self.timeout = timeout
        if security not in SECURITY_MODES:
            security = "auto"
        if security == "auto":
            security = "ssl" if self.smtp_port == 465 else "starttls"
        self.security = security
        self.last_error = ""
        self._server = None

    def connect(self):
        context = ssl.create_default_context()
        if self.security == "ssl":
            server = smtplib.SMTP_SSL(self.smtp_server, self.smtp_port, timeout=self.timeout, context=context)
        else:
            server = smtplib.SMTP(self.smtp_server, self.smtp_port, timeout=self.timeout)
            server.starttls(context=context)
        server.login(self.sender_email, self.password)
        self._server = server

    def close(self):
        if self._server is not None:
            try:
                self._server.quit()
            except Exception:
                pass
            self._server = None

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *exc):
        self.close()

    def build_message(self, recipient_email, subject, body, attachment_paths):
        msg = MIMEMultipart()
        msg['From'] = formataddr((self.sender_name, self.sender_email)) if self.sender_name else self.sender_email
        msg['To'] = recipient_email
        msg['Subject'] = subject
        msg['Message-ID'] = make_msgid()
        msg.attach(MIMEText(body, 'html', 'utf-8'))

        if isinstance(attachment_paths, str):
            attachment_paths = [attachment_paths]
        for path in attachment_paths:
            # Never send a mail without its attachment: a missing file is a failure
            if not path or not os.path.exists(path):
                raise FileNotFoundError(f"Allegato mancante: {os.path.basename(path or '')}")
            with open(path, "rb") as f:
                part = MIMEApplication(f.read())
            part.add_header('Content-Disposition', 'attachment', filename=os.path.basename(path))
            msg.attach(part)
        return msg

    def send_email(self, recipient_email, subject, body, attachment_paths):
        """Sends one email. Returns True/False; the reason of a failure is in self.last_error."""
        self.last_error = ""
        try:
            msg = self.build_message(recipient_email, subject, body, attachment_paths)
        except Exception as e:
            self.last_error = str(e)
            return False

        one_off = self._server is None
        try:
            for attempt in range(2):
                try:
                    if self._server is None:
                        self.connect()
                    self._server.send_message(msg)
                    return True
                except smtplib.SMTPServerDisconnected:
                    # Servers drop idle or long-lived connections: reconnect once
                    self._server = None
                    if attempt == 1:
                        raise
        except smtplib.SMTPAuthenticationError:
            self.last_error = "Autenticazione fallita: controlla email e password (per Gmail serve una 'password per le app')."
        except smtplib.SMTPRecipientsRefused:
            self.last_error = "Indirizzo destinatario rifiutato dal server."
        except Exception as e:
            self.last_error = f"{type(e).__name__}: {e}"
        finally:
            if one_off:
                self.close()
        return False

    def test_connection(self):
        """Connects and logs in without sending. Returns (ok, message)."""
        try:
            self.connect()
            return True, "Connessione e accesso riusciti."
        except smtplib.SMTPAuthenticationError:
            return False, "Autenticazione fallita: controlla email e password."
        except Exception as e:
            return False, f"{type(e).__name__}: {e}"
        finally:
            self.close()
