"""Antrean pekerjaan (queue) untuk tugas yang lambat, mis. kirim email.

Mendefinisikan task (sebaiknya di modules/<modul>/tasks.py agar ditemukan worker):

    from app.core.queue import task

    @task(max_attempts=3, backoff=30)
    async def send_welcome_email(user_id: int) -> None: ...

Menjalankan:

    await send_welcome_email.dispatch(user.id)              # masuk antrean
    await send_welcome_email.later(60).dispatch(user.id)    # ditunda 60 detik
    await send_welcome_email.on_queue("emails").dispatch(user.id)
    await send_welcome_email(user.id)                       # langsung, tanpa antrean

Argumen harus bisa diubah ke JSON: kirim `user.id`, bukan objek `User`.

Driver (QUEUE_DRIVER):
    sync     : langsung dijalankan saat dispatch (development, tanpa worker)
    database : disimpan di tabel `jobs`, dijalankan oleh `python manage.py queue:work`
"""

import asyncio
import importlib
import inspect
import json
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

import typer
from sqlalchemy import Integer, String, Text, delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from .config import settings
from .database import Base, SessionLocal, engine
from .discovery import iter_module_files
from .types import UTCDateTime


def _now() -> datetime:
    return datetime.now(UTC)


# -------------------------------------------------------------------- Tabel


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    queue: Mapped[str] = mapped_column(String(100), index=True)
    task: Mapped[str] = mapped_column(String(255))
    payload: Mapped[str] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer)
    available_at: Mapped[datetime] = mapped_column(UTCDateTime)
    reserved_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)


class FailedJob(Base):
    __tablename__ = "failed_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    queue: Mapped[str] = mapped_column(String(100))
    task: Mapped[str] = mapped_column(String(255))
    payload: Mapped[str] = mapped_column(Text)
    exception: Mapped[str] = mapped_column(Text)
    failed_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)


# --------------------------------------------------------------------- Task

_registry: dict[str, "Task"] = {}


def _encode(args: tuple, kwargs: dict) -> str:
    try:
        return json.dumps({"args": list(args), "kwargs": kwargs})
    except TypeError as exc:
        raise TypeError(
            "Argumen task harus bisa diubah ke JSON (mis. kirim user.id, bukan objek User). "
            f"Detail: {exc}"
        ) from None


def _decode(payload: str) -> tuple[list, dict]:
    data = json.loads(payload)
    return data["args"], data["kwargs"]


class Task:
    def __init__(
        self,
        fn: Callable[..., Any],
        *,
        name: str,
        queue: str,
        max_attempts: int,
        backoff: int,
        timeout: int,
    ):
        self.fn = fn
        self.name = name
        self.queue = queue
        self.max_attempts = max_attempts
        self.backoff = backoff
        self.timeout = timeout

    async def __call__(self, *args: Any, **kwargs: Any) -> Any:
        """Jalankan langsung (tanpa antrean)."""
        if inspect.iscoroutinefunction(self.fn):
            return await self.fn(*args, **kwargs)
        return await asyncio.to_thread(self.fn, *args, **kwargs)

    def later(self, seconds: int) -> "PendingDispatch":
        return PendingDispatch(self).later(seconds)

    def on_queue(self, name: str) -> "PendingDispatch":
        return PendingDispatch(self).on_queue(name)

    def using(self, db: AsyncSession) -> "PendingDispatch":
        return PendingDispatch(self).using(db)

    async def dispatch(self, *args: Any, **kwargs: Any) -> int | None:
        return await PendingDispatch(self).dispatch(*args, **kwargs)

    def __repr__(self) -> str:
        return f"<Task {self.name}>"


@dataclass(frozen=True)
class PendingDispatch:
    task: Task
    delay: int = 0
    queue: str | None = None
    db: AsyncSession | None = None

    def later(self, seconds: int) -> "PendingDispatch":
        return replace(self, delay=seconds)

    def on_queue(self, name: str) -> "PendingDispatch":
        return replace(self, queue=name)

    def using(self, db: AsyncSession) -> "PendingDispatch":
        """Masukkan job lewat session ini (ikut transaksi; job tersimpan saat Anda commit)."""
        return replace(self, db=db)

    async def dispatch(self, *args: Any, **kwargs: Any) -> int | None:
        """Masukkan ke antrean. Mengembalikan id job (driver database) atau None."""
        return await queue.push(self, _encode(args, kwargs))


def task(
    fn: Callable[..., Any] | None = None,
    *,
    name: str | None = None,
    queue: str = "default",
    max_attempts: int = 3,
    backoff: int = 10,
    timeout: int = 60,
) -> Any:
    """Jadikan fungsi sebagai task. Bisa dipakai sebagai `@task` atau `@task(...)`.

    max_attempts : jumlah percobaan sebelum dipindah ke failed_jobs
    backoff      : jeda (detik) sebelum dicoba lagi setelah gagal
    timeout      : batas waktu satu kali eksekusi (detik)
    """

    def decorator(func: Callable[..., Any]) -> Task:
        task_name = name or f"{func.__module__}.{func.__qualname__}"
        if task_name in _registry and _registry[task_name].fn is not func:
            raise ValueError(f"Nama task '{task_name}' sudah dipakai")
        _registry[task_name] = Task(
            func,
            name=task_name,
            queue=queue,
            max_attempts=max_attempts,
            backoff=backoff,
            timeout=timeout,
        )
        return _registry[task_name]

    return decorator(fn) if fn is not None else decorator


def get_task(name: str) -> Task | None:
    if name not in _registry and "." in name:
        # Task mungkin didefinisikan di luar tasks.py; coba import modulnya.
        try:
            importlib.import_module(name.rsplit(".", 1)[0])
        except ImportError:
            return None
    return _registry.get(name)


def import_tasks(package: str) -> list[str]:
    """Import setiap `<package>/<modul>/tasks.py` agar task-nya terdaftar."""
    return [name for name, _ in iter_module_files(package, "tasks")]


# ------------------------------------------------------------------ Manager


@dataclass
class DispatchedJob:
    task: str
    args: list
    kwargs: dict
    queue: str
    delay: int


@dataclass
class FakeQueue:
    """Untuk test: mencatat job yang di-dispatch tanpa menjalankannya."""

    dispatched: list[DispatchedJob] = field(default_factory=list)

    def jobs(self, task: Task) -> list[DispatchedJob]:
        return [job for job in self.dispatched if job.task == task.name]

    def assert_dispatched(self, task: Task, count: int = 1) -> list[DispatchedJob]:
        jobs = self.jobs(task)
        assert len(jobs) == count, (
            f"Diharapkan {task.name} di-dispatch {count} kali, ternyata {len(jobs)} kali"
        )
        return jobs

    def assert_not_dispatched(self, task: Task) -> None:
        self.assert_dispatched(task, count=0)

    def assert_nothing_dispatched(self) -> None:
        assert not self.dispatched, f"Diharapkan tidak ada job, ada {len(self.dispatched)}"

    async def run_all(self) -> None:
        """Jalankan semua job yang tercatat (lalu kosongkan catatannya)."""
        jobs, self.dispatched = self.dispatched, []
        for job in jobs:
            await _registry[job.task](*job.args, **job.kwargs)


class QueueManager:
    def __init__(self) -> None:
        self._fake: FakeQueue | None = None

    async def push(self, pending: PendingDispatch, payload: str) -> int | None:
        task_, queue_name = pending.task, pending.queue or pending.task.queue

        if self._fake is not None:
            args, kwargs = _decode(payload)
            self._fake.dispatched.append(
                DispatchedJob(task_.name, args, kwargs, queue_name, pending.delay)
            )
            return None

        driver = settings.QUEUE_DRIVER.lower()
        if driver == "sync":
            args, kwargs = _decode(payload)  # lewat JSON juga, agar perilakunya sama
            await task_(*args, **kwargs)
            return None

        if driver == "database":
            job = Job(
                queue=queue_name,
                task=task_.name,
                payload=payload,
                attempts=0,
                max_attempts=task_.max_attempts,
                available_at=_now() + timedelta(seconds=pending.delay),
            )
            if pending.db is not None:
                pending.db.add(job)
                await pending.db.flush()
                return job.id
            async with SessionLocal() as db:
                db.add(job)
                await db.commit()
                return job.id

        raise RuntimeError(f"QUEUE_DRIVER tidak dikenal: {driver!r}. Pilihan: sync, database")

    def fake(self) -> FakeQueue:
        self._fake = FakeQueue()
        return self._fake

    def restore(self) -> None:
        self._fake = None


queue = QueueManager()


# ------------------------------------------------------------------- Worker


class Worker:
    def __init__(
        self,
        queues: list[str],
        *,
        sleep: float = 1.0,
        max_jobs: int | None = None,
        stop_when_empty: bool = False,
        echo: Callable[[str], None] = print,
    ):
        self.queues = queues
        self.sleep = sleep
        self.max_jobs = max_jobs
        self.stop_when_empty = stop_when_empty
        self.echo = echo

    async def run(self) -> int:
        """Proses job sampai dihentikan. Mengembalikan jumlah job yang diproses."""
        import_tasks(settings.MODULES_PACKAGE)
        processed = 0
        while self.max_jobs is None or processed < self.max_jobs:
            job = await self._reserve()
            if job is None:
                if self.stop_when_empty:
                    break
                await asyncio.sleep(self.sleep)
                continue
            await self._process(job)
            processed += 1
        return processed

    async def _reserve(self) -> Job | None:
        """Ambil satu job. Aman untuk beberapa worker sekaligus (optimistic locking)."""
        now = _now()
        stale = now - timedelta(seconds=settings.QUEUE_RETRY_AFTER)
        claimable = or_(Job.reserved_at.is_(None), Job.reserved_at < stale)

        async with SessionLocal() as db:
            candidates = await db.scalars(
                select(Job.id)
                .where(Job.queue.in_(self.queues), Job.available_at <= now, claimable)
                .order_by(Job.available_at, Job.id)
                .limit(5)
            )
            for job_id in list(candidates):
                result = await db.execute(
                    update(Job)
                    .where(Job.id == job_id, claimable)
                    .values(reserved_at=now, attempts=Job.attempts + 1)
                )
                await db.commit()
                if result.rowcount == 1:  # berhasil diklaim, worker lain tidak bisa
                    return await db.get(Job, job_id)
        return None

    async def _process(self, job: Job) -> None:
        task_ = get_task(job.task)
        try:
            if task_ is None:
                raise LookupError(f"Task '{job.task}' tidak ditemukan")
            args, kwargs = _decode(job.payload)
            await asyncio.wait_for(task_(*args, **kwargs), timeout=task_.timeout)
        except Exception as exc:
            if isinstance(exc, TimeoutError) and task_ is not None:
                exc = TimeoutError(f"Task melebihi batas waktu {task_.timeout} detik")
            await self._failed(job, task_, exc)
            return

        async with SessionLocal() as db:
            await db.execute(delete(Job).where(Job.id == job.id))
            await db.commit()
        self.echo(f"[{datetime.now():%H:%M:%S}] Selesai : {job.task} (#{job.id})")

    async def _failed(self, job: Job, task_: Task | None, exc: Exception) -> None:
        permanent = task_ is None or job.attempts >= job.max_attempts
        async with SessionLocal() as db:
            if permanent:
                db.add(
                    FailedJob(
                        queue=job.queue,
                        task=job.task,
                        payload=job.payload,
                        exception="".join(traceback.format_exception(exc)),
                    )
                )
                await db.execute(delete(Job).where(Job.id == job.id))
            else:
                await db.execute(
                    update(Job)
                    .where(Job.id == job.id)
                    .values(
                        reserved_at=None, available_at=_now() + timedelta(seconds=task_.backoff)
                    )
                )
            await db.commit()

        status = "GAGAL   " if permanent else "Diulang "
        self.echo(
            f"[{datetime.now():%H:%M:%S}] {status}: {job.task} (#{job.id}, "
            f"percobaan {job.attempts}/{job.max_attempts}) - {exc}"
        )


# ---------------------------------------------------------------------- CLI


def register_commands(cli: typer.Typer) -> None:
    def run(coro_fn: Callable[[], Any]) -> Any:
        async def wrapper():
            try:
                return await coro_fn()
            finally:
                await engine.dispose()

        return asyncio.run(wrapper())

    @cli.command("queue:work")
    def queue_work(
        queues: Annotated[
            str, typer.Option("--queue", help="Nama antrean, pisahkan koma (urutan = prioritas)")
        ] = "default",
        sleep: Annotated[float, typer.Option(help="Jeda (detik) saat antrean kosong")] = 1.0,
        max_jobs: Annotated[int | None, typer.Option(help="Berhenti setelah N job")] = None,
        stop_when_empty: Annotated[bool, typer.Option(help="Berhenti saat antrean kosong")] = False,
    ):
        """Jalankan worker yang memproses job di antrean (driver database)."""
        names = [q.strip() for q in queues.split(",") if q.strip()]
        worker = Worker(
            names, sleep=sleep, max_jobs=max_jobs, stop_when_empty=stop_when_empty, echo=typer.echo
        )
        typer.secho(f"Worker berjalan untuk antrean: {', '.join(names)} (Ctrl+C untuk berhenti)")
        try:
            processed = run(worker.run)
        except KeyboardInterrupt:
            typer.echo("\nWorker dihentikan.")
            return
        typer.echo(f"{processed} job diproses.")

    @cli.command("queue:failed")
    def queue_failed():
        """Tampilkan job yang gagal."""

        async def load():
            async with SessionLocal() as db:
                return list(await db.scalars(select(FailedJob).order_by(FailedJob.id)))

        failed = run(load)
        if not failed:
            typer.echo("Tidak ada job yang gagal.")
            return
        for job in failed:
            reason = job.exception.strip().splitlines()[-1]
            typer.echo(f"#{job.id}  {job.failed_at:%Y-%m-%d %H:%M}  {job.task}  {reason}")

    @cli.command("queue:retry")
    def queue_retry(
        id: Annotated[str, typer.Argument(help="ID job gagal, atau 'all'")],
    ):
        """Masukkan kembali job yang gagal ke antrean."""

        async def retry() -> int:
            async with SessionLocal() as db:
                stmt = select(FailedJob)
                if id != "all":
                    if not id.isdigit():
                        raise typer.BadParameter("Isi dengan angka ID atau 'all'")
                    stmt = stmt.where(FailedJob.id == int(id))
                failed = list(await db.scalars(stmt))
                for job in failed:
                    task_ = get_task(job.task)
                    db.add(
                        Job(
                            queue=job.queue,
                            task=job.task,
                            payload=job.payload,
                            attempts=0,
                            max_attempts=task_.max_attempts if task_ else 1,
                            available_at=_now(),
                        )
                    )
                    await db.delete(job)
                await db.commit()
                return len(failed)

        count = run(retry)
        typer.echo(f"{count} job dimasukkan kembali ke antrean.")

    @cli.command("queue:flush")
    def queue_flush():
        """Hapus semua catatan job yang gagal."""

        async def flush() -> int:
            async with SessionLocal() as db:
                result = await db.execute(delete(FailedJob))
                await db.commit()
                return result.rowcount

        typer.echo(f"{run(flush)} job gagal dihapus.")
