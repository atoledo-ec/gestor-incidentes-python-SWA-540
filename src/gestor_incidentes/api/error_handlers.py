"""Traduce errores de dominio y de validación a códigos HTTP estables."""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from gestor_incidentes.domain.exceptions import (
    AsuntoInvalidoError,
    CodigoInstitucionInvalidoError,
    ConsultaInvalidaError,
    DatosLegadoInvalidosError,
    DescripcionInvalidaError,
    ErrorDominio,
    IncidenteDuplicadoError,
    IncidenteNoEncontradoError,
    NotaInvalidaError,
    PersonasAfectadasInvalidoError,
    PrioridadInvalidaError,
    ReportanteInvalidoError,
    ResumenNoDisponibleError,
    TicketLegadoNoEncontradoError,
    TransicionEstadoInvalidaError,
)
from gestor_incidentes.logging_config import redactar_texto

logger = logging.getLogger("gestor_incidentes.api")

_ESTADOS_HTTP: dict[type[ErrorDominio], int] = {
    IncidenteNoEncontradoError: 404,
    TicketLegadoNoEncontradoError: 404,
    IncidenteDuplicadoError: 409,
    TransicionEstadoInvalidaError: 422,
    PrioridadInvalidaError: 422,
    DatosLegadoInvalidosError: 422,
    AsuntoInvalidoError: 422,
    DescripcionInvalidaError: 422,
    ReportanteInvalidoError: 422,
    NotaInvalidaError: 422,
    CodigoInstitucionInvalidoError: 422,
    PersonasAfectadasInvalidoError: 422,
    ConsultaInvalidaError: 422,
    ResumenNoDisponibleError: 500,
}


def manejar_error_de_dominio(request: Request, exc: ErrorDominio) -> JSONResponse:
    estado = _ESTADOS_HTTP.get(type(exc), 422)
    evento = "recurso_no_ubicado" if estado == 404 else "rechazo_de_dominio"
    logger.log(
        logging.INFO if estado == 404 else logging.WARNING,
        evento,
        extra={"ruta": request.url.path, "metodo": request.method, "codigo": exc.codigo},
    )
    return JSONResponse(
        status_code=estado,
        content={"codigo": exc.codigo, "mensaje": redactar_texto(exc.mensaje)},
    )


def manejar_error_de_validacion(request: Request, exc: RequestValidationError) -> JSONResponse:
    logger.warning(
        "solicitud_invalida",
        extra={"ruta": request.url.path, "metodo": request.method, "codigo": "solicitud_invalida"},
    )
    return JSONResponse(
        status_code=422,
        content={
            "codigo": "solicitud_invalida",
            "mensaje": "La solicitud no cumple las reglas de validación.",
            "detalle": _sanear_errores(exc.errors()),
        },
    )


def manejar_error_interno(request: Request, exc: Exception) -> JSONResponse:
    logger.error(
        "error_no_controlado",
        extra={
            "ruta": request.url.path,
            "metodo": request.method,
            "error_tipo": type(exc).__name__,
        },
    )
    return JSONResponse(
        status_code=500,
        content={
            "codigo": "error_interno",
            "mensaje": "No fue posible completar la operación.",
        },
    )


def registrar_manejadores(aplicacion: FastAPI) -> None:
    aplicacion.add_exception_handler(ErrorDominio, manejar_error_de_dominio)
    aplicacion.add_exception_handler(RequestValidationError, manejar_error_de_validacion)
    aplicacion.add_exception_handler(Exception, manejar_error_interno)


def _sanear_errores(errores: list[dict[str, Any]]) -> list[dict[str, object]]:
    limpios: list[dict[str, object]] = []
    for error in errores:
        limpios.append(
            {
                "ubicacion": [str(parte) for parte in error.get("loc", [])],
                "mensaje": redactar_texto(str(error.get("msg", ""))),
                "tipo": str(error.get("type", "")),
            }
        )
    return limpios
