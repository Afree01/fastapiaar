from app.core.config import settings
from app.core.database import SessionLocal
from app.core.mail import Message, mail
from app.core.queue import task
from app.modules.user.models import User


def password_reset_url(token: str) -> str:
    """Tautan di email reset: PASSWORD_RESET_URL, atau halaman bawaan /reset-password."""
    template = settings.PASSWORD_RESET_URL or (
        settings.APP_URL.rstrip("/") + "/reset-password?token={token}"
    )
    return template.replace("{token}", token)


@task(max_attempts=3, backoff=60)
async def send_password_reset_email(user_id: int, token: str) -> None:
    async with SessionLocal() as db:
        user = await db.get(User, user_id)
    if user is None or not user.is_active:
        return

    await mail.send(
        Message.from_template(
            "password_reset",
            to=user.email,
            subject=f"Reset password {settings.APP_NAME}",
            context={
                "name": user.name,
                "url": password_reset_url(token),
                "expire_minutes": settings.PASSWORD_RESET_EXPIRE_MINUTES,
            },
        )
    )


@task(max_attempts=3, backoff=60)
async def send_password_changed_email(user_id: int, changed_at: str) -> None:
    """Pemberitahuan keamanan: kalau bukan pemilik akun yang mengganti, ia segera tahu."""
    async with SessionLocal() as db:
        user = await db.get(User, user_id)
    if user is None:
        return

    await mail.send(
        Message.from_template(
            "password_changed",
            to=user.email,
            subject=f"Password {settings.APP_NAME} Anda telah diubah",
            context={"name": user.name, "changed_at": changed_at},
        )
    )
