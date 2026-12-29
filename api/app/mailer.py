"""Sending email. Code that needs to send mail depends on `Mailer` (through `get_mailer`) and never
on SMTP, so tests swap in a fake and the production provider is only a setting.

Locally the mail goes to Mailpit (`docker compose up -d`): it accepts anything and shows it at
http://localhost:8025. A failed send raises; the caller decides what that means for its own work.
"""

import asyncio
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Annotated, Protocol

from fastapi import Depends

from app.config import get_settings


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    body: str  # plain text; templates arrive with the first real message


class Mailer(Protocol):
    async def send(self, email: Email) -> None: ...


class SmtpMailer:
    def __init__(
        self, host: str, port: int, sender: str, user: str = "", password: str = ""
    ) -> None:
        self.host = host
        self.port = port
        self.sender = sender
        self.user = user
        self.password = password

    async def send(self, email: Email) -> None:
        # EmailMessage refuses a newline in a header, so a subject or address built from user input
        # cannot smuggle in extra headers (it raises ValueError before anything is sent).
        message = EmailMessage()
        message["From"] = self.sender
        message["To"] = email.to
        message["Subject"] = email.subject
        message.set_content(email.body)
        # smtplib blocks; a thread keeps the event loop free for other requests meanwhile.
        await asyncio.to_thread(self._send_blocking, message)

    def _send_blocking(self, message: EmailMessage) -> None:
        with smtplib.SMTP(self.host, self.port, timeout=10) as smtp:
            if self.user:
                # Encrypt first, so the password never travels in the clear. The default context also
                # checks the server's certificate, which smtplib does not do on its own.
                smtp.starttls(context=ssl.create_default_context())
                smtp.login(self.user, self.password)
            smtp.send_message(message)


def get_mailer() -> Mailer:
    settings = get_settings()
    return SmtpMailer(
        settings.smtp_host,
        settings.smtp_port,
        settings.email_from,
        settings.smtp_user,
        settings.smtp_password,
    )


MailerDep = Annotated[Mailer, Depends(get_mailer)]
