"""Fixtures de PyTest: SQLite temporal real y TestClient."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from gestor_incidentes.config import Settings
from gestor_incidentes.infrastructure.database import crear_fabrica_sesiones, crear_motor, crear_tablas
from gestor_incidentes.main import crear_aplicacion


@pytest.fixture
def sesion(tmp_path) -> Iterator[Session]:
    motor = crear_motor(f"sqlite:///{tmp_path / 'repositorio.db'}")
    crear_tablas(motor)
    fabrica = crear_fabrica_sesiones(motor)
    sesion_db = fabrica()
    try:
        yield sesion_db
    finally:
        sesion_db.close()
        motor.dispose()


@pytest.fixture
def cliente(tmp_path) -> Iterator[TestClient]:
    ajustes = Settings(
        app_name="gestor-incidentes-test",
        database_url=f"sqlite:///{tmp_path / 'api.db'}",
        log_level="WARNING",
    )
    aplicacion = crear_aplicacion(ajustes)
    with TestClient(aplicacion) as cliente_http:
        yield cliente_http


@pytest.fixture
def cuerpo_incidente():
    def construir(**cambios):
        cuerpo = {
            "codigo_institucion": "HOSP-NORTE",
            "tipo_servicio": "historia_clinica",
            "nivel_impacto": "critico",
            "personas_afectadas": 120,
            "asunto": "No abre el modulo de evoluciones",
            "descripcion": "Desde las 08:00 el personal clinico no puede registrar evoluciones de la manana.",
            "reportado_por": "Coordinacion clinica",
        }
        cuerpo.update(cambios)
        return cuerpo

    return construir
