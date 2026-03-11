FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y curl unzip && \
    curl -fsSL https://deb.nodesource.com/setup_20.x | bash - && \
    apt-get install -y nodejs && \
    apt-get clean && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN reflex init
RUN reflex export --no-zip --frontend-only

ENV PORT=8080
EXPOSE 8080

CMD exec reflex run --env prod --frontend-port 8080 --backend-port 8000 --backend-host 0.0.0.0 --loglevel debug
