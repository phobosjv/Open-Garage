# Las imágenes del backend: `api`, `worker` y `copias`. El código es el mismo; cambian los programas.

FROM python:3.12-slim AS system

# Para leer los PDF y las páginas escaneadas (ADR-0005).
RUN apt-get update && apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-spa \
        tesseract-ocr-eng \
        poppler-utils \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Las versiones exactas de uv.lock: lo que se prueba es lo que se instala.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project --no-cache

ENV PATH=/app/.venv/bin:$PATH \
    PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN useradd --create-home --uid 1000 taller && mkdir -p /data && chown -R taller /data


FROM system AS system-with-office

# Para ver los Word y Excel en PDF (ADR-0018). Las letras miden lo mismo que Arial, Times New
# Roman, Courier New, Calibri y Cambria: con otras cambiarían las líneas y las páginas.
RUN apt-get update && apt-get install -y --no-install-recommends \
        libreoffice-writer-nogui \
        libreoffice-calc-nogui \
        fonts-liberation \
        fonts-crosextra-carlito \
        fonts-crosextra-caladea \
    && rm -rf /var/lib/apt/lists/*


FROM system-with-office AS worker

COPY src/ ./src/
USER taller

CMD ["python", "-m", "app.worker.main"]


# Las copias de seguridad (ADR-0024). Las mismas capas que la API: no necesita LibreOffice.
# Lleva las migraciones: una copia restaurada se pone al día con ellas (OPS-R009).
FROM system AS copias

# Cifra lo que se exporta (OPS-R005). Sin red: cifra en una carpeta del servidor.
# rclone en una versión fija, comprobada: la de instalar-rclone.sh, la misma que usa la CI.
COPY instalar-rclone.sh /tmp/
RUN sh /tmp/instalar-rclone.sh && rm /tmp/instalar-rclone.sh

COPY alembic.ini ./
COPY alembic/ ./alembic/
COPY src/ ./src/
USER taller

CMD ["python", "-m", "app.backup_service.main"]


# La última, para que sea la que se construye si no se dice cuál.
FROM system AS api

COPY alembic.ini ./
COPY alembic/ ./alembic/
COPY src/ ./src/
USER taller

EXPOSE 8000

# --no-access-log: el registro de uvicorn guarda la dirección completa, con lo que se
# busca. La aplicación lleva el suyo (FND-R005).
CMD ["uvicorn", "app.main:create_app", "--factory", "--no-access-log", "--host", "0.0.0.0", "--port", "8000"]
