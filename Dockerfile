FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY config ./config
COPY tests ./tests
COPY scripts ./scripts
COPY files/challenge_archive ./challenge_archive

EXPOSE 5000

CMD ["python", "app/run.py"]
