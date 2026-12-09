from __future__ import annotations

import asyncio
import hashlib
import sys
import threading
import urllib.request
from dataclasses import FrozenInstanceError
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

# Ensure /backend is importable regardless of pytest working directory
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import agents.swarm as swarm_module
import gemini_client as gemini_module
from agents.swarm import SwarmOrchestrator, route_intersects_hazard
from config import (
    COLD_CHAIN_MIN_INTEGRITY_PCT,
    FLOOD_BUFFER_M,
    SIMULATION_CONFIG,
    WEATHER_CACHE_TTL_SEC,
    SimulationConfig,
)
from gemini_client import GeminiReasoningClient
from models import AgentMessage, Coordinates, CustomHazardRequest, Hazard, NlSosRequest
from pydantic import ValidationError
from seed_data import build_initial_shelters, build_initial_vehicles
from simulation import SimulationManager
import services.weather as weather_service
from services.weather import WeatherTelemetry, fetch_hyderabad_weather


def test_hazard_intersection_and_reroute(monkeypatch) -> None:
    """Prove PATHFINDER detects a flood polygon intersecting a truck route and computes a safe detour."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    sim = SimulationManager()

    truck_02 = next(v for v in sim.vehicles if v.id == "VEH-TRK-02")
    original_corridor = truck_02.corridor_label

    result = asyncio.run(sim.inject_flash_flood())

    assert result["status"] == "ok"
    assert "Truck-02" in result["rerouted"]

    updated_truck = next(v for v in sim.vehicles if v.id == "VEH-TRK-02")
    new_hazard = sim.hazards[-1]

    assert updated_truck.rerouted is True
    assert updated_truck.status == "REROUTING"
    assert updated_truck.corridor_label != original_corridor
    assert not route_intersects_hazard(updated_truck.route, updated_truck.route_index, new_hazard)


def test_warehouse_depletion_order_split(monkeypatch) -> None:
    """Prove QUARTERMASTER splits supply allocation across secondary depots when a primary depot runs dry."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    sim = SimulationManager()

    sec_before = next(w for w in sim.warehouses if w.id == "WH-SEC")
    gac_before_kits = next(w for w in sim.warehouses if w.id == "WH-GAC").stock.medical_kits
    upp_before_kits = next(w for w in sim.warehouses if w.id == "WH-UPP").stock.medical_kits
    assert sec_before.stock.medical_kits > 0

    result = asyncio.run(sim.deplete_warehouse())

    sec_after = next(w for w in sim.warehouses if w.id == "WH-SEC")
    gac_after_kits = next(w for w in sim.warehouses if w.id == "WH-GAC").stock.medical_kits
    upp_after_kits = next(w for w in sim.warehouses if w.id == "WH-UPP").stock.medical_kits

    assert result["status"] == "ok"
    assert result["splits"] == 2
    assert sec_after.status == "DEPLETED"
    assert sec_after.stock.total_units() == 0
    assert gac_after_kits < gac_before_kits
    assert upp_after_kits < upp_before_kits
    assert any(log.agent == "QUARTERMASTER" and log.event_type == "ORDER_SPLIT" for log in sim.logs)


def test_commander_triage_priority() -> None:
    """Prove COMMANDER ranks critical medical SOS shelters higher than routine deliveries."""
    shelters = build_initial_shelters()
    routine = next(s for s in shelters if s.id == "SH-KUK")
    critical = next(s for s in shelters if s.id == "SH-SHA")

    critical.urgency_level = "CRITICAL"
    critical.sos_active = True
    critical.needed_supplies.medical_kits += 45

    routine_score = SwarmOrchestrator.compute_triage_score(routine)
    critical_score = SwarmOrchestrator.compute_triage_score(critical)

    assert critical_score > routine_score


def test_hybrid_fallback_resilience(monkeypatch) -> None:
    """Prove the swarm remains 100% operational with structured decisions even without a live API key."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    client = GeminiReasoningClient()
    assert client.mode == "HYBRID_FALLBACK"

    captured_logs: list[AgentMessage] = []

    async def capture(msg: AgentMessage) -> None:
        captured_logs.append(msg)

    orchestrator = SwarmOrchestrator(llm=client, on_log=capture)
    shelters = build_initial_shelters()
    vehicles = build_initial_vehicles()

    hazard = Hazard(
        id="HAZ-TEST",
        name="Test NH-65 Flood",
        hazard_type="FLASH_FLOOD",
        center=Coordinates(lat=17.4005, lng=78.4185),
        radius_m=2400,
        severity="CRITICAL",
        affected_corridor="NH-65 Central Corridor",
        active=True,
        created_at="00:00:00",
    )

    asyncio.run(orchestrator.sentinel_evaluate_flash_flood(hazard, [vehicles[1]]))
    rerouted = asyncio.run(orchestrator.pathfinder_reroute_fleet(hazard, vehicles, shelters, [hazard]))
    asyncio.run(
        orchestrator.commander_authorize_decision(
            scenario="Test fallback approval",
            context={"unit": "Truck-02"},
            fallback_title="Fallback Decision Verified",
            fallback_message="Hybrid heuristic engine produced structured approval.",
            event_type="COMMAND_APPROVED",
        )
    )

    assert len(rerouted) >= 1
    assert len(captured_logs) >= 3
    assert all(msg.ai_mode == "HYBRID_FALLBACK" and msg.title and msg.message for msg in captured_logs)


def test_nl_sos_parsing_and_dispatch(monkeypatch) -> None:
    """Prove natural-language Field Radio SOS parses location/supplies and runs Contract-Net dispatch."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert NlSosRequest(text="SOS report").text == "SOS report"
    assert NlSosRequest.model_validate({"message": "SOS report"}).text == "SOS report"
    sim = SimulationManager()

    result = asyncio.run(
        sim.ingest_nl_sos("Bridge flooded near Begumpet, 250 stranded need insulin & water")
    )

    assert result["status"] == "ok"
    assert result["parsed"]["location_name"] == "Begumpet Sector"
    assert result["parsed"]["urgency"] == "CRITICAL"
    assert result["parsed"]["population_affected"] == 250
    assert result["parsed"]["medical_kits"] >= 35
    assert sim.impact.negotiation_rounds >= 1
    assert sim.impact.response_time_saved_min > 0.0
    assert any(s.name == "Begumpet Sector" and s.sos_active for s in sim.shelters)


def test_open_meteo_offline_fallback(monkeypatch) -> None:
    """Prove Open-Meteo weather fetcher degrades cleanly to FALLBACK_SENSOR when offline."""

    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        Mock(side_effect=OSError("Simulated offline network")),
    )
    weather = asyncio.run(fetch_hyderabad_weather())

    assert weather.source == "FALLBACK_SENSOR"
    assert weather.condition
    assert weather.wind_speed_kmh > 0


def test_sha256_audit_chain_integrity(monkeypatch) -> None:
    """Prove COMMANDER decisions form an unbroken SHA-256 hash chain."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    sim = SimulationManager()

    asyncio.run(sim.inject_flash_flood())
    asyncio.run(sim.trigger_critical_sos())

    assert len(sim.audit_ledger) >= 3
    expected_prev = "0" * 64
    for idx, entry in enumerate(sim.audit_ledger):
        assert entry.index == idx
        assert entry.prev_hash == expected_prev
        raw = (
            f"{entry.prev_hash}|{entry.timestamp}|{entry.event_type}|"
            f"{entry.title}|{entry.decision_summary}|{entry.confidence_score:.2f}"
        )
        expected_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        assert entry.decision_hash == expected_hash
        expected_prev = entry.decision_hash


def test_critic_veto_and_self_correction(monkeypatch) -> None:
    """Prove CRITIC vetoes unsafe cold-chain detour margins and PATHFINDER revises onto Drone-01."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    sim = SimulationManager()

    asyncio.run(sim.inject_flash_flood())

    event_types = [(log.agent, log.event_type) for log in sim.logs]
    assert ("CRITIC", "CRITIC_VETO") in event_types
    assert ("PATHFINDER", "PROPOSAL_REVISED") in event_types
    assert ("CRITIC", "CRITIC_RATIFIED") in event_types
    assert ("COMMANDER", "COMMAND_APPROVED") in event_types

    drone = next(v for v in sim.vehicles if v.id == "VEH-DRN-01")
    assert drone.status == "EN_ROUTE"
    assert drone.cargo.medical_kits > 0


def test_ghost_baseline_collision_tracking(monkeypatch) -> None:
    """Prove counterfactual static baseline ghost routes record legacy collision coordinates."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    sim = SimulationManager()

    asyncio.run(sim.inject_flash_flood())

    assert len(sim.ghost_routes) >= 1
    ghost = sim.ghost_routes[0]
    newest_hazard = sim.hazards[-1]

    assert ghost.vehicle_callsign == "Truck-02"
    assert ghost.hazard_id == newest_hazard.id
    assert "STATIC DISPATCH" in ghost.label
    assert len(ghost.route) >= 2
    assert ghost.collision_point.lat != 0.0 and ghost.collision_point.lng != 0.0


def test_input_validation_constraints() -> None:
    """Prove strict Pydantic Field bounds reject invalid coordinates and blank/oversized NL-SOS inputs."""
    with pytest.raises(ValidationError):
        CustomHazardRequest(lat=95.0, lng=78.4867)

    with pytest.raises(ValidationError):
        CustomHazardRequest(lat=17.385, lng=185.0)

    with pytest.raises(ValidationError):
        NlSosRequest(text="   ")

    with pytest.raises(ValidationError):
        NlSosRequest(text="hi")

    valid_alias = NlSosRequest(message="Flood near Begumpet, 100 need water")
    assert "Begumpet" in valid_alias.text


def test_simulation_config_values_are_typed_and_immutable() -> None:
    config = SimulationConfig()

    assert config == SIMULATION_CONFIG
    assert config.weather_cache_ttl_sec == WEATHER_CACHE_TTL_SEC == 60.0
    assert config.flood_buffer_m == FLOOD_BUFFER_M == 180.0
    assert config.cold_chain_min_integrity_pct == COLD_CHAIN_MIN_INTEGRITY_PCT == 85.0
    with pytest.raises(FrozenInstanceError):
        config.weather_cache_ttl_sec = 10.0


def test_state_broadcast_skips_snapshot_without_clients(monkeypatch) -> None:
    sim = SimulationManager()
    snapshot_builder = Mock(side_effect=AssertionError("Snapshot should not be serialized"))
    monkeypatch.setattr(sim, "get_snapshot", snapshot_builder)

    asyncio.run(sim.broadcast_state())

    snapshot_builder.assert_not_called()
    message = Mock()
    message.agent = "SENTINEL"
    message.ai_mode = "HYBRID_FALLBACK"
    message.model_dump.side_effect = AssertionError("Message should not be serialized")

    asyncio.run(sim._record_and_broadcast_log(message))

    message.model_dump.assert_not_called()
    assert sim.logs[-1] is message


def test_weather_fetch_reuses_live_telemetry_until_ttl_expiry(monkeypatch) -> None:
    clock = [0.0]
    calls = 0

    def fake_fetch() -> WeatherTelemetry:
        nonlocal calls
        calls += 1
        return WeatherTelemetry(
            temperature_c=28.0,
            precipitation_mm=0.0,
            wind_speed_kmh=9.0,
            weather_code=1,
            condition="Mainly Clear",
            source="OPEN_METEO_LIVE",
            updated_at="12:00:00",
        )

    monkeypatch.setattr(weather_service, "_weather_cache", None)
    monkeypatch.setattr(weather_service, "_weather_cache_expires_at", 0.0)
    monkeypatch.setattr(weather_service, "_monotonic", lambda: clock[0])
    monkeypatch.setattr(weather_service, "_fetch_open_meteo_sync", fake_fetch)

    async def fetch_three_times() -> tuple[WeatherTelemetry, WeatherTelemetry, WeatherTelemetry]:
        first = await fetch_hyderabad_weather()
        clock[0] = SIMULATION_CONFIG.weather_cache_ttl_sec - 1
        cached = await fetch_hyderabad_weather()
        clock[0] = SIMULATION_CONFIG.weather_cache_ttl_sec + 1
        refreshed = await fetch_hyderabad_weather()
        return first, cached, refreshed

    first, cached, refreshed = asyncio.run(fetch_three_times())

    assert first is cached
    assert refreshed is not cached
    assert calls == 2


def test_weather_fetch_runs_sync_request_off_event_loop(monkeypatch) -> None:
    started = threading.Event()
    release = threading.Event()
    live_weather = WeatherTelemetry(source="OPEN_METEO_LIVE")

    def blocking_fetch() -> WeatherTelemetry:
        started.set()
        release.wait(timeout=0.25)
        return live_weather

    monkeypatch.setattr(weather_service, "_weather_cache", None)
    monkeypatch.setattr(weather_service, "_weather_cache_expires_at", 0.0)
    monkeypatch.setattr(weather_service, "_fetch_open_meteo_sync", blocking_fetch)

    async def exercise_event_loop() -> tuple[bool, WeatherTelemetry]:
        fetch_task = asyncio.create_task(fetch_hyderabad_weather())
        assert await asyncio.wait_for(asyncio.to_thread(started.wait), timeout=0.5)
        await asyncio.sleep(0)
        remained_responsive = not fetch_task.done()
        release.set()
        return remained_responsive, await fetch_task

    remained_responsive, weather = asyncio.run(exercise_event_loop())

    assert remained_responsive
    assert weather is live_weather


def test_gemini_request_runs_off_event_loop(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    started = threading.Event()
    release = threading.Event()

    class BlockingModels:
        def generate_content(self, **kwargs):
            started.set()
            release.wait(timeout=0.25)
            assert kwargs["model"] == "gemini-2.5-flash"
            return SimpleNamespace(
                text='{"title":"Test","message":"Responsive","action_summary":"Test"}'
            )

    client = GeminiReasoningClient()
    client._client = SimpleNamespace(models=BlockingModels())
    monkeypatch.setattr(
        gemini_module,
        "types",
        SimpleNamespace(GenerateContentConfig=lambda **kwargs: kwargs),
    )

    async def exercise_event_loop() -> tuple[bool, tuple[str, str, str]]:
        request_task = asyncio.create_task(
            client.generate_reasoning(
                agent="TEST",
                scenario="Non-blocking test",
                context={},
                fallback_title="Fallback",
                fallback_message="Fallback message",
            )
        )
        assert await asyncio.wait_for(asyncio.to_thread(started.wait), timeout=0.5)
        await asyncio.sleep(0)
        remained_responsive = not request_task.done()
        release.set()
        return remained_responsive, await request_task

    remained_responsive, result = asyncio.run(exercise_event_loop())

    assert remained_responsive
    assert result == ("Test", "Responsive", "GEMINI_LIVE")


def test_hazard_bounding_box_skips_point_distance(monkeypatch) -> None:
    hazard = Hazard(
        id="HAZ-FAR",
        name="Distant Flood",
        hazard_type="FLASH_FLOOD",
        center=Coordinates(lat=17.0, lng=78.0),
        radius_m=100,
        severity="CRITICAL",
        affected_corridor="Distant Corridor",
        active=True,
        created_at="00:00:00",
    )
    distant_route = [
        Coordinates(lat=17.4, lng=78.5),
        Coordinates(lat=17.41, lng=78.51),
    ]

    def fail_if_distance_checked(*args, **kwargs):
        pytest.fail(
            f"Distant hazard should be rejected before distance calculation: {args}, {kwargs}"
        )

    monkeypatch.setattr(swarm_module, "point_to_segment_distance_m", fail_if_distance_checked)

    assert not route_intersects_hazard(distant_route, 0, hazard)
