# syntax=docker/dockerfile:1
FROM node:24-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src DD_WEB_DIR=/app/web/dist DD_WARM=1 DD_TRUST_PROXY=1 FORWARDED_ALLOW_IPS=*
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt
COPY src/ ./src/
COPY --from=web /web/dist ./web/dist
# Hugging Face Spaces runs containers as user 1000. The app writes nothing to disk.
RUN useradd --uid 1000 --no-create-home doctor
USER 1000
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:7860/api/health', timeout=2)"]
CMD ["uvicorn", "datasetdoctor.api:app", "--host", "0.0.0.0", "--port", "7860", "--proxy-headers", "--no-access-log"]
