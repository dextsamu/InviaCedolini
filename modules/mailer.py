import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication
import os

class EmailSender:
    def __init__(self, smtp_server, smtp_port, sender_email, password):
        self.smtp_server = smtp_server
        self.smtp_port = smtp_port
        self.sender_email = sender_email
        self.password = password

    def send_email(self, recipient_email, subject, body, attachment_paths):
        """
        Sends an email with one or more attachments.
        attachment_paths can be a single string path or a list of paths.
        """
        msg = MIMEMultipart()
        msg['From'] = self.sender_email
        msg['To'] = recipient_email
        msg['Subject'] = subject

        msg.attach(MIMEText(body, 'html'))

        # Ensure attachment_paths is a list
        if isinstance(attachment_paths, str):
            attachment_paths = [attachment_paths]
        
        for path in attachment_paths:
            # Never send a mail without its attachment: a missing file is a failure
            if not path or not os.path.exists(path):
                print(f"Attachment missing, email not sent: {path}")
                return False

            try:
                with open(path, "rb") as f:
                    part = MIMEApplication(f.read())
                part.add_header('Content-Disposition', 'attachment', filename=os.path.basename(path))
                msg.attach(part)
            except Exception as e:
                print(f"Error attaching {path}: {e}")
                return False

        try:
            with smtplib.SMTP_SSL(self.smtp_server, self.smtp_port) as server:
                server.login(self.sender_email, self.password)
                server.send_message(msg)
            return True
        except Exception as e:
            print(f"Failed to send email: {type(e).__name__}: {e}")
            return False
