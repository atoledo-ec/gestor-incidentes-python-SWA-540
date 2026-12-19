"""Contratos que la infraestructura implementa y los casos de uso consumen."""

from typing import Protocol
from uuid import UUID

from gestor_incidentes.domain.entities import (
    EstadoAtencion,
    Incidente,
    NivelImpacto,
    Prioridad,
    ResultadoListado,
    TicketExterno,
    TipoServicio,
)


class RepositorioIncidentes(Protocol):
    """Persistencia de incidentes. `agregar` es quien materializa la unicidad."""

    def agregar(self, incidente: Incidente) -> Incidente:
        """Persiste el incidente.

        Raises:
            IncidenteDuplicadoError: la clave de negocio ya existe.
        """

    def obtener_por_id(self, incidente_id: UUID) -> Incidente | None:
        """Devuelve el incidente o None si no existe."""

    def actualizar(self, incidente: Incidente) -> Incidente:
        """Reemplaza el estado y la nota de seguimiento."""

    def listar(
        self,
        *,
        codigo_institucion: str | None,
        estado: EstadoAtencion | None,
        prioridad: Prioridad | None,
        limite: int,
        desplazamiento: int,
    ) -> ResultadoListado:
        """Lista por filtros, del más reciente al más antiguo."""


class SistemaHeredadoPort(Protocol):
    """Origen externo cuya estructura no es la del dominio."""

    def obtener_ticket(self, ticket_id: str) -> TicketExterno:
        """Traduce un ticket heredado al lenguaje del dominio."""


class ResumenIAPort(Protocol):
    """Produce un resumen operativo. La implementación concreta se inyecta fuera."""

    def resumir(
        self,
        *,
        asunto: str,
        descripcion: str,
        tipo_servicio: TipoServicio,
        nivel_impacto: NivelImpacto,
    ) -> str:
        """Resume el incidente sin depender de quién llama."""
