FROM python:3.12-slim

WORKDIR /app

# Install Node.js + standalone Caddy
RUN apt-get update && apt-get install -y curl unzip && \
    curl -fsSL https://deb.nodesource.com/setup_20.x | bash - && \
    apt-get install -y nodejs && \
    curl -OL "https://github.com/caddyserver/caddy/releases/download/v2.8.4/caddy_2.8.4_linux_amd64.tar.gz" && \
    tar xzf caddy_*.tar.gz caddy && mv caddy /usr/local/bin/ && rm caddy_*.tar.gz && \
    apt-get clean && rm -rf /var/lib/apt/lists/*

# Install Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy app source
COPY . .

# Set API_URL for frontend build — must match your Cloud Run URL
ENV API_URL=https://accounting-app-681772008301.asia-south1.run.app

# Build frontend at build time
RUN reflex init
RUN reflex export --no-zip --frontend-only

# Make startup script executable
RUN chmod +x /app/start.sh

ENV PORT=8080
EXPOSE 8080

CMD ["/app/start.sh"]
