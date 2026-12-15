import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.rate_limit import RateLimiter, parse_rate, rate_limit


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.mark.parametrize(
    ("rate", "expected"),
    [
        ("5/minute", (5, 60)),
        ("10/seconds", (10, 1)),
        (" 100 / hour ", (100, 3600)),
        ("1/day", (1, 86400)),
    ],
)
def test_parse_rate(rate, expected):
    assert parse_rate(rate) == expected


@pytest.mark.parametrize("rate", ["5", "0/minute", "5/week", "lima/minute", ""])
def test_parse_rate_invalid(rate):
    with pytest.raises(ValueError, match="Contoh yang benar"):
        parse_rate(rate)


def test_sliding_window():
    clock = FakeClock()
    limiter = RateLimiter(clock=clock)

    assert [limiter.hit("k", 3, 60) for _ in range(3)] == [0, 0, 0]
    assert limiter.hit("k", 3, 60) == 60  # ditolak, tunggu 60 detik

    clock.now += 59
    assert limiter.hit("k", 3, 60) == 1
    clock.now += 1
    assert limiter.hit("k", 3, 60) == 0  # percobaan pertama sudah lewat jendela


def test_keys_are_independent():
    limiter = RateLimiter(clock=FakeClock())
    assert limiter.hit("ip-a", 1, 60) == 0
    assert limiter.hit("ip-a", 1, 60) > 0
    assert limiter.hit("ip-b", 1, 60) == 0


def test_cleanup_removes_idle_keys():
    clock = FakeClock()
    limiter = RateLimiter(clock=clock)
    for i in range(999):
        limiter.hit(f"old-{i}", 5, 60)
    clock.now += 120
    limiter.hit("new", 5, 60)  # panggilan ke-1000 memicu pembersihan

    assert list(limiter._hits) == ["new"]


@pytest.fixture
def client():
    app = FastAPI()
    register_exception_handlers(app)

    @app.post("/login", dependencies=[Depends(rate_limit("2/minute"))])
    def login():
        return {"ok": True}

    @app.post("/other", dependencies=[Depends(rate_limit("2/minute"))])
    def other():
        return {"ok": True}

    return TestClient(app)


def test_dependency_returns_429_with_retry_after(client):
    assert client.post("/login").status_code == 200
    assert client.post("/login").status_code == 200

    response = client.post("/login")

    assert response.status_code == 429
    assert response.headers["Retry-After"] == "60"
    assert response.json() == {"detail": "Terlalu banyak percobaan. Coba lagi dalam 60 detik."}
    assert client.post("/other").status_code == 200  # endpoint lain punya hitungan sendiri


def test_can_be_disabled(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", False)
    assert all(client.post("/login").status_code == 200 for _ in range(5))
