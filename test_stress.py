import asyncio
import pytest
import time
import os
import signal
import subprocess
import requests
import json
from gateway.config import settings

pytestmark = pytest.mark.integration

GATEWAY_URL = f"http://localhost:{settings.ui_port}"
GATEWAY_PROCESS = None

@pytest.fixture(scope="session", autouse=True)
def start_gateway():
    """Start the gateway in a background process for testing."""
    global GATEWAY_PROCESS
    env = os.environ.copy()
    env["PYTHONPATH"] = env.get("PYTHONPATH", "") + ":."
    
    # Kill any existing gateway
    subprocess.run(["pkill", "-f", "gateway.py"])
    
    GATEWAY_PROCESS = subprocess.Popen(
        ["python3", "gateway.py"],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )
    
    # Wait for gateway to start
    for i in range(15):
        try:
            r = requests.get(GATEWAY_URL, timeout=1)
            if r.status_code == 200:
                break
        except:
            pass
        time.sleep(1.0)
    
    yield
    
    # Cleanup
    if GATEWAY_PROCESS:
        GATEWAY_PROCESS.send_signal(signal.SIGTERM)
        try:
            GATEWAY_PROCESS.wait(timeout=35)
        except subprocess.TimeoutExpired:
            GATEWAY_PROCESS.kill()

@pytest.mark.asyncio
async def test_stress_repro():
    """Replay the exact sequence: 200 toggle cycles, rate swings, difficulty shifts."""
    print("Starting stress reproduction test...")
    
    # 1. 200 Toggle Cycles
    for i in range(200):
        requests.post(f"{GATEWAY_URL}/api/toggle", json={"enabled": i % 2 == 0})
        if i % 50 == 0: print(f"Toggle cycle {i}/200")
        await asyncio.sleep(0.01)

    # 2. Rate swings 0 to 1000 within 3s
    print("Simulating rate swings...")
    for rate in range(0, 1001, 100):
        requests.post(f"{GATEWAY_URL}/api/attack", json={"rate": rate})
        await asyncio.sleep(0.3)
    
    # 3. Sustained load for validation
    print("Sustaining 1000 req/s load for 10s...")
    requests.post(f"{GATEWAY_URL}/api/attack", json={"rate": 1000})
    await asyncio.sleep(10.0)
    
    # Assert process is still alive and responsive
    r = requests.get(GATEWAY_URL)
    assert r.status_code == 200
    print("Stress test complete. Process survived.")

@pytest.mark.asyncio
async def test_graceful_shutdown():
    """Verify that SIGTERM triggers the drain logic."""
    if GATEWAY_PROCESS:
        GATEWAY_PROCESS.send_signal(signal.SIGTERM)
        # Wait for log output showing shutdown
        stdout, stderr = GATEWAY_PROCESS.communicate(timeout=40)
        assert "shutdown_initiated" in stdout
        assert "shutdown_complete" in stdout
        print("Graceful shutdown verified.")
