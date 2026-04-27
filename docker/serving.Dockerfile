FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY src /app/src
COPY config /app/config

ENV PYTHONPATH=/app

CMD ["python", "-m", "src.serving.ecs_task"]
