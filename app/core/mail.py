"""Kirim email.

    from app.core.mail import Message, mail

    await mail.send(Message(to="budi@example.com", subject="Halo", text="Isi email"))

    # Dengan template: <MAIL_TEMPLATES_DIR>/welcome.html dan/atau welcome.txt (Jinja2)
    await mail.send(
        Message.from_template("welcome", to=user.email, subject="Selamat datang",
                              context={"name": user.name})
    )

Driver (MAIL_DRIVER):
    log  : email tidak dikirim, hanya ditampilkan di console (development)
    smtp : kirim lewat server SMTP (production)
Di test, `mail.fake()` menampung email tanpa mengirimnya.
"""

import asyncio
import smtplib
import ssl
import sys
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from functools import cache
from typing import Any, Protocol

import typer
from jinja2 import Environment, FileSystemLoader, StrictUndefined, TemplateNotFound

from .config import settings


class MailError(Exception):
    pass


# ------------------------------------------------------------------- Message


@cache
def _jinja(directory: str) -> Environment:
    return Environment(
        loader=FileSystemLoader(directory),
        autoescape=lambda name: bool(name and name.endswith(".html")),
        undefined=StrictUndefined,  # variabel yang lupa dikirim langsung ketahuan
    )


def _render(name: str, context: dict[str, Any]) -> str | None:
    try:
        template = _jinja(settings.MAIL_TEMPLATES_DIR).get_template(name)
    except TemplateNotFound:
        return None
    return template.render(app_name=settings.APP_NAME, **context)


@dataclass
class Message:
    to: list[str] | str
    subject: str
    text: str | None = None
    html: str | None = None
    cc: list[str] = field(default_factory=list)
    bcc: list[str] = field(default_factory=list)
    reply_to: str | None = None

    def __post_init__(self) -> None:
        if isinstance(self.to, str):
            self.to = [self.to]
        if not self.to:
            raise ValueError("Penerima email (to) wajib diisi")
        if self.text is None and self.html is None:
            raise ValueError("Isi email (text atau html) wajib diisi")

    @classmethod
    def from_template(
        cls,
        template: str,
        *,
        to: list[str] | str,
        subject: str,
        context: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> "Message":
        context = context or {}
        html = _render(f"{template}.html", context)
        text = _render(f"{template}.txt", context)
        if html is None and text is None:
            raise MailError(
                f"Template email '{template}' tidak ditemukan di {settings.MAIL_TEMPLATES_DIR} "
                f"(butuh {template}.html atau {template}.txt)"
            )
        return cls(to=to, subject=subject, text=text, html=html, **kwargs)

    @property
    def recipients(self) -> list[str]:
        return [*self.to, *self.cc, *self.bcc]

    def to_email_message(self) -> EmailMessage:
        msg = EmailMessage()
        msg["From"] = formataddr(
            (settings.MAIL_FROM_NAME or settings.APP_NAME, settings.MAIL_FROM_ADDRESS)
        )
        msg["To"] = ", ".join(self.to)
        if self.cc:
            msg["Cc"] = ", ".join(self.cc)
        if self.reply_to:
            msg["Reply-To"] = self.reply_to
        msg["Subject"] = self.subject
        msg["Message-ID"] = make_msgid()

        if self.text is not None:
            msg.set_content(self.text)
            if self.html is not None:
                msg.add_alternative(self.html, subtype="html")
        else:
            msg.set_content(self.html, subtype="html")
        return msg


# ------------------------------------------------------------------- Drivers


class Mailer(Protocol):
    async def send(self, message: Message) -> None: ...


class LogMailer:
    """Tidak mengirim apa pun; menampilkan email di console."""

    async def send(self, message: Message) -> None:
        line = "-" * 60
        body = message.text if message.text is not None else message.html
        print(
            f"\n{line}\n[MAIL] Kepada : {', '.join(message.recipients)}\n"
            f"[MAIL] Subjek : {message.subject}\n{line}\n{body}\n{line}",
            file=sys.stderr,
            flush=True,
        )


class SmtpMailer:
    async def send(self, message: Message) -> None:
        # smtplib bersifat blocking; dijalankan di thread agar server tidak tertahan.
        await asyncio.to_thread(self._send, message)

    def _send(self, message: Message) -> None:
        encryption = settings.MAIL_ENCRYPTION.lower()
        context = ssl.create_default_context()
        try:
            if encryption == "ssl":
                smtp = smtplib.SMTP_SSL(
                    settings.MAIL_HOST,
                    settings.MAIL_PORT,
                    timeout=settings.MAIL_TIMEOUT,
                    context=context,
                )
            else:
                smtp = smtplib.SMTP(
                    settings.MAIL_HOST, settings.MAIL_PORT, timeout=settings.MAIL_TIMEOUT
                )
            with smtp:
                if encryption == "starttls":
                    smtp.starttls(context=context)
                if settings.MAIL_USERNAME:
                    smtp.login(settings.MAIL_USERNAME, settings.MAIL_PASSWORD)
                smtp.send_message(message.to_email_message(), to_addrs=message.recipients)
        except (OSError, smtplib.SMTPException) as exc:
            raise MailError(f"Gagal mengirim email ke {', '.join(message.to)}: {exc}") from exc


class FakeMailer:
    """Untuk test: menampung email yang 'terkirim' agar bisa diperiksa."""

    def __init__(self) -> None:
        self.sent: list[Message] = []

    async def send(self, message: Message) -> None:
        self.sent.append(message)

    def sent_to(self, address: str) -> list[Message]:
        return [m for m in self.sent if address in m.recipients]

    def assert_sent(self, *, to: str | None = None, subject: str | None = None, count: int = 1):
        matches = [
            m
            for m in self.sent
            if (to is None or to in m.recipients) and (subject is None or subject in m.subject)
        ]
        assert len(matches) == count, (
            f"Diharapkan {count} email (to={to!r}, subject={subject!r}), "
            f"ditemukan {len(matches)}. Terkirim: {[(m.to, m.subject) for m in self.sent]}"
        )
        return matches

    def assert_nothing_sent(self) -> None:
        assert not self.sent, f"Diharapkan tidak ada email, terkirim {len(self.sent)}"


_DRIVERS: dict[str, type[Mailer]] = {"log": LogMailer, "smtp": SmtpMailer}


class MailManager:
    def __init__(self) -> None:
        self._fake: FakeMailer | None = None

    def mailer(self) -> Mailer:
        if self._fake is not None:
            return self._fake
        driver = settings.MAIL_DRIVER.lower()
        if driver not in _DRIVERS:
            raise MailError(f"MAIL_DRIVER tidak dikenal: {driver!r}. Pilihan: {list(_DRIVERS)}")
        return _DRIVERS[driver]()

    async def send(self, message: Message) -> None:
        await self.mailer().send(message)

    def fake(self) -> FakeMailer:
        self._fake = FakeMailer()
        return self._fake

    def restore(self) -> None:
        self._fake = None


mail = MailManager()


# ----------------------------------------------------------------------- CLI


def register_commands(cli: typer.Typer) -> None:
    @cli.command("mail:test")
    def mail_test(to: str):
        """Kirim email percobaan untuk mengecek konfigurasi mail."""
        message = Message(
            to=to,
            subject=f"Email percobaan dari {settings.APP_NAME}",
            text="Jika email ini sampai, konfigurasi mail sudah benar.",
        )
        try:
            asyncio.run(mail.send(message))
        except MailError as exc:
            typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
            raise typer.Exit(1) from None
        typer.secho(
            f"Email percobaan dikirim ke {to} (driver: {settings.MAIL_DRIVER})",
            fg=typer.colors.GREEN,
        )
