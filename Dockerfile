FROM python:3.12-slim

WORKDIR /app

# Install Node.js + system deps
RUN apt-get update && apt-get install -y curl unzip && \
    curl -fsSL https://deb.nodesource.com/setup_20.x | bash - && \
    apt-get install -y nodejs && \
    apt-get clean && rm -rf /var/lib/apt/lists/*

# Install Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy app source
COPY . .

# Initialize and build frontend
RUN reflex init
RUN reflex export --no-zip

# Cloud Run port
ENV PORT=8080
EXPOSE 8080

# Start in production mode — serves both frontend + backend on same port
CMD exec reflex run --env prod --backend-port $PORT --backend-host 0.0.0.0 --loglevel info
