FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080

WORKDIR /app

# Create non-root runtime user for hardened container execution
RUN useradd --create-home --shell /bin/bash sentinelops

COPY pyproject.toml README.md ./
COPY sentinelops ./sentinelops

RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir . && \
    chown -R sentinelops:sentinelops /app

USER sentinelops

EXPOSE 8080

# Serves the ADK multi-agent application over HTTP on Cloud Run
CMD ["sh", "-c", "adk api_server --host 0.0.0.0 --port ${PORT} ."]
