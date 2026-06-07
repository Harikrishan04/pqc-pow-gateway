# PQC-Aware PoW Gateway: Comprehensive Guide

This guide provides a detailed overview of the project architecture, setup instructions, and operational procedures for the Post-Quantum Cryptography (PQC) Denial-of-Service (DoS) mitigation system.

---

## 1. Project Architecture

The system is designed as a high-performance protective layer for PQC-enabled services. It uses a **Proof-of-Work (PoW)** challenge-response protocol to authenticate clients before they can trigger expensive cryptographic operations (like ML-KEM/Kyber handshakes) on the backend server.

### **1.1 Component Breakdown**
- **[gateway.py](file:///home/hari/Documents/trae_projects/PQC/gateway.py)**: The primary entry point. Orchestrates the TCP proxy, FastAPI web server, and background control loops.
- **[gateway/config.py](file:///home/hari/Documents/trae_projects/PQC/gateway/config.py)**: Type-safe configuration management using Pydantic and YAML.
- **[gateway/puzzle.py](file:///home/hari/Documents/trae_projects/PQC/gateway/puzzle.py)**: Implementation of the **Argon2id** PoW challenge. Memory-hard parameters (64MB) neutralize GPU botnets.
- **[gateway/controller.py](file:///home/hari/Documents/trae_projects/PQC/gateway/controller.py)**: Contains the **PID-based Adaptive Difficulty** logic. It monitors server CPU and backend latency to adjust challenge difficulty in real-time.
- **[gateway/proxy.py](file:///home/hari/Documents/trae_projects/PQC/gateway/proxy.py)**: An asynchronous TCP proxy that handles the challenge-response handshake and transparently forwards traffic to the backend.
- **[gateway/metrics.py](file:///home/hari/Documents/trae_projects/PQC/gateway/metrics.py)**: Handles structured JSON logging and Prometheus metrics instrumentation.
- **[dashboard.html](file:///home/hari/Documents/trae_projects/PQC/dashboard.html)**: A real-time interactive UI for monitoring and manual control.

---

## 2. Environment Setup

### **2.1 Prerequisites**
- **OS**: Linux (Ubuntu 22.04+ recommended)
- **Python**: 3.12+
- **OpenSSL**: 3.0+ with `oqsprovider` (Post-Quantum support)
- **Docker**: Optional (for containerized deployment)

### **2.2 Local Installation (Step-by-Step)**

1.  **Clone the Repository**:
    ```bash
    git clone <repository_url>
    cd PQC
    ```

2.  **Install Python Dependencies**:
    ```bash
    pip install -r requirements.txt --user --break-system-packages
    ```

3.  **Setup OpenSSL oqsprovider**:
    Ensure `liboqs` and `oqs-provider` are built and the module is located in `install/lib/ossl-modules/`.

4.  **Configure Environment Variables**:
    You can override settings in `config.yaml` using the `PQC_` prefix:
    ```bash
    export PQC_BACKEND_HOST="127.0.0.1"
    export PQC_BACKEND_PORT=9443
    export PYTHONPATH=$PYTHONPATH:.
    ```

---

## 3. Building and Running

### **3.1 Development Mode**
Run the backend and gateway locally for testing.

**Terminal 1 (Backend PQC Server)**:
```bash
export OPENSSL_MODULES=$(pwd)/install/lib/ossl-modules
openssl s_server -cert server.crt -key server.key -accept 9443 -www \
  -provider oqsprovider -provider default -groups mlkem768:x25519
```

**Terminal 2 (PoW Gateway)**:
```bash
export PYTHONPATH=$PYTHONPATH:.
python3 gateway.py
```

### **3.2 Production Mode (Docker)**
Use Docker Compose to spin up the entire stack, including a Redis state backend.

```bash
docker-compose up --build -d
```

---

## 4. Testing Guide

### **4.1 Automated Tests**
Run the comprehensive test suite to verify all components.

```bash
# Unit Tests (Logic verification)
python3 -m pytest test_unit.py -v

# Stress/Integration Tests (Load verification)
python3 -m pytest test_stress.py -v -s
```

### **4.2 Load Testing (Locust)**
Simulate hundreds of concurrent users (legitimate and attackers).

```bash
python3 -m locust -f locustfile.py --headless -u 100 -r 10 --run-time 1m
```

---

## 5. Feature Demonstration

### **Interactive Dashboard**
1.  Navigate to **`http://localhost:8001/`**.
2.  **Feature: Adaptive Difficulty**: Observe the "Current Difficulty" gauge.
3.  **Feature: Attack Simulation**: Use the slider to increase "Simulate Attack Intensity."
    -   *Expected Result*: The "Rejected" count spikes, and the "Difficulty" climbs (e.g., from 4 to 12 bits) to maintain safe CPU load.
4.  **Feature: Gateway Toggle**: Turn the gateway "OFF."
    -   *Expected Result*: All requests are admitted without challenge, but the backend server CPU will spike to 100% under high load.

---

## 6. Troubleshooting

| Issue | Potential Cause | Solution |
| :--- | :--- | :--- |
| `Address already in use` | Zombie process on port 8443/9443 | Run `pkill -9 -f gateway.py` and `pkill -9 -f openssl`. |
| `ModuleNotFoundError` | `PYTHONPATH` not set | Ensure you run `export PYTHONPATH=$PYTHONPATH:.` before starting scripts. |
| `No encoders found` | OpenSSL missing default provider | Ensure `-provider oqsprovider -provider default` are both specified in commands. |
| `OOM Killed` | Memory leak or high task load | Check `POST_MORTEM.md`. Ensure resource limits are applied via `gateway/metrics.py`. |

---

## 7. System Requirements
- **Minimum**: 2 vCPUs, 4GB RAM (2.2GB reserved for gateway).
- **Recommended**: 4+ vCPUs, 8GB RAM for high-throughput (100k+ req/s) scenarios.
