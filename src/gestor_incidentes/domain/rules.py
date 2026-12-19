"""Reglas puras de prioridad, deduplicación, plazos y transiciones."""

import re

from gestor_incidentes.domain.entities import EstadoAtencion, NivelImpacto, Prioridad, TipoServicio
from gestor_incidentes.domain.exceptions import (
    AsuntoInvalidoError,
    CodigoInstitucionInvalidoError,
    DatosLegadoInvalidosError,
    DescripcionInvalidaError,
    NotaInvalidaError,
    PersonasAfectadasInvalidoError,
    PrioridadInvalidaError,
    ReportanteInvalidoError,
    ResumenNoDisponibleError,
    TransicionEstadoInvalidaError,
)

ASUNTO_MIN = 5
ASUNTO_MAX = 160
DESCRIPCION_MIN = 10
DESCRIPCION_MAX = 4000
REPORTANTE_MIN = 3
REPORTANTE_MAX = 120
NOTA_MAX = 1000
RESUMEN_MAX = 2000
PERSONAS_AFECTADAS_MIN = 1
UMBRAL_AFECTACION_MASIVA = 100
CODIGO_INSTITUCION_REGEX = r"^[A-Z0-9][A-Z0-9_-]{1,31}$"
TICKET_LEGADO_REGEX = r"^[A-Za-z0-9][A-Za-z0-9_-]{1,40}$"

_ASISTENCIALES = frozenset(
    {
        TipoServicio.HISTORIA_CLINICA,
        TipoServicio.TELEMEDICINA,
        TipoServicio.AGENDA_CITAS,
    }
)
_ACADEMICOS_CRITICOS = frozenset({TipoServicio.PLATAFORMA_EDUCATIVA})

_ESCALAR_UN_NIVEL = {
    Prioridad.P4: Prioridad.P3,
    Prioridad.P3: Prioridad.P2,
    Prioridad.P2: Prioridad.P1,
    Prioridad.P1: Prioridad.P1,
}

_HORAS_DE_PLAZO = {
    Prioridad.P1: 1,
    Prioridad.P2: 4,
    Prioridad.P3: 24,
    Prioridad.P4: 72,
}

_TRANSICIONES: dict[EstadoAtencion, frozenset[EstadoAtencion]] = {
    EstadoAtencion.RECIBIDO: frozenset({EstadoAtencion.EN_ATENCION, EstadoAtencion.ESCALADO}),
    EstadoAtencion.EN_ATENCION: frozenset({EstadoAtencion.ESCALADO, EstadoAtencion.RESUELTO}),
    EstadoAtencion.ESCALADO: frozenset({EstadoAtencion.EN_ATENCION, EstadoAtencion.RESUELTO}),
    EstadoAtencion.RESUELTO: frozenset({EstadoAtencion.CERRADO, EstadoAtencion.EN_ATENCION}),
    EstadoAtencion.CERRADO: frozenset(),
}


def calcular_prioridad(
    tipo_servicio: TipoServicio,
    nivel_impacto: NivelImpacto,
    personas_afectadas: int = 1,
) -> Prioridad:
    """Asigna prioridad a partir del tipo de servicio, el impacto y las personas afectadas.

    Un servicio asistencial nunca baja de P3 y, si el impacto es alto o crítico, queda en P1.
    La plataforma educativa llega a P1 cuando el impacto es crítico o cuando el impacto es alto
    con afectación masiva (>= 100 personas).
    Si hay afectación masiva (>= 100 personas), la prioridad escala un nivel hacia arriba,
    respetando siempre el techo P2 de los servicios no esenciales (portal y correo).
    """
    if not isinstance(tipo_servicio, TipoServicio) or not isinstance(nivel_impacto, NivelImpacto):
        raise PrioridadInvalidaError(
            "La prioridad solo se calcula con un tipo de servicio y un nivel de impacto válidos."
        )
    if (
        isinstance(personas_afectadas, bool)
        or not isinstance(personas_afectadas, int)
        or personas_afectadas < PERSONAS_AFECTADAS_MIN
    ):
        raise PrioridadInvalidaError(
            f"La cantidad de personas afectadas debe ser un entero mayor o igual a {PERSONAS_AFECTADAS_MIN}."
        )

    asistencial = tipo_servicio in _ASISTENCIALES
    academico_critico = tipo_servicio in _ACADEMICOS_CRITICOS

    if nivel_impacto is NivelImpacto.CRITICO:
        base = Prioridad.P1 if (asistencial or academico_critico) else Prioridad.P2
    elif nivel_impacto is NivelImpacto.ALTO:
        base = Prioridad.P1 if asistencial else Prioridad.P2
    elif nivel_impacto is NivelImpacto.MEDIO:
        base = Prioridad.P2 if asistencial else Prioridad.P3
    elif nivel_impacto is NivelImpacto.BAJO:
        base = Prioridad.P3 if asistencial else Prioridad.P4
    else:
        raise PrioridadInvalidaError("El nivel de impacto no es válido.")

    if personas_afectadas >= UMBRAL_AFECTACION_MASIVA:
        escalada = _ESCALAR_UN_NIVEL[base]
        if not asistencial and not academico_critico and escalada is Prioridad.P1:
            return Prioridad.P2
        return escalada
    return base


def validar_personas_afectadas(valor: int) -> int:
    """Exige un entero estricto mayor o igual a 1."""
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < PERSONAS_AFECTADAS_MIN:
        raise PersonasAfectadasInvalidoError(
            f"La cantidad de personas afectadas debe ser un entero mayor o igual a {PERSONAS_AFECTADAS_MIN}."
        )
    return valor


def horas_de_plazo(prioridad: Prioridad) -> int:
    """Horas objetivo de primera respuesta derivadas de la prioridad."""
    if not isinstance(prioridad, Prioridad):
        raise PrioridadInvalidaError("La prioridad indicada no es válida.")
    return _HORAS_DE_PLAZO[prioridad]


def validar_transicion(actual: EstadoAtencion, nuevo: EstadoAtencion) -> None:
    """Permite solo el grafo de atención. Cerrado es terminal."""
    if not isinstance(actual, EstadoAtencion) or not isinstance(nuevo, EstadoAtencion):
        raise TransicionEstadoInvalidaError("Los estados de atención no son válidos.")
    if nuevo not in _TRANSICIONES[actual]:
        raise TransicionEstadoInvalidaError(
            f"No se puede pasar de {actual.value} a {nuevo.value}."
        )


def validar_codigo_institucion(codigo: str) -> str:
    """Normaliza el código a mayúsculas y exige el formato institucional."""
    if not isinstance(codigo, str):
        raise CodigoInstitucionInvalidoError("El código de institución debe ser texto.")
    limpio = codigo.strip().upper()
    if re.fullmatch(CODIGO_INSTITUCION_REGEX, limpio) is None:
        raise CodigoInstitucionInvalidoError(
            "El código de institución debe tener de 2 a 32 caracteres y usar letras, números, guion o guion bajo."
        )
    return limpio


def validar_ticket_legado(ticket_id: str) -> str:
    """Acepta el identificador externo sin cambiar sus mayúsculas."""
    if not isinstance(ticket_id, str):
        raise DatosLegadoInvalidosError("El identificador del ticket heredado no es válido.")
    limpio = ticket_id.strip()
    if re.fullmatch(TICKET_LEGADO_REGEX, limpio) is None:
        raise DatosLegadoInvalidosError("El identificador del ticket heredado no es válido.")
    return limpio


def preparar_asunto(asunto: str) -> tuple[str, str]:
    """Devuelve el asunto visible y la clave normalizada usada para detectar duplicados."""
    if not isinstance(asunto, str):
        raise AsuntoInvalidoError("El asunto debe ser texto.")
    visible = " ".join(asunto.split())
    normalizado = visible.lower()
    if not ASUNTO_MIN <= len(normalizado) <= ASUNTO_MAX:
        raise AsuntoInvalidoError(
            f"El asunto debe tener entre {ASUNTO_MIN} y {ASUNTO_MAX} caracteres útiles."
        )
    return visible, normalizado


def validar_descripcion(texto: str) -> str:
    if not isinstance(texto, str):
        raise DescripcionInvalidaError("La descripción debe ser texto.")
    limpia = texto.strip()
    if not DESCRIPCION_MIN <= len(limpia) <= DESCRIPCION_MAX:
        raise DescripcionInvalidaError(
            f"La descripción debe tener entre {DESCRIPCION_MIN} y {DESCRIPCION_MAX} caracteres."
        )
    return limpia


def validar_reportado_por(texto: str) -> str:
    if not isinstance(texto, str):
        raise ReportanteInvalidoError("La persona o mesa que reporta debe ser texto.")
    limpio = " ".join(texto.split())
    if not REPORTANTE_MIN <= len(limpio) <= REPORTANTE_MAX:
        raise ReportanteInvalidoError(
            f"Quien reporta debe tener entre {REPORTANTE_MIN} y {REPORTANTE_MAX} caracteres."
        )
    return limpio


def validar_nota(nota: str) -> str:
    if not isinstance(nota, str):
        raise NotaInvalidaError("La nota de seguimiento debe ser texto.")
    limpia = " ".join(nota.split())
    if not 1 <= len(limpia) <= NOTA_MAX:
        raise NotaInvalidaError(f"La nota debe tener entre 1 y {NOTA_MAX} caracteres.")
    return limpia


def validar_resumen(resumen: str) -> str:
    """Acepta el texto del puerto de resumen. No lo registra ni lo devuelve en el error."""
    if not isinstance(resumen, str):
        raise ResumenNoDisponibleError()
    limpio = resumen.strip()
    if not limpio or len(limpio) > RESUMEN_MAX:
        raise ResumenNoDisponibleError()
    return limpio
