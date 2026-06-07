# Template: DESIGN.md

## 1. Architecture Diagram
[Insert Mermaid or SVG Diagram Here]

## 2. Component Design
- **[gateway/config.py]**: Pydantic-based configuration.
- **[gateway/puzzle.py]**: Argon2id-based PoW implementation.
- **[gateway/proxy.py]**: Asyncio-based transparent proxy.
- **[gateway/controller.py]**: Adaptive PID difficulty control.
- **[gateway/metrics.py]**: Prometheus-client instrumentation.

## 3. Data Flow
1. Client Hello (TCP)
2. Gateway Challenge (Type 0x01)
3. Client Solution (Type 0x02)
4. Verification (O(1))
5. Forwarding to Backend (9443)

## 4. Security Hardening
- RLIMIT_AS and cgroup limits.
- HMAC signature rotation.
- Watchdog memory monitoring.
