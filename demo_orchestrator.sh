#!/bin/bash
set -euo pipefail

echo "====================================="
echo "PQC PoW Gateway Demonstration Script"
echo "====================================="

cleanup() {
    echo "Cleaning up processes..."
    kill $(jobs -p) 2>/dev/null || true
}
trap cleanup EXIT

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

show_metric() {
    local metric_name="$1"
    curl -fsS http://127.0.0.1:8001/metrics | grep "${metric_name}" || true
}

echo "1. Starting Dummy Backend Server (port 8080)..."
python3 -u dummy_backend.py > backend.log 2>&1 &
sleep 1

echo "2. Starting PQC PoW Gateway (port 8443)..."
python3 -u gateway.py > gateway.log 2>&1 &
wait_for_ui

echo ""
echo "--------------------------------------------------------"
echo "[SCENARIO 1: Gateway Startup]"
echo "--------------------------------------------------------"
echo "Gateway UI: http://127.0.0.1:8001/"
echo "Metrics endpoint: http://127.0.0.1:8001/metrics"
echo "Initial admitted metric:"
show_metric "gateway_admitted_total"
echo "Initial rejected metric:"
show_metric "gateway_rejected_total"

echo ""
echo "--------------------------------------------------------"
echo "[SCENARIO 2: Legitimate Client]"
echo "--------------------------------------------------------"
python3 client.py
sleep 1
echo "Admitted metric after client:"
show_metric "gateway_admitted_total"
echo "Recent gateway log lines:"
tail -n 5 gateway.log

echo ""
echo "--------------------------------------------------------"
echo "[SCENARIO 3: Invalid / Attacker Traffic]"
echo "--------------------------------------------------------"
python3 attacker.py 25 10
sleep 1
echo "Rejected metric after attacker run:"
show_metric "gateway_rejected_total"
echo "Recent backend log lines:"
tail -n 5 backend.log
echo "Recent gateway log lines:"
tail -n 10 gateway.log

echo ""
echo "Demo note:"
echo "- Keep the gateway enabled for the live panel demo."
echo "- This path shows valid-client admission and invalid-client rejection."
echo "- For a full PQC TLS backend demo, use the Docker path after rehearsal."

echo ""
echo "====================================="
echo "Demonstration Complete!"
echo "Outputs saved to backend.log and gateway.log."
echo "====================================="
