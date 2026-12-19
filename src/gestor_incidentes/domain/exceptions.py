"""Errores de reglas de negocio. No conocen HTTP ni SQL."""

from uuid import UUID


class ErrorDominio(Exception):
    """Fallo explicable por una regla del dominio."""

    codigo = "error_dominio"

    def __init__(self, mensaje: str) -> None:
        super().__init__(mensaje)
        self.mensaje = mensaje


class IncidenteDuplicadoError(ErrorDominio):
    """La clave institución + servicio + asunto ya existe."""

    codigo = "incidente_duplicado"

    def __init__(self) -> None:
        super().__init__(
            "Ya existe un incidente para esa institución, servicio y asunto."
        )


class IncidenteNoEncontradoError(ErrorDominio):
    codigo = "incidente_no_encontrado"

    def __init__(self, incidente_id: UUID) -> None:
        super().__init__(f"No existe el incidente {incidente_id}.")
        self.incidente_id = incidente_id


class TicketLegadoNoEncontradoError(ErrorDominio):
    codigo = "ticket_legado_no_encontrado"

    def __init__(self, ticket_id: str) -> None:
        super().__init__(f"No existe el ticket heredado {ticket_id}.")
        self.ticket_id = ticket_id


class DatosLegadoInvalidosError(ErrorDominio):
    codigo = "datos_legado_invalidos"

    def __init__(self, mensaje: str = "El ticket heredado no tiene una estructura reconocible.") -> None:
        super().__init__(mensaje)


class TransicionEstadoInvalidaError(ErrorDominio):
    codigo = "transicion_invalida"


class PrioridadInvalidaError(ErrorDominio):
    codigo = "prioridad_invalida"


class AsuntoInvalidoError(ErrorDominio):
    codigo = "asunto_invalido"


class DescripcionInvalidaError(ErrorDominio):
    codigo = "descripcion_invalida"


class ReportanteInvalidoError(ErrorDominio):
    codigo = "reportante_invalido"


class NotaInvalidaError(ErrorDominio):
    codigo = "nota_invalida"


class CodigoInstitucionInvalidoError(ErrorDominio):
    codigo = "codigo_institucion_invalido"


class PersonasAfectadasInvalidoError(ErrorDominio):
    codigo = "personas_afectadas_invalido"


class ConsultaInvalidaError(ErrorDominio):
    codigo = "consulta_invalida"


class ResumenNoDisponibleError(ErrorDominio):
    codigo = "resumen_no_disponible"

    def __init__(self) -> None:
        super().__init__("No fue posible generar el resumen del incidente.")
