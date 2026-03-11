FROM python:3.12-slim

WORKDIR /app

# Install Node.js
RUN apt-get update && apt-get install -y curl unzip && \
    curl -fsSL https://deb.nodesource.com/setup_20.x | bash - && \
    apt-get install -y nodejs && \
    apt-get clean && rm -rf /var/lib/apt/lists/*

# Install Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy app source
COPY . .

# Initialize Reflex
RUN reflex init

# Cloud Run port
ENV PORT=8080
EXPOSE 8080

# Let reflex handle everything — compile frontend + start backend + caddy
CMD exec reflex run --env prod --backend-port 8000 --frontend-port $PORT --loglevel info
