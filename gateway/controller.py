import asyncio
import psutil
import time
import tracemalloc
import secrets
from .metrics import (
    state,
    logger,
    PROM_DIFF,
    PROM_CPU,
    get_process_metrics,
    ROTATION_STATE,
    refresh_backend_latency_metrics,
    is_circuit_breaker_open,
)
from .config import settings
from .state_backend import RotationSnapshot, get_state_backend

# ... (other constants)

def apply_synced_difficulty(new_bits: int, source: str = "sync") -> None:
    global diff_bits_float
    if new_bits == state["diff_bits"]:
        return

    old_bits = state["diff_bits"]
    state["diff_bits"] = new_bits
    diff_bits_float = float(new_bits)
    PROM_DIFF.set(new_bits)
    logger.info(
        "difficulty_synced",
        source=source,
        old_bits=old_bits,
        new_bits=new_bits,
        diff_bits=new_bits,
        elapsed_ms=0.0,
    )

async def secret_rotator():
    """Keeps signing keys synchronized across instances and rotates them when due."""
    backend = get_state_backend()
    while not state["shutting_down"]:
        await asyncio.sleep(max(5, min(60, settings.secret_rotation_interval_seconds or 60)))
        old_current_key = ROTATION_STATE["current_key"]
        snapshot = await backend.rotate_keys_if_due(
            snapshot=await backend.sync_rotation_state(
                RotationSnapshot(
                    current_key=ROTATION_STATE["current_key"],
                    previous_key=ROTATION_STATE["previous_key"],
                    last_rotation=ROTATION_STATE["last_rotation"],
                )
            ),
            interval_seconds=settings.secret_rotation_interval_seconds,
            new_current_key=secrets.token_bytes(32),
        )
        ROTATION_STATE["current_key"] = snapshot.current_key
        ROTATION_STATE["previous_key"] = snapshot.previous_key
        ROTATION_STATE["last_rotation"] = snapshot.last_rotation
        if snapshot.current_key != old_current_key:
            logger.info("hmac_secret_rotated", elapsed_ms=0.0, diff_bits=state["diff_bits"])

async def circuit_breaker():
    """Monitors backend latency and triggers difficulty spikes if backend is saturated."""
    while not state["shutting_down"]:
        await asyncio.sleep(1.0)
        p95 = refresh_backend_latency_metrics()

        if not is_circuit_breaker_open() and p95 > settings.circuit_breaker_latency_threshold_ms:
            global diff_bits_float
            diff_bits_float = min(20.0, diff_bits_float + 3.0)
            logger.warning(
                "circuit_breaker_triggered",
                p95_latency=p95,
                diff_bits=state["diff_bits"],
                threshold_ms=settings.circuit_breaker_latency_threshold_ms,
            )

# PID Controller Constants
Kp = 1.2
Ki = 0.5
Kd = 0.1
TARGET_CPU = settings.target_cpu # e.g. 70.0
integral = 0.0
prev_error = 0.0
diff_bits_float = float(settings.diff_bits)

# Observed ceilings
CPU_CEILING_4CORE = 46.8
CPU_CEILING_16CORE = 16.5

def get_current_ceiling():
    cores = psutil.cpu_count() or 1
    return CPU_CEILING_4CORE if cores <= 4 else CPU_CEILING_16CORE

async def difficulty_controller():
    """Adjusts puzzle difficulty using a PID loop and memory forensics."""
    global integral, prev_error, diff_bits_float
    backend = get_state_backend()
    
    tracemalloc.start()
    dt = 0.5 # Update frequency
    
    while not state["shutting_down"]:
        await asyncio.sleep(dt)
        cpu_now = psutil.cpu_percent()
        state["cpu_usage"] = cpu_now
        PROM_CPU.set(cpu_now)
        
        # PID Logic
        error = cpu_now - TARGET_CPU
        integral += error * dt
        # Anti-windup: clamp integral
        integral = max(-10.0, min(10.0, integral))
        
        derivative = (error - prev_error) / dt
        prev_error = error
        
        # Adjust fractional difficulty
        adjustment = (Kp * error) + (Ki * integral) + (Kd * derivative)
        # Scale adjustment down to prevent oscillation
        diff_bits_float += adjustment * 0.01 
        
        # Clamp difficulty
        diff_bits_float = max(2.0, min(20.0, diff_bits_float))
        
        # Update integer difficulty for the current challenges
        # In a more advanced version, we could use fractional difficulty
        # by requiring 7 bits with probability 0.7 if float is 6.7.
        new_bits = int(round(diff_bits_float))
        
        if new_bits != state["diff_bits"]:
            # Memory Forensics: Snapshot before/after
            # snap_before = tracemalloc.take_snapshot()
            
            logger.info("difficulty_changed", 
                        cpu=cpu_now, 
                        old_bits=state["diff_bits"], 
                        new_bits=new_bits,
                        float_val=round(diff_bits_float, 2),
                        diff_bits=new_bits,
                        elapsed_ms=0.0)
            
            state["diff_bits"] = new_bits
            PROM_DIFF.set(new_bits)
            await backend.set_difficulty(new_bits)
            
            # snap_after = tracemalloc.take_snapshot()
            # ts = int(time.time())
            # snap_after.dump(f"gateway_malloc_{ts}.prof")

async def shared_state_sync():
    """Synchronize difficulty across instances via the distributed state backend."""
    backend = get_state_backend()
    while not state["shutting_down"]:
        await asyncio.sleep(settings.difficulty_sync_interval_seconds)
        remote_bits = await backend.get_difficulty()
        if remote_bits != state["diff_bits"]:
            apply_synced_difficulty(remote_bits, source="redis")

async def attack_simulator():
    """Simulates attack traffic with adaptive throttling."""
    ceiling = get_current_ceiling()
    
    while not state["shutting_down"]:
        rate = state["attack_rate"]
        if rate > 0:
            cpu = state["cpu_usage"]
            
            # Adaptive Throttler
            if cpu > ceiling:
                sleep_dur = max(0, (cpu / ceiling) - 1) * 0.1
                state["throttled_events"] += 1
                logger.info("attack_throttled", cpu=cpu, threshold=ceiling, sleep_ms=sleep_dur*1000)
                await asyncio.sleep(sleep_dur)
            
            # Bound the queue simulation
            if state["rejected_delta"] < 10000:
                state["rejected"] += rate
                state["rejected_delta"] += rate
            else:
                logger.warning("internal_queue_overflow", limit=10000)
                # In real proxy, this would return 503

        await asyncio.sleep(1.0)

async def watchdog_task():
    """Monitors cgroup-like limits and initiates graceful shutdown."""
    # Limits (85% of 2.2GB hard limit ≈ 1.87GB)
    MEM_CRITICAL = 1.87 * 1024**3
    
    while not state["shutting_down"]:
        await asyncio.sleep(2.0)
        rss, cpu, fds = get_process_metrics()
        
        if rss > MEM_CRITICAL:
            logger.critical("watchdog_critical_memory", rss_gb=rss/1024**3, limit_gb=2.2)
            state["shutting_down"] = True
        
        if fds > 435: # 85% of 512
            logger.critical("watchdog_critical_fds", fds=fds, limit=512)
            state["shutting_down"] = True
