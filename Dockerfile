FROM python:3.12-slim

WORKDIR /app

# Install Node.js + Caddy
RUN apt-get update && apt-get install -y curl unzip && \
    curl -fsSL https://deb.nodesource.com/setup_20.x | bash - && \
    apt-get install -y nodejs && \
    curl -o /usr/bin/caddy -fsSL "https://caddyserver.com/api/download?os=linux&arch=amd64" && \
    chmod +x /usr/bin/caddy && \
    apt-get clean && rm -rf /var/lib/apt/lists/*

# Install Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy app source
COPY . .

# Build frontend as static files
RUN reflex init
RUN reflex export --no-zip

ENV PORT=8080
EXPOSE 8080

# Start script: Caddy (serves static + proxies API) + Reflex backend
COPY start.sh /app/start.sh
RUN chmod +x /app/start.sh
CMD ["/app/start.sh"]
