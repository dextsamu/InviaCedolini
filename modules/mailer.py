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
            if not path or not os.path.exists(path):
                continue
                
            try:
                with open(path, "rb") as f:
                    part = MIMEApplication(
                        f.read(),
                        Name=os.path.basename(path)
                    )
                part['Content-Disposition'] = f'attachment; filename="{os.path.basename(path)}"'
                msg.attach(part)
            except Exception as e:
                print(f"Error attaching {path}: {e}")

        try:
            with smtplib.SMTP_SSL(self.smtp_server, self.smtp_port) as server:
                server.login(self.sender_email, self.password)
                server.send_message(msg)
            print(f"Email sent successfully to {recipient_email}")
            return True
        except Exception as e:
            print(f"Failed to send email to {recipient_email}: {e}")
            return False
