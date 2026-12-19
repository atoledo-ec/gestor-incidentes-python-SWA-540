"""Persistencia real sobre SQLite temporal."""

from dataclasses import replace
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import inspect

from gestor_incidentes.domain.entities import (
    EstadoAtencion,
    Incidente,
    NivelImpacto,
    Prioridad,
    TipoServicio,
)
from gestor_incidentes.domain.exceptions import IncidenteDuplicadoError, IncidenteNoEncontradoError
from gestor_incidentes.infrastructure.database import crear_fabrica_sesiones
from gestor_incidentes.infrastructure.repositories import RepositorioSQLAlchemy


def _nuevo(**cambios):
    creado = cambios.pop("creado_en", datetime(2026, 5, 1, tzinfo=timezone.utc))
    actualizado = cambios.pop("actualizado_en", creado)
    asunto = cambios.pop("asunto", "Falla de correo institucional")
    datos = {
        "id": uuid4(),
        "codigo_institucion": "UNI-ANDINA",
        "tipo_servicio": TipoServicio.CORREO_INSTITUCIONAL,
        "nivel_impacto": NivelImpacto.BAJO,
        "personas_afectadas": 15,
        "prioridad": Prioridad.P4,
        "estado": EstadoAtencion.RECIBIDO,
        "asunto": asunto,
        "asunto_normalizado": " ".join(asunto.split()).lower(),
        "descripcion": "El correo no entrega mensajes a la facultad desde la mañana.",
        "reportado_por": "Mesa de ayuda",
        "resumen": "Resumen de prueba para el repositorio.",
        "nota_seguimiento": None,
        "creado_en": creado,
        "actualizado_en": actualizado,
    }
    datos.update(cambios)
    return Incidente(**datos)


def test_la_tabla_tiene_la_restriccion_unica_de_negocio(sesion):
    restricciones = inspect(sesion.get_bind()).get_unique_constraints("incidentes")
    columnas = {frozenset(item["column_names"]) for item in restricciones}
    assert frozenset({"codigo_institucion", "tipo_servicio", "asunto_normalizado"}) in columnas


def test_agregar_y_leer_en_otra_sesion(sesion):
    repo = RepositorioSQLAlchemy(sesion)
    creado = repo.agregar(_nuevo())
    otra = crear_fabrica_sesiones(sesion.get_bind())()
    try:
        leido = RepositorioSQLAlchemy(otra).obtener_por_id(creado.id)
    finally:
        otra.close()
    assert leido is not None
    assert leido.asunto == "Falla de correo institucional"
    assert leido.descripcion.startswith("El correo")
    assert leido.estado is EstadoAtencion.RECIBIDO


def test_duplicado_revierte_y_la_sesion_sigue_util(sesion):
    repo = RepositorioSQLAlchemy(sesion)
    repo.agregar(_nuevo())
    with pytest.raises(IncidenteDuplicadoError):
        repo.agregar(_nuevo(id=uuid4()))
    repo.agregar(
        _nuevo(
            asunto="Falla de agenda de citas",
            tipo_servicio=TipoServicio.AGENDA_CITAS,
            nivel_impacto=NivelImpacto.ALTO,
            prioridad=Prioridad.P1,
        )
    )
    otra = crear_fabrica_sesiones(sesion.get_bind())()
    try:
        listado = RepositorioSQLAlchemy(otra).listar(
            codigo_institucion=None,
            estado=None,
            prioridad=None,
            limite=20,
            desplazamiento=0,
        )
    finally:
        otra.close()
    assert listado.total == 2


def test_obtener_desconocido_devuelve_none(sesion):
    assert RepositorioSQLAlchemy(sesion).obtener_por_id(uuid4()) is None


def test_actualizar_desconocido_falla_sin_crear_fila(sesion):
    with pytest.raises(IncidenteNoEncontradoError):
        RepositorioSQLAlchemy(sesion).actualizar(_nuevo())
    total = RepositorioSQLAlchemy(sesion).listar(
        codigo_institucion=None,
        estado=None,
        prioridad=None,
        limite=10,
        desplazamiento=0,
    ).total
    assert total == 0


def test_actualizar_queda_confirmado(sesion):
    repo = RepositorioSQLAlchemy(sesion)
    creado = repo.agregar(_nuevo())
    cambiado = replace(
        creado,
        estado=EstadoAtencion.EN_ATENCION,
        nota_seguimiento="Turno de la tarde avisado",
        actualizado_en=datetime(2026, 5, 2, tzinfo=timezone.utc),
    )
    repo.actualizar(cambiado)
    otra = crear_fabrica_sesiones(sesion.get_bind())()
    try:
        leido = RepositorioSQLAlchemy(otra).obtener_por_id(creado.id)
    finally:
        otra.close()
    assert leido is not None
    assert leido.estado is EstadoAtencion.EN_ATENCION
    assert leido.nota_seguimiento == "Turno de la tarde avisado"


def test_listar_filtra_y_pagina_del_mas_reciente_al_mas_antiguo(sesion):
    repo = RepositorioSQLAlchemy(sesion)
    antiguo = repo.agregar(
        _nuevo(asunto="Falla antigua de correo", creado_en=datetime(2026, 4, 1, tzinfo=timezone.utc))
    )
    medio = repo.agregar(
        _nuevo(
            asunto="Falla de mayo del portal",
            tipo_servicio=TipoServicio.PORTAL_ESTUDIANTES,
            prioridad=Prioridad.P3,
            nivel_impacto=NivelImpacto.MEDIO,
            creado_en=datetime(2026, 5, 1, tzinfo=timezone.utc),
        )
    )
    reciente = repo.agregar(
        _nuevo(
            asunto="Falla reciente de historia",
            codigo_institucion="HOSP-NORTE",
            tipo_servicio=TipoServicio.HISTORIA_CLINICA,
            nivel_impacto=NivelImpacto.CRITICO,
            prioridad=Prioridad.P1,
            creado_en=datetime(2026, 6, 1, tzinfo=timezone.utc),
        )
    )
    repo.actualizar(
        replace(antiguo, estado=EstadoAtencion.RESUELTO, actualizado_en=datetime(2026, 6, 2, tzinfo=timezone.utc))
    )

    pagina = repo.listar(
        codigo_institucion=None,
        estado=None,
        prioridad=None,
        limite=1,
        desplazamiento=1,
    )
    assert pagina.total == 3
    assert [item.id for item in pagina.elementos] == [medio.id]

    por_institucion = repo.listar(
        codigo_institucion="HOSP-NORTE",
        estado=None,
        prioridad=Prioridad.P1,
        limite=20,
        desplazamiento=0,
    )
    assert por_institucion.total == 1
    assert por_institucion.elementos[0].id == reciente.id

    resueltos = repo.listar(
        codigo_institucion="UNI-ANDINA",
        estado=EstadoAtencion.RESUELTO,
        prioridad=None,
        limite=20,
        desplazamiento=0,
    )
    assert resueltos.total == 1
    assert resueltos.elementos[0].id == antiguo.id


def test_la_misma_clave_en_otra_institucion_no_es_duplicado(sesion):
    repo = RepositorioSQLAlchemy(sesion)
    repo.agregar(_nuevo())
    repo.agregar(_nuevo(id=uuid4(), codigo_institucion="HOSP-NORTE"))
    assert repo.listar(
        codigo_institucion=None,
        estado=None,
        prioridad=None,
        limite=10,
        desplazamiento=0,
    ).total == 2


def test_casos_de_uso_no_dependen_de_sqlalchemy_ni_de_fastapi():
    from pathlib import Path

    raiz = Path(__file__).resolve().parents[1] / "src" / "gestor_incidentes"
    for relativo in (
        "domain/entities.py",
        "domain/rules.py",
        "domain/ports.py",
        "domain/exceptions.py",
        "application/services.py",
    ):
        texto = (raiz / relativo).read_text(encoding="utf-8").lower()
        assert "sqlalchemy" not in texto
        assert "fastapi" not in texto
        assert "infrastructure" not in texto
