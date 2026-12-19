"""Casos de uso: crear, consultar, listar, actualizar e importar un incidente."""

import logging
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from uuid import UUID, uuid4

from gestor_incidentes.domain.entities import EstadoAtencion, Incidente, NivelImpacto, Prioridad, TipoServicio
from gestor_incidentes.domain.exceptions import ConsultaInvalidaError, IncidenteNoEncontradoError
from gestor_incidentes.domain.ports import RepositorioIncidentes, ResumenIAPort, SistemaHeredadoPort
from gestor_incidentes.domain.rules import (
    calcular_prioridad,
    horas_de_plazo,
    preparar_asunto,
    validar_codigo_institucion,
    validar_descripcion,
    validar_nota,
    validar_personas_afectadas,
    validar_reportado_por,
    validar_resumen,
    validar_ticket_legado,
    validar_transicion,
)

logger = logging.getLogger("gestor_incidentes.aplicacion")


@dataclass(frozen=True)
class CrearIncidenteComando:
    codigo_institucion: str
    tipo_servicio: TipoServicio
    nivel_impacto: NivelImpacto
    personas_afectadas: int
    asunto: str
    descripcion: str
    reportado_por: str


@dataclass(frozen=True)
class ConsultaIncidentes:
    codigo_institucion: str | None = None
    estado: EstadoAtencion | None = None
    prioridad: Prioridad | None = None
    limite: int = 20
    desplazamiento: int = 0


@dataclass(frozen=True)
class IncidenteVisible:
    """Lectura lista para presentar. El plazo sale de la regla de dominio."""

    incidente: Incidente
    plazo_objetivo_horas: int


@dataclass(frozen=True)
class ListadoVisible:
    total: int
    elementos: list[IncidenteVisible]


class ServicioIncidentes:
    """Aplicación de las reglas sobre los puertos inyectados."""

    def __init__(self, repositorio: RepositorioIncidentes, resumen: ResumenIAPort) -> None:
        self._repositorio = repositorio
        self._resumen = resumen

    def crear(self, comando: CrearIncidenteComando) -> IncidenteVisible:
        codigo = validar_codigo_institucion(comando.codigo_institucion)
        personas = validar_personas_afectadas(comando.personas_afectadas)
        asunto, asunto_normalizado = preparar_asunto(comando.asunto)
        descripcion = validar_descripcion(comando.descripcion)
        reportado_por = validar_reportado_por(comando.reportado_por)
        prioridad = calcular_prioridad(comando.tipo_servicio, comando.nivel_impacto, personas)
        texto_resumen = validar_resumen(
            self._resumen.resumir(
                asunto=asunto,
                descripcion=descripcion,
                tipo_servicio=comando.tipo_servicio,
                nivel_impacto=comando.nivel_impacto,
            )
        )
        ahora = datetime.now(timezone.utc)
        incidente = Incidente(
            id=uuid4(),
            codigo_institucion=codigo,
            tipo_servicio=comando.tipo_servicio,
            nivel_impacto=comando.nivel_impacto,
            personas_afectadas=personas,
            prioridad=prioridad,
            estado=EstadoAtencion.RECIBIDO,
            asunto=asunto,
            asunto_normalizado=asunto_normalizado,
            descripcion=descripcion,
            reportado_por=reportado_por,
            resumen=texto_resumen,
            nota_seguimiento=None,
            creado_en=ahora,
            actualizado_en=ahora,
        )
        guardado = self._repositorio.agregar(incidente)
        logger.info(
            "incidente_creado",
            extra={
                "incidente_id": str(guardado.id),
                "prioridad": guardado.prioridad.value,
                "estado": guardado.estado.value,
                "codigo_institucion": guardado.codigo_institucion,
            },
        )
        return self._visible(guardado)

    def consultar(self, incidente_id: UUID) -> IncidenteVisible:
        incidente = self._repositorio.obtener_por_id(incidente_id)
        if incidente is None:
            raise IncidenteNoEncontradoError(incidente_id)
        return self._visible(incidente)

    def listar(self, consulta: ConsultaIncidentes) -> ListadoVisible:
        if consulta.limite < 1 or consulta.limite > 100 or consulta.desplazamiento < 0:
            raise ConsultaInvalidaError("Los parámetros de paginación no son válidos.")
        codigo = None
        if consulta.codigo_institucion is not None:
            codigo = validar_codigo_institucion(consulta.codigo_institucion)
        resultado = self._repositorio.listar(
            codigo_institucion=codigo,
            estado=consulta.estado,
            prioridad=consulta.prioridad,
            limite=consulta.limite,
            desplazamiento=consulta.desplazamiento,
        )
        return ListadoVisible(
            total=resultado.total,
            elementos=[self._visible(item) for item in resultado.elementos],
        )

    def actualizar(
        self,
        incidente_id: UUID,
        estado: EstadoAtencion,
        nota: str | None,
    ) -> IncidenteVisible:
        existente = self._repositorio.obtener_por_id(incidente_id)
        if existente is None:
            raise IncidenteNoEncontradoError(incidente_id)
        validar_transicion(existente.estado, estado)
        nota_limpia = validar_nota(nota) if nota is not None else existente.nota_seguimiento
        propuesto = replace(
            existente,
            estado=estado,
            nota_seguimiento=nota_limpia,
            actualizado_en=datetime.now(timezone.utc),
        )
        guardado = self._repositorio.actualizar(propuesto)
        logger.info(
            "incidente_actualizado",
            extra={"incidente_id": str(guardado.id), "estado": guardado.estado.value},
        )
        return self._visible(guardado)

    def importar_desde_legado(self, ticket_id: str, sistema: SistemaHeredadoPort) -> IncidenteVisible:
        identificador = validar_ticket_legado(ticket_id)
        ticket = sistema.obtener_ticket(identificador)
        return self.crear(
            CrearIncidenteComando(
                codigo_institucion=ticket.codigo_institucion,
                tipo_servicio=ticket.tipo_servicio,
                nivel_impacto=ticket.nivel_impacto,
                personas_afectadas=ticket.personas_afectadas,
                asunto=ticket.asunto,
                descripcion=ticket.descripcion,
                reportado_por=ticket.reportado_por,
            )
        )

    def _visible(self, incidente: Incidente) -> IncidenteVisible:
        return IncidenteVisible(
            incidente=incidente,
            plazo_objetivo_horas=horas_de_plazo(incidente.prioridad),
        )
