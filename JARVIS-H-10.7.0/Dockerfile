# JARVIS-H — imagen de producción (un solo usuario, datos en volúmenes).
# Construir:  docker build -t jarvis-h:10.7.0 .
# Ver docs/PRODUCTION.md antes de publicar el puerto fuera de loopback.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    JARVIS_HOST=0.0.0.0 \
    JARVIS_PORT=8000

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Usuario sin privilegios; solo data/ y workspace/ son escribibles.
RUN useradd --create-home --uid 10001 jarvis \
    && mkdir -p data workspace \
    && chown -R jarvis:jarvis data workspace
USER jarvis

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3)"

CMD ["python", "main.py"]
