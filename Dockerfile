FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MOCKMATE_LOG_STDOUT=true

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN addgroup --system --gid 1000 mockmate \
    && adduser --system --uid 1000 --ingroup mockmate --no-create-home mockmate \
    && mkdir -p /app/logs \
    && chown -R mockmate:mockmate /app

COPY --chown=mockmate:mockmate src ./src
COPY --chown=mockmate:mockmate data ./data

USER mockmate

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"]

CMD ["uvicorn", "src.app:app", "--host", "0.0.0.0", "--port", "8000"]
