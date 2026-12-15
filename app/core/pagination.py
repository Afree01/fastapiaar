import math
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Query
from pydantic import BaseModel, ConfigDict

from .config import settings


@dataclass(frozen=True)
class PageParams:
    page: int = 1
    per_page: int = settings.PAGINATION_PER_PAGE

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.per_page


def _page_params(
    page: Annotated[int, Query(ge=1, description="Nomor halaman")] = 1,
    per_page: Annotated[
        int,
        Query(ge=1, le=settings.PAGINATION_MAX_PER_PAGE, description="Jumlah data per halaman"),
    ] = settings.PAGINATION_PER_PAGE,
) -> PageParams:
    return PageParams(page=page, per_page=per_page)


# Shortcut dependency: `params: PageParamsDep` -> ?page=1&per_page=15
PageParamsDep = Annotated[PageParams, Depends(_page_params)]


class PageMeta(BaseModel):
    page: int
    per_page: int
    total: int
    last_page: int


@dataclass
class Paginated[T]:
    """Hasil pagination dari repository (berisi objek ORM)."""

    data: list[T]
    meta: PageMeta

    @classmethod
    def create(cls, data: list[T], total: int, params: PageParams) -> "Paginated[T]":
        last_page = max(math.ceil(total / params.per_page), 1)
        meta = PageMeta(
            page=params.page, per_page=params.per_page, total=total, last_page=last_page
        )
        return cls(data=data, meta=meta)


class Page[T](BaseModel):
    """Schema response pagination: `response_model=Page[ProductRead]`."""

    model_config = ConfigDict(from_attributes=True)

    data: list[T]
    meta: PageMeta
