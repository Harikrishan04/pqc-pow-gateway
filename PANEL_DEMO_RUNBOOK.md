# Panel Demo Runbook

## Goal

Show one clear claim:

`The gateway forces clients through a proof-of-work gate, admits valid clients, rejects invalid traffic, and exposes observable counters for both behaviors.`

## Recommended Demo Mode

Use the **dummy backend + gateway** path for the panel demo.

Why this is the safest option:
- no dependence on local PQC certificate files
- fewer moving parts than the full OpenSSL PQC stack
- still demonstrates the gateway handshake, rejection logic, metrics, and dashboard

Use the full PQC backend only if you rehearse it successfully beforehand.

## One-Command Demo

```bash
bash demo_orchestrator.sh
```

This starts:
- dummy backend on `127.0.0.1:8080`
- gateway on `127.0.0.1:8443`
- dashboard on `http://127.0.0.1:8001/`

It then runs:
1. one legitimate client
2. one attacker simulation burst
3. metric and log snapshots

## Manual Demo Flow

### Terminal 1

```bash
export PYTHONPATH=$PYTHONPATH:.
python3 dummy_backend.py
```

### Terminal 2

```bash
export PYTHONPATH=$PYTHONPATH:.
export PQC_BACKEND_HOST=127.0.0.1
export PQC_BACKEND_PORT=8080
python3 gateway.py
```

### Browser

Open:

- `http://127.0.0.1:8001/`
- `http://127.0.0.1:8001/metrics`

### Terminal 3: Legitimate Client

```bash
python3 client.py
```

Expected result:
- client prints `Admitted!`
- admitted counter increases

### Terminal 4: Invalid Traffic

```bash
python3 attacker.py 25 10
```

Expected result:
- many attacker connections are rejected
- rejected counter increases
- backend stays comparatively quiet because invalid traffic is not forwarded

## 5-Minute Talk Track

### 1. Problem

`Post-quantum handshakes are more expensive, so a flood of fake connection attempts can waste backend resources quickly.`

### 2. Idea

`We place a gateway in front of the backend. Before forwarding traffic, the gateway asks clients to solve a proof-of-work puzzle.`

### 3. What the Demo Shows

`A valid client is admitted, but invalid clients are blocked before they can consume backend work.`

### 4. What to Point At Live

- dashboard at `:8001`
- Prometheus metrics at `/metrics`
- legitimate client admission
- attacker rejection counts
- gateway logs showing handshake outcomes

### 5. Honest Status Line

`This is a working prototype demo. The gateway path is functional and testable, while some production-hardening work remains in shutdown handling and richer backend telemetry.`

## Questions You May Get

### Why use a dummy backend in the demo?

`Because it reduces failure risk during the presentation while still proving the gateway behavior clearly. The full PQC backend path exists, but the panel demo is optimized for reliability.`

### Is this production-ready?

`Not yet. It is prototype-ready and demonstration-ready. The core handshake, rejection flow, metrics, and tests work, but some operational hardening is still pending.`

### What did you fix recently?

- test discovery now works from repo root
- gateway no longer reports success before backend readiness
- backend connections now honor configured timeouts
- verification no longer depends on stale worker-process key state

## Fallback Plan

If the live run misbehaves:

1. show `PANEL_DEMO_RUNBOOK.md`
2. show `gateway.log`
3. show `/metrics`
4. explain the expected legit-client and attacker paths

That is much better than trying to improvise under pressure.
