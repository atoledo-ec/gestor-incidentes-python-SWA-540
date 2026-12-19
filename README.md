# Gestor de incidentes de soporte digital

API REST desarrollada en Python con FastAPI y SQLAlchemy para registrar, priorizar y dar seguimiento a incidentes de soporte digital en instituciones educativas y centros de salud.

La prioridad no la elige quien reporta: la calcula el dominio a partir del servicio afectado, el nivel de impacto y la cantidad de personas afectadas. La persistencia incluida utiliza SQLite (creada automáticamente al iniciar) y toda la configuración se carga mediante variables de entorno, sin secretos en el código.

---

## Arquitectura modular en 4 capas

El proyecto sigue una arquitectura en capas con inversión de dependencias apuntando siempre hacia el dominio. `src/gestor_incidentes/main.py` actúa como único punto de composición donde se ensamblan los adaptadores concretos y FastAPI.

```text
api  →  application  →  domain  ←  infrastructure
                         ↑
                        main
```

| Capa | Ubicación | Responsabilidad |
| --- | --- | --- |
| `api` | `src/gestor_incidentes/api/` | Contratos Pydantic, rutas HTTP y traducción de errores de dominio a respuestas JSON |
| `application` | `src/gestor_incidentes/application/` | Casos de uso: crear, consultar, listar, actualizar e importar incidentes |
| `domain` | `src/gestor_incidentes/domain/` | Entidades, reglas de prioridad, máquina de estados, deduplicación y puertos (interfaces) |
| `infrastructure` | `src/gestor_incidentes/infrastructure/` | Persistencia con SQLAlchemy/SQLite, adaptador del sistema heredado y resumen determinista |

- Las rutas HTTP no calculan prioridad ni ejecutan SQL directamente.
- La unicidad de negocio se refuerza también en base de datos (`uq_incidente_negocio`): institución + servicio + asunto normalizado (minúsculas y espacios colapsados).
- `infrastructure/resumen.py` implementa `ResumenIAPort` con una plantilla local determinista, permitiendo ejecutar el proyecto sin claves externas y sustituir el adaptador en `crear_aplicacion` sin modificar los casos de uso.

---

## Reglas de prioridad y estados

### Matriz de prioridad base

- **Servicios asistenciales:** `historia_clinica`, `telemedicina`, `agenda_citas`.
- **Servicio académico crítico:** `plataforma_educativa`.
- **Servicios no esenciales:** `portal_estudiantes`, `correo_institucional`.

| Impacto | Asistencial | Plataforma educativa | Portal o correo |
| --- | --- | --- | --- |
| `critico` | P1 | P1 | P2 |
| `alto` | P1 | P2 | P2 |
| `medio` | P2 | P3 | P3 |
| `bajo` | P3 | P4 | P4 |

- **Plazos objetivo (SLA):** `P1` en 1 hora, `P2` en 4 horas, `P3` en 24 horas y `P4` en 72 horas.
- Un servicio asistencial nunca queda en `P4` y un servicio no esencial nunca sube a `P1`.
- **Escalamiento por personas afectadas (`personas_afectadas >= 1`):** si el incidente afecta a **100 o más personas**, la prioridad escala un nivel hacia arriba (por ejemplo, `P3 → P2` o `P2 → P1`), respetando el techo `P2` de los servicios no esenciales.

### Transiciones de estado permitidas

```text
recibido → en_atencion → resuelto → cerrado
recibido → escalado → en_atencion
en_atencion → escalado → resuelto
resuelto → en_atencion
```

Todo incidente inicia en `recibido` y `cerrado` es un estado terminal.

---

## Requisitos previos

- **Python 3.11 o superior** (con `pip` y `venv`).
- **Docker** (necesario únicamente si desea construir y ejecutar el contenedor).

Verifique las versiones instaladas:

```bash
python3 --version
docker --version
```

---

## Instalación local paso a paso

1. Ubíquese en el directorio del proyecto:

```bash
cd gestor-incidentes
```

2. Cree y active un entorno virtual:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

> En Windows (PowerShell): `.venv\Scripts\Activate.ps1`

3. Instale el paquete en modo editable junto con las dependencias de desarrollo y pruebas:

```bash
pip install -e ".[dev]"
```

---

## Configuración de variables de entorno

El proyecto incluye una plantilla segura en `.env.example` sin credenciales ni secretos reales. Para personalizar la configuración local, copie el archivo:

```bash
cp .env.example .env
```

Variables disponibles en `.env.example`:

| Variable | Valor de ejemplo | Descripción |
| --- | --- | --- |
| `APP_NAME` | `gestor-incidentes` | Nombre lógico del servicio expuesto en `/salud` |
| `LOG_LEVEL` | `INFO` | Nivel de registro estructurado (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |
| `DATABASE_URL` | `sqlite:///./data/incidentes.db` | Cadena de conexión de SQLAlchemy |

Si no crea un archivo `.env`, la aplicación utilizará estos mismos valores por defecto y creará automáticamente `./data/incidentes.db`. El archivo `.env` está ignorado en `.gitignore` para evitar subir configuraciones locales o credenciales al repositorio.

---

## Ejecución de la API y prueba de endpoints

### Levantar el servidor local con Uvicorn

```bash
uvicorn gestor_incidentes.main:app --reload
```

La API quedará disponible en `http://127.0.0.1:8000` (documentación interactiva OpenAPI en `http://127.0.0.1:8000/docs`).

### Endpoints disponibles

| Método | Ruta | Descripción |
| --- | --- | --- |
| `GET` | `/salud` | Verifica que el proceso esté activo (`200`) |
| `POST` | `/api/v1/incidentes` | Registra un incidente y calcula prioridad (`201` o `409` duplicado) |
| `POST` | `/api/v1/incidentes/legado/{ticket_id}` | Importa un ticket desde el sistema heredado simulado (`201`, `404` o `409`) |
| `GET` | `/api/v1/incidentes` | Lista incidentes con filtros (`codigo_institucion`, `estado`, `prioridad`, `limite`, `desplazamiento`) |
| `GET` | `/api/v1/incidentes/{id}` | Consulta un incidente por UUID (`200` o `404`) |
| `PATCH` | `/api/v1/incidentes/{id}` | Actualiza estado y nota de seguimiento (`200`, `404` o `422` transición inválida) |

### Ejemplos reproducibles con `curl`

1. **Verificar estado de salud (`GET /salud`):**

```bash
curl -s http://127.0.0.1:8000/salud
```

2. **Crear un incidente (`POST /api/v1/incidentes`):**

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/incidentes \
  -H 'content-type: application/json' \
  -d '{
    "codigo_institucion": "HOSP-NORTE",
    "tipo_servicio": "historia_clinica",
    "nivel_impacto": "critico",
    "personas_afectadas": 120,
    "asunto": "No abre el modulo de evoluciones",
    "descripcion": "Desde las 08:00 el personal no puede registrar evoluciones.",
    "reportado_por": "Coordinacion clinica"
  }'
```

3. **Importar un ticket del sistema heredado (`POST /api/v1/incidentes/legado/LEG-1001`):**

El catálogo simulado incluye `LEG-1001` (historia clínica crítica, `P1`) y `LEG-2002` (plataforma educativa impacto alto, `P2`).

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/incidentes/legado/LEG-1001
```

4. **Listar incidentes (`GET /api/v1/incidentes`):**

```bash
curl -s "http://127.0.0.1:8000/api/v1/incidentes?limite=20&desplazamiento=0"
```

5. **Actualizar estado de un incidente (`PATCH /api/v1/incidentes/{id}`):**

Reemplace `{id}` por el UUID devuelto al crear o importar un incidente:

```bash
curl -s -X PATCH http://127.0.0.1:8000/api/v1/incidentes/{id} \
  -H 'content-type: application/json' \
  -d '{
    "estado": "en_atencion",
    "nota": "Equipo de guardia asignado al incidente"
  }'
```

### Códigos de error controlados

| Situación | HTTP | `codigo` |
| --- | --- | --- |
| No existe el incidente o el ticket heredado | `404` | `incidente_no_encontrado` / `ticket_legado_no_encontrado` |
| Misma institución, servicio y asunto normalizado | `409` | `incidente_duplicado` |
| Transición inválida, campos extra o ticket ilegible | `422` | `transicion_invalida`, `solicitud_invalida`, `datos_legado_invalidos` |
| Fallo interno no controlado (sin filtrar trazas) | `500` | `error_interno` |

---

## Pruebas, carga y perfilado

Con el entorno virtual activado (`.venv`):

### 1. Suite de 112 pruebas automatizadas

```bash
pytest -v
```

Cubre la matriz de prioridad y reglas de dominio (`tests/test_domain_priority.py`), integración del repositorio sobre SQLite real (`tests/test_repository_integration.py`), pruebas funcionales HTTP de punta a punta (`tests/test_api_functional.py`) y el adaptador del sistema heredado con stubs y mocks (`tests/test_legacy_adapter.py`).

### 2. Prueba de carga

Ejecuta dos niveles de concurrencia (5 workers / 100 solicitudes y 25 workers / 250 solicitudes) reportando códigos HTTP, throughput y percentiles de latencia (`p50`, `p95`, `p99`):

```bash
python scripts/load_test.py
```

También puede apuntar a una instancia ya levantada:

```bash
python scripts/load_test.py --base-url http://127.0.0.1:8000
```

### 3. Perfilado de rendimiento

Mide tiempos acumulados (`cumtime`) y propios (`tottime`) con `cProfile` y `pstats` sobre 250 altas, 50 consultas/actualizaciones y 5 listados en SQLite:

```bash
python scripts/profile_app.py
```

---

## Construcción y ejecución con Docker

El proyecto incluye un `Dockerfile` y un `.dockerignore` listos para construir una imagen reproducible y segura:

- **Imagen base:** `python:3.11-slim`.
- **Seguridad:** ejecuta el proceso con un usuario no privilegiado (`appuser`, UID `10001`).
- **Contexto limpio:** `.dockerignore` excluye `.venv`, `__pycache__`, `.pytest_cache`, `.env`, `data/*.db` y `.git` para mantener la imagen liviana y sin datos locales.
- **Persistencia:** crea el directorio `/app/data` con permisos para `appuser` donde se almacena la base SQLite.
- **Salud integrada (`HEALTHCHECK`):** consulta `http://127.0.0.1:8000/salud` cada 30 segundos y expone el puerto `8000`.

### 1. Construir la imagen del contenedor

Desde la raíz del proyecto (`gestor-incidentes`), ejecute:

```bash
docker build -t gestor-incidentes:latest .
```

Si necesita forzar una reconstrucción limpia sin usar caché de capas:

```bash
docker build --no-cache -t gestor-incidentes:latest .
```

Verifique que la imagen quedó creada:

```bash
docker images gestor-incidentes
```

### 2. Ejecutar el contenedor

Ejecución en primer plano (ideal para pruebas rápidas):

```bash
docker run --rm -p 8000:8000 -v incidentes-data:/app/data gestor-incidentes:latest
```

Ejecución en segundo plano (`-d`) con nombre fijo y volumen persistente:

```bash
docker run -d --name gestor-incidentes -p 8000:8000 -v incidentes-data:/app/data gestor-incidentes:latest
```

Si desea pasar variables de entorno personalizadas desde `.env` (o con `-e`):

```bash
docker run -d --name gestor-incidentes -p 8000:8000 --env-file .env -v incidentes-data:/app/data gestor-incidentes:latest
```

### 3. Verificar, inspeccionar logs y detener el contenedor

```bash
# Comprobar estado y HEALTHCHECK del contenedor
docker ps

# Probar el endpoint de salud
curl -s http://127.0.0.1:8000/salud

# Ver logs estructurados en JSON
docker logs -f gestor-incidentes

# Detener y eliminar el contenedor (el volumen incidentes-data conserva los datos)
docker stop gestor-incidentes && docker rm gestor-incidentes
```

---

## Observabilidad y seguridad

- **Registro estructurado en JSON:** cada evento se escribe en una línea JSON; correos electrónicos y números telefónicos largos se enmascaran como `[correo]` y `[telefono]`.
- **Protección de datos sensibles:** no se registran descripciones, notas de seguimiento ni credenciales presentes en `DATABASE_URL`. Los errores `500` nunca exponen mensajes de excepciones internas.
- **Validación estricta:** los esquemas Pydantic rechazan campos no declarados (`extra="forbid"`), impidiendo que el cliente fuerce la prioridad o el estado inicial.

---

## Enlaces de entrega (SWA 540)

- **Repositorio del proyecto:** `[Pendiente: pegar enlace al repositorio Git]`
- **Video demostrativo:** `[Pendiente: pegar enlace al video demostrativo]`
