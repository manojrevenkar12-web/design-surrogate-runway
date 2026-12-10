FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DSR_REGISTRY=/var/lib/dsr/registry \
    DSR_CONFIG=/app/configs DSR_SEED_MODEL=/app/deploy/model/v1.json
WORKDIR /app
COPY pyproject.toml constraints.txt ./
COPY src ./src
COPY configs ./configs
COPY deploy/model ./deploy/model
RUN pip install --no-cache-dir -c constraints.txt ".[service]" \
 && useradd --uid 10001 --create-home dsr && mkdir -p /var/lib/dsr && chown dsr /var/lib/dsr
USER 10001
EXPOSE 8080
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/healthz')"
CMD ["uvicorn", "dsr.serve.app:app", "--host", "0.0.0.0", "--port", "8080"]
