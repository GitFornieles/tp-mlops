# Guía paso a paso para rehacer el TP

Esta guía es para construir el TP de nuevo, en equipo y a mano, usando la
versión de la rama `main` como referencia. La idea no es copiarla: en cada
etapa primero lo resuelven ustedes, después verifican con los valores de
control y recién al final comparan con la referencia.

Cada etapa entra en una reunión de 1 a 2 horas y deja algo funcionando. Las
etapas siguen el orden "primero todo en local, después AWS", para que los
errores de lógica no se mezclen con los de infraestructura.

| Etapa | Qué queda andando | Clase |
|---|---|---|
| 0 | Repo, rama propia y entorno | 1 (Git, venvs) |
| 1 | Los dos modelos en Python plano | — |
| 2 | La tabla en PostgreSQL y la escritura con psycopg2 | — |
| 3 | La API leyendo de la base | 2 (FastAPI) |
| 4 | La API dockerizada, con Postgres en Compose | 1 (Docker) |
| 5 | S3 local y el pipeline leyendo y escribiendo ahí | 4 (Cloud) |
| 6 | El DAG de Airflow procesando todos los días | 3 (Airflow) |
| 7 | Todo en AWS | 4 (Cloud) |
| 8 | Informe y entrega | — |

## Cómo comparar con la referencia

Trabajen en una rama propia que arranque **vacía**, así no ven el código de
referencia hasta que quieran:

```bash
git clone https://github.com/GitFornieles/tp-mlops.git && cd tp-mlops
git switch --orphan equipo        # rama nueva sin archivos ni historia
git rm -rf --cached . >/dev/null 2>&1; rm -rf -- * .gitignore .env.example
```

Cuando terminen una etapa, comparen solo los archivos de esa etapa:

```bash
git diff equipo main -- pipeline/dags/recommender/models.py   # un archivo
git show main:api/app/main.py                                 # ver la referencia entera
```

Las diferencias no son errores por sí mismas. Si llegaron a otra solución,
anoten por qué: es material para el informe.

---

## Etapa 0: preparación

**Objetivo:** que cada integrante pueda correr todo en su máquina.

- [ ] Leer el enunciado completo (`Enunciado TP.pdf`) y el README de este repo.
- [ ] Instalar Docker con Compose y verificar con `docker run --rm hello-world`.
- [ ] Crear un venv del proyecto e instalar `pandas boto3 psycopg2-binary "fastapi[standard]" pytest httpx`.
- [ ] Generar los datos: copiar `scripts/generate_data.py` de la referencia o correr el notebook de la cátedra.

**Verificación:** los archivos `advertiser_ids`, `product_views` y `ads_views` tienen 21, 100.001 y 100.001 líneas (contando el encabezado).

---

## Etapa 1: los modelos en Python plano

**Objetivo:** las tres tareas de cálculo como funciones de pandas, sin Airflow, S3 ni base de datos.

**Qué construir:**
- `filter_day(df, fecha, advertisers_activos)`: FiltrarDatos.
- `top_product(product_views)`: los 20 productos más vistos por advertiser.
- `top_ctr(ads_views)`: los 20 productos con mejor CTR por advertiser.

Que las tres devuelvan las mismas columnas (por ejemplo `advertiser_id, rank, product_id, score`): después va a ser lo que se guarda en la base.

**Discutir antes de programar:**
- ¿Qué pasa con un producto que tiene clicks pero 0 impresiones? (Pasa en estos datos.)
- ¿Entran productos con CTR 0? Si no entran, ¿cuántas recomendaciones quedan por advertiser?
- ¿Cómo desempatan? Sin un criterio fijo, el resultado cambia entre corridas.

**Verificación** con el 2026-11-15:

| Control | Valor esperado |
|---|---|
| product_views filtrados | 2.339 filas |
| ads_views filtrados | 2.295 filas, 33 clicks |
| Filas de TopProduct | 400 (20 advertisers × 20) |
| Advertisers con algún producto con CTR > 0 | 16 |
| TopProduct de `IDOFCO721HTJGDH7332G`, puesto 1 | `eo2sq5` con 4 vistas |
| Puestos 2 y 3 | dos productos con 3 vistas cada uno |

Si los desempates de ustedes son distintos, los productos con igual puntaje
pueden aparecer en otro orden: comparen los puntajes, no solo los IDs.

**Escriban tests** con casos chicos armados a mano (3 o 4 filas) donde sepan el resultado de memoria.

**Referencia:** `pipeline/dags/recommender/models.py`, `pipeline/tests/test_models.py`.

---

## Etapa 2: la base de datos

**Objetivo:** la tabla creada en un Postgres local y una función que guarda los resultados de la etapa 1.

**Qué construir:**
- El `CREATE TABLE`. Lo levantan con `docker run` o con un `docker-compose.yml` que por ahora tenga solo el servicio `db`.
- Una función con psycopg2 que escriba las recomendaciones de una fecha y un modelo.

**Discutir antes de programar:**
- ¿Qué columnas necesita una fila para responder los tres endpoints? Piensen sobre todo en `/history` (últimos 7 días).
- ¿Cuál es la clave primaria? ¿Qué índices necesitan las consultas de la API?
- Si la tarea se corre dos veces para el mismo día, ¿se duplican las filas? ¿Cómo lo evitan?

**Verificación:**
- Escribir dos veces el mismo día y comprobar que hay 400 filas por modelo, no 800.
- `SELECT date, model, count(*) FROM recommendations GROUP BY 1, 2;`

**Referencia:** `pipeline/dags/recommender/schema.sql`, `pipeline/dags/recommender/db.py`.

---

## Etapa 3: la API

**Objetivo:** los tres endpoints del enunciado respondiendo con datos de la base.

**Qué construir:** `/recommendations/{adv}/{modelo}`, `/history/{adv}/` y `/stats/`, con psycopg2 para leer.

**Discutir antes de programar:**
- "Las recomendaciones del día": ¿del día del reloj o del último día que hay en la base? ¿Qué pasa si el pipeline de anoche falló?
- ¿Qué devuelven si el advertiser o el modelo no existen? ¿Qué código HTTP corresponde?
- ¿Qué estadísticas van a mostrar en `/stats/`? El enunciado deja elegir.
- ¿Dónde van el host, el usuario y la contraseña de la base? (No en el código.)

**Verificación:**
- http://localhost:8000/docs muestra los tres endpoints y se pueden probar desde ahí.
- Modelo inexistente → 404. Fecha mal escrita → 422. Base apagada → no debería ser un 500 sin explicación.
- Tests con `TestClient`. Para no depender de Postgres en los tests, pueden reemplazar el acceso a la base con `app.dependency_overrides`.

**Referencia:** `api/app/main.py`, `api/app/repository.py`, `api/app/stats.py`, `api/tests/`.

---

## Etapa 4: dockerizar la API

**Objetivo:** la API corriendo en un contenedor y hablando con Postgres por la red de Compose.

**Qué construir:**
- `api/Dockerfile`: imagen base de Python slim, `WORKDIR /app` y uvicorn (lo pide el enunciado).
- El servicio `api` en `docker-compose.yml`.

**Discutir antes de programar:**
- Desde adentro del contenedor de la API, ¿por qué `localhost:5432` no llega a Postgres? ¿Qué nombre se usa?
- ¿En qué orden van los `COPY` del Dockerfile para que Docker no reinstale las dependencias cada vez que cambia el código?

**Verificación:** `docker compose up --build` y los mismos `curl` de la etapa 3 contra `localhost:8000`.

**Referencia:** `api/Dockerfile`, el servicio `api` en `docker-compose.yml`.

---

## Etapa 5: S3 local

**Objetivo:** que el pipeline lea los datos crudos de S3 y escriba ahí sus resultados intermedios, como pide el enunciado.

**Qué construir:**
- Un emulador de S3 en Compose. La referencia usa RustFS porque la imagen de MinIO ya no se publica.
- Un script que cree el bucket y suba los datos crudos.
- Una capa chica de lectura y escritura de CSV con boto3, que en AWS funcione sin cambios.

**Discutir antes de programar:**
- ¿Cómo hacen para que el mismo código use el emulador en local y el S3 real en AWS? (Pista: `endpoint_url`.)
- ¿Qué rutas usan dentro del bucket para los datos crudos, los intermedios y los resultados?

**Verificación:** en la consola del emulador se ven `raw/...` y, después de correr las tareas de un día, los archivos intermedios y de resultados de esa fecha.

**Referencia:** `pipeline/dags/recommender/storage.py`, `scripts/seed_s3.py`, los servicios `s3` y `s3-init` en `docker-compose.yml`.

---

## Etapa 6: Airflow

**Objetivo:** el DAG con FiltrarDatos → TopCTR y TopProduct en paralelo → DBWriting, procesando todos los días.

**Qué construir:**
- El DAG con `PythonOperator`, como en la clase 3.
- El servicio `airflow` en Compose, con la metadata en Postgres (no SQLite).

**Discutir antes de programar:**
- La corrida de las 00:00 del día D, ¿qué día de logs tiene que procesar? ¿Qué vale `{{ ds }}` en esa corrida en Airflow 3?
- Con `catchup=True`, ¿desde qué `start_date` arrancan para que el primer día procesado sea el 15/11?
- ¿Cómo se pasan los datos entre tareas? ¿Por XCom o por archivos en S3?
- ¿Cómo importa el DAG el código de las etapas 1, 2 y 5?

**Verificación:**
- En http://localhost:8080 todas las corridas quedan en verde.
- En la base hay un día por cada corrida, y el primero es el 2026-11-15.
- Hoy (29/11) eso son 14 días y 11.200 filas.
- Limpiar y volver a correr un día no duplica filas.

**Referencia:** `pipeline/dags/recommendations_dag.py`, `pipeline/dags/recommender/jobs.py`, el servicio `airflow` en `docker-compose.yml`.

---

## Etapa 7: AWS

**Objetivo:** los tres componentes corriendo en AWS con las credenciales del grupo.

Sigan [deploy-aws.md](deploy-aws.md), en este orden: S3 → RDS → EC2 → ECR + ECS. Después de cada servicio, prueben antes de pasar al siguiente.

**Discutir antes de empezar:**
- ¿Quién maneja las credenciales y dónde se guardan? (Nunca en el repo ni en un chat.)
- ¿Quién apaga qué y cuándo, para no generar costos? Anótenlo.

**Verificación:**
- `curl https://URL-DE-ECS/stats/` devuelve datos.
- El DAG en la EC2 corre de noche sin intervención.

---

## Etapa 8: informe y entrega

El enunciado pide el repositorio y un informe corto con los pasos más importantes y las dificultades. Material para el informe:

- Las decisiones de las secciones "Discutir" de cada etapa, con lo que eligieron y por qué. La sección "Decisiones de diseño" del README tiene las de la referencia.
- Los errores que más tiempo les llevaron y cómo los resolvieron.
- Un diagrama de la arquitectura en AWS.

**Fechas:** entrega el lunes 14/12 a las 23:59 por el campus (una por grupo). Los servicios tienen que estar levantados el jueves 17/12, en el horario que coordinen con el corrector.
