from pydantic import BaseModel, ConfigDict


class ${class_name}Base(BaseModel):
    """Field yang dipakai bersama oleh input dan output."""


class ${class_name}Create(${class_name}Base):
    """Data yang diterima saat membuat ${class_name} baru."""


class ${class_name}Read(${class_name}Base):
    """Data yang dikembalikan ke client."""

    model_config = ConfigDict(from_attributes=True)

    id: int
