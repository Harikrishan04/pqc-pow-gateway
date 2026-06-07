import asyncio
import json
import uvicorn
import signal
import sys
import time
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from gateway.config import settings
from gateway.metrics import state, logger, clients, apply_resource_limits, ROTATION_STATE
from gateway.proxy import handle_client
from gateway.controller import (
    apply_synced_difficulty,
    difficulty_controller,
    attack_simulator,
    watchdog_task,
    secret_rotator,
    circuit_breaker,
    shared_state_sync,
)
from gateway.state_backend import (
    RotationSnapshot,
    get_state_backend,
    initialize_state_backend,
    shutdown_state_backend,
)

app = FastAPI()

class ToggleRequest(BaseModel):
    enabled: bool

class AttackRequest(BaseModel):
    rate: int

@app.get("/", response_class=HTMLResponse)
async def get_dashboard() -> HTMLResponse:
    """Serves the real-time interactive dashboard HTML."""
    with open("dashboard.html", "r") as f:
        return HTMLResponse(content=f.read())

@app.get("/metrics")
async def get_metrics() -> Response:
    """Exposes Prometheus metrics for scraping."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """Handles WebSocket connections for real-time UI updates."""
    await websocket.accept()
    clients.add(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        clients.remove(websocket)

@app.post("/api/toggle")
async def toggle_gateway(req: ToggleRequest) -> dict[str, str | bool]:
    """Toggles the PoW puzzle requirement on or off."""
    state["enabled"] = req.enabled
    logger.info("gateway_toggle", enabled=state["enabled"])
    return {"status": "ok", "enabled": state["enabled"]}

@app.post("/api/attack")
async def set_attack(req: AttackRequest) -> dict[str, str | int]:
    """Updates the simulated attack rate."""
    state["attack_rate"] = req.rate
    logger.info("attack_sim_update", rate=state["attack_rate"])
    return {"status": "ok", "rate": state["attack_rate"]}

async def ui_broadcaster():
    while not state["shutting_down"]:
        await asyncio.sleep(1.0)
        
        # Instrument acceptance graph diagnostics
        graph_data = {
            "timestamp": time.time(),
            "accepted": state["admitted_delta"],
            "rejected": state["rejected_delta"],
            "difficulty": state["diff_bits"],
            "graph_update_id": int(time.time() * 1000)
        }
        logger.info(
            "graph_diag",
            diff_bits=state["diff_bits"],
            elapsed_ms=0.0,
            **graph_data,
        )

        payload = json.dumps(state)
        for client in list(clients):
            try:
                await client.send_text(payload)
            except:
                clients.remove(client)
        
        # Reset deltas
        state["admitted_delta"] = 0
        state["rejected_delta"] = 0

async def shutdown_handler(sig, frame):
    """Graceful shutdown logic."""
    if state["shutting_down"]:
        return # Already shutting down
    
    logger.info("shutdown_initiated", signal=str(sig))
    state["shutting_down"] = True
    
    # Wait for drain (up to 30s as requested)
    for i in range(30):
        if state["ntt_queue"] == 0:
            break
        await asyncio.sleep(1.0)
        logger.info("waiting_for_drain", remaining=state["ntt_queue"])
    
    logger.info("shutdown_complete")
    await shutdown_state_backend()
    sys.exit(0)

async def run_all():
    # Apply resource limits at startup
    apply_resource_limits()
    initial_diff = await initialize_state_backend(
        initial_diff_bits=state["diff_bits"],
        rotation_snapshot=RotationSnapshot(
            current_key=ROTATION_STATE["current_key"],
            previous_key=ROTATION_STATE["previous_key"],
            last_rotation=ROTATION_STATE["last_rotation"],
        ),
    )
    apply_synced_difficulty(initial_diff, source="startup")
    rotation_snapshot = await get_state_backend().sync_rotation_state(
        RotationSnapshot(
            current_key=ROTATION_STATE["current_key"],
            previous_key=ROTATION_STATE["previous_key"],
            last_rotation=ROTATION_STATE["last_rotation"],
        )
    )
    ROTATION_STATE["current_key"] = rotation_snapshot.current_key
    ROTATION_STATE["previous_key"] = rotation_snapshot.previous_key
    ROTATION_STATE["last_rotation"] = rotation_snapshot.last_rotation
    
    # Register signal handlers
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, lambda s=sig: asyncio.create_task(shutdown_handler(s, None)))

    # Start background tasks
    asyncio.create_task(difficulty_controller())
    asyncio.create_task(attack_simulator())
    asyncio.create_task(ui_broadcaster())
    asyncio.create_task(watchdog_task())
    asyncio.create_task(secret_rotator())
    asyncio.create_task(circuit_breaker())
    asyncio.create_task(shared_state_sync())
    
    # TCP Gateway server
    server = await asyncio.start_server(handle_client, settings.listen_host, settings.listen_port)
    logger.info("gateway_started", host=settings.listen_host, port=settings.listen_port)
    
    # FastAPI UI server
    config = uvicorn.Config(app, host="0.0.0.0", port=settings.ui_port, log_level="error")
    uviserver = uvicorn.Server(config)
    
    await asyncio.gather(
        server.serve_forever(),
        uviserver.serve()
    )

if __name__ == "__main__":
    try:
        asyncio.run(run_all())
    except (KeyboardInterrupt, SystemExit):
        pass
