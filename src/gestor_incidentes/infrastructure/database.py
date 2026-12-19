"""Motor y sesiones de SQLAlchemy. No contiene reglas de incidentes."""

from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    """Metadatos compartidos por los modelos ORM."""


def crear_motor(database_url: str) -> Engine:
    if database_url.startswith("sqlite"):
        _preparar_directorio_sqlite(database_url)
        return create_engine(
            database_url,
            connect_args={"check_same_thread": False},
            pool_pre_ping=True,
        )
    return create_engine(database_url, pool_pre_ping=True)


def crear_fabrica_sesiones(motor: Engine) -> sessionmaker:
    return sessionmaker(bind=motor, autoflush=False, autocommit=False, expire_on_commit=False)


def crear_tablas(motor: Engine) -> None:
    from gestor_incidentes.infrastructure import models

    if models.IncidenteORM.__tablename__ != "incidentes":
        raise RuntimeError("El modelo de incidentes no quedó registrado.")
    Base.metadata.create_all(bind=motor)


def _preparar_directorio_sqlite(url: str) -> None:
    if not url.startswith("sqlite:///"):
        return
    ruta = url.removeprefix("sqlite:///")
    if ruta in ("", ":memory:") or ruta.startswith(":memory:"):
        return
    archivo = Path(ruta)
    if str(archivo.parent) not in ("", "."):
        archivo.parent.mkdir(parents=True, exist_ok=True)
