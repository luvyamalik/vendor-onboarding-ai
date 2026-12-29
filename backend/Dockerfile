# syntax=docker/dockerfile:1
FROM python:3.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    APP_ENV=demo \
    TESSERACT_CMD=/usr/bin/tesseract \
    PORT=8000

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-eng \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && tesseract --list-langs | grep -qx eng

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY migrations ./migrations
COPY start-api.sh start-worker.sh start-colocated.sh forwarded_allow_ips.default ./
RUN chmod +x start-api.sh start-worker.sh start-colocated.sh \
    && useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

# Render injects PORT. Documents are never stored on the container disk.
CMD ["./start-api.sh"]
