FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY ominsights-shared /app/ominsights-shared
COPY om-insights-mcp-servers /app/om-insights-mcp-servers

WORKDIR /app/om-insights-mcp-servers

RUN grep -Ev '^\s*($|#|-e ../ominsights-shared|pytest)' requirements.txt > /tmp/runtime-requirements.txt \
    && pip install --no-cache-dir /app/ominsights-shared \
    && pip install --no-cache-dir -r /tmp/runtime-requirements.txt \
    # Remove torch/nvidia — MCP uses Bedrock, not local GPU inference
    && pip uninstall -y torch torchvision torchaudio 2>/dev/null || true

EXPOSE 8001

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8001/ping', timeout=3)"

CMD ["python", "-m", "mcp_server.app", "--transport", "streamable-http", "--port", "8001"]
