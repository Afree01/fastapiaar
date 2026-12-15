"""Rate limiting sederhana berbasis sliding window, disimpan di memori.

Pemakaian:
    from app.core.rate_limit import rate_limit

    @router.post("/login", dependencies=[Depends(rate_limit("5/minute"))])

Default-nya dibatasi per IP per endpoint. Batasan: penyimpanan di memori hanya
berlaku untuk satu proses. Jika menjalankan beberapa worker, setiap worker punya
hitungannya sendiri; gunakan backend bersama (mis. Redis) untuk kasus itu.
"""

import math
import re
import time
from collections import deque
from collections.abc import Awaitable, Callable

from fastapi import Request

from .config import settings
from .exceptions import TooManyRequestsError

_UNITS = {"second": 1, "minute": 60, "hour": 3600, "day": 86400}
_CLEANUP_EVERY = 1000


def parse_rate(rate: str) -> tuple[int, int]:
    """'5/minute' -> (5, 60)."""
    match = re.fullmatch(r"\s*(\d+)\s*/\s*(second|minute|hour|day)s?\s*", rate)
    if not match or int(match[1]) < 1:
        raise ValueError(f"Format rate limit tidak valid: {rate!r}. Contoh yang benar: '5/minute'")
    return int(match[1]), _UNITS[match[2]]


class RateLimiter:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._windows: dict[str, int] = {}
        self._calls = 0

    def hit(self, key: str, limit: int, window: int) -> float:
        """Catat satu percobaan. Mengembalikan 0 jika diizinkan, atau sisa detik tunggu."""
        now = self._clock()
        hits = self._hits.setdefault(key, deque())
        self._windows[key] = window

        while hits and hits[0] <= now - window:
            hits.popleft()

        if len(hits) >= limit:
            return hits[0] + window - now

        hits.append(now)
        self._calls += 1
        if self._calls % _CLEANUP_EVERY == 0:
            self._cleanup(now)
        return 0.0

    def _cleanup(self, now: float) -> None:
        """Buang key yang sudah tidak aktif supaya memori tidak terus bertambah."""
        for key in list(self._hits):
            hits = self._hits[key]
            if not hits or hits[-1] <= now - self._windows[key]:
                del self._hits[key], self._windows[key]

    def reset(self) -> None:
        self._hits.clear()
        self._windows.clear()


limiter = RateLimiter()


def _client_ip(request: Request) -> str:
    # Di belakang reverse proxy, jalankan uvicorn dengan --proxy-headers agar ini
    # berisi IP asli client, bukan IP proxy.
    return request.client.host if request.client else "unknown"


def rate_limit(
    rate: str,
    *,
    scope: str | None = None,
    key_func: Callable[[Request], str] = _client_ip,
) -> Callable[[Request], Awaitable[None]]:
    """Buat dependency pembatas request. `scope` default: path endpoint."""
    limit, window = parse_rate(rate)  # format salah langsung ketahuan saat start

    async def dependency(request: Request) -> None:
        if not settings.RATE_LIMIT_ENABLED:
            return
        route = request.scope.get("route")
        name = scope or getattr(route, "path", request.url.path)
        retry_after = limiter.hit(f"{name}:{key_func(request)}", limit, window)
        if retry_after > 0:
            raise TooManyRequestsError(retry_after=math.ceil(retry_after))

    return dependency
