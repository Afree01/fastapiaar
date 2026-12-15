from datetime import UTC, datetime

from sqlalchemy import func
from sqlalchemy.engine.default import DefaultExecutionContext
from sqlalchemy.orm import Mapped, mapped_column

from .types import UTCDateTime


def _now() -> datetime:
    return datetime.now(UTC)


def _same_as_created_at(context: DefaultExecutionContext) -> datetime:
    # Saat INSERT, updated_at disamakan persis dengan created_at.
    return context.get_current_parameters().get("created_at") or _now()


class TimestampMixin:
    """Kolom created_at dan updated_at yang terisi otomatis (seperti timestamps() di Laravel).

    Nilai diisi dari Python dalam UTC; server_default menjaga baris lama tetap valid
    saat kolom ditambahkan lewat migration.
    """

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, default=_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, default=_same_as_created_at, onupdate=_now, server_default=func.now()
    )
