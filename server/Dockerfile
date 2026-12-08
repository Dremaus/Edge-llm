# Obraz produkcyjny serwera Versus (Linux, bez roota).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    EDGE_PROVIDER=nvidia \
    EDGE_TOKENS_FILE=/data/tokens.json \
    EDGE_DB_FILE=/data/versus.db \
    EDGE_PAIRING_FILE=/data/pairing.json \
    EDGE_FILES_DIR=/data/files \
    EDGE_SANDBOX_DIR=/data/sandbox \
    EDGE_DEBUG=0

WORKDIR /app

RUN groupadd --gid 10001 versus \
    && useradd --uid 10001 --gid versus --create-home --shell /usr/sbin/nologin versus

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.lock pyproject.toml ./
# Domyślnie pełna weryfikacja TLS. W sieci z lokalnym proxy MITM można podać
# --build-arg PIP_TRUSTED_HOSTS="--trusted-host pypi.org --trusted-host files.pythonhosted.org"
# wyłącznie do lokalnego testu; na produkcji zostaw puste.
ARG PIP_TRUSTED_HOSTS=""
RUN pip install --require-hashes -r requirements.lock $PIP_TRUSTED_HOSTS

COPY app ./app
# .pyc powstają w obrazie; read-only rootfs i tak nie pozwala ich dopisać.
RUN python -m compileall -q app \
    && mkdir -p /data/files /data/sandbox \
    && chown -R versus:versus /app /data

USER versus

EXPOSE 8088

HEALTHCHECK --interval=5s --timeout=3s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8088/health', timeout=3)"

CMD ["python", "-m", "uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8088", "--no-access-log"]
