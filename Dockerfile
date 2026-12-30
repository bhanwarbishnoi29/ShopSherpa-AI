# One container: FastAPI serves the API and the built React website from one address.
# Build:  docker build -t shopsherpa .        Run locally:  docker compose --profile app up --build
FROM node:24-slim AS website
WORKDIR /site
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /srv/backend
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 STATIC_DIR=/srv/website UPLOAD_DIR=/srv/uploads
# Safe by default: without your own secrets the container does not start. docker-compose.yml sets "local" for this computer.
ENV ENVIRONMENT=production
COPY backend/requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock
COPY backend/ ./
COPY --from=website /site/dist /srv/website
RUN useradd --create-home shopsherpa && mkdir -p /srv/uploads && chown shopsherpa /srv/uploads
USER shopsherpa
EXPOSE 8000
# Run "alembic upgrade head" as a separate release step, not on every start.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips=\"${FORWARDED_ALLOW_IPS:-127.0.0.1}\""]
