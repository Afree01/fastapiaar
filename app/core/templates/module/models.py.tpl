from sqlalchemy.orm import Mapped, mapped_column

from ${core}.database import Base
from ${core}.mixins import TimestampMixin


class ${class_name}(TimestampMixin, Base):
    __tablename__ = "${table}"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Tambahkan kolom di sini, contoh:
    # name: Mapped[str] = mapped_column(String(255))
