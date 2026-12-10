FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
# libgomp1: needed by onnxruntime (Silero voice-activity detection).
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
RUN useradd --create-home nida
USER nida
EXPOSE 8100 9092
# One process: sessions live in memory (single-use tickets, active sessions).
# No access log: the talk URL carries a short-lived ticket that should not end up in logs.
CMD ["uvicorn", "voice_worker.main:app", "--host", "0.0.0.0", "--port", "8100", "--ws-max-size", "1048576", "--no-access-log"]
