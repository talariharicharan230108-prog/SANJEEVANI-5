from __future__ import annotations

import asyncio
import hashlib
import sys
import urllib.request
from pathlib import Path

# Ensure /backend is importable regardless of pytest working directory
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from agents.swarm import SwarmOrchestrator, route_intersects_hazard
from gemini_client import GeminiReasoningClient
from models import AgentMessage, Coordinates, CustomHazardRequest, Hazard, NlSosRequest
from pydantic import ValidationError
from seed_data import build_initial_shelters, build_initial_vehicles, build_initial_warehouses
from simulation import SimulationManager
from weather_service import fetch_hyderabad_weather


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
    warehouses = build_initial_warehouses()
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

    def raise_offline(*_args, **_kwargs):
        raise OSError("Simulated offline network")

    monkeypatch.setattr(urllib.request, "urlopen", raise_offline)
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
    import pytest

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
