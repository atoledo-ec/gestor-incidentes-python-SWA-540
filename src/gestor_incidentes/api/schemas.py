"""Contratos HTTP. La prioridad y el estado inicial no se aceptan del cliente."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt

from gestor_incidentes.domain.entities import EstadoAtencion, NivelImpacto, Prioridad, TipoServicio
from gestor_incidentes.domain.rules import (
    ASUNTO_MAX,
    ASUNTO_MIN,
    CODIGO_INSTITUCION_REGEX,
    DESCRIPCION_MAX,
    DESCRIPCION_MIN,
    NOTA_MAX,
    PERSONAS_AFECTADAS_MIN,
    REPORTANTE_MAX,
    REPORTANTE_MIN,
)


class CrearIncidenteSolicitud(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={
            "examples": [
                {
                    "codigo_institucion": "HOSP-NORTE",
                    "tipo_servicio": "historia_clinica",
                    "nivel_impacto": "critico",
                    "personas_afectadas": 120,
                    "asunto": "No abre el modulo de evoluciones",
                    "descripcion": "Desde las 08:00 el personal no puede registrar evoluciones.",
                    "reportado_por": "Coordinacion clinica",
                }
            ]
        },
    )

    codigo_institucion: str = Field(pattern=CODIGO_INSTITUCION_REGEX)
    tipo_servicio: TipoServicio
    nivel_impacto: NivelImpacto
    personas_afectadas: StrictInt = Field(ge=PERSONAS_AFECTADAS_MIN)
    asunto: str = Field(min_length=ASUNTO_MIN, max_length=ASUNTO_MAX)
    descripcion: str = Field(min_length=DESCRIPCION_MIN, max_length=DESCRIPCION_MAX)
    reportado_por: str = Field(min_length=REPORTANTE_MIN, max_length=REPORTANTE_MAX)


class ActualizarIncidenteSolicitud(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    estado: EstadoAtencion
    nota: str | None = Field(default=None, min_length=1, max_length=NOTA_MAX)


class IncidenteRespuesta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    codigo_institucion: str
    tipo_servicio: TipoServicio
    nivel_impacto: NivelImpacto
    personas_afectadas: int
    prioridad: Prioridad
    plazo_objetivo_horas: int
    estado: EstadoAtencion
    asunto: str
    descripcion: str
    reportado_por: str
    resumen: str
    nota_seguimiento: str | None
    creado_en: datetime
    actualizado_en: datetime


class ListaIncidentesRespuesta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: int
    limite: int
    desplazamiento: int
    elementos: list[IncidenteRespuesta]


class DetalleValidacion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ubicacion: list[str]
    mensaje: str
    tipo: str


class ErrorRespuesta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    codigo: str
    mensaje: str


class ErrorValidacionRespuesta(ErrorRespuesta):
    detalle: list[DetalleValidacion]
