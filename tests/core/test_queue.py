import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, update
from typer.testing import CliRunner

from app.core.cli import create_cli
from app.core.config import settings
from app.core.queue import FailedJob, Job, Task, Worker, get_task, queue, task

calls: list = []


@task
async def record(value: str) -> None:
    calls.append(value)


@task(name="tests.sync_record")
def sync_record(value: str) -> None:  # fungsi biasa (bukan async) juga didukung
    calls.append(f"sync:{value}")


@task(max_attempts=2, backoff=0)
async def always_fails() -> None:
    calls.append("attempt")
    raise RuntimeError("server email mati")


@task(timeout=1, max_attempts=1)
async def too_slow() -> None:
    await asyncio.sleep(5)


@pytest.fixture(autouse=True)
def _reset_calls():
    calls.clear()


@pytest.fixture
def database_queue(session_factory, monkeypatch):
    monkeypatch.setattr(settings, "QUEUE_DRIVER", "database")
    return session_factory


def run(coro):
    return asyncio.run(coro)


def work(**kwargs) -> int:
    return run(Worker(["default"], stop_when_empty=True, echo=lambda _: None, **kwargs).run())


def count(session_factory, model) -> int:
    async def go():
        async with session_factory() as db:
            return await db.scalar(select(func.count()).select_from(model))

    return run(go())


# -------------------------------------------------------------- Definisi task


def test_task_decorator_forms():
    assert isinstance(record, Task)
    assert record.name == f"{__name__}.record"
    assert sync_record.name == "tests.sync_record"
    assert get_task("tests.sync_record") is sync_record


def test_duplicate_task_name_is_rejected():
    with pytest.raises(ValueError, match="sudah dipakai"):
        task(name="tests.sync_record")(lambda: None)


def test_calling_task_runs_it_directly():
    run(record("langsung"))
    run(sync_record("langsung"))
    assert calls == ["langsung", "sync:langsung"]


def test_arguments_must_be_json(monkeypatch):
    with pytest.raises(TypeError, match="harus bisa diubah ke JSON"):
        run(record.dispatch(object()))


# --------------------------------------------------------------------- Sync


def test_sync_driver_runs_immediately(monkeypatch):
    monkeypatch.setattr(settings, "QUEUE_DRIVER", "sync")
    assert run(record.dispatch("a")) is None
    run(sync_record.dispatch(value="b"))
    assert calls == ["a", "sync:b"]


def test_unknown_driver(monkeypatch):
    monkeypatch.setattr(settings, "QUEUE_DRIVER", "merpati")
    with pytest.raises(RuntimeError, match="QUEUE_DRIVER tidak dikenal"):
        run(record.dispatch("a"))


# --------------------------------------------------------------------- Fake


def test_fake_queue_records_without_running():
    fake = queue.fake()

    run(record.on_queue("emails").later(30).dispatch("a"))

    assert calls == []
    [job] = fake.assert_dispatched(record)
    assert (job.args, job.queue, job.delay) == (["a"], "emails", 30)
    fake.assert_not_dispatched(always_fails)

    run(fake.run_all())
    assert calls == ["a"]
    fake.assert_nothing_dispatched()


# ----------------------------------------------------------------- Database


def test_database_driver_stores_and_worker_runs(database_queue):
    job_id = run(record.dispatch("a"))

    assert isinstance(job_id, int)
    assert calls == []  # belum dijalankan sebelum ada worker
    assert work() == 1
    assert calls == ["a"]
    assert count(database_queue, Job) == 0


def test_delayed_job_waits(database_queue):
    run(record.later(60).dispatch("nanti"))
    assert work() == 0

    async def make_available():
        async with database_queue() as db:
            await db.execute(update(Job).values(available_at=datetime.now(UTC)))
            await db.commit()

    run(make_available())
    assert work() == 1
    assert calls == ["nanti"]


def test_failed_job_is_retried_then_moved_to_failed_jobs(database_queue):
    run(always_fails.dispatch())

    assert work(max_jobs=1) == 1  # percobaan 1 gagal -> diulang
    assert count(database_queue, Job) == 1
    assert work() == 1  # percobaan 2 gagal -> permanen

    assert calls == ["attempt", "attempt"]
    assert count(database_queue, Job) == 0

    async def failed():
        async with database_queue() as db:
            return await db.scalar(select(FailedJob))

    failed_job = run(failed())
    assert failed_job.task == always_fails.name
    assert "server email mati" in failed_job.exception


def test_timeout(database_queue):
    run(too_slow.dispatch())
    work()

    async def failed():
        async with database_queue() as db:
            return await db.scalar(select(FailedJob))

    assert "batas waktu 1 detik" in run(failed()).exception


def test_unknown_task_fails_permanently(database_queue):
    async def insert():
        async with database_queue() as db:
            db.add(
                Job(
                    queue="default",
                    task="tidak.ada.sama_sekali",
                    payload='{"args": [], "kwargs": {}}',
                    attempts=0,
                    max_attempts=5,
                    available_at=datetime.now(UTC),
                )
            )
            await db.commit()

    run(insert())
    work()
    assert count(database_queue, FailedJob) == 1


def test_queue_priority_and_other_queues(database_queue):
    run(record.on_queue("low").dispatch("low"))
    run(record.on_queue("high").dispatch("high"))
    run(record.on_queue("lain").dispatch("lain"))

    run(Worker(["high", "low"], stop_when_empty=True, echo=lambda _: None).run())

    assert sorted(calls) == ["high", "low"]
    assert count(database_queue, Job) == 1  # antrean "lain" tidak disentuh


def test_reserved_job_is_not_taken_twice_but_stale_one_is(database_queue):
    run(record.dispatch("a"))

    async def reserve(minutes_ago: int):
        async with database_queue() as db:
            when = datetime.now(UTC) - timedelta(minutes=minutes_ago)
            await db.execute(update(Job).values(reserved_at=when))
            await db.commit()

    run(reserve(minutes_ago=0))  # sedang dipegang worker lain
    assert work() == 0

    run(reserve(minutes_ago=10))  # worker sebelumnya mati -> boleh diambil lagi
    assert work() == 1
    assert calls == ["a"]


def test_using_session_joins_its_transaction(database_queue):
    async def go(commit: bool):
        async with database_queue() as db:
            await record.using(db).dispatch("tx")
            if commit:
                await db.commit()

    run(go(commit=False))
    assert count(database_queue, Job) == 0  # rollback -> job ikut batal
    run(go(commit=True))
    assert count(database_queue, Job) == 1


# ---------------------------------------------------------------------- CLI


def test_failed_jobs_commands(database_queue):
    run(always_fails.dispatch())
    work()
    work()
    cli = create_cli()
    runner = CliRunner()

    listing = runner.invoke(cli, ["queue:failed"])
    assert always_fails.name in listing.output
    assert "server email mati" in listing.output

    assert "1 job dimasukkan kembali" in runner.invoke(cli, ["queue:retry", "all"]).output
    assert count(database_queue, FailedJob) == 0
    assert count(database_queue, Job) == 1

    work()
    work()
    assert "1 job gagal dihapus" in runner.invoke(cli, ["queue:flush"]).output
    assert "Tidak ada job yang gagal" in runner.invoke(cli, ["queue:failed"]).output


def test_queue_work_command(database_queue):
    run(record.dispatch("cli"))
    result = CliRunner().invoke(create_cli(), ["queue:work", "--stop-when-empty"])

    assert result.exit_code == 0, result.output
    assert "Selesai" in result.output
    assert calls == ["cli"]
