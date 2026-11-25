# syntax=docker/dockerfile:1.7

FROM python:3.12-slim AS builder
WORKDIR /build

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

COPY requirements.txt .
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip \
    && /opt/venv/bin/pip install -r requirements.txt

FROM python:3.12-slim AS runner
WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

RUN groupadd --system --gid 1001 appuser \
    && useradd --system --uid 1001 --gid appuser --create-home appuser \
    && mkdir -p /app/mcp

COPY --from=builder /opt/venv /opt/venv
COPY --chown=appuser:appuser server.py ./mcp/server.py
RUN touch /app/mcp/__init__.py && chown appuser:appuser /app/mcp/__init__.py

USER appuser
EXPOSE 8001

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import socket; s=socket.create_connection(('127.0.0.1',8001),3); s.close()"

CMD ["python", "-m", "mcp.server", "--transport", "streamable-http", "--host", "0.0.0.0", "--port", "8001"]
