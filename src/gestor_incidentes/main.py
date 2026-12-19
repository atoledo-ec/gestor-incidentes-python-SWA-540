"""Punto de composición: configuración, persistencia, adaptadores y HTTP."""

import logging
from collections.abc import Generator

from fastapi import Depends, FastAPI
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from gestor_incidentes import __version__
from gestor_incidentes.api.error_handlers import registrar_manejadores
from gestor_incidentes.api.routes import crear_enrutador
from gestor_incidentes.application.services import ServicioIncidentes
from gestor_incidentes.config import Settings, obtener_ajustes
from gestor_incidentes.domain.ports import ResumenIAPort, SistemaHeredadoPort
from gestor_incidentes.infrastructure.database import crear_fabrica_sesiones, crear_motor, crear_tablas
from gestor_incidentes.infrastructure.legacy_adapter import SistemaHeredadoSimulado
from gestor_incidentes.infrastructure.repositories import RepositorioSQLAlchemy
from gestor_incidentes.infrastructure.resumen import ResumenDeterminista
from gestor_incidentes.logging_config import configurar_logging, ocultar_credenciales_en_url

logger = logging.getLogger("gestor_incidentes.composicion")


def crear_aplicacion(
    ajustes: Settings | None = None,
    motor: Engine | None = None,
    resumen: ResumenIAPort | None = None,
    sistema_legado: SistemaHeredadoPort | None = None,
) -> FastAPI:
    """Ensambla el proceso. Los tests sustituyen motor y adaptadores desde aquí."""
    ajustes_resueltos = ajustes or obtener_ajustes()
    configurar_logging(ajustes_resueltos.log_level)
    motor_resuelto = motor or crear_motor(ajustes_resueltos.database_url)
    crear_tablas(motor_resuelto)
    fabrica = crear_fabrica_sesiones(motor_resuelto)
    resumen_resuelto = resumen or ResumenDeterminista()
    legado_resuelto = sistema_legado or SistemaHeredadoSimulado()

    aplicacion = FastAPI(
        title="Gestor de incidentes de soporte digital",
        summary="Incidentes de instituciones educativas y centros de salud.",
        version=__version__,
        debug=False,
    )

    def obtener_sesion() -> Generator[Session, None, None]:
        sesion = fabrica()
        try:
            yield sesion
        except Exception:
            sesion.rollback()
            raise
        finally:
            sesion.close()

    def obtener_repositorio(sesion: Session = Depends(obtener_sesion)) -> RepositorioSQLAlchemy:
        return RepositorioSQLAlchemy(sesion)

    def obtener_servicio(
        repositorio: RepositorioSQLAlchemy = Depends(obtener_repositorio),
    ) -> ServicioIncidentes:
        return ServicioIncidentes(repositorio, resumen_resuelto)

    def obtener_sistema_legado() -> SistemaHeredadoPort:
        return legado_resuelto

    aplicacion.include_router(crear_enrutador(obtener_servicio, obtener_sistema_legado))
    registrar_manejadores(aplicacion)

    @aplicacion.get("/salud", tags=["sistema"])
    def salud() -> dict[str, str]:
        return {"estado": "ok", "aplicacion": ajustes_resueltos.app_name}

    logger.info("aplicacion_lista")
    logger.info(
        "base_de_datos_configurada",
        extra={"destino_bd": ocultar_credenciales_en_url(ajustes_resueltos.database_url)},
    )
    return aplicacion


def __getattr__(nombre: str) -> FastAPI:
    if nombre == "app":
        aplicacion = crear_aplicacion()
        globals()["app"] = aplicacion
        return aplicacion
    raise AttributeError(f"módulo {__name__!r} no tiene el atributo {nombre!r}")
