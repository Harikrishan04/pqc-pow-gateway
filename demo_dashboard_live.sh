#!/bin/bash
set -euo pipefail

echo "====================================="
echo "PQC PoW Gateway Live Dashboard Demo"
echo "====================================="

cleanup() {
    echo ""
    echo "Stopping demo processes..."
    kill "${BACKEND_PID:-}" "${GATEWAY_PID:-}" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

export PYTHONPATH="${PYTHONPATH:-}:."
export PQC_BACKEND_HOST="127.0.0.1"
export PQC_BACKEND_PORT="8080"

wait_for_ui() {
    for _ in $(seq 1 20); do
        if curl -fsS http://127.0.0.1:8001/ >/dev/null 2>&1; then
            return 0
        fi
        sleep 1
    done
    echo "Gateway UI did not become ready in time."
    exit 1
}

echo "1. Starting dummy backend on 127.0.0.1:8080..."
python3 -u dummy_backend.py > backend.log 2>&1 &
BACKEND_PID=$!

echo "2. Starting gateway on 127.0.0.1:8443..."
python3 -u gateway.py > gateway.log 2>&1 &
GATEWAY_PID=$!

wait_for_ui

echo ""
echo "Dashboard is ready:"
echo "  http://127.0.0.1:8001/"
echo ""
echo "Now use separate terminals for the demo:"
echo "  python3 client.py"
echo "  python3 attacker.py 25 10"
echo ""
echo "Helpful pages:"
echo "  http://127.0.0.1:8001/metrics"
echo ""
echo "Press Ctrl+C here when you are done."

wait "$BACKEND_PID" "$GATEWAY_PID"
