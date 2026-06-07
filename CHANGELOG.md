# Changelog: PQC-Aware PoW Gateway

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0-rc1] - 2026-04-21

### Added
- **[gateway/config.py]**: Pydantic-based configuration management.
- **[gateway/metrics.py]**: Prometheus metrics and structured JSON logging.
- **[gateway/controller.py]**: Adaptive difficulty scaling and watchdog monitor.
- **[gateway/proxy.py]**: Transparent TCP proxy for PQC handshakes.
- **[dashboard.html]**: Real-time interactive control panel.
- **[Dockerfile]**: Containerized build and deployment environment.
- **[AUDIT_REPORT.md]**: Initial security and performance audit results.
- **[SDLC_PROCESS.md]**: Formal software development life cycle.
- **[templates/]**: Standardized project documentation templates.

### Fixed
- Resolved zombie process conflicts on ports 9443 and 8443.
- Fixed UI dashboard state synchronization for bypassed connections.
- Remediated OOM "Killed" events via RLIMIT and adaptive throttling.

### Changed
- Refactored single-file script into a modular Python package structure.
- Migrated from simple difficulty thresholds to CPU-aware adaptive control.
