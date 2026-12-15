import asyncio
import smtplib

import pytest
from jinja2 import UndefinedError
from typer.testing import CliRunner

from app.core import mail as mail_module
from app.core.cli import create_cli
from app.core.config import settings
from app.core.mail import FakeMailer, MailError, Message, SmtpMailer, mail


@pytest.fixture(autouse=True)
def _real_mailer():
    # conftest memalsukan mail di semua test; file ini justru menguji driver aslinya.
    mail.restore()
    yield
    mail.restore()


# ------------------------------------------------------------------- Message


def test_message_accepts_single_address():
    assert Message(to="a@example.com", subject="s", text="t").to == ["a@example.com"]


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [({"to": [], "text": "t"}, "Penerima"), ({"to": "a@example.com"}, "Isi email")],
)
def test_message_validation(kwargs, error):
    with pytest.raises(ValueError, match=error):
        Message(subject="s", **kwargs)


def test_email_message_has_text_and_html_parts(monkeypatch):
    monkeypatch.setattr(settings, "MAIL_FROM_ADDRESS", "noreply@toko.com")
    monkeypatch.setattr(settings, "MAIL_FROM_NAME", "Toko Kita")

    email = Message(
        to="a@example.com", cc=["b@example.com"], subject="Halo", text="teks", html="<b>html</b>"
    ).to_email_message()

    assert email["From"] == "Toko Kita <noreply@toko.com>"
    assert email["Cc"] == "b@example.com"
    assert email.is_multipart()
    assert [part.get_content_type() for part in email.iter_parts()] == [
        "text/plain",
        "text/html",
    ]


# ------------------------------------------------------------------ Template


@pytest.fixture
def templates(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MAIL_TEMPLATES_DIR", str(tmp_path))
    (tmp_path / "hello.html").write_text("<p>Halo {{ name }} dari {{ app_name }}</p>")
    (tmp_path / "hello.txt").write_text("Halo {{ name }}")
    (tmp_path / "only_text.txt").write_text("Teks saja")
    return tmp_path


def test_from_template_renders_html_escaped_and_text_raw(templates):
    message = Message.from_template(
        "hello", to="a@example.com", subject="s", context={"name": "<Budi>"}
    )
    assert message.html == f"<p>Halo &lt;Budi&gt; dari {settings.APP_NAME}</p>"
    assert message.text == "Halo <Budi>"


def test_template_with_only_text(templates):
    message = Message.from_template("only_text", to="a@example.com", subject="s")
    assert (message.text, message.html) == ("Teks saja", None)


def test_missing_template(templates):
    with pytest.raises(MailError, match="tidak ditemukan"):
        Message.from_template("tidak_ada", to="a@example.com", subject="s")


def test_missing_template_variable_is_an_error(templates):
    with pytest.raises(UndefinedError):
        Message.from_template("hello", to="a@example.com", subject="s")


def test_welcome_template_of_the_project_renders():
    message = Message.from_template(
        "welcome", to="a@example.com", subject="s", context={"name": "Budi", "email": "a@b.c"}
    )
    assert "Budi" in message.html and "Budi" in message.text


# ------------------------------------------------------------------- Drivers


def test_log_driver_prints_instead_of_sending(monkeypatch, capsys):
    monkeypatch.setattr(settings, "MAIL_DRIVER", "log")
    asyncio.run(mail.send(Message(to="a@example.com", subject="Halo", text="Isi")))

    err = capsys.readouterr().err
    assert "[MAIL] Kepada : a@example.com" in err
    assert "Isi" in err


class FakeSMTP:
    calls: list = []

    def __init__(self, host, port, timeout=None, context=None):
        FakeSMTP.calls.append(("connect", type(self).__name__, host, port))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, context=None):
        FakeSMTP.calls.append(("starttls",))

    def login(self, username, password):
        FakeSMTP.calls.append(("login", username))

    def send_message(self, msg, to_addrs):
        FakeSMTP.calls.append(("send", tuple(to_addrs)))


class FakeSMTPSSL(FakeSMTP):
    pass


@pytest.fixture
def smtp(monkeypatch):
    FakeSMTP.calls = []
    monkeypatch.setattr(mail_module.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(mail_module.smtplib, "SMTP_SSL", FakeSMTPSSL)
    monkeypatch.setattr(settings, "MAIL_DRIVER", "smtp")
    monkeypatch.setattr(settings, "MAIL_HOST", "smtp.example.com")
    monkeypatch.setattr(settings, "MAIL_USERNAME", "user")
    return FakeSMTP.calls


def test_smtp_starttls(smtp, monkeypatch):
    monkeypatch.setattr(settings, "MAIL_ENCRYPTION", "starttls")
    message = Message(to="a@example.com", bcc=["rahasia@example.com"], subject="s", text="t")

    asyncio.run(mail.send(message))

    assert smtp == [
        ("connect", "FakeSMTP", "smtp.example.com", 587),
        ("starttls",),
        ("login", "user"),
        ("send", ("a@example.com", "rahasia@example.com")),
    ]


def test_smtp_ssl(smtp, monkeypatch):
    monkeypatch.setattr(settings, "MAIL_ENCRYPTION", "ssl")
    monkeypatch.setattr(settings, "MAIL_PORT", 465)

    asyncio.run(mail.send(Message(to="a@example.com", subject="s", text="t")))

    assert smtp[0] == ("connect", "FakeSMTPSSL", "smtp.example.com", 465)
    assert ("starttls",) not in smtp


def test_smtp_error_is_wrapped(monkeypatch):
    def broken(*args, **kwargs):
        raise smtplib.SMTPAuthenticationError(535, b"bad credentials")

    monkeypatch.setattr(mail_module.smtplib, "SMTP", broken)
    monkeypatch.setattr(settings, "MAIL_ENCRYPTION", "starttls")
    with pytest.raises(MailError, match="Gagal mengirim email ke a@example.com"):
        SmtpMailer()._send(Message(to="a@example.com", subject="s", text="t"))


def test_unknown_driver(monkeypatch):
    monkeypatch.setattr(settings, "MAIL_DRIVER", "merpati")
    with pytest.raises(MailError, match="MAIL_DRIVER tidak dikenal"):
        mail.mailer()


# ---------------------------------------------------------------------- Fake


def test_fake_mailer_assertions():
    fake = mail.fake()
    assert isinstance(mail.mailer(), FakeMailer)
    fake.assert_nothing_sent()

    asyncio.run(mail.send(Message(to="a@example.com", subject="Selamat datang", text="t")))

    fake.assert_sent(to="a@example.com", subject="Selamat")
    assert len(fake.sent_to("a@example.com")) == 1
    with pytest.raises(AssertionError):
        fake.assert_sent(to="lain@example.com")


def test_mail_test_command(monkeypatch):
    fake = mail.fake()
    result = CliRunner().invoke(create_cli(), ["mail:test", "a@example.com"])

    assert result.exit_code == 0, result.output
    fake.assert_sent(to="a@example.com", subject="Email percobaan")
