



# PQC-Aware Proof-of-Work Gateway

![Python Version](https://img.shields.io/badge/python-3.12%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![CI](https://github.com/yourusername/pqc-pow-gateway/actions/workflows/ci.yml/badge.svg)

A high-performance, self-hosted denial-of-service (DoS) mitigation gateway designed specifically for **Post-Quantum Cryptography (PQC)** TLS endpoints. 

## 🚨 The Problem

NIST is standardizing Post-Quantum Cryptography (like ML-KEM/Kyber) to protect against future quantum computer attacks. However, **PQC handshakes are computationally heavy**. When a server upgrades to PQC TLS, it becomes extremely vulnerable to computational DoS attacks. An attacker can easily exhaust the server's CPU by opening thousands of connections and forcing the server to perform expensive PQC math, without ever completing the handshake.

Traditional IP-based rate limiting is ineffective against distributed botnets.

## 💡 The Solution

This gateway acts as a reverse proxy that sits in front of your expensive PQC OpenSSL server. Before a client is allowed to talk to the backend server, they must solve a **Memory-Hard Proof-of-Work Puzzle (Argon2id)**.

*   **GPU-Resistant:** Because Argon2id requires 64MB of RAM per attempt, attackers cannot use GPU farms to bulk-solve puzzles.
*   **Adaptive Difficulty (PID Controller):** The gateway constantly monitors the server's CPU load. If an attack is detected, the puzzle difficulty automatically increases. When traffic is normal, the difficulty drops so legitimate users aren't delayed.
*   **Anti-Replay & Distributed State:** Clients who solve the puzzle are issued an HMAC-signed resume token. Redis and Bloom Filters are used to prevent attackers from replaying old tokens.

## 🏗️ Architecture

```mermaid
graph TD
    subgraph "Public Internet"
        LC["Legitimate Client"]
        AT["Attacker (Botnet)"]
    end

    subgraph "Gateway (Python/asyncio)"
        TCP["TCP Proxy Listener<br>:8443"]
        PID["PID Controller<br>Monitors CPU"]
        PW["Argon2id<br>Puzzle Issuer"]
    end

    subgraph "Protected Network"
        BE["Backend OpenSSL<br>PQC Server"]
    end

    LC -->|Solves PoW| TCP
    AT -->|Fails PoW| TCP
    TCP --> PW
    PW -.->|"Updates Difficulty"| PID
    TCP -->|"Proxies Admitted Traffic"| BE
```

## 🚀 Quick Start

### 1. Prerequisites
*   Ubuntu 22.04+ (or WSL2)
*   Python 3.12+
*   Docker & Docker Compose (Optional but recommended)

### 2. Local Setup (Docker)
The easiest way to run the entire stack (Gateway, PQC Backend, Redis) is using Docker Compose:

```bash
git clone https://github.com/yourusername/pqc-pow-gateway.git
cd pqc-pow-gateway
docker-compose up --build -d
```

### 3. Local Setup (Native)
If you prefer to run it natively for development:

```bash
# Install dependencies
pip install -r requirements.txt

# Start the gateway
python3 gateway.py
```

## 📊 Real-Time Dashboard

The gateway includes a built-in FastAPI dashboard for monitoring traffic and adjusting the simulated attack rate.

https://github.com/user-attachments/assets/f5ea6801-523d-49bf-95fb-c491c53627a1

Navigate to `http://localhost:8001/` in your browser.

*   **Admitted vs Rejected:** Watch the gateway drop bad traffic.
*   **Simulate Attack:** Use the slider to simulate a 1000 req/s flood and watch the PID controller adapt the difficulty instantly.

## 🧪 Testing

This project includes a comprehensive suite of unit and integration tests.

```bash
# Run unit tests
python3 -m pytest test_unit.py test_state_backend.py -v

# Run stress tests
python3 -m pytest test_stress.py -v
```

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
