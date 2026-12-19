"""Perfilado de rendimiento con cProfile y pstats sobre casos de uso y SQLite real.

Uso:
    python scripts/profile_app.py
"""

from __future__ import annotations

import cProfile
import io
import pstats
import tempfile
import time
from pathlib import Path

from gestor_incidentes.application.services import (
    ConsultaIncidentes,
    CrearIncidenteComando,
    ServicioIncidentes,
)
from gestor_incidentes.domain.entities import EstadoAtencion, NivelImpacto, TipoServicio
from gestor_incidentes.infrastructure.database import (
    crear_fabrica_sesiones,
    crear_motor,
    crear_tablas,
)
from gestor_incidentes.infrastructure.repositories import RepositorioSQLAlchemy
from gestor_incidentes.infrastructure.resumen import ResumenDeterminista


def _ejecutar_carga_de_trabajo(iteraciones: int = 250) -> None:
    servicios = list(TipoServicio)
    impactos = list(NivelImpacto)

    with tempfile.TemporaryDirectory(prefix="perfil_incidentes_") as tmp:
        motor = crear_motor(f"sqlite:///{Path(tmp) / 'perfil.db'}")
        crear_tablas(motor)
        fabrica = crear_fabrica_sesiones(motor)
        resumen = ResumenDeterminista()

        try:
            ids = []
            for i in range(iteraciones):
                with fabrica() as sesion:
                    servicio = ServicioIncidentes(RepositorioSQLAlchemy(sesion), resumen)
                    creado = servicio.crear(
                        CrearIncidenteComando(
                            codigo_institucion="HOSP-NORTE" if i % 2 == 0 else "UNI-ANDINA",
                            tipo_servicio=servicios[i % len(servicios)],
                            nivel_impacto=impactos[i % len(impactos)],
                            personas_afectadas=15 + (i % 150),
                            asunto=f"Incidente perfilado numero {i}",
                            descripcion="Evento de prueba para medir tiempos en dominio, servicios y SQLAlchemy.",
                            reportado_por="Perfilador automatico",
                        )
                    )
                    ids.append(creado.incidente.id)

            for incidente_id in ids[:50]:
                with fabrica() as sesion:
                    servicio = ServicioIncidentes(RepositorioSQLAlchemy(sesion), resumen)
                    servicio.consultar(incidente_id)
                    servicio.actualizar(incidente_id, EstadoAtencion.EN_ATENCION, "Asignado a soporte")

            for desplazamiento in range(0, 100, 20):
                with fabrica() as sesion:
                    servicio = ServicioIncidentes(RepositorioSQLAlchemy(sesion), resumen)
                    servicio.listar(ConsultaIncidentes(limite=20, desplazamiento=desplazamiento))
        finally:
            motor.dispose()


def main() -> None:
    perfilador = cProfile.Profile()
    inicio = time.perf_counter()
    perfilador.enable()
    _ejecutar_carga_de_trabajo(iteraciones=250)
    perfilador.disable()
    duracion = time.perf_counter() - inicio

    print(f"Perfilado completado (250 altas + 50 consultas/actualizaciones + 5 listados) en {duracion:.3f} s\n")

    print("=== Top 20 funciones por tiempo acumulado (cumtime) ===")
    buf_cum = io.StringIO()
    pstats.Stats(perfilador, stream=buf_cum).strip_dirs().sort_stats("cumtime").print_stats(20)
    print(buf_cum.getvalue())

    print("=== Top 15 funciones por tiempo propio (tottime) ===")
    buf_tot = io.StringIO()
    pstats.Stats(perfilador, stream=buf_tot).strip_dirs().sort_stats("tottime").print_stats(15)
    print(buf_tot.getvalue())


if __name__ == "__main__":
    main()
