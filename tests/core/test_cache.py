import asyncio

import pytest
from typer.testing import CliRunner

from app.core.cache import MemoryStore, cache
from app.core.cli import create_cli
from app.core.config import settings


def run(coro):
    return asyncio.run(coro)


@pytest.fixture(params=["memory", "database"])
def driver(request, session_factory, monkeypatch):
    """Setiap test di file ini dijalankan untuk kedua driver."""
    monkeypatch.setattr(settings, "CACHE_DRIVER", request.param)
    run(cache.clear())
    return request.param


def test_set_get_delete(driver):
    assert run(cache.get("kosong")) is None
    assert run(cache.get("kosong", "bawaan")) == "bawaan"

    run(cache.set("produk:1", {"nama": "Kopi", "harga": 15000, "tag": ["minuman"]}))

    assert run(cache.get("produk:1")) == {"nama": "Kopi", "harga": 15000, "tag": ["minuman"]}
    assert run(cache.has("produk:1")) is True
    assert run(cache.delete("produk:1")) is True
    assert run(cache.delete("produk:1")) is False
    assert run(cache.has("produk:1")) is False


def test_overwrite(driver):
    run(cache.set("k", 1))
    run(cache.set("k", 2))
    assert run(cache.get("k")) == 2


def test_none_and_falsy_values_are_cached(driver):
    run(cache.set("nol", 0))
    run(cache.set("kosong", None))
    assert run(cache.get("nol", "bawaan")) == 0
    assert run(cache.has("kosong")) is True


def test_expired_value_is_gone(driver):
    run(cache.set("sebentar", "x", ttl=-1))  # sudah kedaluwarsa
    run(cache.set("selamanya", "y", ttl=None))
    assert run(cache.get("sebentar")) is None
    assert run(cache.get("selamanya")) == "y"


def test_remember_calls_factory_once(driver):
    calls = []

    async def expensive():
        calls.append(1)
        return {"total": 42}

    first = run(cache.remember("stats", 60, expensive))
    second = run(cache.remember("stats", 60, expensive))

    assert first == second == {"total": 42}
    assert calls == [1]


def test_remember_with_sync_factory_and_none(driver):
    calls = []

    def nothing():
        calls.append(1)
        return None

    assert run(cache.remember("n", 60, nothing)) is None
    assert run(cache.remember("n", 60, nothing)) is None
    assert calls == [1]  # None pun disimpan, tidak dihitung ulang


def test_concurrent_remember_runs_factory_once(driver):
    calls = []

    async def slow():
        calls.append(1)
        await asyncio.sleep(0.05)
        return "hasil"

    async def many():
        return await asyncio.gather(*(cache.remember("lambat", 60, slow) for _ in range(5)))

    assert run(many()) == ["hasil"] * 5
    assert calls == [1]


def test_remember_does_not_cache_errors(driver):
    def broken():
        raise ValueError("gagal hitung")

    with pytest.raises(ValueError):
        run(cache.remember("rusak", 60, broken))
    assert run(cache.remember("rusak", 60, lambda: "pulih")) == "pulih"
    assert cache._locks == {}


def test_prefix(driver, monkeypatch):
    run(cache.set("k", "tanpa prefix"))
    monkeypatch.setattr(settings, "CACHE_PREFIX", "app2:")
    assert run(cache.get("k")) is None


def test_clear(driver):
    run(cache.set("a", 1))
    run(cache.set("b", 2))
    run(cache.clear())
    assert run(cache.get("a")) is None


def test_non_json_value_is_rejected(driver):
    with pytest.raises(TypeError, match="harus bisa diubah ke JSON"):
        run(cache.set("objek", object()))


def test_unknown_driver(monkeypatch):
    monkeypatch.setattr(settings, "CACHE_DRIVER", "awan")
    with pytest.raises(RuntimeError, match="CACHE_DRIVER tidak dikenal"):
        run(cache.get("k"))


def test_memory_store_sweeps_expired_entries():
    now = [0.0]
    store = MemoryStore(clock=lambda: now[0])
    for i in range(999):
        run(store.put(f"k{i}", "v", ttl=10))
    now[0] = 100
    run(store.put("baru", "v", ttl=10))  # penulisan ke-1000 memicu pembersihan
    assert list(store._data) == ["baru"]


def test_cache_commands(session_factory, monkeypatch):
    monkeypatch.setattr(settings, "CACHE_DRIVER", "database")
    run(cache.set("basi", 1, ttl=-1))
    run(cache.set("segar", 2))
    cli = create_cli()

    assert "1 entri kedaluwarsa dihapus" in CliRunner().invoke(cli, ["cache:prune"]).output
    assert run(cache.get("segar")) == 2

    assert CliRunner().invoke(cli, ["cache:clear"]).exit_code == 0
    assert run(cache.get("segar")) is None
