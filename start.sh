#!/bin/bash
set -e

echo "=== Checking static files ==="
echo "Looking for index.html..."
find /app/.web -name "index.html" 2>/dev/null | head -5
echo "---"
ls -la /app/.web/ 2>/dev/null | head -10
echo "---"
ls -la /app/.web/_static/ 2>/dev/null | head -10
echo "---"
ls -la /app/.web/_static/index.html 2>/dev/null || echo "NOT at .web/_static/index.html"
echo "=== End file check ==="

echo "=== Starting backend on port 8000 ==="
cd /app
python -m reflex run --env prod --backend-only --backend-port 8000 --backend-host 0.0.0.0 --loglevel info &
BACKEND_PID=$!

echo "Waiting for backend to start..."
for i in $(seq 1 60); do
    if curl -sf http://localhost:8000/ping > /dev/null 2>&1; then
        echo "Backend is ready!"
        break
    fi
    if [ $i -eq 60 ]; then
        echo "Backend failed to start in 60s"
        exit 1
    fi
    sleep 1
done

echo "=== Starting Caddy on port 8080 ==="
caddy run --config /app/Caddyfile &
CADDY_PID=$!

echo "=== App ready! Backend=$BACKEND_PID Caddy=$CADDY_PID ==="

wait -n $BACKEND_PID $CADDY_PID
exit 1
