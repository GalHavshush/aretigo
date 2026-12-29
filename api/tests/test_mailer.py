import smtplib
import ssl
from typing import ClassVar

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

import app.mailer as mailer_module
from app.config import get_settings
from app.mailer import Email, MailerDep, SmtpMailer, get_mailer


class FakeSMTP:
    """Stands in for smtplib.SMTP: remembers where it connected and what it was asked to send."""

    connections: ClassVar[list["FakeSMTP"]] = []
    refuse: ClassVar[bool] = False
    offers_encryption: ClassVar[bool] = True

    def __init__(self, host, port, timeout):
        if FakeSMTP.refuse:
            raise ConnectionRefusedError("nothing is listening")
        self.host, self.port, self.timeout = host, port, timeout
        self.sent = []
        self.steps = []
        FakeSMTP.connections.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, *, context):
        if not FakeSMTP.offers_encryption:
            raise smtplib.SMTPNotSupportedError("STARTTLS extension not supported by server.")
        self.context = context
        self.steps.append("encrypt")

    def login(self, user, password):
        self.credentials = (user, password)
        self.steps.append("login")

    def send_message(self, message):
        self.sent.append(message)
        self.steps.append("send")


@pytest.fixture
def smtp(monkeypatch) -> type[FakeSMTP]:
    FakeSMTP.connections = []
    FakeSMTP.refuse = False
    FakeSMTP.offers_encryption = True
    monkeypatch.setattr(mailer_module.smtplib, "SMTP", FakeSMTP)
    return FakeSMTP


MAILER = SmtpMailer("mail.test", 2525, "Studio <no-reply@studio.test>")
PROVIDER = SmtpMailer("mail.test", 587, "Studio <no-reply@studio.test>", "studio", "s3cret")


async def test_send_connects_to_the_configured_host_and_builds_the_message(smtp):
    await MAILER.send(Email(to="maya@example.com", subject="Welcome", body="Hello Maya"))

    (connection,) = smtp.connections
    assert (connection.host, connection.port) == ("mail.test", 2525)
    (message,) = connection.sent
    assert message["From"] == "Studio <no-reply@studio.test>"
    assert message["To"] == "maya@example.com"
    assert message["Subject"] == "Welcome"
    assert message.get_content().strip() == "Hello Maya"


async def test_send_gives_up_after_a_timeout_instead_of_hanging(smtp):
    await MAILER.send(Email(to="a@example.com", subject="s", body="b"))

    assert smtp.connections[0].timeout == 10


async def test_a_connection_failure_is_raised_to_the_caller(smtp):
    smtp.refuse = True

    with pytest.raises(ConnectionRefusedError):
        await MAILER.send(Email(to="a@example.com", subject="s", body="b"))


async def test_without_a_user_it_neither_encrypts_nor_logs_in(smtp):
    await MAILER.send(Email(to="a@example.com", subject="s", body="b"))

    assert smtp.connections[0].steps == ["send"]


async def test_with_a_user_it_encrypts_before_it_logs_in(smtp):
    await PROVIDER.send(Email(to="a@example.com", subject="s", body="b"))

    (connection,) = smtp.connections
    assert connection.steps == ["encrypt", "login", "send"]
    assert connection.credentials == ("studio", "s3cret")
    # The server has to prove who it is, or anyone in between could collect the password.
    assert connection.context.verify_mode == ssl.CERT_REQUIRED
    assert connection.context.check_hostname


async def test_the_password_is_not_sent_when_the_server_cannot_encrypt(smtp):
    smtp.offers_encryption = False

    with pytest.raises(smtplib.SMTPNotSupportedError):
        await PROVIDER.send(Email(to="a@example.com", subject="s", body="b"))

    assert smtp.connections[0].steps == []


@pytest.mark.parametrize("field", ["subject", "to"])
async def test_a_newline_in_a_header_is_refused_and_nothing_is_sent(smtp, field):
    values = {"to": "a@example.com", "subject": "Hi", "body": "b"}
    values[field] = "x\nBcc: attacker@example.com"

    with pytest.raises(ValueError):
        await MAILER.send(Email(**values))

    assert smtp.connections == []


def test_get_mailer_reads_the_settings(monkeypatch):
    monkeypatch.setenv("SMTP_HOST", "smtp.provider.test")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("EMAIL_FROM", "Aretigo <hello@aretigo.test>")
    monkeypatch.setenv("SMTP_USER", "studio")
    monkeypatch.setenv("SMTP_PASSWORD", "s3cret")
    get_settings.cache_clear()
    try:
        mailer = get_mailer()
    finally:
        get_settings.cache_clear()

    assert isinstance(mailer, SmtpMailer)
    assert (mailer.host, mailer.port, mailer.sender) == (
        "smtp.provider.test",
        587,
        "Aretigo <hello@aretigo.test>",
    )
    assert (mailer.user, mailer.password) == ("studio", "s3cret")


async def test_an_endpoint_can_be_given_a_fake_mailer():
    class RecordingMailer:
        def __init__(self):
            self.sent: list[Email] = []

        async def send(self, email: Email) -> None:
            self.sent.append(email)

    recorder = RecordingMailer()
    test_app = FastAPI()

    @test_app.post("/ping")
    async def ping(mailer: MailerDep):
        await mailer.send(Email(to="a@example.com", subject="Ping", body="pong"))

    test_app.dependency_overrides[get_mailer] = lambda: recorder
    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
        response = await client.post("/ping")

    assert response.status_code == 200
    assert recorder.sent == [Email(to="a@example.com", subject="Ping", body="pong")]
