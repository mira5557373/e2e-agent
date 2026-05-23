# Dockerfile — multi-stage build for e2e-agent-service

# Stage 1: Build frontend
FROM node:22-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json* frontend/pnpm-lock.yaml* ./
RUN if [ -f pnpm-lock.yaml ]; then corepack enable && pnpm install --frozen-lockfile; \
    else npm ci; fi
COPY frontend/ ./
RUN npm run build

# Stage 2: Python service
FROM python:3.11-slim AS service
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev gcc && \
    rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY e2e_agent/ e2e_agent/
RUN pip install --no-cache-dir ".[web]"

COPY --from=frontend /app/frontend/dist /app/frontend-dist

ENV FRONTEND_DIST_DIR=/app/frontend-dist
EXPOSE 8000

CMD ["e2e-agent-service"]
