from app.core.config import settings
from app.core.database import SessionLocal
from app.core.mail import Message, mail
from app.core.queue import task

from .models import User


@task(max_attempts=3, backoff=60)
async def send_welcome_email(user_id: int) -> None:
    async with SessionLocal() as db:
        user = await db.get(User, user_id)
    if user is None:  # user sudah dihapus sebelum job dijalankan
        return

    await mail.send(
        Message.from_template(
            "welcome",
            to=user.email,
            subject=f"Selamat datang di {settings.APP_NAME}",
            context={"name": user.name, "email": user.email},
        )
    )
