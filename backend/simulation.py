from __future__ import annotations

import asyncio
import hashlib
import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import WebSocketDisconnect

from agents.swarm import (
    SwarmOrchestrator,
    haversine_km,
    point_to_segment_distance_m,
    route_distance_km,
    route_intersects_hazard,
)
from config import SIMULATION_CONFIG
from gemini_client import GeminiReasoningClient
from models import (
    AgentMessage,
    AuditLedgerEntry,
    Coordinates,
    GhostRoute,
    Hazard,
    ImpactMetrics,
    InventoryStock,
    KpiMetrics,
    Shelter,
    SimulationSnapshot,
    Vehicle,
    Warehouse,
)
from services.weather import WeatherTelemetry, fetch_hyderabad_weather
from seed_data import (
    build_initial_hazards,
    build_initial_logs,
    build_initial_shelters,
    build_initial_vehicles,
    build_initial_warehouses,
)

logger = logging.getLogger("sanjeevani5")


class SimulationManager:
    """Thread-safe / async simulation state manager and WebSocket broadcaster."""

    def __init__(self) -> None:
        """Initialize swarm orchestrator, reasoning client, and Hyderabad seed state."""
        self.llm = GeminiReasoningClient()
        self.clients: set[Any] = set()
        self._lock = asyncio.Lock()
        self.swarm = SwarmOrchestrator(llm=self.llm, on_log=self._record_and_broadcast_log)

        self.warehouses: list[Warehouse] = []
        self.shelters: list[Shelter] = []
        self.vehicles: list[Vehicle] = []
        self.hazards: list[Hazard] = []
        self.ghost_routes: list[GhostRoute] = []
        self.logs: list[AgentMessage] = []
        self.audit_ledger: list[AuditLedgerEntry] = []
        self.impact = ImpactMetrics()
        self.weather = WeatherTelemetry(updated_at=datetime.now(timezone.utc).strftime("%H:%M:%S"))
        self.supplies_delivered_units: int = 445
        self.response_times_min: list[float] = [11.2, 13.5, 9.8]
        self.tick_count: int = 0
        self._flood_counter: int = 0
        self._nl_sos_counter: int = 0

        self._load_seed_state()

    def _append_audit_entry(self, msg: AgentMessage, confidence: float = 0.96) -> None:
        """Append a SHA-256 hash-chained decision entry for every COMMANDER decision."""
        if msg.agent != "COMMANDER":
            return
        prev_hash = self.audit_ledger[-1].decision_hash if self.audit_ledger else ("0" * 64)
        payload = f"{prev_hash}|{msg.timestamp}|{msg.event_type}|{msg.title}|{msg.message}|{confidence:.2f}"
        decision_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        self.audit_ledger.append(
            AuditLedgerEntry(
                index=len(self.audit_ledger),
                timestamp=msg.timestamp,
                agent=msg.agent,
                event_type=msg.event_type,
                title=msg.title,
                decision_summary=msg.message,
                confidence_score=confidence,
                prev_hash=prev_hash,
                decision_hash=decision_hash,
            )
        )

    def _load_seed_state(self) -> None:
        self.warehouses = build_initial_warehouses()
        self.shelters = build_initial_shelters()
        self.vehicles = build_initial_vehicles()
        self.hazards = build_initial_hazards()
        self.ghost_routes = []
        self.logs = build_initial_logs()
        self.audit_ledger = []
        for boot_msg in self.logs:
            self._append_audit_entry(boot_msg, confidence=0.98)
        self.impact = ImpactMetrics(response_time_saved_min=0.0, hazards_evaded=0, negotiation_rounds=0)
        self.supplies_delivered_units = 445
        self.response_times_min = [11.2, 13.5, 9.8]
        self.tick_count = 0
        self._flood_counter = 0
        self._nl_sos_counter = 0

    async def refresh_weather(self, emit_log: bool = False) -> WeatherTelemetry:
        """Pull live Hyderabad weather from Open-Meteo and optionally log to SENTINEL."""
        self.weather = await fetch_hyderabad_weather(previous=self.weather)
        if emit_log:
            await self.swarm.emit_agent_log(
                agent="SENTINEL",
                scenario="Real-time meteorological telemetry sweep",
                context={
                    "source": self.weather.source,
                    "temp_c": self.weather.temperature_c,
                    "wind_kmh": self.weather.wind_speed_kmh,
                    "precip_mm": self.weather.precipitation_mm,
                    "condition": self.weather.condition,
                },
                fallback_title=f"HYD METEO SYNC ({self.weather.condition})",
                fallback_message=(
                    f"Live Hyderabad sensor feed ({self.weather.source}): {self.weather.temperature_c}°C, "
                    f"wind {self.weather.wind_speed_kmh} km/h, precip {self.weather.precipitation_mm} mm."
                ),
                event_type="WEATHER_TELEMETRY",
            )
            await self.broadcast_state()
        return self.weather

    def get_snapshot(self) -> SimulationSnapshot:
        """Build an immutable SimulationSnapshot of current telemetry, KPIs, and logs."""
        active_missions = sum(1 for v in self.vehicles if v.status in ("EN_ROUTE", "REROUTING", "DELIVERING"))
        active_hazards = sum(1 for h in self.hazards if h.active)
        avg_rt = (
            round(sum(self.response_times_min) / len(self.response_times_min), 1)
            if self.response_times_min
            else 10.5
        )
        return SimulationSnapshot(
            warehouses=self.warehouses,
            shelters=self.shelters,
            vehicles=self.vehicles,
            hazards=self.hazards,
            ghost_routes=self.ghost_routes,
            kpis=KpiMetrics(
                active_missions=active_missions,
                supplies_delivered_units=self.supplies_delivered_units,
                active_hazards=active_hazards,
                avg_response_time_min=avg_rt,
                system_status="SWARM AUTONOMOUS: ONLINE",
                ai_engine_mode=self.llm.mode,
            ),
            impact=self.impact,
            weather=self.weather,
            audit_ledger=self.audit_ledger[-40:],
            recent_logs=self.logs[-60:],
            tick_count=self.tick_count,
        )

    async def _broadcast_json(self, payload: dict[str, Any]) -> None:
        if not self.clients:
            return
        dead: list[Any] = []
        for ws in list(self.clients):
            try:
                await ws.send_json(payload)
            except (WebSocketDisconnect, RuntimeError, OSError) as exc:
                logger.warning("Removing disconnected websocket client: %s", exc)
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)

    async def _record_and_broadcast_log(self, msg: AgentMessage) -> None:
        self.logs.append(msg)
        if len(self.logs) > 120:
            self.logs = self.logs[-120:]
        self._append_audit_entry(msg, confidence=0.97 if msg.ai_mode == "GEMINI_LIVE" else 0.94)
        if not self.clients:
            return
        await self._broadcast_json({"type": "AGENT_LOG", "data": msg.model_dump()})

    async def broadcast_state(self) -> None:
        if not self.clients:
            return
        snapshot = self.get_snapshot()
        await self._broadcast_json({"type": "STATE_UPDATE", "data": snapshot.model_dump()})

    # ------------------------------------------------------------------
    # 1-Second Simulation Tick Loop
    # ------------------------------------------------------------------
    async def tick_once(self, dt_seconds: float = 1.0) -> None:
        """Advance active fleet positions, ETAs, battery/fuel, and completed deliveries."""
        completed_events: list[tuple[Vehicle, Shelter]] = []
        async with self._lock:
            self.tick_count += 1
            # 6x visual time acceleration so smooth motion is clearly visible live
            visual_hours = (dt_seconds * SIMULATION_CONFIG.visual_time_acceleration) / 3600.0

            for v in self.vehicles:
                if v.status not in ("EN_ROUTE", "REROUTING") or len(v.route) < 2:
                    continue

                if v.route_index >= len(v.route) - 1:
                    # Arrived at destination
                    target = next((s for s in self.shelters if s.id == v.target_shelter_id), None)
                    if target:
                        completed_events.append((v, target))
                    continue

                target_wp = v.route[v.route_index + 1]
                step_km = v.speed_kmh * visual_hours
                seg_dist_km = haversine_km(v.location, target_wp)

                if (
                    seg_dist_km <= step_km
                    or seg_dist_km < SIMULATION_CONFIG.delivery_segment_tolerance_km
                ):
                    v.location = target_wp.model_copy()
                    v.route_index += 1
                else:
                    ratio = step_km / seg_dist_km
                    v.location = Coordinates(
                        lat=round(v.location.lat + (target_wp.lat - v.location.lat) * ratio, 6),
                        lng=round(v.location.lng + (target_wp.lng - v.location.lng) * ratio, 6),
                    )

                # Recalculate remaining distance & ETA
                remaining_points = [v.location] + v.route[v.route_index + 1 :]
                rem_km = route_distance_km(remaining_points)
                v.distance_remaining_km = round(rem_km, 2)
                v.eta_minutes = round(
                    (
                        rem_km
                        / max(v.speed_kmh, SIMULATION_CONFIG.minimum_tick_vehicle_speed_kmph)
                    )
                    * 60.0,
                    1,
                )
                drain = (
                    SIMULATION_CONFIG.drone_fuel_drain_pct_per_tick
                    if v.vehicle_type == "MEDICAL_DRONE"
                    else SIMULATION_CONFIG.ground_fuel_drain_pct_per_tick
                )
                v.fuel_or_battery_pct = round(
                    max(
                        SIMULATION_CONFIG.fuel_depletion_floor_pct,
                        v.fuel_or_battery_pct - drain,
                    ),
                    1,
                )

                if v.cargo.medical_kits > 0:
                    ambient_factor = max(
                        SIMULATION_CONFIG.cold_chain_tick_ambient_floor,
                        1.0
                        + max(
                            0.0,
                            self.weather.temperature_c
                            - SIMULATION_CONFIG.cold_chain_tick_reference_c,
                        )
                        * SIMULATION_CONFIG.cold_chain_tick_ambient_factor_per_c,
                    )
                    delay_factor = (
                        SIMULATION_CONFIG.rerouted_cold_chain_delay_factor
                        if v.rerouted
                        else 1.0
                    )
                    decay = (
                        SIMULATION_CONFIG.drone_cold_chain_decay_pct_per_tick
                        if v.vehicle_type == "MEDICAL_DRONE"
                        else SIMULATION_CONFIG.ground_cold_chain_decay_pct_per_tick
                    )
                    thermal_decay = decay * ambient_factor * delay_factor
                    v.cold_chain_integrity_pct = round(
                        max(
                            SIMULATION_CONFIG.cold_chain_integrity_floor_pct,
                            v.cold_chain_integrity_pct - thermal_decay,
                        ),
                        1,
                    )

                if (
                    v.route_index >= len(v.route) - 1
                    and rem_km < SIMULATION_CONFIG.delivery_completion_tolerance_km
                ):
                    target = next((s for s in self.shelters if s.id == v.target_shelter_id), None)
                    if target:
                        completed_events.append((v, target))

            for v, shelter in completed_events:
                delivered = v.cargo.total_units()
                self.supplies_delivered_units += delivered
                shelter.received_units += delivered
                shelter.needed_supplies.medical_kits = max(0, shelter.needed_supplies.medical_kits - v.cargo.medical_kits)
                shelter.needed_supplies.clean_water = max(0, shelter.needed_supplies.clean_water - v.cargo.clean_water)
                shelter.needed_supplies.food_rations = max(0, shelter.needed_supplies.food_rations - v.cargo.food_rations)
                shelter.needed_supplies.power_packs = max(0, shelter.needed_supplies.power_packs - v.cargo.power_packs)

                if (
                    shelter.needed_supplies.medical_kits
                    <= SIMULATION_CONFIG.minimum_delivery_sos_medical_kits
                ):
                    shelter.sos_active = False
                    if shelter.urgency_level == "CRITICAL":
                        shelter.urgency_level = "HIGH"

                if v.id in shelter.assigned_vehicle_ids:
                    shelter.assigned_vehicle_ids.remove(v.id)

                self.response_times_min.append(max(2.5, 12.0 - (len(self.response_times_min) % 4)))
                self.response_times_min = self.response_times_min[-12:]

                # Immediately cycle vehicle onto next shelter need so demo map stays lively
                self._assign_next_mission_or_idle(v)

            # Dynamic flood expansion driven by real-time Open-Meteo precipitation
            if self.tick_count % SIMULATION_CONFIG.hazard_expansion_interval_ticks == 0:
                for h in self.hazards:
                    if h.active and h.hazard_type in ("FLASH_FLOOD", "STORM_SURGE"):
                        rate = h.expansion_rate_m_per_min or (
                            SIMULATION_CONFIG.hazard_expansion_base_rate_m_per_min
                            + self.weather.precipitation_mm
                            * SIMULATION_CONFIG.hazard_expansion_precip_factor
                        )
                        step_m = max(
                            SIMULATION_CONFIG.minimum_hazard_expansion_step_m,
                            int(
                                round(
                                    (rate / 60.0)
                                    * SIMULATION_CONFIG.hazard_expansion_interval_ticks
                                )
                            ),
                        )
                        h.radius_m = min(
                            SIMULATION_CONFIG.max_hazard_radius_m,
                            h.radius_m + step_m,
                        )

        for v, shelter in completed_events:
            await self.swarm.commander_authorize_decision(
                scenario="Relief delivery completed at emergency shelter",
                context={
                    "vehicle": v.callsign,
                    "shelter": shelter.name,
                    "units_delivered": shelter.received_units,
                    "next_status": v.status,
                },
                fallback_title=f"Delivery Confirmed @ {shelter.name}",
                fallback_message=(
                    f"{v.callsign} completed relief drop at {shelter.name}. "
                    f"Shelter total received: {shelter.received_units} units. Unit status: {v.status}."
                ),
                event_type="DELIVERY_COMPLETE",
            )

        await self.broadcast_state()

    def _assign_next_mission_or_idle(self, v: Vehicle) -> None:
        """Keep ground trucks circulating on needed shelter runs or park drone on standby."""
        if v.vehicle_type == "MEDICAL_DRONE":
            v.status = "IDLE"
            v.cargo = InventoryStock(medical_kits=0, clean_water=0, food_rations=0, power_packs=0)
            v.route = []
            v.route_index = 0
            v.target_shelter_id = None
            v.eta_minutes = 0.0
            v.distance_remaining_km = 0.0
            v.fuel_or_battery_pct = 96.0
            v.corridor_label = "Airborne Standby"
            return

        # Find highest-need shelter and a stocked warehouse
        shelters_by_need = sorted(
            self.shelters,
            key=lambda s: (1 if s.sos_active else 0, s.needed_supplies.total_units()),
            reverse=True,
        )
        stock_wh = next(
            (
                w
                for w in self.warehouses
                if w.status != "DEPLETED"
                and w.stock.total_units() > SIMULATION_CONFIG.minimum_warehouse_mission_stock_units
            ),
            None,
        )
        if not shelters_by_need or not stock_wh:
            v.status = "IDLE"
            v.route = []
            v.target_shelter_id = None
            v.eta_minutes = 0.0
            v.distance_remaining_km = 0.0
            return

        target = shelters_by_need[0]
        cargo = InventoryStock(
            medical_kits=min(25, stock_wh.stock.medical_kits),
            clean_water=min(160, stock_wh.stock.clean_water),
            food_rations=min(140, stock_wh.stock.food_rations),
            power_packs=min(15, stock_wh.stock.power_packs),
        )
        stock_wh.stock.medical_kits -= cargo.medical_kits
        stock_wh.stock.clean_water -= cargo.clean_water
        stock_wh.stock.food_rations -= cargo.food_rations
        stock_wh.stock.power_packs -= cargo.power_packs

        poly, corridor, _ = self.swarm.compute_safe_ground_route(v.location, target.location, self.hazards)
        v.origin_warehouse_id = stock_wh.id
        v.target_shelter_id = target.id
        v.cargo = cargo
        v.route = poly
        v.route_index = 0
        v.rerouted = False
        v.cold_chain_integrity_pct = 100.0
        v.status = "EN_ROUTE"
        v.corridor_label = corridor
        rem = route_distance_km(poly)
        v.distance_remaining_km = round(rem, 2)
        v.eta_minutes = round(
            (rem / max(v.speed_kmh, SIMULATION_CONFIG.minimum_ground_speed_kmph)) * 60.0,
            1,
        )
        if v.id not in target.assigned_vehicle_ids:
            target.assigned_vehicle_ids.append(v.id)

    # ------------------------------------------------------------------
    # Chaos Control Handlers
    # ------------------------------------------------------------------
    @staticmethod
    def _find_collision_point(route: list[Coordinates], start_idx: int, hazard: Hazard) -> Coordinates:
        """Estimate the point on a legacy static route that collides with an active hazard."""
        idx = max(0, min(start_idx, max(0, len(route) - 2)))
        for i in range(idx, len(route) - 1):
            a, b = route[i], route[i + 1]
            if (
                point_to_segment_distance_m(hazard.center, a, b)
                <= hazard.radius_m + SIMULATION_CONFIG.flood_buffer_m
            ):
                return Coordinates(
                    lat=round((a.lat + b.lat) / 2.0, 6),
                    lng=round((a.lng + b.lng) / 2.0, 6),
                )
        return hazard.center.model_copy()

    async def _spawn_hazard_and_react(
        self,
        center: Coordinates,
        corridor: str,
        radius_m: int = SIMULATION_CONFIG.default_hazard_radius_m,
        label_prefix: str = "Flash Flood Zone",
    ) -> dict[str, Any]:
        async with self._lock:
            self._flood_counter += 1
            expansion_rate = round(
                SIMULATION_CONFIG.injected_hazard_base_rate_m_per_min
                + self.weather.precipitation_mm
                * SIMULATION_CONFIG.injected_hazard_precip_factor,
                1,
            )
            hazard = Hazard(
                id=f"HAZ-FL-{self._flood_counter:02d}",
                name=f"{label_prefix} #{self._flood_counter:02d}",
                hazard_type="FLASH_FLOOD",
                center=center,
                radius_m=radius_m,
                severity="CRITICAL",
                affected_corridor=corridor,
                active=True,
                created_at=datetime.now(timezone.utc).strftime("%H:%M:%S"),
                expansion_rate_m_per_min=expansion_rate,
            )
            self.hazards.append(hazard)

            impacted = [
                v for v in self.vehicles
                if v.vehicle_type != "MEDICAL_DRONE" and route_intersects_hazard(v.route, v.route_index, hazard)
            ]

            # Record counterfactual Static Baseline Ghost routes before PATHFINDER reroutes them
            for v in impacted:
                legacy_route = [v.location.model_copy()] + [
                    pt.model_copy() for pt in v.route[v.route_index + 1 :]
                ]
                if len(legacy_route) >= 2:
                    collision_pt = self._find_collision_point(v.route, v.route_index, hazard)
                    self.ghost_routes.append(
                        GhostRoute(
                            id=f"GHOST-{v.id}-{hazard.id}",
                            vehicle_callsign=v.callsign,
                            route=legacy_route,
                            collision_point=collision_pt,
                            hazard_id=hazard.id,
                            label=f"STATIC DISPATCH: {v.callsign} STRANDED IN HAZARD",
                        )
                    )
            self.ghost_routes = self.ghost_routes[-8:]

        # Run collaborative swarm reaction outside lock so logs stream live
        await self.swarm.sentinel_evaluate_flash_flood(hazard, impacted)

        async with self._lock:
            rerouted = await self.swarm.pathfinder_reroute_fleet(
                hazard=hazard,
                vehicles=self.vehicles,
                shelters=self.shelters,
                hazards=self.hazards,
                ambient_temp_c=self.weather.temperature_c,
            )
            if rerouted:
                self.impact.hazards_evaded += len(rerouted)
                self.impact.response_time_saved_min = round(
                    self.impact.response_time_saved_min + 6.4 * len(rerouted), 1
                )
                self.impact.negotiation_rounds += 2  # Pathfinder proposal + Critic audit round

        if not rerouted:
            await self.swarm.emit_agent_log(
                agent="PATHFINDER",
                scenario="Evaluate active fleet paths against newly dropped hazard zone",
                context={
                    "hazard": hazard.name,
                    "corridor": hazard.affected_corridor,
                    "radius_m": hazard.radius_m,
                },
                fallback_title="Corridor Perimeter Verified Clear",
                fallback_message=(
                    f"Scanned active ground vectors against {hazard.name} ({hazard.radius_m}m radius). "
                    f"Current convoy polylines remain outside flood geofence; monitoring perimeter."
                ),
                event_type="ROUTE_VERIFIED",
                metadata={"hazard_id": hazard.id},
            )

        rerouted_names = ", ".join(v.callsign for v in rerouted)
        await self.swarm.commander_authorize_decision(
            scenario="Approve emergency flood detour and perimeter defense",
            context={
                "hazard": hazard.name,
                "rerouted_units": rerouted_names or "none required",
                "active_hazards": sum(1 for h in self.hazards if h.active),
            },
            fallback_title="Flash Flood Detour Approved" if rerouted else "Hazard Geofence Locked",
            fallback_message=(
                f"Authorized autonomous reroute for {rerouted_names}. Corridor {hazard.affected_corridor} "
                f"marked impassable; zero cargo loss projected."
                if rerouted
                else f"Locked no-entry geofence around {hazard.affected_corridor}. Fleet telemetry remains green."
            ),
            event_type="COMMAND_APPROVED",
        )
        await self.broadcast_state()
        return {"status": "ok", "hazard": hazard.model_dump(), "rerouted": [v.callsign for v in rerouted]}

    async def inject_flash_flood(self) -> dict[str, Any]:
        """Spawn a critical flash flood ahead of an active truck and trigger autonomous detouring."""
        async with self._lock:
            # Prefer Truck-02 or first active ground vehicle
            target_veh = next(
                (v for v in self.vehicles if v.id == "VEH-TRK-02" and v.status in ("EN_ROUTE", "REROUTING")),
                next((v for v in self.vehicles if v.vehicle_type != "MEDICAL_DRONE" and v.status in ("EN_ROUTE", "REROUTING")), None),
            )
            if target_veh and target_veh.route_index < len(target_veh.route) - 1:
                a = target_veh.location
                b = target_veh.route[target_veh.route_index + 1]
                flood_center = Coordinates(
                    lat=round(a.lat + (b.lat - a.lat) * 0.55, 6),
                    lng=round(a.lng + (b.lng - a.lng) * 0.55, 6),
                )
                corridor = target_veh.corridor_label
            else:
                flood_center = Coordinates(lat=17.3920, lng=78.4480)
                corridor = "NH-65 Central Corridor"

        return await self._spawn_hazard_and_react(
            center=flood_center,
            corridor=corridor,
            radius_m=SIMULATION_CONFIG.default_hazard_radius_m,
            label_prefix="Flash Flood Zone",
        )

    async def inject_custom_hazard(self, lat: float, lng: float) -> dict[str, Any]:
        """Spawn a custom geofenced flood zone at (lat, lng) and invoke swarm rerouting."""
        center = Coordinates(lat=round(lat, 6), lng=round(lng, 6))
        corridor = f"Tactical Drop ({lat:.4f}, {lng:.4f})"
        return await self._spawn_hazard_and_react(
            center=center,
            corridor=corridor,
            radius_m=SIMULATION_CONFIG.custom_hazard_radius_m,
            label_prefix="Custom Flood Zone",
        )

    async def _dispatch_sos_to_shelter(
        self,
        target_shelter: Shelter,
        source_label: str = "Automated SOS Drill",
    ) -> dict[str, Any]:
        """Shared Contract-Net bidding, Quartermaster allocation, and Commander triage for SOS shelters."""
        async with self._lock:
            triage_scores = {
                s.name: self.swarm.compute_triage_score(s) for s in self.shelters
            }
            depot, cargo = await self.swarm.quartermaster_handle_sos(target_shelter, self.warehouses)

            origin_coord = depot.location if depot else None
            winner, bids = self.swarm.evaluate_contract_net_bids(
                target_shelter=target_shelter,
                vehicles=self.vehicles,
                hazards=self.hazards,
                origin=origin_coord,
            )
            self.impact.negotiation_rounds += 1
            self.impact.response_time_saved_min = round(self.impact.response_time_saved_min + 8.5, 1)

            bid_summary = " | ".join(
                f"{b['callsign']}={b['bid']}" for b in bids[:3]
            ) or "No bids"

            drone = next((v for v in self.vehicles if v.id == "VEH-DRN-01"), None)
            van = next((v for v in self.vehicles if v.id == "VEH-VAN-02"), None)
            dispatched: list[str] = []

            if drone and depot:
                if drone.status == "IDLE":
                    drone.location = depot.location.model_copy()
                drone_cargo = InventoryStock(
                    medical_kits=min(25, cargo.medical_kits or 20),
                    clean_water=0,
                    food_rations=0,
                    power_packs=min(10, cargo.power_packs or 5),
                )
                await self.swarm.dispatch_drone(drone, depot.location, target_shelter, drone_cargo)
                dispatched.append(f"{drone.callsign} (ETA {drone.eta_minutes}m)")

            if van and depot:
                origin_loc = depot.location if van.status == "IDLE" else van.location
                poly, corridor, blocked = self.swarm.compute_safe_ground_route(
                    origin_loc, target_shelter.location, self.hazards
                )
                if not blocked:
                    if van.status == "IDLE":
                        van.location = depot.location.model_copy()
                    van.origin_warehouse_id = depot.id
                    van.target_shelter_id = target_shelter.id
                    van.cargo = InventoryStock(
                        medical_kits=max(10, cargo.medical_kits - 20),
                        clean_water=cargo.clean_water,
                        food_rations=cargo.food_rations,
                        power_packs=5,
                    )
                    van.route = poly
                    van.route_index = 0
                    van.status = "EN_ROUTE"
                    van.corridor_label = corridor
                    dist = route_distance_km(poly)
                    van.distance_remaining_km = round(dist, 2)
                    van.eta_minutes = round((dist / van.speed_kmh) * 60.0, 1)
                    if van.id not in target_shelter.assigned_vehicle_ids:
                        target_shelter.assigned_vehicle_ids.append(van.id)
                    dispatched.append(f"{van.callsign} (ETA {van.eta_minutes}m)")

        score = triage_scores.get(target_shelter.name, 9.5)
        winner_name = winner.callsign if winner else "Drone-01"
        await self.swarm.emit_agent_log(
            agent="PATHFINDER",
            scenario="Contract-Net Protocol bidding and rapid SOS routing",
            context={
                "shelter": target_shelter.name,
                "winner": winner_name,
                "bids": bid_summary,
                "dispatched": ", ".join(dispatched),
            },
            fallback_title=f"Contract-Net Bid Won ({winner_name}) -> {target_shelter.name}",
            fallback_message=(
                f"Evaluated fleet bids [{bid_summary}]. Plotted hazard-free air & ground vectors for "
                f"{', '.join(dispatched) or 'reserve fleet'} to {target_shelter.name}."
            ),
            event_type="SOS_ROUTED",
        )
        await self.swarm.commander_authorize_decision(
            scenario="Resolve shelter resource conflict using life-safety triage score",
            context={
                "source": source_label,
                "priority_shelter": target_shelter.name,
                "triage_score": score,
                "population": target_shelter.population,
                "bids": bid_summary,
                "dispatched": dispatched,
            },
            fallback_title=f"TRIAGE PRIORITY #1: {target_shelter.name}",
            fallback_message=(
                f"Life-safety triage score {score} (pop. {target_shelter.population}) + Contract-Net winner "
                f"{winner_name} [{bid_summary}]. Dispatched {', '.join(dispatched) or 'reserve'}."
            ),
            event_type="TRIAGE_APPROVED",
        )
        await self.broadcast_state()
        return {
            "status": "ok",
            "shelter": target_shelter.name,
            "dispatched": dispatched,
            "triage_score": score,
            "bids": bids,
        }

    async def trigger_critical_sos(self) -> dict[str, Any]:
        """Escalate a shelter to CRITICAL SOS, compute triage scores, and dispatch Drone-01/Van-02."""
        async with self._lock:
            candidates = [s for s in self.shelters if not s.sos_active] or self.shelters
            target_shelter = next(
                (s for s in candidates if s.id == "SH-SHA"),
                max(candidates, key=lambda s: s.population),
            )
            target_shelter.sos_active = True
            target_shelter.urgency_level = "CRITICAL"
            target_shelter.needed_supplies.medical_kits += 45
            target_shelter.needed_supplies.clean_water += 180

        return await self._dispatch_sos_to_shelter(target_shelter, source_label="Critical SOS Trigger")

    async def ingest_nl_sos(self, text: str) -> dict[str, Any]:
        """Parse natural-language field radio/citizen SOS text and launch multi-agent relief."""
        parsed, parse_mode = await self.llm.parse_nl_sos(text)
        loc_coord = Coordinates(lat=round(parsed.lat, 6), lng=round(parsed.lng, 6))

        async with self._lock:
            existing = next(
                (
                    s
                    for s in self.shelters
                    if haversine_km(s.location, loc_coord)
                    <= SIMULATION_CONFIG.nearby_shelter_match_radius_km
                ),
                None,
            )
            if existing:
                existing.sos_active = True
                existing.urgency_level = parsed.urgency
                existing.population = max(existing.population, parsed.population_affected)
                existing.needed_supplies.medical_kits += parsed.medical_kits
                existing.needed_supplies.clean_water += parsed.clean_water
                existing.needed_supplies.food_rations += parsed.food_rations
                existing.needed_supplies.power_packs += parsed.power_packs
                target_shelter = existing
            else:
                self._nl_sos_counter += 1
                target_shelter = Shelter(
                    id=f"SH-NL-{self._nl_sos_counter:02d}",
                    name=parsed.location_name,
                    location=loc_coord,
                    population=parsed.population_affected,
                    urgency_level=parsed.urgency,
                    sos_active=True,
                    needed_supplies=InventoryStock(
                        medical_kits=parsed.medical_kits,
                        clean_water=parsed.clean_water,
                        food_rations=parsed.food_rations,
                        power_packs=parsed.power_packs,
                    ),
                    received_units=0,
                    assigned_vehicle_ids=[],
                )
                self.shelters.append(target_shelter)

        await self.swarm.emit_agent_log(
            agent="SENTINEL",
            scenario="Natural-language field radio SOS parsed and geolocated",
            context={
                "raw_text": text,
                "location": parsed.location_name,
                "lat": loc_coord.lat,
                "lng": loc_coord.lng,
                "urgency": parsed.urgency,
                "parse_mode": parse_mode,
            },
            fallback_title=f"Field Radio SOS Parsed -> {parsed.location_name}",
            fallback_message=(
                f"Decoded citizen radio ({parse_mode}): {parsed.population_affected} affected @ "
                f"{parsed.location_name} ({loc_coord.lat:.4f}, {loc_coord.lng:.4f}), urgency {parsed.urgency}."
            ),
            event_type="NL_SOS_PARSED",
        )
        result = await self._dispatch_sos_to_shelter(target_shelter, source_label="Field Radio NL-SOS")
        result["parsed"] = parsed.model_dump()
        return result

    async def deplete_warehouse(self) -> dict[str, Any]:
        """Exhaust a primary depot's stock and split replenishment across secondary Hyderabad hubs."""
        async with self._lock:
            operational = [w for w in self.warehouses if w.status != "DEPLETED"]
            if not operational:
                # Replenish one quickly if all were already depleted, or pick first
                target_wh = self.warehouses[0]
            else:
                target_wh = next((w for w in operational if w.id == "WH-SEC"), operational[0])

            target_wh.stock = InventoryStock(medical_kits=0, clean_water=0, food_rations=0, power_packs=0)
            target_wh.status = "DEPLETED"

            splits = await self.swarm.quartermaster_handle_depletion(
                depleted_wh=target_wh,
                warehouses=self.warehouses,
                shelters=self.shelters,
            )

            # Reassign an idle or returning vehicle to haul from secondary depot
            reassigned = []
            backup_veh = next((v for v in self.vehicles if v.id == "VEH-VAN-02" or v.status == "IDLE"), None)
            if splits and backup_veh:
                sec_wh, sec_cargo = splits[0]
                neediest = max(self.shelters, key=lambda s: s.needed_supplies.total_units())
                poly, _, _ = self.swarm.compute_safe_ground_route(
                    sec_wh.location, neediest.location, self.hazards
                )
                backup_veh.location = sec_wh.location.model_copy()
                backup_veh.origin_warehouse_id = sec_wh.id
                backup_veh.target_shelter_id = neediest.id
                backup_veh.cargo = sec_cargo
                backup_veh.route = poly
                backup_veh.route_index = 0
                backup_veh.status = "EN_ROUTE"
                backup_veh.corridor_label = f"Split Fulfillment: {sec_wh.code} -> {neediest.name}"
                dist = route_distance_km(poly)
                backup_veh.distance_remaining_km = round(dist, 2)
                backup_veh.eta_minutes = round((dist / backup_veh.speed_kmh) * 60.0, 1)
                reassigned.append(f"{backup_veh.callsign} from {sec_wh.code}")

        await self.swarm.emit_agent_log(
            agent="PATHFINDER",
            scenario="Rebalance fleet origin after depot depletion",
            context={
                "depleted_depot": target_wh.name,
                "reassigned": ", ".join(reassigned) or "active fleet",
            },
            fallback_title="Fleet Origin Rebalanced",
            fallback_message=(
                f"Shifted outbound staging away from {target_wh.code}. "
                f"Dispatched {', '.join(reassigned) or 'secondary hub units'} along clear corridors."
            ),
            event_type="FLEET_REBALANCED",
        )
        await self.swarm.commander_authorize_decision(
            scenario="Approve multi-depot split supply chain recovery",
            context={
                "depleted_depot": target_wh.name,
                "secondary_count": len(splits),
            },
            fallback_title="Split-Depot Continuity Confirmed",
            fallback_message=(
                f"Confirmed multi-depot contingency across {len(splits)} secondary Hyderabad hubs. "
                f"Shelter supply continuity maintained without interruption."
            ),
            event_type="CONTINGENCY_APPROVED",
        )
        await self.broadcast_state()
        return {"status": "ok", "depleted_warehouse": target_wh.name, "splits": len(splits)}

    async def reset_simulation(self) -> dict[str, Any]:
        """Restore baseline Hyderabad seed state, hazards, KPIs, and initial agent logs."""
        async with self._lock:
            self._load_seed_state()
        await self.swarm.commander_authorize_decision(
            scenario="Simulation reset to baseline Hyderabad state",
            context={"region": "Hyderabad/Secunderabad", "depots": 3, "shelters": 4, "fleet": 6},
            fallback_title="Simulation Reset Complete",
            fallback_message="Restored baseline Hyderabad telemetry: 3 depots, 4 shelters, 6 fleet units ready.",
            event_type="SYSTEM_RESET",
        )
        await self.broadcast_state()
        return {"status": "ok", "message": "Simulation reset"}
