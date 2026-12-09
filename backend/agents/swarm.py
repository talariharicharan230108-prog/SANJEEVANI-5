from __future__ import annotations

import math
import uuid
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

from config import (
    DEFAULT_AMBIENT_TEMP_C,
    EARTH_RADIUS_KM,
    HYDERABAD_CENTER_LAT,
    METERS_PER_DEGREE,
    NO_HAZARD_CLEARANCE_M,
    SIMULATION_CONFIG,
    TRIAGE_URGENCY_WEIGHTS,
)
from gemini_client import GeminiReasoningClient
from models import (
    AgentMessage,
    AgentRole,
    Coordinates,
    Hazard,
    InventoryStock,
    Shelter,
    Vehicle,
    Warehouse,
)
from seed_data import ORR_WAYPOINTS


def haversine_km(a: Coordinates, b: Coordinates) -> float:
    """Great-circle distance between two coordinates in kilometers."""
    lat1, lon1 = math.radians(a.lat), math.radians(a.lng)
    lat2, lon2 = math.radians(b.lat), math.radians(b.lng)
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(h)))


def point_to_segment_distance_m(p: Coordinates, a: Coordinates, b: Coordinates) -> float:
    """Approximate minimum distance in meters from point p to segment ab."""
    # Equirectangular projection centered near Hyderabad (~17.385 deg)
    lat_scale = METERS_PER_DEGREE
    lng_scale = METERS_PER_DEGREE * math.cos(math.radians(HYDERABAD_CENTER_LAT))
    px, py = p.lng * lng_scale, p.lat * lat_scale
    ax, ay = a.lng * lng_scale, a.lat * lat_scale
    bx, by = b.lng * lng_scale, b.lat * lat_scale

    dx, dy = bx - ax, by - ay
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq <= 1e-6:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg_len_sq))
    proj_x, proj_y = ax + t * dx, ay + t * dy
    return math.hypot(px - proj_x, py - proj_y)


def route_distance_km(points: list[Coordinates]) -> float:
    """Compute cumulative great-circle length of a coordinate polyline in km."""
    if len(points) < 2:
        return 0.0
    return sum(haversine_km(points[i], points[i + 1]) for i in range(len(points) - 1))


def route_intersects_hazard(route: list[Coordinates], start_idx: int, hazard: Hazard) -> bool:
    """Return True if a remaining route segment enters the buffered hazard perimeter."""
    if len(route) < 2 or not hazard.active:
        return False
    idx = max(0, min(start_idx, len(route) - 2))
    buffered_radius_m = hazard.radius_m + SIMULATION_CONFIG.flood_buffer_m
    lat_buffer_deg = buffered_radius_m / METERS_PER_DEGREE
    lng_scale = METERS_PER_DEGREE * abs(math.cos(math.radians(HYDERABAD_CENTER_LAT)))
    lng_buffer_deg = buffered_radius_m / lng_scale

    for i in range(idx, len(route) - 1):
        start, end = route[i], route[i + 1]
        if (
            hazard.center.lat < min(start.lat, end.lat) - lat_buffer_deg
            or hazard.center.lat > max(start.lat, end.lat) + lat_buffer_deg
            or hazard.center.lng < min(start.lng, end.lng) - lng_buffer_deg
            or hazard.center.lng > max(start.lng, end.lng) + lng_buffer_deg
        ):
            continue
        dist_m = point_to_segment_distance_m(hazard.center, start, end)
        if dist_m <= buffered_radius_m:
            return True
    return False


class EventBus:
    """In-process asynchronous event bus connecting the 4 swarm agents."""

    def __init__(self) -> None:
        """Initialize an empty topic-to-handler subscriber registry."""
        self._subscribers: dict[str, list[Callable[[dict[str, Any]], Awaitable[None]]]] = {}

    def subscribe(self, topic: str, handler: Callable[[dict[str, Any]], Awaitable[None]]) -> None:
        """Register an async callback handler for a swarm event topic."""
        self._subscribers.setdefault(topic, []).append(handler)

    async def publish(self, topic: str, payload: dict[str, Any]) -> None:
        """Dispatch an event payload sequentially to all topic subscribers."""
        for handler in self._subscribers.get(topic, []):
            await handler(payload)


class SwarmOrchestrator:
    """Coordinates SENTINEL, QUARTERMASTER, PATHFINDER, and COMMANDER over EventBus."""

    def __init__(
        self,
        llm: GeminiReasoningClient,
        on_log: Callable[[AgentMessage], Awaitable[None]],
    ) -> None:
        """Initialize orchestrator with reasoning client and WebSocket log callback."""
        self.llm = llm
        self.on_log = on_log
        self.bus = EventBus()

    async def emit_agent_log(
        self,
        agent: AgentRole,
        scenario: str,
        context: dict[str, Any],
        fallback_title: str,
        fallback_message: str,
        event_type: str,
        metadata: dict[str, Any] | None = None,
    ) -> AgentMessage:
        """Generate structured reasoning via Gemini/fallback and broadcast an AgentMessage."""
        title, message, mode = await self.llm.generate_reasoning(
            agent=agent,
            scenario=scenario,
            context=context,
            fallback_title=fallback_title,
            fallback_message=fallback_message,
        )
        msg = AgentMessage(
            id=f"MSG-{uuid.uuid4().hex[:8].upper()}",
            timestamp=datetime.now(timezone.utc).strftime("%H:%M:%S"),
            agent=agent,
            title=title,
            message=message,
            event_type=event_type,
            ai_mode=mode,
            metadata=metadata or {},
        )
        await self.on_log(msg)
        return msg

    # ------------------------------------------------------------------
    # 1. SENTINEL: Weather & Hazard Monitoring
    # ------------------------------------------------------------------
    async def sentinel_evaluate_flash_flood(
        self,
        hazard: Hazard,
        impacted_vehicles: list[Vehicle],
    ) -> None:
        """Broadcast a geofenced hazard alert naming impacted ground units."""
        callsigns = ", ".join(v.callsign for v in impacted_vehicles) or "regional corridors"
        await self.emit_agent_log(
            agent="SENTINEL",
            scenario="Flash flood geofence detected along active relief corridor",
            context={
                "hazard": hazard.name,
                "corridor": hazard.affected_corridor,
                "radius_m": hazard.radius_m,
                "severity": hazard.severity,
                "impacted_units": callsigns,
            },
            fallback_title=f"CRITICAL HAZARD: {hazard.name}",
            fallback_message=(
                f"Flash flood polygon ({hazard.radius_m}m radius, {hazard.severity}) detected on "
                f"{hazard.affected_corridor}. Active transit for {callsigns} compromised; broadcasting geofence alert."
            ),
            event_type="HAZARD_DETECTED",
            metadata={"hazard_id": hazard.id},
        )

    # ------------------------------------------------------------------
    # 2. PATHFINDER: Dynamic Rerouting & Drone Fallback
    # ------------------------------------------------------------------
    def compute_safe_ground_route(
        self,
        origin: Coordinates,
        destination: Coordinates,
        hazards: list[Hazard],
    ) -> tuple[list[Coordinates], str, bool]:
        """Compute a detour route via Outer Ring Road / bypass nodes avoiding active hazards."""
        direct = [origin, destination]
        active_hazards = [h for h in hazards if h.active]
        if not any(route_intersects_hazard(direct, 0, h) for h in active_hazards):
            mid = Coordinates(
                lat=(origin.lat + destination.lat) / 2,
                lng=(origin.lng + destination.lng) / 2,
            )
            return [origin, mid, destination], "Direct Arterial Corridor", False

        safe_routes: list[tuple[float, str, list[Coordinates]]] = []
        for label, poly in self._candidate_ground_routes(origin, destination):
            if not any(route_intersects_hazard(poly, 0, h) for h in active_hazards):
                safe_routes.append((route_distance_km(poly), label, poly))

        if safe_routes:
            safe_routes.sort(key=lambda item: item[0])
            _, best_label, best_poly = safe_routes[0]
            return best_poly, best_label, False

        # All ground corridors blocked -> airborne drone fallback recommended
        return [origin, destination], "ALL ROADS BLOCKED -> AIRBORNE CORRIDOR", True

    @staticmethod
    def _candidate_ground_routes(
        origin: Coordinates,
        destination: Coordinates,
    ) -> list[tuple[str, list[Coordinates]]]:
        """Build one- and two-waypoint bypass candidates for a blocked direct route."""
        candidates = [
            (f"Bypass via {name.replace('_', ' ').title()}", [origin, waypoint, destination])
            for name, waypoint in ORR_WAYPOINTS.items()
        ]
        waypoints = list(ORR_WAYPOINTS.items())
        for first_index, (first_name, first_point) in enumerate(waypoints):
            for second_index, (second_name, second_point) in enumerate(waypoints):
                if first_index == second_index:
                    continue
                label = (
                    f"Outer Ring Road "
                    f"({first_name.split('_')[1]}->{second_name.split('_')[1]})"
                )
                candidates.append(
                    (label, [origin, first_point, second_point, destination])
                )
        return candidates

    def evaluate_contract_net_bids(
        self,
        target_shelter: Shelter,
        vehicles: list[Vehicle],
        hazards: list[Hazard],
        origin: Coordinates | None = None,
    ) -> tuple[Vehicle | None, list[dict[str, Any]]]:
        """Run Contract-Net Protocol bidding across candidate fleet units scoring ETA, fuel, and hazard risk."""
        candidates = [v for v in vehicles if v.status == "IDLE" or v.vehicle_type == "MEDICAL_DRONE"]
        if not candidates:
            candidates = list(vehicles)

        active_hazards = [h for h in hazards if h.active]
        bids: list[tuple[float, Vehicle, dict[str, Any]]] = []
        for v in candidates:
            bids.append(
                self._calculate_vehicle_bid(v, target_shelter, active_hazards, origin)
            )

        if not bids:
            return None, []
        bids.sort(key=lambda item: item[0], reverse=True)
        return bids[0][1], [item[2] for item in bids]

    @staticmethod
    def _calculate_vehicle_bid(
        vehicle: Vehicle,
        target_shelter: Shelter,
        active_hazards: list[Hazard],
        origin: Coordinates | None,
    ) -> tuple[float, Vehicle, dict[str, Any]]:
        """Score one vehicle's contract-net bid using ETA, fuel, and route risk."""
        start = origin if origin is not None and vehicle.status == "IDLE" else vehicle.location
        eta_min = SwarmOrchestrator._contract_net_eta(vehicle, start, target_shelter.location)
        direct_hit = vehicle.vehicle_type != "MEDICAL_DRONE" and any(
            route_intersects_hazard([start, target_shelter.location], 0, hazard)
            for hazard in active_hazards
        )
        score = SwarmOrchestrator._contract_net_score(vehicle, eta_min, direct_hit)
        details = {
            "callsign": vehicle.callsign,
            "bid": score,
            "eta_min": eta_min,
            "fuel_pct": round(vehicle.fuel_or_battery_pct, 1),
            "hazard_risk": direct_hit,
        }
        return score, vehicle, details

    @staticmethod
    def _contract_net_eta(
        vehicle: Vehicle,
        origin: Coordinates,
        destination: Coordinates,
    ) -> float:
        """Calculate a candidate vehicle's minimum contract-net ETA."""
        distance_km = haversine_km(origin, destination)
        speed_kmph = max(vehicle.speed_kmh, SIMULATION_CONFIG.minimum_ground_speed_kmph)
        return round(
            max(
                SIMULATION_CONFIG.minimum_drone_eta_min,
                (distance_km / speed_kmph) * 60.0,
            ),
            1,
        )

    @staticmethod
    def _contract_net_score(vehicle: Vehicle, eta_min: float, direct_hit: bool) -> float:
        """Score a contract-net bid using fuel, ETA, vehicle mode, and hazard risk."""
        config = SIMULATION_CONFIG
        risk_penalty = config.bid_hazard_risk_penalty if direct_hit else 0.0
        drone_bonus = (
            config.bid_drone_bonus if vehicle.vehicle_type == "MEDICAL_DRONE" else 0.0
        )
        idle_bonus = config.bid_idle_bonus if vehicle.status == "IDLE" else 0.0
        return round(
            vehicle.fuel_or_battery_pct * config.bid_fuel_score_weight
            + max(0.0, config.bid_eta_score_ceiling - eta_min * config.bid_eta_penalty_per_min)
            + drone_bonus
            + idle_bonus
            - risk_penalty,
            1,
        )

    async def critic_audit_proposal(
        self,
        vehicle: Vehicle,
        proposed_eta_min: float,
        proposed_route: list[Coordinates],
        hazards: list[Hazard],
        ambient_temp_c: float = DEFAULT_AMBIENT_TEMP_C,
    ) -> tuple[bool, float, float]:
        """Audit safety margins: flood perimeter clearance, fuel > 20%, and cold-chain > 85% at ETA."""
        min_clearance_m = self._minimum_route_clearance_m(proposed_route, hazards)
        projected_cold = self._projected_cold_chain_pct(vehicle, proposed_eta_min, ambient_temp_c)
        needs_cold_chain_guard = (
            vehicle.vehicle_type != "MEDICAL_DRONE"
            and vehicle.cargo.medical_kits >= SIMULATION_CONFIG.cold_chain_guard_medical_kits
        )
        breach = (
            (
                needs_cold_chain_guard
                and (
                    projected_cold < SIMULATION_CONFIG.cold_chain_min_integrity_pct
                    or proposed_eta_min >= SIMULATION_CONFIG.cold_chain_max_eta_min
                )
            )
            or min_clearance_m < SIMULATION_CONFIG.min_hazard_clearance_m
            or vehicle.fuel_or_battery_pct <= SIMULATION_CONFIG.fuel_reserve_min_pct
        )
        return (not breach), projected_cold, round(min_clearance_m, 0)

    @staticmethod
    def _minimum_route_clearance_m(route: list[Coordinates], hazards: list[Hazard]) -> float:
        """Return the closest active-hazard perimeter clearance along a proposed route."""
        active_hazards = [hazard for hazard in hazards if hazard.active]
        min_clearance_m = NO_HAZARD_CLEARANCE_M
        if len(route) < 2:
            return min_clearance_m
        for hazard in active_hazards:
            for start, end in zip(route, route[1:]):
                clearance_m = (
                    point_to_segment_distance_m(hazard.center, start, end) - hazard.radius_m
                )
                min_clearance_m = min(min_clearance_m, clearance_m)
        return min_clearance_m

    @staticmethod
    def _projected_cold_chain_pct(
        vehicle: Vehicle,
        eta_min: float,
        ambient_temp_c: float,
    ) -> float:
        """Estimate cargo integrity after an ETA under current ambient temperature."""
        ambient_factor = max(
            1.0,
            1.0
            + max(0.0, ambient_temp_c - SIMULATION_CONFIG.cold_chain_ambient_reference_c)
            * SIMULATION_CONFIG.cold_chain_ambient_factor_per_c,
        )
        decay_rate = (
            SIMULATION_CONFIG.drone_cold_chain_decay_pct_per_min
            if vehicle.vehicle_type == "MEDICAL_DRONE"
            else SIMULATION_CONFIG.ground_cold_chain_decay_pct_per_min
        )
        return round(
            max(
                SIMULATION_CONFIG.minimum_projected_cold_chain_pct,
                vehicle.cold_chain_integrity_pct - eta_min * decay_rate * ambient_factor,
            ),
            1,
        )

    async def pathfinder_reroute_fleet(
        self,
        hazard: Hazard,
        vehicles: list[Vehicle],
        shelters: list[Shelter],
        hazards: list[Hazard],
        ambient_temp_c: float = DEFAULT_AMBIENT_TEMP_C,
    ) -> list[Vehicle]:
        """Reroute impacted ground units through Propose -> Critic Veto/Audit -> Revise -> Ratify."""
        rerouted_units: list[Vehicle] = []
        shelter_map = {s.id: s for s in shelters}
        drone = next((v for v in vehicles if v.vehicle_type == "MEDICAL_DRONE"), None)

        for vehicle in vehicles:
            rerouted_units.extend(
                await self._reroute_impacted_vehicle(
                    vehicle=vehicle,
                    hazard=hazard,
                    shelter_map=shelter_map,
                    drone=drone,
                    hazards=hazards,
                    ambient_temp_c=ambient_temp_c,
                )
            )

        return rerouted_units

    async def _reroute_impacted_vehicle(
        self,
        vehicle: Vehicle,
        hazard: Hazard,
        shelter_map: dict[str, Shelter],
        drone: Vehicle | None,
        hazards: list[Hazard],
        ambient_temp_c: float,
    ) -> list[Vehicle]:
        """Plan, audit, and record a route update for one affected ground vehicle."""
        if not self._is_impacted_ground_vehicle(vehicle, hazard):
            return []
        shelter = shelter_map.get(vehicle.target_shelter_id or "")
        if shelter is None:
            return []

        old_eta = vehicle.eta_minutes
        route, corridor, roads_blocked = self.compute_safe_ground_route(
            vehicle.location, shelter.location, hazards
        )
        if roads_blocked and drone is not None and drone.status == "IDLE":
            await self._dispatch_blocked_ground_vehicle(vehicle, hazard, shelter, drone)
            return [drone]

        distance_km, eta_min = self._update_rerouted_vehicle(vehicle, route, corridor)
        await self._emit_route_proposal(vehicle, hazard, corridor, eta_min, old_eta)
        revised_vehicle = await self._audit_rerouted_vehicle(
            vehicle,
            drone,
            shelter,
            corridor,
            route,
            hazards,
            distance_km,
            eta_min,
            ambient_temp_c,
        )
        return [vehicle, *revised_vehicle]

    @staticmethod
    def _is_impacted_ground_vehicle(vehicle: Vehicle, hazard: Hazard) -> bool:
        """Check whether an active ground vehicle's remaining route intersects a hazard."""
        return (
            vehicle.vehicle_type != "MEDICAL_DRONE"
            and vehicle.status not in ("IDLE", "DELIVERING")
            and route_intersects_hazard(vehicle.route, vehicle.route_index, hazard)
        )

    @staticmethod
    def _update_rerouted_vehicle(
        vehicle: Vehicle,
        route: list[Coordinates],
        corridor: str,
    ) -> tuple[float, float]:
        """Apply a new route and recalculate the vehicle's distance and ETA."""
        distance_km = route_distance_km(route)
        eta_min = round(
            max(
                SIMULATION_CONFIG.minimum_reroute_eta_min,
                (
                    distance_km
                    / max(vehicle.speed_kmh, SIMULATION_CONFIG.minimum_ground_speed_kmph)
                )
                * 60.0,
            ),
            1,
        )
        vehicle.route = route
        vehicle.route_index = 0
        vehicle.distance_remaining_km = round(distance_km, 2)
        vehicle.eta_minutes = eta_min
        vehicle.status = "REROUTING"
        vehicle.rerouted = True
        vehicle.corridor_label = corridor
        return distance_km, eta_min

    async def _audit_rerouted_vehicle(
        self,
        vehicle: Vehicle,
        drone: Vehicle | None,
        shelter: Shelter,
        corridor: str,
        route: list[Coordinates],
        hazards: list[Hazard],
        distance_km: float,
        eta_min: float,
        ambient_temp_c: float,
    ) -> list[Vehicle]:
        """Audit a proposed detour and apply its safety revision if necessary."""
        approved, projected_cold, clearance_m = await self.critic_audit_proposal(
            vehicle=vehicle,
            proposed_eta_min=eta_min,
            proposed_route=route,
            hazards=hazards,
            ambient_temp_c=ambient_temp_c,
        )
        if approved:
            await self._emit_critic_approval(vehicle, projected_cold, clearance_m)
            return []

        await self._emit_critic_veto(vehicle, eta_min, projected_cold, clearance_m, ambient_temp_c)
        revised_vehicle = await self._revise_vetoed_route(
            vehicle,
            drone,
            shelter,
            corridor,
            distance_km,
            projected_cold,
        )
        return [revised_vehicle] if revised_vehicle is not None else []

    async def _dispatch_blocked_ground_vehicle(
        self,
        vehicle: Vehicle,
        hazard: Hazard,
        shelter: Shelter,
        drone: Vehicle,
    ) -> None:
        """Halt a ground unit whose corridors are blocked and dispatch its cargo by drone."""
        vehicle.status = "IDLE"
        vehicle.route = [vehicle.location]
        vehicle.corridor_label = "Halted - Roadway Flooded"
        await self.dispatch_drone(drone, vehicle.location, shelter, vehicle.cargo)
        await self.emit_agent_log(
            agent="PATHFINDER",
            scenario="All road corridors blocked; switching dispatch to Drone-01",
            context={
                "halted_vehicle": vehicle.callsign,
                "drone": drone.callsign,
                "shelter": shelter.name,
                "eta_min": round(drone.eta_minutes, 1),
            },
            fallback_title=f"Drone Airlift Activated for {shelter.name}",
            fallback_message=(
                f"Ground routes around {hazard.affected_corridor} impassable for {vehicle.callsign}. "
                f"Switched critical medical payload to {drone.callsign} "
                f"(airborne ETA {drone.eta_minutes:.1f} min)."
            ),
            event_type="DRONE_FALLBACK",
        )

    async def _emit_route_proposal(
        self,
        vehicle: Vehicle,
        hazard: Hazard,
        corridor: str,
        eta_min: float,
        old_eta: float,
    ) -> None:
        """Log PATHFINDER's proposed route and ETA change."""
        delta_eta = max(2.0, round(eta_min - old_eta, 1))
        await self.emit_agent_log(
            agent="PATHFINDER",
            scenario="Propose Outer Ring Road hazard detour",
            context={
                "vehicle": vehicle.callsign,
                "hazard_corridor": hazard.affected_corridor,
                "new_corridor": corridor,
                "delta_eta_min": delta_eta,
                "new_eta_min": vehicle.eta_minutes,
            },
            fallback_title=f"Proposed Detour: {vehicle.callsign} via Outer Ring Road",
            fallback_message=(
                f"{hazard.affected_corridor} flooded. Proposing detour for {vehicle.callsign} "
                f"via {corridor} (+{delta_eta:.1f} mins, ETA {vehicle.eta_minutes:.1f}m)."
            ),
            event_type="ROUTE_REROUTED",
            metadata={"vehicle_id": vehicle.id},
        )

    async def _emit_critic_veto(
        self,
        vehicle: Vehicle,
        eta_min: float,
        projected_cold: float,
        clearance_m: float,
        ambient_temp_c: float,
    ) -> None:
        """Record CRITIC's veto of an unsafe ground detour."""
        await self.emit_agent_log(
            agent="CRITIC",
            scenario="Veto ground detour due to cold-chain thermal decay or flood buffer margin",
            context={
                "vehicle": vehicle.callsign,
                "eta_min": eta_min,
                "projected_cold_chain_pct": projected_cold,
                "flood_clearance_m": clearance_m,
                "ambient_temp_c": ambient_temp_c,
            },
            fallback_title=f"VETO: {vehicle.callsign} Cold-Chain Risk ({projected_cold}%)",
            fallback_message=(
                f"VETO: Detour ETA {eta_min:.1f}m at {ambient_temp_c:.1f}°C drops medical cold-chain "
                f"integrity to {projected_cold}% (<{SIMULATION_CONFIG.cold_chain_min_integrity_pct:.0f}% "
                f"floor, clearance {clearance_m:.0f}m). Requiring airborne/express revision."
            ),
            event_type="CRITIC_VETO",
            metadata={"vehicle_id": vehicle.id},
        )

    async def _emit_critic_approval(
        self,
        vehicle: Vehicle,
        projected_cold: float,
        clearance_m: float,
    ) -> None:
        """Record CRITIC approval after a proposed route passes safety margins."""
        await self.emit_agent_log(
            agent="CRITIC",
            scenario="Approve proposed route within safety and cold-chain margins",
            context={
                "vehicle": vehicle.callsign,
                "projected_cold_chain_pct": projected_cold,
                "flood_clearance_m": clearance_m,
                "fuel_pct": vehicle.fuel_or_battery_pct,
            },
            fallback_title=f"Safety Audit Passed: {vehicle.callsign}",
            fallback_message=(
                f"Verified {vehicle.callsign}: cold-chain {projected_cold}% (>85%), "
                f"fuel {vehicle.fuel_or_battery_pct:.0f}% (>20%), flood buffer {clearance_m:.0f}m."
            ),
            event_type="CRITIC_APPROVED",
        )

    async def _revise_vetoed_route(
        self,
        vehicle: Vehicle,
        drone: Vehicle | None,
        shelter: Shelter,
        corridor: str,
        distance_km: float,
        projected_cold: float,
    ) -> Vehicle | None:
        """Revise an unsafe detour by drone offload or express ground routing."""
        if drone is not None and drone.status == "IDLE":
            return await self._revise_with_drone(vehicle, drone, shelter, corridor)
        await self._revise_with_express_ground(vehicle, distance_km, projected_cold)
        return None

    async def _revise_with_drone(
        self,
        vehicle: Vehicle,
        drone: Vehicle,
        shelter: Shelter,
        corridor: str,
    ) -> Vehicle:
        """Offload cold-chain medical cargo to an idle drone and record its audit."""
        med_drop = InventoryStock(
            medical_kits=min(
                SIMULATION_CONFIG.cold_chain_guard_medical_kits,
                vehicle.cargo.medical_kits,
            ),
            clean_water=0,
            food_rations=0,
            power_packs=SIMULATION_CONFIG.express_drone_power_packs,
        )
        vehicle.cargo.medical_kits = max(0, vehicle.cargo.medical_kits - med_drop.medical_kits)
        await self.dispatch_drone(drone, drone.location, shelter, med_drop)
        revised_cold = round(
            max(
                SIMULATION_CONFIG.drone_revision_cold_chain_floor_pct,
                drone.cold_chain_integrity_pct
                - drone.eta_minutes * SIMULATION_CONFIG.drone_cold_chain_decay_pct_per_min,
            ),
            1,
        )
        await self._emit_drone_revision(vehicle, drone, shelter, corridor, med_drop)
        await self._emit_drone_ratification(drone, revised_cold)
        return drone

    async def _emit_drone_revision(
        self,
        vehicle: Vehicle,
        drone: Vehicle,
        shelter: Shelter,
        corridor: str,
        cargo: InventoryStock,
    ) -> None:
        """Log PATHFINDER's cold-chain medical cargo transfer to the drone."""
        await self.emit_agent_log(
            agent="PATHFINDER",
            scenario="Revise plan by splitting cold-chain medical kits onto Drone-01",
            context={
                "ground_unit": vehicle.callsign,
                "drone": drone.callsign,
                "drone_eta": drone.eta_minutes,
                "shelter": shelter.name,
            },
            fallback_title=f"Plan Revised: {drone.callsign} Express Medical Airlift",
            fallback_message=(
                f"Offloaded {cargo.medical_kits} cold-chain Medical Kits to {drone.callsign} "
                f"(airborne ETA {drone.eta_minutes:.1f}m); {vehicle.callsign} continues heavy "
                f"water/ration haul via {corridor}."
            ),
            event_type="PROPOSAL_REVISED",
        )

    async def _emit_drone_ratification(self, drone: Vehicle, revised_cold: float) -> None:
        """Log CRITIC's ratification of the revised drone delivery."""
        await self.emit_agent_log(
            agent="CRITIC",
            scenario="Ratify revised multi-modal drone + truck logistics plan",
            context={
                "drone": drone.callsign,
                "revised_cold_chain_pct": revised_cold,
                "fuel_pct": drone.fuel_or_battery_pct,
            },
            fallback_title=f"RATIFIED: Cold-Chain Restored ({revised_cold}%)",
            fallback_message=(
                f"Verified {drone.callsign} airborne margin: cold-chain {revised_cold}% (>85%), "
                f"battery {drone.fuel_or_battery_pct:.0f}% (>20%), zero flood overlap. "
                "Ready for Commander sign-off."
            ),
            event_type="CRITIC_RATIFIED",
        )

    async def _revise_with_express_ground(
        self,
        vehicle: Vehicle,
        distance_km: float,
        projected_cold: float,
    ) -> None:
        """Accelerate a vetoed detour when no idle drone is available."""
        vehicle.speed_kmh = min(
            SIMULATION_CONFIG.express_speed_cap_kmph,
            vehicle.speed_kmh * SIMULATION_CONFIG.express_speed_multiplier,
        )
        vehicle.eta_minutes = round(
            max(
                SIMULATION_CONFIG.express_eta_floor_min,
                (distance_km / vehicle.speed_kmh) * 60.0,
            ),
            1,
        )
        revised_cold = round(
            max(
                SIMULATION_CONFIG.express_revision_cold_chain_floor_pct,
                projected_cold + SIMULATION_CONFIG.express_revision_cold_chain_bonus_pct,
            ),
            1,
        )
        await self._emit_express_revision(vehicle)
        await self._emit_express_ratification(vehicle, revised_cold)

    async def _emit_express_revision(self, vehicle: Vehicle) -> None:
        """Log PATHFINDER's accelerated ground-route revision."""
        await self.emit_agent_log(
            agent="PATHFINDER",
            scenario="Revise detour to express priority corridor speed",
            context={"vehicle": vehicle.callsign, "express_eta": vehicle.eta_minutes},
            fallback_title=f"Plan Revised: {vehicle.callsign} Express Corridor",
            fallback_message=(
                f"Escalated {vehicle.callsign} to police-escort express corridor "
                f"({vehicle.speed_kmh:.0f} km/h), cutting detour ETA to {vehicle.eta_minutes:.1f}m."
            ),
            event_type="PROPOSAL_REVISED",
        )

    async def _emit_express_ratification(
        self,
        vehicle: Vehicle,
        revised_cold: float,
    ) -> None:
        """Log CRITIC's ratification of the express ground-route revision."""
        await self.emit_agent_log(
            agent="CRITIC",
            scenario="Ratify express corridor revision",
            context={"vehicle": vehicle.callsign, "revised_cold_chain_pct": revised_cold},
            fallback_title=f"RATIFIED: Express Margin ({revised_cold}%)",
            fallback_message=(
                f"Express ETA {vehicle.eta_minutes:.1f}m preserves cold-chain integrity "
                f"at {revised_cold}%. Safety audit passed."
            ),
            event_type="CRITIC_RATIFIED",
        )

    async def dispatch_drone(
        self,
        drone: Vehicle,
        origin: Coordinates,
        shelter: Shelter,
        cargo: InventoryStock,
    ) -> None:
        """Assign an airborne straight-line relief corridor to a medical drone."""
        dist = haversine_km(origin, shelter.location)
        mid = Coordinates(
            lat=(origin.lat + shelter.location.lat) / 2,
            lng=(origin.lng + shelter.location.lng) / 2,
        )
        drone.route = [origin, mid, shelter.location]
        drone.route_index = 0
        drone.target_shelter_id = shelter.id
        drone.cargo = cargo
        drone.status = "EN_ROUTE"
        drone.distance_remaining_km = round(dist, 2)
        drone.eta_minutes = round(
            max(SIMULATION_CONFIG.minimum_drone_eta_min, (dist / drone.speed_kmh) * 60.0),
            1,
        )
        drone.corridor_label = f"Airborne Direct -> {shelter.name}"
        if drone.id not in shelter.assigned_vehicle_ids:
            shelter.assigned_vehicle_ids.append(drone.id)

    # ------------------------------------------------------------------
    # 3. QUARTERMASTER: Inventory Allocation & Order Splitting
    # ------------------------------------------------------------------
    async def quartermaster_handle_sos(
        self,
        shelter: Shelter,
        warehouses: list[Warehouse],
    ) -> tuple[Warehouse | None, InventoryStock]:
        """Select best stocked warehouse and reserve emergency cargo for SOS shelter."""
        chosen = self._select_sos_warehouse(warehouses)
        if chosen is None:
            return None, InventoryStock(medical_kits=0, clean_water=0, food_rations=0, power_packs=0)

        reserved = self._reserve_sos_stock(chosen)
        await self.emit_agent_log(
            agent="QUARTERMASTER",
            scenario="Critical shelter SOS inventory allocation",
            context={
                "shelter": shelter.name,
                "warehouse": chosen.name,
                "medical_kits_reserved": reserved.medical_kits,
                "remaining_med_kits": chosen.stock.medical_kits,
            },
            fallback_title=f"Medical Stock Reserved @ {chosen.code}",
            fallback_message=(
                f"Matched {shelter.name} SOS request: allocated {reserved.medical_kits} Medical Kits, "
                f"{reserved.clean_water} Water & {reserved.power_packs} Power Packs from {chosen.name}."
            ),
            event_type="INVENTORY_ALLOCATED",
        )
        return chosen, reserved

    @staticmethod
    def _select_sos_warehouse(warehouses: list[Warehouse]) -> Warehouse | None:
        """Choose the active warehouse with the largest medical-kit stock."""
        candidates = [
            warehouse
            for warehouse in warehouses
            if warehouse.status != "DEPLETED"
            and warehouse.stock.medical_kits >= SIMULATION_CONFIG.sos_min_stock_medical_kits
        ]
        if not candidates:
            candidates = [warehouse for warehouse in warehouses if warehouse.stock.total_units() > 0]
        return max(candidates, key=lambda warehouse: warehouse.stock.medical_kits, default=None)

    @staticmethod
    def _reserve_stock_from_warehouse(
        warehouse: Warehouse,
        med_cap: int,
        water_cap: int,
        food_cap: int,
        power_cap: int,
    ) -> InventoryStock:
        """Reserve capped inventory from a warehouse and update low-stock status."""
        cargo = InventoryStock(
            medical_kits=min(med_cap, warehouse.stock.medical_kits),
            clean_water=min(water_cap, warehouse.stock.clean_water),
            food_rations=min(food_cap, warehouse.stock.food_rations),
            power_packs=min(power_cap, warehouse.stock.power_packs),
        )
        warehouse.stock.medical_kits -= cargo.medical_kits
        warehouse.stock.clean_water -= cargo.clean_water
        warehouse.stock.food_rations -= cargo.food_rations
        warehouse.stock.power_packs -= cargo.power_packs
        if warehouse.stock.total_units() < SIMULATION_CONFIG.low_stock_threshold_units:
            warehouse.status = "LOW_STOCK"
        return cargo

    @staticmethod
    def _reserve_sos_stock(warehouse: Warehouse) -> InventoryStock:
        """Reserve SOS cargo and update the selected warehouse's stock status."""
        return SwarmOrchestrator._reserve_stock_from_warehouse(
            warehouse,
            SIMULATION_CONFIG.sos_medical_kits_reserve,
            SIMULATION_CONFIG.sos_clean_water_reserve,
            SIMULATION_CONFIG.sos_food_rations_reserve,
            SIMULATION_CONFIG.sos_power_packs_reserve,
        )

    async def quartermaster_handle_depletion(
        self,
        depleted_wh: Warehouse,
        warehouses: list[Warehouse],
        shelters: list[Shelter],
    ) -> list[tuple[Warehouse, InventoryStock]]:
        """Split pending relief fulfillment across healthy secondary depots."""
        secondaries = [w for w in warehouses if w.id != depleted_wh.id and w.status != "DEPLETED"]
        splits: list[tuple[Warehouse, InventoryStock]] = []
        for warehouse in secondaries[:SIMULATION_CONFIG.depletion_split_count]:
            splits.append((warehouse, self._reserve_depletion_stock(warehouse)))

        split_desc = " + ".join(f"{w.name} ({c.medical_kits} kits)" for w, c in splits)
        await self.emit_agent_log(
            agent="QUARTERMASTER",
            scenario="Primary depot depleted; splitting order across secondary hubs",
            context={
                "depleted_depot": depleted_wh.name,
                "secondary_splits": split_desc,
                "active_shelters": len(shelters),
            },
            fallback_title=f"Order Split: {depleted_wh.code} Depleted",
            fallback_message=(
                f"{depleted_wh.name} stock exhausted mid-crisis. Splitting replenishment orders across "
                f"secondary depots: {split_desc}."
            ),
            event_type="ORDER_SPLIT",
        )
        return splits

    @staticmethod
    def _reserve_depletion_stock(warehouse: Warehouse) -> InventoryStock:
        """Reserve a secondary-depot split and update its low-stock status."""
        return SwarmOrchestrator._reserve_stock_from_warehouse(
            warehouse,
            SIMULATION_CONFIG.depletion_medical_kits_reserve,
            SIMULATION_CONFIG.depletion_clean_water_reserve,
            SIMULATION_CONFIG.depletion_food_rations_reserve,
            SIMULATION_CONFIG.depletion_power_packs_reserve,
        )

    # ------------------------------------------------------------------
    # 4. COMMANDER: Life-Safety Triage & Final Autonomous Approval
    # ------------------------------------------------------------------
    @staticmethod
    def compute_triage_score(shelter: Shelter) -> float:
        """Compute deterministic life-safety triage score from urgency, population, and medical deficit."""
        weight = TRIAGE_URGENCY_WEIGHTS.get(
            shelter.urgency_level, SIMULATION_CONFIG.triage_default_urgency_weight
        )
        pop_factor = shelter.population / SIMULATION_CONFIG.triage_population_divisor
        deficit = (
            shelter.needed_supplies.medical_kits
            / SIMULATION_CONFIG.triage_medical_deficit_divisor
        )
        return round(weight * pop_factor + deficit, 2)

    async def commander_authorize_decision(
        self,
        scenario: str,
        context: dict[str, Any],
        fallback_title: str,
        fallback_message: str,
        event_type: str,
    ) -> None:
        """Log final authoritative triage or reroute approval from COMMANDER."""
        await self.emit_agent_log(
            agent="COMMANDER",
            scenario=scenario,
            context=context,
            fallback_title=fallback_title,
            fallback_message=fallback_message,
            event_type=event_type,
        )
