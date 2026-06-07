# Template: TEST_PLAN.md

## 1. Test Objectives
- Verify PQC-aware DoS mitigation efficiency.
- Validate adaptive difficulty stability.
- Ensure zero service interruption during attacks.

## 2. Test Scope
- **Unit Testing**: pytest with pytest-asyncio.
- **Integration Testing**: Docker-compose e2e.
- **Stress Testing**: 10x Load Reproduction (100k+ req/s).
- **Security Audit**: PoW binding and replay resistance.

## 3. Test Environment
- OS: Ubuntu 22.04.
- CPU: 4-Core VM.
- RAM: 8GB (Capped at 2GB via RLIMIT).

## 4. Test Schedule & Responsibilities
- [QA Engineer]
- [Lead Developer]

## 5. Pass/Fail Criteria
- **Pass**: Zero "Killed" (OOM) events; 90%+ rejection of attacks.
- **Fail**: >1% false positive rate; RSS > 2GB.
