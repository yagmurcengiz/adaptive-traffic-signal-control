FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    libx11-6 \
    libxext6 \
    libxrender1 \
    libxtst6 \
    libxi6 \
    libgl1 \
    libglu1-mesa \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY services/producer/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN apt-get update && apt-get install -y --no-install-recommends \
    libatomic1 \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

ENV SUMO_HOME=/usr/local/lib/python3.12/site-packages/sumo
ENV PATH="${SUMO_HOME}/bin:${PATH}"
ENV PROJ_DATA="${SUMO_HOME}/share/proj"
ENV PROJ_LIB="${SUMO_HOME}/share/proj"

COPY services/producer/bridge.py .
COPY config /app/config
COPY simulation /app/simulation

CMD ["python", "-u", "bridge.py"]


