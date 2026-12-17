def test_disconnect_during_login_reads_as_auth_error(monkeypatch):
    import smtplib
    from modules.mailer import EmailSender

    class DropOnLogin:
        def __init__(self, *a, **k):
            pass

        def login(self, user, password):
            raise smtplib.SMTPServerDisconnected("Connection unexpectedly closed")

    monkeypatch.setattr(smtplib, "SMTP_SSL", DropOnLogin)
    ok, message = EmailSender("smtp.gmail.com", 465, "a@example.com", "x", security="ssl").test_connection()
    assert not ok and message.startswith("Autenticazione fallita") and "revocata" in message
