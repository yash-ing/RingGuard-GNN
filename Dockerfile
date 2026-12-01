FROM node:22-bookworm-slim AS web
WORKDIR /web
COPY frontend/package.json ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 RINGGUARD_WORKSPACE=/app/data/workspace
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/* \
    && pip install --index-url https://download.pytorch.org/whl/cpu 'torch>=2.4,<3'
COPY pyproject.toml ./
COPY src/ ./src/
RUN pip install .
COPY app/ ./app/
COPY --from=web /web/dist/ ./frontend/dist/
RUN mkdir -p /app/data/workspace && useradd --system --uid 10001 ringguard && chown -R ringguard:ringguard /app/data
USER ringguard
EXPOSE 8000
CMD ["sh","-c","if [ ! -f /app/data/workspace/metrics.json ]; then ringguard prepare; fi; exec uvicorn app.api:app --host 0.0.0.0 --port 8000"]
