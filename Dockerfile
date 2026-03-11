FROM python:3.12-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    curl \
    unzip \
    && rm -rf /var/lib/apt/lists/*

# Install Node.js (required by Reflex)
RUN curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
    && apt-get install -y nodejs

# Copy requirements and install
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy app
COPY . .

# Initialize Reflex
RUN reflex init

# Export production build
RUN reflex export --no-zip

# Cloud Run uses PORT env variable
ENV PORT=8080

# Run the production server
CMD exec reflex run --env prod --backend-port $PORT --backend-host 0.0.0.0
