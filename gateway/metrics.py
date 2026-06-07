import structlog
import time
import os
import psutil
import resource
from pybloom_live import BloomFilter
from .config import settings
from prometheus_client import Counter, Gauge

# Configure structlog
structlog.configure(
    processors=[
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(),
    ],
)

logger = structlog.get_logger()

# Prometheus Metrics
PROM_ADMITTED = Counter('gateway_admitted_total', 'Total admitted connections')
PROM_REJECTED = Counter('gateway_rejected_total', 'Total rejected connections')
PROM_QUEUE_OVERFLOW = Counter('gateway_queue_overflow_total', 'Total queue overflows')
PROM_CPU = Gauge('gateway_cpu_percent', 'Current CPU usage percentage')
PROM_RSS = Gauge('gateway_memory_rss_bytes', 'Current RSS memory usage')
PROM_DIFF = Gauge('gateway_difficulty_bits', 'Current puzzle difficulty')

# Anti-replay Bloom Filter: 100,000 capacity, 0.001 error rate
BLOOM_FILTER = BloomFilter(capacity=100000, error_rate=0.001)

# HMAC Secret Rotation
ROTATION_STATE = {
    "current_key": settings.hmac_secret.encode(),
    "previous_key": None,
    "last_rotation": time.time()
}

clients = set()

state = {
    "enabled": True,
    "diff_bits": settings.diff_bits,
    "ntt_queue": 0,        
    "admitted":  0,
    "rejected":  0,
    "admitted_delta": 0,
    "rejected_delta": 0,
    "cpu_usage": 0.0,
    "attack_rate": 0,
    "shutting_down": False,
    "throttled_events": 0,
    "reputation_cache": {}, # ip -> score
    "backend_p95_latency": 0.0,
}

def apply_resource_limits():
    """Apply RLIMIT_AS and other hardening measures."""
    try:
        # 2GB Soft, 2.2GB Hard
        soft, hard = int(2 * 1024**3), int(2.2 * 1024**3)
        resource.setrlimit(resource.RLIMIT_AS, (soft, hard))
        logger.info("resource_limits_applied", soft_limit_gb=2.0, hard_limit_gb=2.2)
    except Exception as e:
        logger.error("resource_limit_failed", error=str(e))
        os._exit(2)

def get_process_metrics():
    """Sample RSS, CPU, and open FDs."""
    proc = psutil.Process()
    with proc.oneshot():
        rss = proc.memory_info().rss
        cpu = proc.cpu_percent()
        fds = proc.num_fds()
    return rss, cpu, fds

def refresh_backend_latency_metrics(latencies: list | None = None) -> float:
    """Updates and returns backend p95 latency."""
    if latencies:
        p95 = sorted(latencies)[int(len(latencies)*0.95)]
        state["backend_p95_latency"] = p95
        return p95
    return state.get("backend_p95_latency", 0.0)

def is_circuit_breaker_open() -> bool:
    """Returns True if the circuit breaker is currently open."""
    return state.get("circuit_breaker_open", False)
