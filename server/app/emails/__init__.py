"""Sending email (architecture §8). EMAIL_BACKEND=smtp sends through SMTP_HOST; "log" only writes the email to the log
(development and staging). The API never sends directly: it queues an "email.send" job in the same transaction as the
change, and the worker sends it (with retries), so a slow mail server never slows a request.
"""

import logging
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import make_msgid

from ..config import Settings, get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    text: str
    html: str | None = None
    # Replies reach this address (a staff message's sender); otherwise they go to EMAIL_SENDER.
    reply_to: str | None = None


def build(email: Email, settings: Settings) -> EmailMessage:
    message = EmailMessage()
    message["From"] = settings.email_sender
    message["To"] = email.to
    message["Subject"] = email.subject
    if email.reply_to:
        message["Reply-To"] = email.reply_to
    message["Message-ID"] = make_msgid(domain=settings.kiet_google_domain)
    message.set_content(email.text)
    if email.html:
        message.add_alternative(email.html, subtype="html")
    return message


def send(email: Email, settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    if settings.email_backend == "log":
        logger.info("Email (not sent, EMAIL_BACKEND=log) to=%s subject=%r\n%s", email.to, email.subject, email.text)
        return
    message = build(email, settings)
    timeout = 30
    if settings.smtp_port == 465:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=timeout, context=ssl.create_default_context()) as server:
            _login_and_send(server, message, settings)
        return
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=timeout) as server:
        # Port 587 (submission) always upgrades to TLS. Plain SMTP is only for a local catcher such as Mailpit (port 1025).
        if settings.smtp_port == 587:
            server.starttls(context=ssl.create_default_context())
        _login_and_send(server, message, settings)


def _login_and_send(server: smtplib.SMTP, message: EmailMessage, settings: Settings) -> None:
    if settings.smtp_user:
        server.login(settings.smtp_user, settings.smtp_password)
    server.send_message(message)


def layout(title: str, paragraphs: list[str], link: tuple[str, str] | None = None) -> tuple[str, str]:
    """Plain text and simple HTML in the portal's voice; always a link to the exact page when there is one (§8)."""
    from html import escape

    text = (
        "\n\n".join([title, *paragraphs])
        + (f"\n\n{link[0]}: {link[1]}" if link else "")
        + "\n\nKIET Projects, KIET Deemed to be University"
    )
    body = "".join(f"<p style='margin:0 0 12px'>{escape(paragraph)}</p>" for paragraph in paragraphs)
    button = (
        f"<p style='margin:20px 0'><a href='{escape(link[1])}' style='background:#bf4a0e;color:#fff;padding:10px 18px;"
        f"border-radius:999px;text-decoration:none;font-weight:600'>{escape(link[0])}</a></p>"
        if link
        else ""
    )
    html = (
        "<div style='font-family:Arial,sans-serif;color:#1c2433;max-width:560px'>"
        f"<h1 style='font-size:20px;color:#00304c'>{escape(title)}</h1>{body}{button}"
        "<p style='color:#5b6475;font-size:12px'>KIET Projects, KIET Deemed to be University</p></div>"
    )
    return text, html
