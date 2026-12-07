# Hand-over: sistema de recomendaciones AdTech (grupo 7)

Estado al 7/12/2026. Este documento alcanza para que cualquiera del equipo
retome el proyecto: qué hay, dónde está, cómo se opera y qué falta.

## En una línea

El sistema está **construido, probado y desplegado en AWS**. Funcionó de punta a
punta el 2/12. El servicio de la API se eliminó el 3/12 y el 7/12 se recreó como
`grupo-7-2026-api-v2`. Al 7/12 todo está **encendido**: hay que mantenerlo así
hasta la corrección y apagarlo después. Falta el informe.

## Fechas

| Fecha | Qué |
|---|---|
| ~9/12 | AWS vuelve a encender la RDS sola (7 días después de detenerla). **Hay que detenerla de nuevo** |
| 14/12, 23:59 | Entrega por el campus: link al repo + informe corto (pasos importantes y dificultades). Una entrega por grupo |
| 16/12 | Verificar que todo siga arriba; si se apagó, volver a levantarlo (ver [Operación](#operación)) |
| 17/12 | Corrección con los servicios levantados, en el horario que coordinemos con el corrector |

## Qué hace el sistema

Todas las noches, un pipeline de Airflow calcula para cada advertiser activo dos
listas de 20 productos recomendados y las guarda en PostgreSQL. Una API en
FastAPI las sirve.

- **TopProduct:** los 20 productos más vistos en el sitio del advertiser.
- **TopCTR:** los 20 productos con mejor tasa de clicks en los anuncios.

```
S3 raw/ ──► FiltrarDatos ──┬──► TopCTR ─────┬──► DBWriting ──► PostgreSQL ──► API
            (intermediate/) └──► TopProduct ─┘   (results/)
```

Cada corrida de las 00:00 procesa los logs del día anterior. Los datos van del
15/11 al 19/12.

## El repositorio

`https://github.com/GitFornieles/tp-mlops` (público).

| Carpeta o archivo | Contenido |
|---|---|
| `pipeline/dags/` | El DAG y el paquete `recommender/` (modelos, S3, base, tareas) |
| `api/` | La API, su `Dockerfile` y tests |
| `scripts/` | Generador de datos y carga a S3 local |
| `docker-compose.yml` | Todo el sistema en local, simulando AWS con contenedores |
| `docs/deploy-aws.md` | **El deploy real en AWS, el apagado y el reencendido, paso a paso** |
| `docs/reporte-2026-12-02.md` | Qué se hizo el día del deploy |
| `docs/guia-paso-a-paso.md` | Guía para rehacer el TP por etapas, con valores de control |
| `docs/resumen-tp.html` | Resumen visual del enunciado y la arquitectura |

### Correrlo en local (opcional)

Requiere Docker con Compose y unos 4 GB de RAM libres.

```bash
git clone https://github.com/GitFornieles/tp-mlops.git && cd tp-mlops
cp .env.example .env        # y cambiar las contraseñas
docker compose up -d --build
```

API en http://localhost:8000/docs y Airflow en http://localhost:8080. Tests:
ver el README.

## Lo que está en AWS

Región **us-east-2 (Ohio)**. La cuenta es **compartida con todos los grupos**:
nuestros recursos son los que empiezan con `grupo-7-`. No toquen nada más.

| Servicio | Recurso | Estado hoy |
|---|---|---|
| S3 | `grupo-7-tp-mlops-2026-125135877685-us-east-2-an` | Activo. Datos en `raw/` + salidas del pipeline |
| EC2 (Airflow) | `grupo-7-2026-airflow` (t2.small, Ubuntu 26.04) | **Encendida**, Airflow corriendo |
| RDS (PostgreSQL 18) | `grupo-7-2026-rds` | **Disponible** |
| ECR | `grupo-7-2026-api` | Activo. Imagen `latest` |
| ECS Express Mode (API) | `grupo-7-2026-api-v2` | **1 tarea** en ejecución (creado el 7/12). El servicio `grupo-7-2026-api` se eliminó el 3/12 por una identidad ajena al grupo (registrada en CloudTrail) |

- **URL de la API:** `https://gr-9ea93a56bf1a4b5485402ad4f044bdcf.ecs.us-east-2.on.aws`
  Cambió al recrear el servicio. Con la API apagada (0 tareas) responde 503; eso es lo esperado.
- **Endpoints:** `/recommendations/{adv}/{TopCTR|TopProduct}`, `/history/{adv}/`,
  `/stats/` y `/health`.

### Última verificación (7/12)

- `/health` responde `{"status":"ok"}`.
- `/stats/` lee la base: `latest_date` 2026-12-06 (el día anterior), 20 advertisers, 17.600 filas.
- Regla de red API → RDS agregada en `rds-ec2-9`, desde el security group de la API v2.

### Verificación anterior (2/12)

- 18 corridas del DAG en `success`, días 15/11 al 2/12, 14.400 filas en la base.
- Los cuatro endpoints respondieron con datos; un modelo inexistente da 404.
- Resultados idénticos a los de la versión local.

## Accesos

Nada de esto va al repo ni a chats grupales. Se pasa por mensaje privado.

| Para qué | Qué se necesita | Quién lo tiene |
|---|---|---|
| Consola web y AWS CLI | Credenciales del grupo 7 (usuario `grupo-7-2026`), las que dio la cátedra | Todos (PDF de la cátedra) |
| SSH a la EC2 | Archivo `grupo-7-2026-keypair.pem` | Pedírselo a quien hizo el deploy. **No se puede volver a descargar de AWS**: no lo pierdan |
| Base de datos | Usuario `grupo7` + contraseña | Pedírsela a quien hizo el deploy |
| UI de Airflow | Usuario `admin`; la contraseña está en la EC2, en `~/airflow/simple_auth_manager_passwords.json.generated` | Cualquiera con acceso SSH |

Para usar el CLI: `aws configure` con las claves del grupo y región `us-east-2`.
`aws sts get-caller-identity` tiene que mostrar `grupo-7-2026`.

Para el `.pem`: guardarlo en `~/.ssh/` y correr `chmod 400` sobre él, o `ssh`
lo rechaza.

## Operación

Los comandos exactos están en [deploy-aws.md](deploy-aws.md#apagado). En
resumen:

**Apagar** (en este orden):
1. API: bajar el servicio de ECS a 0 tareas.
2. EC2: **Stop**. **Nunca Terminate**: borra el disco con Airflow instalado.
3. RDS: *Stop temporarily*. Se vuelve a encender sola a los 7 días.

**Encender** (en este orden):
1. RDS: *Start* y esperar a que esté `available`.
2. EC2: *Start*. El DNS público cambia en cada encendido.
3. Por SSH: activar el venv y volver a levantar `airflow api-server -D`,
   `airflow scheduler -D` y `airflow dag-processor -D`. La configuración y las
   variables de entorno quedan guardadas en la instancia.
4. API: subir el servicio de ECS a 1 tarea.
5. Verificar con `curl <URL>/stats/`: `latest_date` tiene que llegar a ayer.

Al encender, Airflow procesa solo los días que quedaron pendientes
(`catchup=True`).

**Ver la UI de Airflow:** el puerto 8080 no está abierto a internet. Se ve con
un túnel: `ssh -i grupo-7-2026-keypair.pem -L 8080:localhost:8080 ubuntu@DNS-EC2`
y entrando a http://localhost:8080.

## Para el informe

**Decisiones de diseño:** están en la sección "Decisiones de diseño" del README
(qué día procesa cada corrida, cálculo del CTR con casos borde, idempotencia,
datos entre tareas por S3, etc.).

**Problemas que aparecieron en el deploy y cómo se resolvieron:**

1. **Faltaba `asyncpg`.** Con PostgreSQL como metadata, Airflow 3 necesita ese
   driver, que no viene en la instalación de la clase. Se instaló el extra
   `apache-airflow[postgres]`.
2. **Falta de memoria en la t2.small.** El OOM killer de Linux mató el
   api-server de Airflow durante el catchup. Se agregaron 2 GB de swap y se bajó
   `parallelism` a 4.
3. **Login de Docker a ECR.** Docker Desktop en Linux no tenía configurado dónde
   guardar credenciales. Se hizo el push con una configuración temporal.
4. **Permisos de KMS.** El usuario del grupo no tiene acceso a KMS: la RDS se
   creó sin cifrado y sin métricas detalladas.

**Criterio general:** seguimos los pasos de la cátedra al pie de la letra y solo
los ampliamos cuando apareció un problema. Cada ampliación está documentada en
`deploy-aws.md`.

## Pendientes

- [ ] Detener la RDS cuando AWS la vuelva a encender (~9/12).
- [ ] Escribir el informe y entregarlo con el link al repo (14/12).
- [ ] Coordinar con el corrector el horario del 17/12.
- [ ] Verificar `/stats/` el 16/12 y después de cada reencendido.
- [ ] Informar la URL nueva al corrector y ponerla en el informe.
- [ ] Borrar la regla vieja de RDS que apunta a `sg-0c81a28c271bf399b` (servicio anterior).
- [ ] Confirmar con la cátedra el apagado de la EC2: la clase enseña *Terminate*; el repo dice *Stop*.
- [ ] Decidir si el corrector necesita ver la UI de Airflow. Si es así, hay que
      abrir el puerto 8080 en el security group de la EC2 o mostrarla por túnel.
- [ ] Después de la corrección: apagar todo de nuevo.

## Reglas

- Cuenta compartida: solo recursos `grupo-7-*`.
- EC2: **Stop**, nunca **Terminate**.
- Nada de contraseñas, claves ni el `.pem` en el repo o en chats grupales.
- Antes de cambiar algo en AWS, revisar `deploy-aws.md` y avisar al grupo.
