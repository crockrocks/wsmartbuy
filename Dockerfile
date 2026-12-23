# Single container: Vite build served by the Flask API (gunicorn).
FROM node:22-alpine AS web
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY index.html vite.config.ts tsconfig.json tsconfig.app.json tsconfig.node.json tailwind.config.js postcss.config.js ./
COPY public public
COPY src src
ARG BASE_PATH=/
RUN BASE_PATH=$BASE_PATH npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY backend/requirements.txt .
RUN pip install -r requirements.txt
COPY backend/*.py ./
COPY --from=web /web/dist /app/dist
ENV DIST_DIR=/app/dist DATA_DIR=/data
RUN useradd -m app && mkdir -p /data && chown app /data
USER app
EXPOSE 8000
# One worker keeps the in-memory rate limits and job registry consistent; threads handle concurrency.
CMD ["gunicorn", "-b", "0.0.0.0:8000", "-w", "1", "--threads", "8", "--timeout", "120", "--access-logfile", "-", "app:app"]
