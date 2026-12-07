"""Email sending. Every email is recorded in the Outbox, sent or not.

Safety: real emails only go to addresses in ALLOWED_RECIPIENTS. Anything else is
stored as a preview, so a public demo form can't be used to email strangers.
"""
import smtplib
from email.message import EmailMessage

from . import config
from .db import now_iso


def send_email(conn, to_email, subject, body, kind):
    to_email = (to_email or "").strip()
    status, detail = "preview", ""

    if not config.smtp_enabled():
        detail = "SMTP not configured: preview only"
    elif to_email.lower() not in config.ALLOWED_RECIPIENTS:
        detail = "Recipient not in ALLOWED_RECIPIENTS: preview only (demo safety)"
    else:
        msg = EmailMessage()
        msg["From"] = config.FROM_EMAIL
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.set_content(body)
        try:
            if config.SMTP_PORT == 465:
                smtp = smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT, timeout=15)
            else:
                smtp = smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=15)
            with smtp:
                if config.SMTP_PORT != 465:
                    smtp.starttls()
                smtp.login(config.SMTP_USER, config.SMTP_PASSWORD)
                smtp.send_message(msg)
            status, detail = "sent", "Delivered to mail server"
        except (smtplib.SMTPException, OSError) as exc:
            status, detail = "failed", f"{type(exc).__name__}: {exc}"

    conn.execute(
        "INSERT INTO outbox (created_at, to_email, subject, body, kind, status, detail) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (now_iso(), to_email, subject, body, kind, status, detail),
    )
    conn.commit()
    return status, detail
