"""Configuración cargada desde el entorno. No contiene secretos."""

import logging
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Ajustes de proceso. Los valores reales llegan por variables de entorno."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "gestor-incidentes"
    database_url: str = "sqlite:///./data/incidentes.db"
    log_level: str = "INFO"

    @field_validator("app_name")
    @classmethod
    def nombre_no_vacio(cls, valor: str) -> str:
        limpio = valor.strip()
        if not limpio:
            raise ValueError("APP_NAME es obligatoria.")
        return limpio

    @field_validator("database_url")
    @classmethod
    def url_no_vacia(cls, valor: str) -> str:
        limpio = valor.strip()
        if not limpio:
            raise ValueError("DATABASE_URL es obligatoria.")
        return limpio

    @field_validator("log_level")
    @classmethod
    def nivel_reconocido(cls, valor: str) -> str:
        nombre = valor.strip().upper()
        if nombre not in logging.getLevelNamesMapping():
            raise ValueError("LOG_LEVEL no reconocido.")
        return nombre


@lru_cache(maxsize=1)
def obtener_ajustes() -> Settings:
    """Devuelve los ajustes del proceso. La caché evita releer el entorno en cada request."""
    return Settings()
