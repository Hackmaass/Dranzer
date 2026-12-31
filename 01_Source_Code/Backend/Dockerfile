FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

COPY Backend/pyproject.toml Backend/uv.lock /app/Backend/
RUN cd /app/Backend && uv sync --frozen --no-dev --no-install-project

COPY Backend /app/Backend
COPY Other_Files/data /app/Other_Files/data
COPY Database /app/Database

WORKDIR /app/Backend

EXPOSE 8000

CMD ["sh", "-c", "exec uv run --no-sync uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
