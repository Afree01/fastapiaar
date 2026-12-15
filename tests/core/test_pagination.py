import pytest

from app.core.pagination import PageParams, Paginated


@pytest.mark.parametrize(
    ("total", "per_page", "last_page"),
    [(0, 15, 1), (1, 15, 1), (15, 15, 1), (16, 15, 2), (100, 10, 10)],
)
def test_last_page(total, per_page, last_page):
    result = Paginated.create([], total, PageParams(page=1, per_page=per_page))
    assert result.meta.last_page == last_page


def test_offset():
    assert PageParams(page=1, per_page=15).offset == 0
    assert PageParams(page=3, per_page=10).offset == 20
