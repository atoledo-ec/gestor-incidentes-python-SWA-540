"""Adaptador heredado con catálogo stub y puerto simulado mediante Mock."""

from unittest.mock import Mock
from uuid import UUID

import pytest

from gestor_incidentes.application.services import CrearIncidenteComando, ServicioIncidentes
from gestor_incidentes.domain.entities import (
    EstadoAtencion,
    NivelImpacto,
    Prioridad,
    ResultadoListado,
    TicketExterno,
    TipoServicio,
)
from gestor_incidentes.domain.exceptions import (
    DatosLegadoInvalidosError,
    ResumenNoDisponibleError,
    TicketLegadoNoEncontradoError,
)
from gestor_incidentes.infrastructure.legacy_adapter import (
    CANALES_HEREDADOS,
    SistemaHeredadoSimulado,
    traducir_ticket_legado,
)


class RepositorioStub:
    def __init__(self) -> None:
        self.guardados = []

    def agregar(self, incidente):
        self.guardados.append(incidente)
        return incidente

    def obtener_por_id(self, incidente_id: UUID):
        return next((item for item in self.guardados if item.id == incidente_id), None)

    def actualizar(self, incidente):
        raise AssertionError("esta prueba no actualiza")

    def listar(self, **_kwargs) -> ResultadoListado:
        raise AssertionError("esta prueba no lista")


class ResumenStub:
    def __init__(self) -> None:
        self.llamadas = []

    def resumir(self, *, asunto, descripcion, tipo_servicio, nivel_impacto) -> str:
        self.llamadas.append(
            {
                "asunto": asunto,
                "descripcion": descripcion,
                "tipo_servicio": tipo_servicio,
                "nivel_impacto": nivel_impacto,
            }
        )
        return "resumen de prueba"


def _payload(**cambios):
    base = {
        "ticket_id": "LEG-9",
        "org_code": "hosp-norte",
        "channel": "TELEHEALTH",
        "severity": "SEV2",
        "affected_users": 35,
        "headline": "Video consulta no conecta",
        "narrative": "La sala de telemedicina queda en negro al iniciar la atencion.",
        "opened_by": "Admision central",
        "internal_note": "dato que no debe entrar al dominio",
    }
    base.update(cambios)
    return base


def test_traduce_una_estructura_distinta_e_ignora_campos_extra():
    ticket = traducir_ticket_legado(_payload())
    assert isinstance(ticket, TicketExterno)
    assert ticket.codigo_institucion == "hosp-norte"
    assert ticket.tipo_servicio is TipoServicio.TELEMEDICINA
    assert ticket.nivel_impacto is NivelImpacto.ALTO
    assert ticket.personas_afectadas == 35
    assert ticket.asunto == "Video consulta no conecta"
    assert not hasattr(ticket, "internal_note")
    assert not hasattr(ticket, "channel")


@pytest.mark.parametrize("canal,tipo", list(CANALES_HEREDADOS.items()))
def test_cada_canal_heredado_tiene_un_servicio(canal, tipo):
    ticket = traducir_ticket_legado(_payload(channel=canal))
    assert ticket.tipo_servicio is tipo


def test_canal_y_severidad_desconocidos_no_devuelven_el_payload():
    with pytest.raises(DatosLegadoInvalidosError):
        traducir_ticket_legado(_payload(channel="FAX"))
    with pytest.raises(DatosLegadoInvalidosError):
        traducir_ticket_legado(_payload(severity="SEV9"))
    with pytest.raises(DatosLegadoInvalidosError):
        traducir_ticket_legado(_payload(affected_users=0))
    with pytest.raises(DatosLegadoInvalidosError):
        traducir_ticket_legado(_payload(affected_users=True))
    with pytest.raises(DatosLegadoInvalidosError):
        traducir_ticket_legado({"channel": "MAIL"})
    with pytest.raises(DatosLegadoInvalidosError):
        traducir_ticket_legado(["no", "es", "un", "mapa"])


def test_catalogo_stub_traduce_y_el_desconocido_falla():
    sistema = SistemaHeredadoSimulado(
        {
            "LEG-9": _payload(),
        }
    )
    ticket = sistema.obtener_ticket("LEG-9")
    assert ticket.tipo_servicio is TipoServicio.TELEMEDICINA
    with pytest.raises(TicketLegadoNoEncontradoError):
        sistema.obtener_ticket("LEG-0")


def test_importar_usa_el_puerto_simulado_y_no_persiste_si_el_legado_falla():
    sistema = Mock()
    sistema.obtener_ticket.return_value = traducir_ticket_legado(_payload())
    repositorio = RepositorioStub()
    resumen = ResumenStub()
    servicio = ServicioIncidentes(repositorio, resumen)

    vista = servicio.importar_desde_legado("LEG-9", sistema)

    sistema.obtener_ticket.assert_called_once_with("LEG-9")
    assert len(repositorio.guardados) == 1
    assert vista.incidente.codigo_institucion == "HOSP-NORTE"
    assert vista.incidente.prioridad is Prioridad.P1
    assert vista.incidente.estado is EstadoAtencion.RECIBIDO
    assert vista.plazo_objetivo_horas == 1
    assert resumen.llamadas[0]["descripcion"].startswith("La sala de telemedicina")
    assert vista.incidente.resumen == "resumen de prueba"

    sistema.obtener_ticket.side_effect = TicketLegadoNoEncontradoError("LEG-404")
    with pytest.raises(TicketLegadoNoEncontradoError):
        servicio.importar_desde_legado("LEG-404", sistema)
    assert len(repositorio.guardados) == 1


def test_resumen_vacio_no_persiste():
    resumen = Mock()
    resumen.resumir.return_value = "   "
    repositorio = RepositorioStub()
    servicio = ServicioIncidentes(repositorio, resumen)
    with pytest.raises(ResumenNoDisponibleError):
        servicio.crear(
            CrearIncidenteComando(
                codigo_institucion="hosp-norte",
                tipo_servicio=TipoServicio.TELEMEDICINA,
                nivel_impacto=NivelImpacto.ALTO,
                personas_afectadas=35,
                asunto="Video consulta no conecta",
                descripcion="La sala de telemedicina queda en negro al iniciar la atencion.",
                reportado_por="Admision central",
            )
        )
    resumen.resumir.assert_called_once()
    assert repositorio.guardados == []
