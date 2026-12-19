"""Prueba de carga con dos niveles de concurrencia contra la API FastAPI/Uvicorn.

Uso:
    python scripts/load_test.py
    python scripts/load_test.py --base-url http://127.0.0.1:8000
"""

from __future__ import annotations

import argparse
import socket
import statistics
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from uuid import uuid4

import httpx
import uvicorn

from gestor_incidentes.config import Settings
from gestor_incidentes.main import crear_aplicacion


def _puerto_libre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _percentil(valores_ordenados: list[float], p: float) -> float:
    if not valores_ordenados:
        return 0.0
    indice = (len(valores_ordenados) - 1) * p
    bajo = int(indice)
    alto = min(bajo + 1, len(valores_ordenados) - 1)
    frac = indice - bajo
    return valores_ordenados[bajo] + (valores_ordenados[alto] - valores_ordenados[bajo]) * frac


def _ejecutar_escenario(
    base_url: str,
    *,
    nombre: str,
    concurrencia: int,
    total_solicitudes: int,
) -> dict[str, object]:
    latencias_ms: list[float] = []
    exitosas = 0
    errores = 0
    codigos: dict[int, int] = {}

    def tarea(indice: int) -> tuple[int, float]:
        inicio = time.perf_counter()
        with httpx.Client(base_url=base_url, timeout=15.0) as cliente:
            if indice % 3 == 0:
                payload = {
                    "codigo_institucion": "HOSP-NORTE" if indice % 2 == 0 else "UNI-ANDINA",
                    "tipo_servicio": "historia_clinica" if indice % 2 == 0 else "plataforma_educativa",
                    "nivel_impacto": "alto",
                    "personas_afectadas": 120 if indice % 4 == 0 else 25,
                    "asunto": f"Incidente de carga {nombre}-{indice}-{uuid4().hex[:8]}",
                    "descripcion": "Evento sintetico generado por el script de prueba de carga controlada.",
                    "reportado_por": "Prueba de carga",
                }
                resp = cliente.post("/api/v1/incidentes", json=payload)
            elif indice % 3 == 1:
                resp = cliente.get("/api/v1/incidentes", params={"limite": 20, "desplazamiento": 0})
            else:
                resp = cliente.get("/salud")
        duracion_ms = (time.perf_counter() - inicio) * 1000.0
        return resp.status_code, duracion_ms

    inicio_global = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrencia) as pool:
        futuros = [pool.submit(tarea, i) for i in range(total_solicitudes)]
        for futuro in as_completed(futuros):
            try:
                codigo, ms = futuro.result()
                latencias_ms.append(ms)
                codigos[codigo] = codigos.get(codigo, 0) + 1
                if 200 <= codigo < 300:
                    exitosas += 1
                else:
                    errores += 1
            except Exception:
                errores += 1
    duracion_total = time.perf_counter() - inicio_global
    latencias_ms.sort()

    return {
        "nombre": nombre,
        "concurrencia": concurrencia,
        "total_solicitudes": total_solicitudes,
        "exitosas": exitosas,
        "errores": errores,
        "codigos": codigos,
        "duracion_s": duracion_total,
        "throughput_rps": total_solicitudes / duracion_total if duracion_total > 0 else 0.0,
        "min_ms": latencias_ms[0] if latencias_ms else 0.0,
        "promedio_ms": statistics.mean(latencias_ms) if latencias_ms else 0.0,
        "p50_ms": _percentil(latencias_ms, 0.50),
        "p95_ms": _percentil(latencias_ms, 0.95),
        "p99_ms": _percentil(latencias_ms, 0.99),
        "max_ms": latencias_ms[-1] if latencias_ms else 0.0,
    }


def _imprimir_resumen(res: dict[str, object]) -> None:
    print(f"\n=== {res['nombre']} ===")
    print(f"  Concurrencia      : {res['concurrencia']} workers")
    print(f"  Solicitudes       : {res['total_solicitudes']} (OK: {res['exitosas']}, Errores: {res['errores']})")
    print(f"  Códigos HTTP      : {res['codigos']}")
    print(f"  Duración total    : {res['duracion_s']:.3f} s")
    print(f"  Throughput        : {res['throughput_rps']:.2f} req/s")
    print(
        f"  Latencia (ms)     : min={res['min_ms']:.2f} | prom={res['promedio_ms']:.2f} "
        f"| p50={res['p50_ms']:.2f} | p95={res['p95_ms']:.2f} | p99={res['p99_ms']:.2f} | max={res['max_ms']:.2f}"
    )


def _esperar_salud(base_url: str, timeout_s: float = 10.0) -> None:
    limite = time.perf_counter() + timeout_s
    while time.perf_counter() < limite:
        try:
            resp = httpx.get(f"{base_url}/salud", timeout=1.0)
            if resp.status_code == 200:
                return
        except Exception:
            time.sleep(0.05)
    raise RuntimeError("El servidor temporal de pruebas no respondió a tiempo.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Prueba de carga con 2 niveles de concurrencia.")
    parser.add_argument("--base-url", default=None, help="URL de una instancia ya levantada.")
    args = parser.parse_args()

    servidor: uvicorn.Server | None = None
    hilo: threading.Thread | None = None
    directorio_temporal: tempfile.TemporaryDirectory[str] | None = None

    try:
        if args.base_url:
            base_url = args.base_url.rstrip("/")
        else:
            directorio_temporal = tempfile.TemporaryDirectory(prefix="carga_incidentes_")
            db_path = Path(directorio_temporal.name) / "carga.db"
            puerto = _puerto_libre()
            app = crear_aplicacion(
                Settings(
                    app_name="gestor-incidentes-carga",
                    database_url=f"sqlite:///{db_path}",
                    log_level="ERROR",
                )
            )
            config = uvicorn.Config(app, host="127.0.0.1", port=puerto, log_level="error")
            servidor = uvicorn.Server(config)
            hilo = threading.Thread(target=servidor.run, daemon=True)
            hilo.start()
            base_url = f"http://127.0.0.1:{puerto}"
            _esperar_salud(base_url)

        print(f"Objetivo de carga: {base_url}")
        nivel_1 = _ejecutar_escenario(
            base_url,
            nombre="Nivel 1 - Concurrencia moderada",
            concurrencia=5,
            total_solicitudes=100,
        )
        nivel_2 = _ejecutar_escenario(
            base_url,
            nombre="Nivel 2 - Concurrencia alta",
            concurrencia=25,
            total_solicitudes=250,
        )

        _imprimir_resumen(nivel_1)
        _imprimir_resumen(nivel_2)
    finally:
        if servidor is not None:
            servidor.should_exit = True
        if hilo is not None:
            hilo.join(timeout=5.0)
        if directorio_temporal is not None:
            directorio_temporal.cleanup()


if __name__ == "__main__":
    main()
