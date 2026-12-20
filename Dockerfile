# Build the frontend
FROM node:22-slim AS frontend
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Run the backend, which also serves the built frontend
FROM python:3.12-slim
WORKDIR /app/backend

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY --from=frontend /src/dist /app/frontend/dist

ARG VERSION=dev
RUN echo "$VERSION" > /app/VERSION

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    LISTABOB_DATA_DIR=/data \
    LISTABOB_CONFIG_PATH=/data/config.json \
    LISTABOB_BACKUP_DIR=/backups

USER 1000:1000
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --start-interval=2s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"]

# One worker only: the login limiter is in memory and SQLite has a single writer
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
