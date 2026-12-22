FROM python:3.12-slim

# Tesseract y poppler son necesarios para el OCR de PDFs escaneados (ADR-0005).
RUN apt-get update && apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-spa \
        tesseract-ocr-eng \
        poppler-utils \
        libmagic1 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Las versiones exactas de uv.lock: lo que se prueba es lo que se instala.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project --no-cache

COPY alembic.ini ./
COPY alembic/ ./alembic/
COPY src/ ./src/

ENV PATH=/app/.venv/bin:$PATH \
    PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN useradd --create-home --uid 1000 taller && mkdir -p /data && chown -R taller /data
USER taller

EXPOSE 8000

# --no-access-log: el registro de uvicorn guarda la dirección completa, con lo que se
# busca. La aplicación lleva el suyo (FND-R005).
CMD ["uvicorn", "app.main:create_app", "--factory", "--no-access-log", "--host", "0.0.0.0", "--port", "8000"]
