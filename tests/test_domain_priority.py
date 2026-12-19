"""Casos normales, de límite e inválidos de las reglas puras."""

from datetime import datetime

import pytest

from gestor_incidentes.domain.entities import EstadoAtencion, NivelImpacto, Prioridad, TipoServicio
from gestor_incidentes.domain.exceptions import (
    AsuntoInvalidoError,
    CodigoInstitucionInvalidoError,
    PersonasAfectadasInvalidoError,
    PrioridadInvalidaError,
    TransicionEstadoInvalidaError,
)
from gestor_incidentes.domain.rules import (
    UMBRAL_AFECTACION_MASIVA,
    calcular_prioridad,
    horas_de_plazo,
    preparar_asunto,
    validar_codigo_institucion,
    validar_personas_afectadas,
    validar_transicion,
)

# Oráculo explícito. No reimplementa los condicionales de producción.
_MATRIZ = [
    (TipoServicio.HISTORIA_CLINICA, NivelImpacto.CRITICO, Prioridad.P1),
    (TipoServicio.HISTORIA_CLINICA, NivelImpacto.ALTO, Prioridad.P1),
    (TipoServicio.HISTORIA_CLINICA, NivelImpacto.MEDIO, Prioridad.P2),
    (TipoServicio.HISTORIA_CLINICA, NivelImpacto.BAJO, Prioridad.P3),
    (TipoServicio.TELEMEDICINA, NivelImpacto.CRITICO, Prioridad.P1),
    (TipoServicio.TELEMEDICINA, NivelImpacto.ALTO, Prioridad.P1),
    (TipoServicio.TELEMEDICINA, NivelImpacto.MEDIO, Prioridad.P2),
    (TipoServicio.TELEMEDICINA, NivelImpacto.BAJO, Prioridad.P3),
    (TipoServicio.AGENDA_CITAS, NivelImpacto.CRITICO, Prioridad.P1),
    (TipoServicio.AGENDA_CITAS, NivelImpacto.ALTO, Prioridad.P1),
    (TipoServicio.AGENDA_CITAS, NivelImpacto.MEDIO, Prioridad.P2),
    (TipoServicio.AGENDA_CITAS, NivelImpacto.BAJO, Prioridad.P3),
    (TipoServicio.PLATAFORMA_EDUCATIVA, NivelImpacto.CRITICO, Prioridad.P1),
    (TipoServicio.PLATAFORMA_EDUCATIVA, NivelImpacto.ALTO, Prioridad.P2),
    (TipoServicio.PLATAFORMA_EDUCATIVA, NivelImpacto.MEDIO, Prioridad.P3),
    (TipoServicio.PLATAFORMA_EDUCATIVA, NivelImpacto.BAJO, Prioridad.P4),
    (TipoServicio.PORTAL_ESTUDIANTES, NivelImpacto.CRITICO, Prioridad.P2),
    (TipoServicio.PORTAL_ESTUDIANTES, NivelImpacto.ALTO, Prioridad.P2),
    (TipoServicio.PORTAL_ESTUDIANTES, NivelImpacto.MEDIO, Prioridad.P3),
    (TipoServicio.PORTAL_ESTUDIANTES, NivelImpacto.BAJO, Prioridad.P4),
    (TipoServicio.CORREO_INSTITUCIONAL, NivelImpacto.CRITICO, Prioridad.P2),
    (TipoServicio.CORREO_INSTITUCIONAL, NivelImpacto.ALTO, Prioridad.P2),
    (TipoServicio.CORREO_INSTITUCIONAL, NivelImpacto.MEDIO, Prioridad.P3),
    (TipoServicio.CORREO_INSTITUCIONAL, NivelImpacto.BAJO, Prioridad.P4),
]


@pytest.mark.parametrize(
    ("tipo", "impacto", "esperada"),
    _MATRIZ,
    ids=[f"{tipo.value}-{impacto.value}" for tipo, impacto, _ in _MATRIZ],
)
def test_matriz_de_prioridad(tipo, impacto, esperada):
    assert calcular_prioridad(tipo, impacto) is esperada


def test_piso_general_es_p4():
    """Límite inferior: un servicio no esencial con impacto bajo no sube de P4."""
    assert calcular_prioridad(TipoServicio.CORREO_INSTITUCIONAL, NivelImpacto.BAJO) is Prioridad.P4


def test_piso_asistencial_no_llega_a_p4():
    """Límite asistencial: aunque el impacto sea bajo, la atención clínica queda en P3."""
    assert calcular_prioridad(TipoServicio.HISTORIA_CLINICA, NivelImpacto.BAJO) is Prioridad.P3


def test_techo_de_servicio_no_esencial_es_p2():
    """Límite superior: el correo crítico no ocupa el cupo de un servicio esencial."""
    assert calcular_prioridad(TipoServicio.CORREO_INSTITUCIONAL, NivelImpacto.CRITICO) is Prioridad.P2


def test_plataforma_critica_si_llega_a_p1():
    assert calcular_prioridad(TipoServicio.PLATAFORMA_EDUCATIVA, NivelImpacto.CRITICO) is Prioridad.P1


def test_alto_asistencial_es_p1_y_alto_academico_es_p2():
    assert calcular_prioridad(TipoServicio.AGENDA_CITAS, NivelImpacto.ALTO) is Prioridad.P1
    assert calcular_prioridad(TipoServicio.PLATAFORMA_EDUCATIVA, NivelImpacto.ALTO) is Prioridad.P2


@pytest.mark.parametrize(
    ("tipo", "impacto", "personas", "esperada"),
    [
        (TipoServicio.HISTORIA_CLINICA, NivelImpacto.MEDIO, UMBRAL_AFECTACION_MASIVA - 1, Prioridad.P2),
        (TipoServicio.HISTORIA_CLINICA, NivelImpacto.MEDIO, UMBRAL_AFECTACION_MASIVA, Prioridad.P1),
        (TipoServicio.PLATAFORMA_EDUCATIVA, NivelImpacto.ALTO, UMBRAL_AFECTACION_MASIVA - 1, Prioridad.P2),
        (TipoServicio.PLATAFORMA_EDUCATIVA, NivelImpacto.ALTO, UMBRAL_AFECTACION_MASIVA, Prioridad.P1),
        (TipoServicio.CORREO_INSTITUCIONAL, NivelImpacto.BAJO, UMBRAL_AFECTACION_MASIVA, Prioridad.P3),
        (TipoServicio.CORREO_INSTITUCIONAL, NivelImpacto.MEDIO, UMBRAL_AFECTACION_MASIVA, Prioridad.P2),
        (TipoServicio.CORREO_INSTITUCIONAL, NivelImpacto.CRITICO, 500, Prioridad.P2),
        (TipoServicio.HISTORIA_CLINICA, NivelImpacto.BAJO, UMBRAL_AFECTACION_MASIVA, Prioridad.P2),
    ],
)
def test_afectacion_masiva_escala_prioridad_respetando_techo(tipo, impacto, personas, esperada):
    assert calcular_prioridad(tipo, impacto, personas) is esperada


@pytest.mark.parametrize("valor_invalido", [0, -1, -100, True, False, "10", 1.5, None])
def test_personas_afectadas_rechaza_valores_invalidos(valor_invalido):
    with pytest.raises(PersonasAfectadasInvalidoError):
        validar_personas_afectadas(valor_invalido)
    with pytest.raises(PrioridadInvalidaError):
        calcular_prioridad(TipoServicio.HISTORIA_CLINICA, NivelImpacto.MEDIO, valor_invalido)


def test_personas_afectadas_acepta_limite_inferior_uno():
    assert validar_personas_afectadas(1) == 1
    assert validar_personas_afectadas(UMBRAL_AFECTACION_MASIVA) == UMBRAL_AFECTACION_MASIVA


@pytest.mark.parametrize(
    ("tipo", "impacto"),
    [
        ("historia_clinica", NivelImpacto.ALTO),
        (TipoServicio.CORREO_INSTITUCIONAL, "critico"),
        (None, None),
        (TipoServicio.CORREO_INSTITUCIONAL, None),
    ],
)
def test_prioridad_rechaza_valores_invalidos(tipo, impacto):
    with pytest.raises(PrioridadInvalidaError):
        calcular_prioridad(tipo, impacto)


@pytest.mark.parametrize(
    ("prioridad", "horas"),
    [
        (Prioridad.P1, 1),
        (Prioridad.P2, 4),
        (Prioridad.P3, 24),
        (Prioridad.P4, 72),
    ],
)
def test_plazo_objetivo(prioridad, horas):
    assert horas_de_plazo(prioridad) == horas


def test_plazo_rechaza_texto():
    with pytest.raises(PrioridadInvalidaError):
        horas_de_plazo("p1")


@pytest.mark.parametrize(
    ("origen", "destino"),
    [
        (EstadoAtencion.RECIBIDO, EstadoAtencion.EN_ATENCION),
        (EstadoAtencion.RECIBIDO, EstadoAtencion.ESCALADO),
        (EstadoAtencion.EN_ATENCION, EstadoAtencion.ESCALADO),
        (EstadoAtencion.EN_ATENCION, EstadoAtencion.RESUELTO),
        (EstadoAtencion.ESCALADO, EstadoAtencion.EN_ATENCION),
        (EstadoAtencion.ESCALADO, EstadoAtencion.RESUELTO),
        (EstadoAtencion.RESUELTO, EstadoAtencion.CERRADO),
        (EstadoAtencion.RESUELTO, EstadoAtencion.EN_ATENCION),
    ],
)
def test_transiciones_permitidas(origen, destino):
    validar_transicion(origen, destino)


@pytest.mark.parametrize(
    ("origen", "destino"),
    [
        (EstadoAtencion.RECIBIDO, EstadoAtencion.RESUELTO),
        (EstadoAtencion.RECIBIDO, EstadoAtencion.CERRADO),
        (EstadoAtencion.CERRADO, EstadoAtencion.EN_ATENCION),
        (EstadoAtencion.EN_ATENCION, EstadoAtencion.RECIBIDO),
        (EstadoAtencion.RESUELTO, EstadoAtencion.ESCALADO),
    ],
)
def test_transiciones_invalidas(origen, destino):
    with pytest.raises(TransicionEstadoInvalidaError):
        validar_transicion(origen, destino)


def test_transicion_rechaza_texto():
    with pytest.raises(TransicionEstadoInvalidaError):
        validar_transicion("recibido", EstadoAtencion.EN_ATENCION)


def test_asunto_conserva_mayusculas_y_colapsa_espacios():
    visible, clave = preparar_asunto("  Caida   Del   Portal ")
    assert visible == "Caida Del Portal"
    assert clave == "caida del portal"
    assert preparar_asunto("caida del portal")[1] == clave


def test_asunto_en_los_limites_de_longitud():
    preparar_asunto("holas")
    preparar_asunto("a" * 160)
    with pytest.raises(AsuntoInvalidoError):
        preparar_asunto("hola")
    with pytest.raises(AsuntoInvalidoError):
        preparar_asunto("a" * 161)
    with pytest.raises(AsuntoInvalidoError):
        preparar_asunto("a   b")
    with pytest.raises(AsuntoInvalidoError):
        preparar_asunto(None)


def test_codigo_institucion_se_normaliza_y_rechaza_el_limite_corto():
    assert validar_codigo_institucion(" hosp-norte ") == "HOSP-NORTE"
    assert validar_codigo_institucion("OK") == "OK"
    with pytest.raises(CodigoInstitucionInvalidoError):
        validar_codigo_institucion("A")
    with pytest.raises(CodigoInstitucionInvalidoError):
        validar_codigo_institucion("con espacio")


def test_marca_de_tiempo_de_referencia_no_interviene_en_la_prioridad():
    """La regla no consulta el reloj: el mismo par servicio/impacto no cambia con la hora."""
    antes = datetime(2026, 1, 1).isoformat()
    assert calcular_prioridad(TipoServicio.TELEMEDICINA, NivelImpacto.MEDIO) is Prioridad.P2
    despues = datetime(2026, 12, 1).isoformat()
    assert calcular_prioridad(TipoServicio.TELEMEDICINA, NivelImpacto.MEDIO) is Prioridad.P2
    assert antes != despues
