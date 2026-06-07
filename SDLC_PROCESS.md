# Software Development Life Cycle (SDLC) Process: PQC-Aware PoW Gateway

This document establishes the official SDLC process for the PQC-Aware PoW Gateway project.

---

## 1. SDLC Phases

### **Phase 1: Requirements Gathering & Analysis**
- **Objective**: Define functional and security requirements for the PQC defense.
- **Entry Criteria**: Project initiation approval.
- **Exit Criteria**: Signed-off [REQUIREMENTS.md](file:///home/hari/Documents/trae_projects/PQC/templates/REQUIREMENTS.md).
- **Quality Measure**: Traceability matrix linking each requirement to a user story.

### **Phase 2: System Design & Architecture**
- **Objective**: Define modular structure, data flow, and resource limits.
- **Entry Criteria**: Approved Requirements.
- **Exit Criteria**: Approved [DESIGN.md](file:///home/hari/Documents/trae_projects/PQC/templates/DESIGN.md).
- **Quality Measure**: Peer architecture review for potential "death spiral" vulnerabilities.

### **Phase 3: Implementation & Coding Standards**
- **Objective**: Develop modular, documented, and tested code.
- **Entry Criteria**: Approved Design.
- **Exit Criteria**: Feature-complete code with 80%+ unit test coverage.
- **Standards**:
    - Python PEP 8 compliance.
    - Structured JSON logging.
    - Type hints using Pydantic.
- **Quality Measure**: Static analysis (mypy, ruff) and pre-commit hook validation.

### **Phase 4: Testing & Quality Assurance**
- **Objective**: Validate security, performance, and stability.
- **Entry Criteria**: Feature-complete implementation.
- **Exit Criteria**: [AUDIT_REPORT.md](file:///home/hari/Documents/trae_projects/PQC/AUDIT_REPORT.md) with "Zero Critical Issues".
- **Quality Measure**: 10x Stress Reproduction Test (60 min).

### **Phase 5: Deployment & Release**
- **Objective**: Secure and reproducible production rollout.
- **Entry Criteria**: Approved Audit Report.
- **Exit Criteria**: Successful Docker-compose deployment with verified health checks.
- **Quality Measure**: Automated rollback verification.

### **Phase 6: Maintenance & Operations**
- **Objective**: Ongoing monitoring, patching, and improvement.
- **Entry Criteria**: Live Production Environment.
- **Exit Criteria**: Continuous monitoring via Prometheus/Grafana.
- **Quality Measure**: Mean Time to Detect (MTTD) < 5 min for DoS spikes.

---

## 2. Roles & Responsibilities

| Role | Responsibility |
| :--- | :--- |
| **Security Architect** | Threat modeling, KEM parameter selection, PID tuning. |
| **Lead Developer** | Package structure, performance optimization, CI/CD. |
| **QA Engineer** | Stress test design, forensic log analysis, audit. |
| **DevOps Engineer** | Docker orchestration, Prometheus monitoring, cgroup tuning. |

---

## 3. Risk & Change Management

### **3.1. Risk Assessment**
- **High Risk**: Argon2id memory cost exceeds hardware limits on small VMs.
- **Mitigation**: Adaptive difficulty starts with minimal memory footprint.

### **3.2. Change Management**
- All changes must be submitted via Pull Requests.
- Each PR requires a passing build and one peer approval.
- Large architectural shifts require an updated [POST_MORTEM.md](file:///home/hari/Documents/trae_projects/PQC/POST_MORTEM.md) if they follow a failure.

---

## 4. Documentation Templates
Standardized templates are located in the `/templates` directory:
- `REQUIREMENTS.md`
- `DESIGN.md`
- `TEST_PLAN.md`
- `CHANGELOG.md`
