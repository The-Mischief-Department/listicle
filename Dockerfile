# One image for every Lists pod; the command picks the role:
#   python -m lists_app web | places | wish | shopping | sync
FROM --platform=$BUILDPLATFORM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 STATIC_DIR=/app/static PORT=8000
WORKDIR /app
COPY backend/pyproject.toml ./
COPY backend/lists_app ./lists_app
RUN pip install --no-cache-dir . && useradd -u 10001 -M lists
COPY --from=web /web/dist ./static
USER 10001
EXPOSE 8000
CMD ["python", "-m", "lists_app", "web"]
