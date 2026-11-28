FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    sumo \
    && rm -rf /var/lib/apt/lists/*

ENV SUMO_HOME=/usr/share/sumo

WORKDIR /app
COPY services/producer/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY services/producer/bridge.py .
COPY config /app/config
COPY simulation /app/simulation

CMD ["python", "-u", "bridge.py"]
