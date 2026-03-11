#!/bin/bash
set -e

# Replace API URL placeholder in compiled frontend files
# At build time, api_url defaults to "http://localhost:8000"
# At runtime, replace with actual Cloud Run URL
if [ -n "$API_URL" ]; then
    echo "Injecting API_URL: $API_URL"
    find /app/.web/_static -name "*.js" -exec sed -i "s|http://localhost:8000|$API_URL|g" {} + 2>/dev/null || true
fi

# Start Reflex backend on port 8000
reflex run --env prod --backend-only --backend-port 8000 --backend-host 0.0.0.0 --loglevel info &
BACKEND_PID=$!

# Wait for backend
sleep 5

# Start Caddy on $PORT
caddy run --config /app/Caddyfile --adapter caddyfile &
CADDY_PID=$!

echo "Backend PID: $BACKEND_PID, Caddy PID: $CADDY_PID"
echo "App ready on port ${PORT:-8080}"

# Wait for any process to exit
wait -n
exit $?
