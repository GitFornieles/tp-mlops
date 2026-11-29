# El enunciado sugiere python:3.12-slim-bullseye como ejemplo. Usamos bookworm
# (Debian 12): la variante bullseye no recibe actualizaciones desde julio de 2025.
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

# El código va en el working directory "app", como pide el enunciado
WORKDIR /app

# Primero las dependencias: así Docker reutiliza esta capa si solo cambia el código
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ .

# No correr como root dentro del contenedor
RUN useradd --create-home appuser
USER appuser

EXPOSE 8000

# Servidor ASGI uvicorn. El puerto sale de $PORT por si ECS necesita otro.
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT}"]
