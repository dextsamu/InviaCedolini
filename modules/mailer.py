import os
import smtplib
import socket
import ssl
from email.mime.application import MIMEApplication
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, make_msgid

SECURITY_MODES = ("auto", "ssl", "starttls")


def describe_error(e):
    """Returns (message for the user, fatal). Fatal errors would repeat for every mail: stop the batch."""
    if type(e).__name__ == "OAuthError":
        return str(e), True
    if isinstance(e, smtplib.SMTPAuthenticationError):
        return ("Autenticazione fallita: controlla email e password "
                "(per Gmail serve una 'password per le app': se è stata revocata, creane una nuova).", True)
    if isinstance(e, smtplib.SMTPSenderRefused):
        return "Il server ha rifiutato il mittente: l'email mittente deve essere quella dell'account.", True
    if isinstance(e, smtplib.SMTPRecipientsRefused):
        return "Indirizzo destinatario rifiutato dal server.", False
    # Network problems: the technical detail tells firewall/antivirus blocks apart from DNS or timeouts
    detail = f" (dettaglio tecnico: {type(e).__name__}: {e})"
    if isinstance(e, ssl.SSLError) or isinstance(e, smtplib.SMTPNotSupportedError):
        return ("Errore nella connessione sicura: prova a cambiare 'Sicurezza connessione' "
                "(SSL per la porta 465, STARTTLS per la 587)." + detail, True)
    if isinstance(e, (ConnectionError, socket.gaierror, TimeoutError, socket.timeout,
                      smtplib.SMTPConnectError, smtplib.SMTPServerDisconnected)) or (
            isinstance(e, OSError) and getattr(e, "winerror", None) is not None):
        return ("Server email non raggiungibile: controlla server e porta, la connessione a internet "
                "e che antivirus o firewall non blocchino il programma." + detail, True)
    return f"{type(e).__name__}: {e}", False


class EmailSender:
    """
    SMTP sender that keeps one connection open for a whole batch.

    security: "ssl" (implicit TLS, usually port 465), "starttls" (usually 587),
    or "auto" (ssl on 465, starttls otherwise).
    Use as a context manager, or call send_email() directly for a one-off mail.
    """

    def __init__(self, smtp_server, smtp_port, sender_email, password, security="auto", sender_name="", timeout=30,
                 token_provider=None):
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
        self.last_fatal = False
        self.token_provider = token_provider  # OAuth (Microsoft 365): callable returning an access token
        self._server = None

    def connect(self):
        context = ssl.create_default_context()
        if self.security == "ssl":
            server = smtplib.SMTP_SSL(self.smtp_server, self.smtp_port, timeout=self.timeout, context=context)
        else:
            server = smtplib.SMTP(self.smtp_server, self.smtp_port, timeout=self.timeout)
            server.starttls(context=context)
        if self.token_provider:
            token = self.token_provider()
            server.ehlo()
            server.auth("XOAUTH2", lambda challenge=None: f"user={self.sender_email}\x01auth=Bearer {token}\x01\x01",
                        initial_response_ok=True)
        else:
            try:
                server.login(self.sender_email, self.password)
            except smtplib.SMTPServerDisconnected as e:
                # Gmail may drop the connection on a wrong/revoked app password instead of answering 535
                raise smtplib.SMTPAuthenticationError(535, f"connessione chiusa durante l'accesso ({e})") from e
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

    def build_message(self, recipient_email, subject, body, attachment_paths, inline_images=None):
        """inline_images: list of (content_id, path) referenced in the HTML body as cid:<content_id>."""
        msg = MIMEMultipart()
        msg['From'] = formataddr((self.sender_name, self.sender_email)) if self.sender_name else self.sender_email
        msg['To'] = recipient_email
        msg['Subject'] = subject
        msg['Message-ID'] = make_msgid()
        if inline_images:
            related = MIMEMultipart('related')
            related.attach(MIMEText(body, 'html', 'utf-8'))
            for cid, path in inline_images:
                with open(path, "rb") as f:
                    image = MIMEImage(f.read())
                image.add_header('Content-ID', f'<{cid}>')
                image.add_header('Content-Disposition', 'inline', filename=os.path.basename(path))
                related.attach(image)
            msg.attach(related)
        else:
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

    def send_email(self, recipient_email, subject, body, attachment_paths, inline_images=None):
        """Sends one email. Returns True/False; the reason of a failure is in self.last_error."""
        self.last_error = ""
        self.last_fatal = False
        try:
            msg = self.build_message(recipient_email, subject, body, attachment_paths, inline_images)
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
        except Exception as e:
            self.last_error, self.last_fatal = describe_error(e)
        finally:
            if one_off:
                self.close()
        return False

    def test_connection(self):
        """Connects and logs in without sending. Returns (ok, message)."""
        try:
            self.connect()
            return True, "Connessione e accesso riusciti."
        except Exception as e:
            return False, describe_error(e)[0]
        finally:
            self.close()
