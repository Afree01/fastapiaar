from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import settings
from app.core.cors import register_cors
from app.core.database import engine
from app.core.discovery import register_routers
from app.core.exceptions import register_exception_handlers
from app.core.security import check_secret_key


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    await engine.dispose()


def create_app() -> FastAPI:
    check_secret_key()
    app = FastAPI(
        title=settings.APP_NAME,
        debug=settings.APP_DEBUG,
        lifespan=lifespan,
    )
    register_cors(app)
    register_exception_handlers(app)
    register_routers(app, settings.MODULES_PACKAGE, prefix=settings.API_PREFIX)
    return app


app = create_app()
