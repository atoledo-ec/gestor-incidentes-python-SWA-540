"""Rutas como adaptadores HTTP. La decisión de negocio ocurre en el caso de uso."""

from collections.abc import Callable
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status

from gestor_incidentes.api.schemas import (
    ActualizarIncidenteSolicitud,
    CrearIncidenteSolicitud,
    ErrorRespuesta,
    ErrorValidacionRespuesta,
    IncidenteRespuesta,
    ListaIncidentesRespuesta,
)
from gestor_incidentes.application.services import (
    ConsultaIncidentes,
    CrearIncidenteComando,
    IncidenteVisible,
    ServicioIncidentes,
)
from gestor_incidentes.domain.entities import EstadoAtencion, Prioridad
from gestor_incidentes.domain.ports import SistemaHeredadoPort
from gestor_incidentes.domain.rules import CODIGO_INSTITUCION_REGEX, TICKET_LEGADO_REGEX

_ERRORES = {
    422: {"model": ErrorValidacionRespuesta},
    500: {"model": ErrorRespuesta},
}


def crear_enrutador(
    obtener_servicio: Callable[..., ServicioIncidentes],
    obtener_sistema_legado: Callable[..., SistemaHeredadoPort],
) -> APIRouter:
    enrutador = APIRouter(prefix="/api/v1", tags=["incidentes"])

    @enrutador.post(
        "/incidentes",
        status_code=status.HTTP_201_CREATED,
        response_model=IncidenteRespuesta,
        responses={409: {"model": ErrorRespuesta}, **_ERRORES},
    )
    def crear_incidente(
        datos: CrearIncidenteSolicitud,
        servicio: ServicioIncidentes = Depends(obtener_servicio),
    ) -> IncidenteRespuesta:
        vista = servicio.crear(
            CrearIncidenteComando(
                codigo_institucion=datos.codigo_institucion,
                tipo_servicio=datos.tipo_servicio,
                nivel_impacto=datos.nivel_impacto,
                personas_afectadas=datos.personas_afectadas,
                asunto=datos.asunto,
                descripcion=datos.descripcion,
                reportado_por=datos.reportado_por,
            )
        )
        return _a_respuesta(vista)

    @enrutador.get(
        "/incidentes",
        response_model=ListaIncidentesRespuesta,
        responses=_ERRORES,
    )
    def listar_incidentes(
        codigo_institucion: str | None = Query(default=None, pattern=CODIGO_INSTITUCION_REGEX),
        estado: EstadoAtencion | None = None,
        prioridad: Prioridad | None = None,
        limite: int = Query(default=20, ge=1, le=100),
        desplazamiento: int = Query(default=0, ge=0),
        servicio: ServicioIncidentes = Depends(obtener_servicio),
    ) -> ListaIncidentesRespuesta:
        listado = servicio.listar(
            ConsultaIncidentes(
                codigo_institucion=codigo_institucion,
                estado=estado,
                prioridad=prioridad,
                limite=limite,
                desplazamiento=desplazamiento,
            )
        )
        return ListaIncidentesRespuesta(
            total=listado.total,
            limite=limite,
            desplazamiento=desplazamiento,
            elementos=[_a_respuesta(item) for item in listado.elementos],
        )

    @enrutador.post(
        "/incidentes/legado/{ticket_id}",
        status_code=status.HTTP_201_CREATED,
        response_model=IncidenteRespuesta,
        responses={404: {"model": ErrorRespuesta}, 409: {"model": ErrorRespuesta}, **_ERRORES},
    )
    def importar_incidente(
        ticket_id: str = Path(pattern=TICKET_LEGADO_REGEX),
        servicio: ServicioIncidentes = Depends(obtener_servicio),
        sistema: SistemaHeredadoPort = Depends(obtener_sistema_legado),
    ) -> IncidenteRespuesta:
        return _a_respuesta(servicio.importar_desde_legado(ticket_id, sistema))

    @enrutador.get(
        "/incidentes/{incidente_id}",
        response_model=IncidenteRespuesta,
        responses={404: {"model": ErrorRespuesta}, **_ERRORES},
    )
    def consultar_incidente(
        incidente_id: UUID,
        servicio: ServicioIncidentes = Depends(obtener_servicio),
    ) -> IncidenteRespuesta:
        return _a_respuesta(servicio.consultar(incidente_id))

    @enrutador.patch(
        "/incidentes/{incidente_id}",
        response_model=IncidenteRespuesta,
        responses={404: {"model": ErrorRespuesta}, **_ERRORES},
    )
    def actualizar_incidente(
        incidente_id: UUID,
        datos: ActualizarIncidenteSolicitud,
        servicio: ServicioIncidentes = Depends(obtener_servicio),
    ) -> IncidenteRespuesta:
        return _a_respuesta(servicio.actualizar(incidente_id, datos.estado, datos.nota))

    return enrutador


def _a_respuesta(vista: IncidenteVisible) -> IncidenteRespuesta:
    incidente = vista.incidente
    return IncidenteRespuesta(
        id=incidente.id,
        codigo_institucion=incidente.codigo_institucion,
        tipo_servicio=incidente.tipo_servicio,
        nivel_impacto=incidente.nivel_impacto,
        personas_afectadas=incidente.personas_afectadas,
        prioridad=incidente.prioridad,
        plazo_objetivo_horas=vista.plazo_objetivo_horas,
        estado=incidente.estado,
        asunto=incidente.asunto,
        descripcion=incidente.descripcion,
        reportado_por=incidente.reportado_por,
        resumen=incidente.resumen,
        nota_seguimiento=incidente.nota_seguimiento,
        creado_en=incidente.creado_en,
        actualizado_en=incidente.actualizado_en,
    )
