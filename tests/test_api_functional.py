"""Recorridos HTTP sobre SQLite real y TestClient."""

import json
import logging
from pathlib import Path

from fastapi.testclient import TestClient
from starlette.requests import Request

from gestor_incidentes.api.error_handlers import manejar_error_interno
from gestor_incidentes.config import Settings
from gestor_incidentes.logging_config import FormateadorJson, ocultar_credenciales_en_url
from gestor_incidentes.main import crear_aplicacion


def test_salud(cliente):
    respuesta = cliente.get("/salud")
    assert respuesta.status_code == 200
    assert respuesta.json()["estado"] == "ok"


def test_crear_asigna_prioridad_y_plazo(cliente, cuerpo_incidente):
    respuesta = cliente.post("/api/v1/incidentes", json=cuerpo_incidente())
    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert cuerpo["prioridad"] == "p1"
    assert cuerpo["plazo_objetivo_horas"] == 1
    assert cuerpo["personas_afectadas"] == 120
    assert cuerpo["estado"] == "recibido"
    assert cuerpo["codigo_institucion"] == "HOSP-NORTE"
    assert "asunto_normalizado" not in cuerpo

    consulta = cliente.get(f"/api/v1/incidentes/{cuerpo['id']}")
    assert consulta.status_code == 200
    assert consulta.json()["id"] == cuerpo["id"]
    assert consulta.json()["personas_afectadas"] == 120


def test_personas_afectadas_invalido_responde_422_y_masivo_escala_prioridad(cliente, cuerpo_incidente):
    invalido = cliente.post("/api/v1/incidentes", json=cuerpo_incidente(personas_afectadas=0))
    assert invalido.status_code == 422
    assert invalido.json()["codigo"] == "solicitud_invalida"

    booleano = cliente.post("/api/v1/incidentes", json=cuerpo_incidente(personas_afectadas=True))
    assert booleano.status_code == 422

    masivo = cliente.post(
        "/api/v1/incidentes",
        json=cuerpo_incidente(
            codigo_institucion="UNI-ANDINA",
            tipo_servicio="plataforma_educativa",
            nivel_impacto="alto",
            personas_afectadas=150,
            asunto="Caida masiva de evaluaciones en linea",
        ),
    )
    assert masivo.status_code == 201
    assert masivo.json()["prioridad"] == "p1"
    assert masivo.json()["plazo_objetivo_horas"] == 1


def test_el_cliente_no_puede_forzar_la_prioridad(cliente, cuerpo_incidente):
    cuerpo = cuerpo_incidente()
    cuerpo["prioridad"] = "p4"
    respuesta = cliente.post("/api/v1/incidentes", json=cuerpo)
    assert respuesta.status_code == 422
    assert respuesta.json()["codigo"] == "solicitud_invalida"


def test_duplicado_responde_409_aunque_cambien_mayusculas_y_espacios(cliente, cuerpo_incidente):
    alta = cliente.post("/api/v1/incidentes", json=cuerpo_incidente())
    assert alta.status_code == 201
    repetido = cuerpo_incidente(asunto="  NO   abre el modulo de evoluciones  ")
    conflicto = cliente.post("/api/v1/incidentes", json=repetido)
    assert conflicto.status_code == 409
    assert conflicto.json()["codigo"] == "incidente_duplicado"
    listado = cliente.get("/api/v1/incidentes")
    assert listado.json()["total"] == 1


def test_recorrido_de_atencion_y_nota_que_se_conserva(cliente, cuerpo_incidente):
    creado = cliente.post("/api/v1/incidentes", json=cuerpo_incidente()).json()
    identificador = creado["id"]
    salto = cliente.patch(
        f"/api/v1/incidentes/{identificador}",
        json={"estado": "resuelto"},
    )
    assert salto.status_code == 422
    assert salto.json()["codigo"] == "transicion_invalida"

    en_atencion = cliente.patch(
        f"/api/v1/incidentes/{identificador}",
        json={"estado": "en_atencion", "nota": "Turno de la tarde avisado"},
    )
    assert en_atencion.status_code == 200
    resuelto = cliente.patch(
        f"/api/v1/incidentes/{identificador}",
        json={"estado": "resuelto"},
    )
    assert resuelto.status_code == 200
    assert resuelto.json()["nota_seguimiento"] == "Turno de la tarde avisado"
    cerrado = cliente.patch(
        f"/api/v1/incidentes/{identificador}",
        json={"estado": "cerrado"},
    )
    assert cerrado.status_code == 200
    terminal = cliente.patch(
        f"/api/v1/incidentes/{identificador}",
        json={"estado": "en_atencion"},
    )
    assert terminal.status_code == 422


def test_consulta_desconocida_es_404(cliente):
    respuesta = cliente.get("/api/v1/incidentes/11111111-1111-1111-1111-111111111111")
    assert respuesta.status_code == 404
    assert respuesta.json()["codigo"] == "incidente_no_encontrado"


def test_uuid_mal_formado_es_422(cliente):
    respuesta = cliente.get("/api/v1/incidentes/no-es-uuid")
    assert respuesta.status_code == 422
    assert respuesta.json()["codigo"] == "solicitud_invalida"


def test_validacion_no_eco_datos_del_cuerpo(cliente, cuerpo_incidente):
    cuerpo = cuerpo_incidente(
        asunto="abc",
        descripcion="escribir a ana@hospital.edu.co con el numero 3001234567 hoy mismo",
    )
    respuesta = cliente.post("/api/v1/incidentes", json=cuerpo)
    assert respuesta.status_code == 422
    assert "ana@hospital.edu.co" not in respuesta.text
    assert "3001234567" not in respuesta.text
    assert "input" not in respuesta.text


def test_resumen_redacta_correo_y_telefono(cliente, cuerpo_incidente):
    cuerpo = cuerpo_incidente(
        descripcion="Escribir a ana@colegio.edu o al 3001234567 si el modulo sigue caido en la mañana.",
    )
    respuesta = cliente.post("/api/v1/incidentes", json=cuerpo)
    assert respuesta.status_code == 201
    resumen = respuesta.json()["resumen"]
    assert "ana@colegio.edu" not in resumen
    assert "3001234567" not in resumen
    assert "[correo]" in resumen
    assert "[telefono]" in resumen


def test_listado_filtra_por_institucion_y_pagina(cliente, cuerpo_incidente):
    cliente.post("/api/v1/incidentes", json=cuerpo_incidente())
    cliente.post(
        "/api/v1/incidentes",
        json=cuerpo_incidente(
            codigo_institucion="UNI-ANDINA",
            tipo_servicio="correo_institucional",
            nivel_impacto="bajo",
            personas_afectadas=10,
            asunto="El correo de la facultad rebota",
            descripcion="Los mensajes al dominio academico vuelven con error desde ayer.",
        ),
    )
    pagina = cliente.get("/api/v1/incidentes", params={"limite": 1, "desplazamiento": 0})
    assert pagina.status_code == 200
    assert pagina.json()["total"] == 2
    assert len(pagina.json()["elementos"]) == 1
    filtrado = cliente.get("/api/v1/incidentes", params={"codigo_institucion": "UNI-ANDINA"})
    assert filtrado.json()["total"] == 1
    assert filtrado.json()["elementos"][0]["prioridad"] == "p4"


def test_importar_legado_asigna_prioridad_y_el_repetido_choca(cliente):
    alta = cliente.post("/api/v1/incidentes/legado/LEG-1001")
    assert alta.status_code == 201
    cuerpo = alta.json()
    assert cuerpo["tipo_servicio"] == "historia_clinica"
    assert cuerpo["prioridad"] == "p1"
    assert cuerpo["codigo_institucion"] == "HOSP-NORTE"
    conflicto = cliente.post("/api/v1/incidentes/legado/LEG-1001")
    assert conflicto.status_code == 409

    academico = cliente.post("/api/v1/incidentes/legado/LEG-2002")
    assert academico.status_code == 201
    assert academico.json()["tipo_servicio"] == "plataforma_educativa"
    assert academico.json()["prioridad"] == "p2"
    assert academico.json()["plazo_objetivo_horas"] == 4


def test_ticket_legado_desconocido_es_404_y_el_identificador_corto_es_422(cliente):
    desconocido = cliente.post("/api/v1/incidentes/legado/LEG-4040")
    assert desconocido.status_code == 404
    assert desconocido.json()["codigo"] == "ticket_legado_no_encontrado"
    corto = cliente.post("/api/v1/incidentes/legado/x")
    assert corto.status_code == 422


def test_ruta_desconocida_no_se_convierte_en_error_interno(cliente):
    respuesta = cliente.get("/no-existe")
    assert respuesta.status_code == 404
    assert "error_interno" not in respuesta.text


def test_error_interno_oculta_el_detalle(tmp_path: Path, cuerpo_incidente):
    class ResumenRoto:
        def resumir(self, **_kwargs: object) -> str:
            raise RuntimeError("paciente ana@colegio.edu secreto interno")

    aplicacion = crear_aplicacion(
        Settings(
            app_name="gestor-incidentes-test",
            database_url=f"sqlite:///{tmp_path / 'roto.db'}",
            log_level="ERROR",
        ),
        resumen=ResumenRoto(),
    )
    with TestClient(aplicacion, raise_server_exceptions=False) as cliente_roto:
        respuesta = cliente_roto.post("/api/v1/incidentes", json=cuerpo_incidente())
    assert respuesta.status_code == 500
    assert respuesta.json() == {
        "codigo": "error_interno",
        "mensaje": "No fue posible completar la operación.",
    }
    assert "ana@colegio.edu" not in respuesta.text
    assert "secreto" not in respuesta.text


def test_manejador_interno_no_usa_el_mensaje_de_la_excepcion():
    solicitud = Request(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/api/v1/incidentes",
            "raw_path": b"/api/v1/incidentes",
            "query_string": b"",
            "headers": [],
            "client": ("127.0.0.1", 123),
            "server": ("testserver", 80),
        }
    )
    respuesta = manejar_error_interno(solicitud, RuntimeError("clave=super ana@colegio.edu"))
    texto = respuesta.body.decode()
    assert respuesta.status_code == 500
    assert "super" not in texto
    assert "ana@colegio.edu" not in texto


def test_registro_estructurado_redacta_datos_sensibles_y_conserva_el_id():
    identificador = "11111111-1111-1111-1111-111111111111"
    record = logging.LogRecord(
        name="gestor_incidentes",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="aviso %s",
        args=("escribir a ana@colegio.edu o al 3001234567",),
        exc_info=None,
    )
    record.incidente_id = identificador
    texto = FormateadorJson().format(record)
    evento = json.loads(texto)
    assert "ana@colegio.edu" not in texto
    assert "3001234567" not in texto
    assert evento["mensaje"].count("[correo]") == 1
    assert "[telefono]" in evento["mensaje"]
    assert evento["incidente_id"] == identificador
    assert redactar("aviso 550e8400-e29b-41d4-a716-426614174000") == (
        "aviso 550e8400-e29b-41d4-a716-426614174000"
    )


def redactar(texto: str) -> str:
    from gestor_incidentes.logging_config import redactar_texto

    return redactar_texto(texto)


def test_la_url_de_base_no_conserva_la_clave():
    url = "postgresql+psycopg://mesa:clave-super@localhost:5432/incidentes"
    oculto = ocultar_credenciales_en_url(url)
    assert "clave-super" not in oculto
    assert "***" in oculto
    assert ocultar_credenciales_en_url("sqlite:///./data/incidentes.db").endswith("incidentes.db")


def test_las_rutas_no_consultan_sql_ni_calculan_la_prioridad():
    raiz = Path(__file__).resolve().parents[1] / "src" / "gestor_incidentes"
    rutas = (raiz / "api" / "routes.py").read_text(encoding="utf-8").lower()
    esquemas = (raiz / "api" / "schemas.py").read_text(encoding="utf-8").lower()
    assert "sqlalchemy" not in rutas
    assert "sqlalchemy" not in esquemas
    assert "infrastructure" not in rutas
    assert "select(" not in rutas
    assert "calcular_prioridad" not in rutas
