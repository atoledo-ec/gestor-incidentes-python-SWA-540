"""Modelo ORM. La unicidad de negocio se exige en la base, no solo en memoria."""

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from gestor_incidentes.infrastructure.database import Base


class IncidenteORM(Base):
    __tablename__ = "incidentes"
    __table_args__ = (
        UniqueConstraint(
            "codigo_institucion",
            "tipo_servicio",
            "asunto_normalizado",
            name="uq_incidente_negocio",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    codigo_institucion: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    tipo_servicio: Mapped[str] = mapped_column(String(40), nullable=False)
    nivel_impacto: Mapped[str] = mapped_column(String(20), nullable=False)
    personas_afectadas: Mapped[int] = mapped_column(Integer, nullable=False)
    prioridad: Mapped[str] = mapped_column(String(4), nullable=False, index=True)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    asunto: Mapped[str] = mapped_column(String(160), nullable=False)
    asunto_normalizado: Mapped[str] = mapped_column(String(160), nullable=False)
    descripcion: Mapped[str] = mapped_column(Text, nullable=False)
    reportado_por: Mapped[str] = mapped_column(String(120), nullable=False)
    resumen: Mapped[str] = mapped_column(Text, nullable=False)
    nota_seguimiento: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
