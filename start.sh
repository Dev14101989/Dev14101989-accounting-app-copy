#!/bin/bash
set -e

echo "Starting Reflex backend on port 8000..."
cd /app
reflex run --env prod --backend-only --backend-port 8000 --backend-host 0.0.0.0 --loglevel info &
BACKEND_PID=$!

# Wait for backend to be ready
echo "Waiting for backend..."
for i in $(seq 1 30); do
    if curl -sf http://localhost:8000/ping > /dev/null 2>&1; then
        echo "Backend ready!"
        break
    fi
    sleep 1
done

echo "Starting Caddy on port 8080..."
caddy run --config /app/Caddyfile --adapter caddyfile &
CADDY_PID=$!

echo "App ready — Backend PID: $BACKEND_PID, Caddy PID: $CADDY_PID"

# Wait for either process to exit
wait -n $BACKEND_PID $CADDY_PID
echo "Process exited, shutting down..."
kill $BACKEND_PID $CADDY_PID 2>/dev/null
exit 1
