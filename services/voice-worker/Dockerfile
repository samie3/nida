FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
RUN useradd --create-home nida
USER nida
EXPOSE 8100 9092
CMD ["uvicorn", "voice_worker.main:app", "--host", "0.0.0.0", "--port", "8100"]
