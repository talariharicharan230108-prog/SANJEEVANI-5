from __future__ import annotations

import asyncio
import contextlib
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from config import DEFAULT_SIMULATION_TICK_INTERVAL_SEC, SIMULATION_CONFIG
from models import CustomHazardRequest, NlSosRequest
from simulation import SimulationManager

load_dotenv()

logger = logging.getLogger("sanjeevani5")
TICK_INTERVAL_SEC = float(
    os.getenv("SIMULATION_TICK_SEC", str(DEFAULT_SIMULATION_TICK_INTERVAL_SEC))
)
sim_manager = SimulationManager()

OPENAPI_TAGS = [
    {
        "name": "Telemetry",
        "description": "Real-time system health and regional Hyderabad simulation state snapshots.",
    },
    {
        "name": "Chaos Controls",
        "description": "Live crisis injection endpoints triggering SENTINEL, QUARTERMASTER, PATHFINDER, and COMMANDER.",
    },
]


async def simulation_loop() -> None:
    """Background 1Hz simulation ticker advancing fleet positions and broadcasting state."""
    while True:
        await asyncio.sleep(TICK_INTERVAL_SEC)
        try:
            await sim_manager.tick_once(dt_seconds=TICK_INTERVAL_SEC)
            if (
                sim_manager.tick_count > 0
                and sim_manager.tick_count % SIMULATION_CONFIG.weather_refresh_interval_ticks == 0
            ):
                await sim_manager.refresh_weather(emit_log=False)
        except (KeyError, ValueError, RuntimeError):
            logger.exception("Recoverable simulation tick failed; continuing the loop")
            continue


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Manage background simulation loop lifecycle across FastAPI startup and shutdown."""
    await sim_manager.refresh_weather(emit_log=True)
    task = asyncio.create_task(simulation_loop())
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(
    title="SANJEEVANI-5 Command API",
    description=(
        "Autonomous Emergency Response & Supply Chain Logistics Multi-Agent Swarm.\n\n"
        "Coordinates **SENTINEL** (Hazard Detection), **QUARTERMASTER** (Depot Inventory & Order Splitting), "
        "**PATHFINDER** (Haversine Hazard Detouring & Drone Fallback), **CRITIC** (Cold-Chain & Safety Audit), "
        "and **COMMANDER** (Life-Safety Triage) over an asynchronous EventBus and WebSocket stream (`/ws`)."
    ),
    version="1.2.0",
    openapi_tags=OPENAPI_TAGS,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get(
    "/health",
    tags=["Telemetry"],
    summary="Health & AI Engine Status",
    description="Returns service health, active AI reasoning mode (GEMINI_LIVE or HYBRID_FALLBACK), and swarm status.",
)
async def health() -> dict[str, str]:
    """Return service health and active reasoning engine mode."""
    return {
        "status": "ok",
        "ai_engine_mode": sim_manager.llm.mode,
        "system_status": "SWARM AUTONOMOUS: ONLINE",
    }


@app.get(
    "/api/state",
    tags=["Telemetry"],
    summary="Get Full Simulation Snapshot",
    description="Returns current warehouses, shelters, moving fleet vehicles, active hazards, KPIs, and recent agent logs.",
)
async def get_state() -> dict[str, Any]:
    """Return current serialized SimulationSnapshot."""
    return sim_manager.get_snapshot().model_dump()


@app.post(
    "/api/chaos/flash-flood",
    tags=["Chaos Controls"],
    summary="Inject Flash Flood on Active Route",
    description="Spawns a critical flood zone ahead of an active truck and triggers SENTINEL -> PATHFINDER -> COMMANDER rerouting.",
)
async def chaos_flash_flood() -> dict[str, Any]:
    """Trigger automated flash flood injection and fleet detouring."""
    return await sim_manager.inject_flash_flood()


@app.post(
    "/api/chaos/custom-hazard",
    tags=["Chaos Controls"],
    summary="Drop Custom Flood Hazard at Coordinates",
    description="Spawns a geofenced flood hazard at user-specified (lat, lng) coordinates and evaluates/reroutes affected fleet routes.",
)
async def chaos_custom_hazard(payload: CustomHazardRequest) -> dict[str, Any]:
    """Spawn a custom hazard polygon at the requested coordinates."""
    return await sim_manager.inject_custom_hazard(payload.lat, payload.lng)


@app.post(
    "/api/chaos/critical-sos",
    tags=["Chaos Controls"],
    summary="Trigger Critical Shelter SOS",
    description="Escalates a shelter to CRITICAL SOS, computes life-safety triage priority, reserves stock, and dispatches Drone-01 and Van-02.",
)
async def chaos_critical_sos() -> dict[str, Any]:
    """Trigger high-priority shelter medical emergency and multi-modal dispatch."""
    return await sim_manager.trigger_critical_sos()


@app.post(
    "/api/chaos/nl-sos",
    tags=["Chaos Controls"],
    summary="Ingest Natural-Language Field Radio / Citizen SOS",
    description="Parses free-form emergency radio text via Gemini/heuristic fallback, geolocates the incident, and launches QUARTERMASTER -> PATHFINDER -> COMMANDER negotiation.",
)
async def chaos_nl_sos(payload: NlSosRequest) -> dict[str, Any]:
    """Parse natural-language emergency radio message and coordinate swarm relief."""
    return await sim_manager.ingest_nl_sos(payload.text)


@app.get(
    "/api/audit/ledger",
    tags=["Telemetry"],
    summary="Export SHA-256 Decision Audit Ledger",
    description="Returns the cryptographically hash-chained COMMANDER decision ledger and impact summary.",
)
async def get_audit_ledger() -> dict[str, Any]:
    """Return full tamper-evident SHA-256 decision audit ledger."""
    return {
        "system": "SANJEEVANI-5",
        "sector": "Hyderabad / Secunderabad",
        "hash_algorithm": "SHA-256",
        "entry_count": len(sim_manager.audit_ledger),
        "impact": sim_manager.impact.model_dump(),
        "weather": sim_manager.weather.model_dump(),
        "entries": [entry.model_dump() for entry in sim_manager.audit_ledger],
    }


@app.post(
    "/api/chaos/deplete-warehouse",
    tags=["Chaos Controls"],
    summary="Deplete Primary Warehouse Inventory",
    description="Exhausts a primary depot mid-crisis, forcing QUARTERMASTER to split orders across secondary depots and PATHFINDER to rebalance staging.",
)
async def chaos_deplete_warehouse() -> dict[str, Any]:
    """Simulate primary warehouse stock exhaustion and secondary split recovery."""
    return await sim_manager.deplete_warehouse()


@app.post(
    "/api/chaos/reset",
    tags=["Chaos Controls"],
    summary="Reset Simulation to Baseline",
    description="Restores initial Hyderabad/Secunderabad depots, shelters, fleet routes, hazards, and logs.",
)
async def chaos_reset() -> dict[str, Any]:
    """Reset the simulation to its initial Hyderabad baseline state."""
    return await sim_manager.reset_simulation()


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """Stream live STATE_UPDATE snapshots and instant AGENT_LOG handoffs to dashboard clients."""
    await websocket.accept()
    sim_manager.clients.add(websocket)
    try:
        # Immediately push full snapshot on connect
        await websocket.send_json({
            "type": "STATE_UPDATE",
            "data": sim_manager.get_snapshot().model_dump(),
        })
        while True:
            # Keep connection open & listen for optional ping/control frames
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_json({"type": "PONG"})
    except WebSocketDisconnect:
        pass
    except (RuntimeError, OSError) as exc:
        logger.warning("WebSocket connection closed unexpectedly: %s", exc)
    finally:
        sim_manager.clients.discard(websocket)


# Serve built frontend assets in single-container Cloud Run / production deployments
_BASE_DIR = Path(__file__).resolve().parent
_STATIC_DIR = next(
    (p for p in (_BASE_DIR / "static", _BASE_DIR.parent / "frontend" / "dist") if p.is_dir()),
    None,
)
if _STATIC_DIR is not None:
    _ASSETS_DIR = _STATIC_DIR / "assets"
    if _ASSETS_DIR.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_ASSETS_DIR)), name="static-assets")

    @app.get("/", include_in_schema=False)
    async def serve_spa_root():
        """Serve the compiled React mission-control entrypoint at '/'."""
        return FileResponse(_STATIC_DIR / "index.html")
