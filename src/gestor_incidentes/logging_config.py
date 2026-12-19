"""Registro estructurado. El texto libre se redacta antes de salir del proceso."""

import json
import logging
import re
from datetime import datetime, timezone

_CORREO = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
_TELEFONO = re.compile(r"(?<![\w-])(?:\+\d[\d\s().-]{7,}\d|\d{7,15})(?![\w-])")
_CREDENCIALES_URL = re.compile(r"(://[^:/?#]+):([^@]+)@")

CAMPOS_SEGUROS = (
    "incidente_id",
    "prioridad",
    "estado",
    "ruta",
    "metodo",
    "codigo_institucion",
    "destino_bd",
    "operacion",
    "error_tipo",
    "codigo",
)


def redactar_texto(texto: str) -> str:
    """Sustituye correos y secuencias largas de dígitos. No altera el resto del mensaje."""
    sin_correo = _CORREO.sub("[correo]", texto)
    return _TELEFONO.sub("[telefono]", sin_correo)


def ocultar_credenciales_en_url(url: str) -> str:
    """Enmascara la contraseña de una URL de base de datos antes de registrarla."""
    return _CREDENCIALES_URL.sub(r"\1:***@", url)


class FormateadorJson(logging.Formatter):
    """Una línea JSON por evento, sin volcado de excepciones ni campos libres."""

    def format(self, record: logging.LogRecord) -> str:
        evento: dict[str, object] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "nivel": record.levelname,
            "logger": record.name,
            "mensaje": redactar_texto(record.getMessage()),
        }
        for campo in CAMPOS_SEGUROS:
            if campo in record.__dict__:
                evento[campo] = record.__dict__[campo]
        if record.exc_info and record.exc_info[0] is not None:
            evento["error_tipo"] = record.exc_info[0].__name__
        return json.dumps(evento, ensure_ascii=False)


def configurar_logging(nivel: str) -> None:
    """Configura el logger del paquete. Los loggers hijos propagan hasta este manejador."""
    registro = logging.getLogger("gestor_incidentes")
    registro.handlers.clear()
    registro.setLevel(nivel.upper())
    manejador = logging.StreamHandler()
    manejador.setFormatter(FormateadorJson())
    registro.addHandler(manejador)
    registro.propagate = False
