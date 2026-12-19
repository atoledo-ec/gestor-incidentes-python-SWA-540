"""Repositorio SQLAlchemy. Confirma o revierte cada escritura en esta capa."""

import logging
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from gestor_incidentes.domain.entities import (
    EstadoAtencion,
    Incidente,
    NivelImpacto,
    Prioridad,
    ResultadoListado,
    TipoServicio,
)
from gestor_incidentes.domain.exceptions import IncidenteDuplicadoError, IncidenteNoEncontradoError
from gestor_incidentes.infrastructure.models import IncidenteORM

logger = logging.getLogger("gestor_incidentes.infraestructura")


class ErrorPersistencia(Exception):
    """Fallo técnico de almacenamiento. El mensaje no sale hacia el cliente."""


class RepositorioSQLAlchemy:
    def __init__(self, sesion: Session) -> None:
        self._sesion = sesion

    def agregar(self, incidente: Incidente) -> Incidente:
        modelo = _modelo_desde(incidente)
        self._sesion.add(modelo)
        self._confirmar("agregar")
        self._sesion.refresh(modelo)
        return _entidad_desde(modelo)

    def obtener_por_id(self, incidente_id: UUID) -> Incidente | None:
        modelo = self._sesion.get(IncidenteORM, str(incidente_id))
        if modelo is None:
            return None
        return _entidad_desde(modelo)

    def actualizar(self, incidente: Incidente) -> Incidente:
        modelo = self._sesion.get(IncidenteORM, str(incidente.id))
        if modelo is None:
            raise IncidenteNoEncontradoError(incidente.id)
        modelo.estado = incidente.estado.value
        modelo.nota_seguimiento = incidente.nota_seguimiento
        modelo.actualizado_en = incidente.actualizado_en
        self._confirmar("actualizar")
        self._sesion.refresh(modelo)
        return _entidad_desde(modelo)

    def listar(
        self,
        *,
        codigo_institucion: str | None,
        estado: EstadoAtencion | None,
        prioridad: Prioridad | None,
        limite: int,
        desplazamiento: int,
    ) -> ResultadoListado:
        filtros = _condiciones(codigo_institucion, estado, prioridad)
        total = int(self._sesion.scalar(select(func.count()).select_from(IncidenteORM).where(*filtros)) or 0)
        sentencia = (
            select(IncidenteORM)
            .where(*filtros)
            .order_by(IncidenteORM.creado_en.desc(), IncidenteORM.id.desc())
            .offset(desplazamiento)
            .limit(limite)
        )
        modelos = self._sesion.scalars(sentencia).all()
        return ResultadoListado(total=total, elementos=[_entidad_desde(modelo) for modelo in modelos])

    def _confirmar(self, operacion: str) -> None:
        try:
            self._sesion.commit()
        except IntegrityError as exc:
            self._sesion.rollback()
            if _es_violacion_de_unicidad(exc):
                raise IncidenteDuplicadoError() from None
            logger.error("fallo_de_persistencia", extra={"operacion": operacion})
            raise ErrorPersistencia("No fue posible persistir el incidente.") from None
        except SQLAlchemyError:
            self._sesion.rollback()
            logger.error("fallo_de_persistencia", extra={"operacion": operacion})
            raise ErrorPersistencia("No fue posible persistir el incidente.") from None


def _condiciones(
    codigo_institucion: str | None,
    estado: EstadoAtencion | None,
    prioridad: Prioridad | None,
) -> list[object]:
    condiciones: list[object] = []
    if codigo_institucion is not None:
        condiciones.append(IncidenteORM.codigo_institucion == codigo_institucion)
    if estado is not None:
        condiciones.append(IncidenteORM.estado == estado.value)
    if prioridad is not None:
        condiciones.append(IncidenteORM.prioridad == prioridad.value)
    return condiciones


def _es_violacion_de_unicidad(exc: IntegrityError) -> bool:
    origen = getattr(exc, "orig", None)
    texto = str(origen if origen is not None else exc).lower()
    return "unique" in texto or "uq_incidente_negocio" in texto


def _modelo_desde(incidente: Incidente) -> IncidenteORM:
    return IncidenteORM(
        id=str(incidente.id),
        codigo_institucion=incidente.codigo_institucion,
        tipo_servicio=incidente.tipo_servicio.value,
        nivel_impacto=incidente.nivel_impacto.value,
        personas_afectadas=incidente.personas_afectadas,
        prioridad=incidente.prioridad.value,
        estado=incidente.estado.value,
        asunto=incidente.asunto,
        asunto_normalizado=incidente.asunto_normalizado,
        descripcion=incidente.descripcion,
        reportado_por=incidente.reportado_por,
        resumen=incidente.resumen,
        nota_seguimiento=incidente.nota_seguimiento,
        creado_en=incidente.creado_en,
        actualizado_en=incidente.actualizado_en,
    )


def _entidad_desde(modelo: IncidenteORM) -> Incidente:
    return Incidente(
        id=UUID(modelo.id),
        codigo_institucion=modelo.codigo_institucion,
        tipo_servicio=TipoServicio(modelo.tipo_servicio),
        nivel_impacto=NivelImpacto(modelo.nivel_impacto),
        personas_afectadas=modelo.personas_afectadas,
        prioridad=Prioridad(modelo.prioridad),
        estado=EstadoAtencion(modelo.estado),
        asunto=modelo.asunto,
        asunto_normalizado=modelo.asunto_normalizado,
        descripcion=modelo.descripcion,
        reportado_por=modelo.reportado_por,
        resumen=modelo.resumen,
        nota_seguimiento=modelo.nota_seguimiento,
        creado_en=_utc(modelo.creado_en),
        actualizado_en=_utc(modelo.actualizado_en),
    )


def _utc(valor: datetime) -> datetime:
    if valor.tzinfo is None:
        return valor.replace(tzinfo=timezone.utc)
    return valor.astimezone(timezone.utc)
