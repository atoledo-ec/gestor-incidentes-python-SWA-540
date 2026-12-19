"""Traduce el ticket del sistema heredado, cuya forma no coincide con el dominio."""

from collections.abc import Mapping
from typing import Any

from gestor_incidentes.domain.entities import NivelImpacto, TicketExterno, TipoServicio
from gestor_incidentes.domain.exceptions import DatosLegadoInvalidosError, TicketLegadoNoEncontradoError

CANALES_HEREDADOS: dict[str, TipoServicio] = {
    "CLINICAL_EHR": TipoServicio.HISTORIA_CLINICA,
    "TELEHEALTH": TipoServicio.TELEMEDICINA,
    "APPOINTMENTS": TipoServicio.AGENDA_CITAS,
    "LMS": TipoServicio.PLATAFORMA_EDUCATIVA,
    "STUDENT_PORTAL": TipoServicio.PORTAL_ESTUDIANTES,
    "MAIL": TipoServicio.CORREO_INSTITUCIONAL,
}

SEVERIDADES_HEREDADAS: dict[str, NivelImpacto] = {
    "SEV1": NivelImpacto.CRITICO,
    "SEV2": NivelImpacto.ALTO,
    "SEV3": NivelImpacto.MEDIO,
    "SEV4": NivelImpacto.BAJO,
}

_CAMPOS_OBLIGATORIOS = ("org_code", "channel", "severity", "headline", "narrative", "opened_by")

CATALOGO_DEMO: dict[str, dict[str, Any]] = {
    "LEG-1001": {
        "ticket_id": "LEG-1001",
        "org_code": "HOSP-NORTE",
        "channel": "CLINICAL_EHR",
        "severity": "SEV1",
        "affected_users": 180,
        "headline": "Caida de historia clinica",
        "narrative": "El modulo de evoluciones no abre desde las 08:00.",
        "opened_by": "Coordinacion clinica",
    },
    "LEG-2002": {
        "ticket_id": "LEG-2002",
        "org_code": "UNI-ANDINA",
        "channel": "LMS",
        "severity": "SEV2",
        "affected_users": 45,
        "headline": "El aula virtual no carga",
        "narrative": "Los cursos del pregrado quedan en blanco al ingresar.",
        "opened_by": "Soporte academico",
    },
}


def traducir_ticket_legado(payload: Mapping[str, Any]) -> TicketExterno:
    """Convierte claves heredadas (`channel`, `severity`, `headline`, `affected_users`) al dominio.

    Los campos desconocidos se ignoran. Un canal o una severidad sin mapa se rechazan
    sin devolver el payload original.
    """
    if not isinstance(payload, Mapping):
        raise DatosLegadoInvalidosError()
    if any(not isinstance(payload.get(campo), str) or not str(payload.get(campo)).strip() for campo in _CAMPOS_OBLIGATORIOS):
        raise DatosLegadoInvalidosError("Faltan campos obligatorios del ticket heredado.")

    afectados = payload.get("affected_users")
    if isinstance(afectados, bool) or not isinstance(afectados, int) or afectados < 1:
        raise DatosLegadoInvalidosError("La cantidad de personas afectadas del ticket heredado no es válida.")

    canal = str(payload["channel"]).strip()
    severidad = str(payload["severity"]).strip()
    tipo_servicio = CANALES_HEREDADOS.get(canal)
    nivel_impacto = SEVERIDADES_HEREDADAS.get(severidad)
    if tipo_servicio is None:
        raise DatosLegadoInvalidosError("El canal del sistema heredado no está mapeado.")
    if nivel_impacto is None:
        raise DatosLegadoInvalidosError("La severidad del sistema heredado no está mapeada.")

    return TicketExterno(
        codigo_institucion=str(payload["org_code"]).strip(),
        tipo_servicio=tipo_servicio,
        nivel_impacto=nivel_impacto,
        personas_afectadas=afectados,
        asunto=str(payload["headline"]).strip(),
        descripcion=str(payload["narrative"]).strip(),
        reportado_por=str(payload["opened_by"]).strip(),
    )


class SistemaHeredadoSimulado:
    """Catálogo en memoria con la forma del sistema anterior."""

    def __init__(self, catalogo: Mapping[str, Mapping[str, Any]] | None = None) -> None:
        self._catalogo = dict(CATALOGO_DEMO if catalogo is None else catalogo)

    def obtener_ticket(self, ticket_id: str) -> TicketExterno:
        crudo = self._catalogo.get(ticket_id)
        if crudo is None:
            raise TicketLegadoNoEncontradoError(ticket_id)
        return traducir_ticket_legado(crudo)
