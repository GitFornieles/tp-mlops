# Deploy en AWS

Guía para pasar el entorno local a AWS. El código no cambia: solo las variables
de entorno. Orden sugerido: S3 → RDS → EC2 (Airflow) → ECR + ECS (API).

> **Costos.** Apaguen lo que no usen: la EC2 se puede detener, RDS se puede
> detener hasta 7 días y el servicio de ECS se puede borrar y volver a crear.
> Revisen seguido que no quede nada prendido.

> **Antes de empezar.** Los permisos de la cuenta del curso pueden ser
> limitados. Si algo da `AccessDenied`, el problema es de IAM, no del código.
> Los pasos de ECS Express Mode son orientativos: es un servicio nuevo,
> verifiquen el detalle en la documentación oficial de AWS.

## 0. Credenciales

```bash
aws configure                   # access key y secret que da la cátedra; región us-east-1
aws sts get-caller-identity     # confirma con qué usuario quedaron
```

Las credenciales nunca van al repo ni al chat.

## 1. S3: datos crudos

```bash
aws s3 mb s3://NOMBRE-DEL-BUCKET
aws s3 cp data/raw/advertiser_ids s3://NOMBRE-DEL-BUCKET/raw/advertiser_ids
aws s3 cp data/raw/product_views  s3://NOMBRE-DEL-BUCKET/raw/product_views
aws s3 cp data/raw/ads_views      s3://NOMBRE-DEL-BUCKET/raw/ads_views
```

Si la cátedra provee su propio bucket con los datos, apunten `S3_BUCKET` a ese
y respeten las rutas `raw/...` (o cambien las constantes de `recommender/storage.py`).

## 2. RDS: PostgreSQL

- Motor PostgreSQL 17, instancia chica (free tier si está disponible).
- **Security group**: abrir el puerto 5432 **solo** para los security groups de
  la EC2 y del servicio de ECS. Nunca a `0.0.0.0/0`.
- Crear las dos bases (desde la EC2, con `psql`):

  ```sql
  CREATE DATABASE recommendations;
  CREATE DATABASE airflow;
  ```

La tabla `recommendations` la crea el pipeline solo (DBWriting ejecuta
`schema.sql`, que usa `CREATE TABLE IF NOT EXISTS`).

## 3. EC2: Airflow

- Instancia `t2.small` (2 GB de RAM, lo que recomienda el enunciado). Conviene
  sumar 1-2 GB de swap: Airflow anda justo con 2 GB.
- **Rol IAM** de la instancia con permiso de lectura y escritura sobre el
  bucket. Así `boto3` no necesita access keys.
- Instalar Airflow igual que en la clase 3, con los providers de Postgres y AWS:

  ```bash
  python3 -m venv ~/airflow-venv && source ~/airflow-venv/bin/activate
  AIRFLOW_VERSION=3.3.2
  PYTHON_VERSION="$(python -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
  CONSTRAINT_URL="https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-${PYTHON_VERSION}.txt"
  pip install "apache-airflow[postgres,amazon]==${AIRFLOW_VERSION}" pandas --constraint "${CONSTRAINT_URL}"
  ```

- Copiar `pipeline/dags/` (con la carpeta `recommender/` adentro) a `~/airflow/dags/`.
- En `~/airflow/airflow.cfg`:

  ```ini
  [database]
  sql_alchemy_conn = postgresql+psycopg2://USUARIO:CONTRASEÑA@ENDPOINT-RDS:5432/airflow

  [core]
  executor = LocalExecutor
  load_examples = False
  ```

- Variables de entorno que usa el pipeline. Tienen que estar exportadas en la
  terminal desde la que se levantan los procesos (por ejemplo, en `~/.bashrc`):

  ```bash
  export DB_HOST=ENDPOINT-RDS DB_PORT=5432 DB_NAME=recommendations
  export DB_USER=USUARIO DB_PASSWORD=CONTRASEÑA
  export S3_BUCKET=NOMBRE-DEL-BUCKET     # sin S3_ENDPOINT_URL: va al S3 real
  ```

- Inicializar y levantar como daemons. En Airflow 3 el "webserver" se llama `api-server`:

  ```bash
  airflow db migrate
  airflow api-server -D
  airflow scheduler -D
  airflow dag-processor -D
  ```

- La UI queda en el puerto 8080 de la EC2. Para verla sin abrir el puerto a
  internet: `ssh -L 8080:localhost:8080 ec2-user@IP-DE-LA-EC2` y entrar a
  http://localhost:8080. La contraseña del usuario admin está en
  `~/airflow/simple_auth_manager_passwords.json.generated`.

## 4. ECR + ECS Express Mode: la API

1. Crear un repositorio en ECR y subir la imagen. Construyan para `linux/amd64`,
   aunque su máquina sea ARM:

   ```bash
   aws ecr create-repository --repository-name tp-mlops-api
   aws ecr get-login-password | docker login --username AWS --password-stdin CUENTA.dkr.ecr.us-east-1.amazonaws.com
   docker build --platform linux/amd64 -t CUENTA.dkr.ecr.us-east-1.amazonaws.com/tp-mlops-api:v1 api/
   docker push CUENTA.dkr.ecr.us-east-1.amazonaws.com/tp-mlops-api:v1
   ```

2. Crear el servicio en ECS Express Mode con esa imagen:
   - Puerto del contenedor: **8000** (o definan `PORT` con el que pida el servicio).
   - Health check: **`/health`**.
   - Variables de entorno: `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`.
     Mejor todavía: la contraseña en Secrets Manager y no como texto plano.
   - Que el security group del servicio pueda llegar a RDS (paso 2).

3. Probar con la URL pública que da el servicio:

   ```bash
   curl https://URL-DEL-SERVICIO/health
   curl https://URL-DEL-SERVICIO/stats/
   ```

## Errores típicos

| Síntoma | Causa probable |
|---|---|
| Timeout al conectar a RDS | Security group de RDS sin regla para la EC2 o ECS |
| `AccessDenied` en S3 | Al rol de la EC2 le falta permiso sobre el bucket |
| El scheduler se cae sin mensaje | Falta de memoria en la t2.small: sumar swap |
| La tarea de ECS se reinicia en loop | Health check mal configurado (path o puerto) |
| `exec format error` en ECS | Imagen construida para ARM: usar `--platform linux/amd64` |
| La API responde 503 | La API no llega a la base: revisar variables `DB_*` y security groups |
