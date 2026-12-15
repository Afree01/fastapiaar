from fastapi import APIRouter
from sqlalchemy import text

from app.core.config import settings
from app.core.database import DBSession

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("")
async def health_check(db: DBSession):
    await db.execute(text("SELECT 1"))
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "env": settings.APP_ENV,
        "database": "connected",
    }
