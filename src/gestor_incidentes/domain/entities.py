"""Entidades y enumeraciones del lenguaje del soporte institucional."""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from uuid import UUID


class TipoServicio(str, Enum):
    """Canal digital afectado. Los tres primeros son asistenciales."""

    HISTORIA_CLINICA = "historia_clinica"
    TELEMEDICINA = "telemedicina"
    AGENDA_CITAS = "agenda_citas"
    PLATAFORMA_EDUCATIVA = "plataforma_educativa"
    PORTAL_ESTUDIANTES = "portal_estudiantes"
    CORREO_INSTITUCIONAL = "correo_institucional"


class NivelImpacto(str, Enum):
    """Alcance operativo declarado por quien reporta el incidente."""

    BAJO = "bajo"
    MEDIO = "medio"
    ALTO = "alto"
    CRITICO = "critico"


class Prioridad(str, Enum):
    """Prioridad calculada por el dominio. Quien reporta no la elige."""

    P1 = "p1"
    P2 = "p2"
    P3 = "p3"
    P4 = "p4"


class EstadoAtencion(str, Enum):
    """Ciclo de atención. Las transiciones válidas viven en las reglas."""

    RECIBIDO = "recibido"
    EN_ATENCION = "en_atencion"
    ESCALADO = "escalado"
    RESUELTO = "resuelto"
    CERRADO = "cerrado"


@dataclass(frozen=True)
class Incidente:
    """Hecho de soporte ya validado. La identidad la asigna el caso de uso."""

    id: UUID
    codigo_institucion: str
    tipo_servicio: TipoServicio
    nivel_impacto: NivelImpacto
    personas_afectadas: int
    prioridad: Prioridad
    estado: EstadoAtencion
    asunto: str
    asunto_normalizado: str
    descripcion: str
    reportado_por: str
    resumen: str
    nota_seguimiento: str | None
    creado_en: datetime
    actualizado_en: datetime


@dataclass(frozen=True)
class TicketExterno:
    """Ticket ya traducido al lenguaje del dominio. No conserva campos heredados."""

    codigo_institucion: str
    tipo_servicio: TipoServicio
    nivel_impacto: NivelImpacto
    personas_afectadas: int
    asunto: str
    descripcion: str
    reportado_por: str


@dataclass(frozen=True)
class ResultadoListado:
    """Página de incidentes más el total que cumple el filtro."""

    total: int
    elementos: list[Incidente]
