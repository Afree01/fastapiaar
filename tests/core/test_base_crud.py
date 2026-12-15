"""BaseRepository + BaseService dengan model yang punya kolom sungguhan."""

import asyncio
from datetime import datetime
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI, status
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict
from sqlalchemy import String, pool
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.exceptions import register_exception_handlers
from app.core.mixins import TimestampMixin
from app.core.pagination import Page, PageParamsDep
from app.core.repository import BaseRepository
from app.core.service import BaseService


class Widget(TimestampMixin, Base):
    __tablename__ = "test_widgets"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    stock: Mapped[int] = mapped_column(default=0)


class WidgetCreate(BaseModel):
    name: str
    stock: int = 0


class WidgetUpdate(BaseModel):
    name: str | None = None
    stock: int | None = None


class WidgetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    stock: int
    created_at: datetime
    updated_at: datetime


class WidgetRepository(BaseRepository[Widget]):
    model = Widget
    label = "Widget"


class WidgetService(BaseService[Widget]):
    repository_class = WidgetRepository


@pytest.fixture(scope="module", autouse=True)
def _cleanup_metadata():
    yield
    Base.metadata.remove(Widget.__table__)


@pytest.fixture
def client(tmp_path):
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{(tmp_path / 'crud.db').as_posix()}", poolclass=pool.NullPool
    )

    async def create_tables():
        async with engine.begin() as conn:
            await conn.run_sync(Widget.__table__.create)

    asyncio.run(create_tables())
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def get_service():
        async with session_factory() as session:
            yield WidgetService(session)

    Service = Annotated[WidgetService, Depends(get_service)]
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/widgets", response_model=Page[WidgetRead])
    async def index(service: Service, params: PageParamsDep):
        return await service.paginate(params)

    @app.post("/widgets", response_model=WidgetRead, status_code=status.HTTP_201_CREATED)
    async def store(data: WidgetCreate, service: Service):
        return await service.create(data)

    @app.patch("/widgets/{id}", response_model=WidgetRead)
    async def update(id: int, data: WidgetUpdate, service: Service):
        return await service.update(id, data)

    with TestClient(app) as c:
        yield c


def test_partial_update_changes_only_sent_fields(client):
    created = client.post("/widgets", json={"name": "Baut", "stock": 5}).json()
    assert created["created_at"] == created["updated_at"]

    updated = client.patch(f"/widgets/{created['id']}", json={"stock": 9}).json()

    assert updated["name"] == "Baut"
    assert updated["stock"] == 9
    assert updated["created_at"] == created["created_at"]
    assert updated["updated_at"] != created["updated_at"]


def test_duplicate_unique_value_returns_409(client):
    assert client.post("/widgets", json={"name": "Mur"}).status_code == 201

    response = client.post("/widgets", json={"name": "Mur"})

    assert response.status_code == 409
    assert response.json() == {"detail": "Data bertentangan dengan data yang sudah ada"}
    assert client.get("/widgets").json()["meta"]["total"] == 1


def test_custom_label_in_not_found_message(client):
    response = client.patch("/widgets/123", json={"stock": 1})
    assert response.status_code == 404
    assert response.json() == {"detail": "Widget tidak ditemukan"}
