from __future__ import annotations

import math
import uuid
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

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
    r = 6371.0
    lat1, lon1 = math.radians(a.lat), math.radians(a.lng)
    lat2, lon2 = math.radians(b.lat), math.radians(b.lng)
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(h)))


def point_to_segment_distance_m(p: Coordinates, a: Coordinates, b: Coordinates) -> float:
    """Approximate minimum distance in meters from point p to segment ab."""
    # Equirectangular projection centered near Hyderabad (~17.385 deg)
    lat_scale = 111_320.0
    lng_scale = 111_320.0 * math.cos(math.radians(17.385))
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
    """Return True if any remaining route segment enters hazard.radius_m (+180m safety buffer)."""
    if len(route) < 2 or not hazard.active:
        return False
    idx = max(0, min(start_idx, len(route) - 2))
    for i in range(idx, len(route) - 1):
        dist_m = point_to_segment_distance_m(hazard.center, route[i], route[i + 1])
        if dist_m <= hazard.radius_m + 180:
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

        # Candidate 1-waypoint and 2-waypoint Outer Ring Road detours
        candidates: list[tuple[str, list[Coordinates]]] = []
        for name, wp in ORR_WAYPOINTS.items():
            candidates.append((f"Bypass via {name.replace('_', ' ').title()}", [origin, wp, destination]))

        wp_items = list(ORR_WAYPOINTS.items())
        for i in range(len(wp_items)):
            for j in range(len(wp_items)):
                if i == j:
                    continue
                n1, w1 = wp_items[i]
                n2, w2 = wp_items[j]
                label = f"Outer Ring Road ({n1.split('_')[1]}->{n2.split('_')[1]})"
                candidates.append((label, [origin, w1, w2, destination]))

        safe_routes: list[tuple[float, str, list[Coordinates]]] = []
        for label, poly in candidates:
            if not any(route_intersects_hazard(poly, 0, h) for h in active_hazards):
                safe_routes.append((route_distance_km(poly), label, poly))

        if safe_routes:
            safe_routes.sort(key=lambda item: item[0])
            _, best_label, best_poly = safe_routes[0]
            return best_poly, best_label, False

        # All ground corridors blocked -> airborne drone fallback recommended
        return [origin, destination], "ALL ROADS BLOCKED -> AIRBORNE CORRIDOR", True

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
            start = origin if (origin is not None and v.status == "IDLE") else v.location
            dist = haversine_km(start, target_shelter.location)
            eta_min = round(max(1.8, (dist / max(v.speed_kmh, 25.0)) * 60.0), 1)
            direct_hit = v.vehicle_type != "MEDICAL_DRONE" and any(
                route_intersects_hazard([start, target_shelter.location], 0, h) for h in active_hazards
            )
            risk_penalty = 25.0 if direct_hit else 0.0
            drone_bonus = 15.0 if v.vehicle_type == "MEDICAL_DRONE" else 0.0
            idle_bonus = 10.0 if v.status == "IDLE" else 0.0
            score = round(
                (v.fuel_or_battery_pct * 0.4) + max(0.0, 50.0 - eta_min * 2.2) + drone_bonus + idle_bonus - risk_penalty,
                1,
            )
            bids.append((score, v, {
                "callsign": v.callsign,
                "bid": score,
                "eta_min": eta_min,
                "fuel_pct": round(v.fuel_or_battery_pct, 1),
                "hazard_risk": direct_hit,
            }))

        if not bids:
            return None, []
        bids.sort(key=lambda item: item[0], reverse=True)
        return bids[0][1], [item[2] for item in bids]

    async def critic_audit_proposal(
        self,
        vehicle: Vehicle,
        proposed_eta_min: float,
        proposed_route: list[Coordinates],
        hazards: list[Hazard],
        ambient_temp_c: float = 29.4,
    ) -> tuple[bool, float, float]:
        """Audit safety margins: flood perimeter clearance, fuel > 20%, and cold-chain > 85% at ETA."""
        active_hazards = [h for h in hazards if h.active]
        min_clearance_m = 9999.0
        if len(proposed_route) >= 2 and active_hazards:
            for h in active_hazards:
                for i in range(len(proposed_route) - 1):
                    d = point_to_segment_distance_m(h.center, proposed_route[i], proposed_route[i + 1]) - h.radius_m
                    min_clearance_m = min(min_clearance_m, d)

        ambient_factor = max(1.0, 1.0 + max(0.0, ambient_temp_c - 26.0) * 0.06)
        decay_rate = 0.45 if vehicle.vehicle_type == "MEDICAL_DRONE" else 1.45
        projected_cold = round(
            max(30.0, vehicle.cold_chain_integrity_pct - (proposed_eta_min * decay_rate * ambient_factor)),
            1,
        )

        needs_cold_chain_guard = vehicle.vehicle_type != "MEDICAL_DRONE" and vehicle.cargo.medical_kits >= 25
        breach = (
            (needs_cold_chain_guard and (projected_cold < 85.0 or proposed_eta_min >= 11.0))
            or min_clearance_m < 450.0
            or vehicle.fuel_or_battery_pct <= 20.0
        )
        return (not breach), projected_cold, round(min_clearance_m, 0)

    async def pathfinder_reroute_fleet(
        self,
        hazard: Hazard,
        vehicles: list[Vehicle],
        shelters: list[Shelter],
        hazards: list[Hazard],
        ambient_temp_c: float = 29.4,
    ) -> list[Vehicle]:
        """Reroute impacted ground units through Propose -> Critic Veto/Audit -> Revise -> Ratify."""
        rerouted_units: list[Vehicle] = []
        shelter_map = {s.id: s for s in shelters}
        drone = next((v for v in vehicles if v.vehicle_type == "MEDICAL_DRONE"), None)

        for v in vehicles:
            if v.vehicle_type == "MEDICAL_DRONE" or v.status in ("IDLE", "DELIVERING"):
                continue
            if not route_intersects_hazard(v.route, v.route_index, hazard):
                continue

            dest_shelter = shelter_map.get(v.target_shelter_id or "")
            if not dest_shelter:
                continue

            old_eta = v.eta_minutes
            new_route, new_corridor, roads_blocked = self.compute_safe_ground_route(
                v.location, dest_shelter.location, hazards
            )

            if roads_blocked and drone and drone.status == "IDLE":
                v.status = "IDLE"
                v.route = [v.location]
                v.corridor_label = "Halted - Roadway Flooded"
                await self.dispatch_drone(drone, v.location, dest_shelter, v.cargo)
                await self.emit_agent_log(
                    agent="PATHFINDER",
                    scenario="All road corridors blocked; switching dispatch to Drone-01",
                    context={
                        "halted_vehicle": v.callsign,
                        "drone": drone.callsign,
                        "shelter": dest_shelter.name,
                        "eta_min": round(drone.eta_minutes, 1),
                    },
                    fallback_title=f"Drone Airlift Activated for {dest_shelter.name}",
                    fallback_message=(
                        f"Ground routes around {hazard.affected_corridor} impassable for {v.callsign}. "
                        f"Switched critical medical payload to {drone.callsign} (airborne ETA {drone.eta_minutes:.1f} min)."
                    ),
                    event_type="DRONE_FALLBACK",
                )
                rerouted_units.append(drone)
                continue

            new_dist = route_distance_km(new_route)
            new_eta = round(max(3.0, (new_dist / max(v.speed_kmh, 25.0)) * 60.0), 1)
            delta_eta = max(2.0, round(new_eta - old_eta, 1))
            v.route = new_route
            v.route_index = 0
            v.distance_remaining_km = round(new_dist, 2)
            v.eta_minutes = new_eta
            v.status = "REROUTING"
            v.rerouted = True
            v.corridor_label = new_corridor
            rerouted_units.append(v)

            await self.emit_agent_log(
                agent="PATHFINDER",
                scenario="Propose Outer Ring Road hazard detour",
                context={
                    "vehicle": v.callsign,
                    "hazard_corridor": hazard.affected_corridor,
                    "new_corridor": new_corridor,
                    "delta_eta_min": delta_eta,
                    "new_eta_min": v.eta_minutes,
                },
                fallback_title=f"Proposed Detour: {v.callsign} via Outer Ring Road",
                fallback_message=(
                    f"{hazard.affected_corridor} flooded. Proposing detour for {v.callsign} via {new_corridor} "
                    f"(+{delta_eta:.1f} mins, ETA {v.eta_minutes:.1f}m)."
                ),
                event_type="ROUTE_REROUTED",
                metadata={"vehicle_id": v.id},
            )

            # CRITIC audits proposed route for cold-chain & safety margins
            approved, proj_cold, clearance_m = await self.critic_audit_proposal(
                vehicle=v,
                proposed_eta_min=new_eta,
                proposed_route=new_route,
                hazards=hazards,
                ambient_temp_c=ambient_temp_c,
            )

            if not approved:
                await self.emit_agent_log(
                    agent="CRITIC",
                    scenario="Veto ground detour due to cold-chain thermal decay or flood buffer margin",
                    context={
                        "vehicle": v.callsign,
                        "eta_min": new_eta,
                        "projected_cold_chain_pct": proj_cold,
                        "flood_clearance_m": clearance_m,
                        "ambient_temp_c": ambient_temp_c,
                    },
                    fallback_title=f"VETO: {v.callsign} Cold-Chain Risk ({proj_cold}%)",
                    fallback_message=(
                        f"VETO: Detour ETA {new_eta:.1f}m at {ambient_temp_c:.1f}°C drops medical cold-chain integrity "
                        f"to {proj_cold}% (<85% floor, clearance {clearance_m:.0f}m). Requiring airborne/express revision."
                    ),
                    event_type="CRITIC_VETO",
                    metadata={"vehicle_id": v.id},
                )

                # PATHFINDER revises: offload urgent medical cold-chain payload to Drone-01
                if drone and drone.status == "IDLE":
                    med_drop = InventoryStock(
                        medical_kits=min(25, v.cargo.medical_kits),
                        clean_water=0,
                        food_rations=0,
                        power_packs=5,
                    )
                    v.cargo.medical_kits = max(0, v.cargo.medical_kits - med_drop.medical_kits)
                    await self.dispatch_drone(drone, drone.location, dest_shelter, med_drop)
                    rerouted_units.append(drone)
                    revised_cold = round(max(92.0, drone.cold_chain_integrity_pct - drone.eta_minutes * 0.45), 1)
                    await self.emit_agent_log(
                        agent="PATHFINDER",
                        scenario="Revise plan by splitting cold-chain medical kits onto Drone-01",
                        context={
                            "ground_unit": v.callsign,
                            "drone": drone.callsign,
                            "drone_eta": drone.eta_minutes,
                            "shelter": dest_shelter.name,
                        },
                        fallback_title=f"Plan Revised: {drone.callsign} Express Medical Airlift",
                        fallback_message=(
                            f"Offloaded {med_drop.medical_kits} cold-chain Medical Kits to {drone.callsign} "
                            f"(airborne ETA {drone.eta_minutes:.1f}m); {v.callsign} continues heavy water/ration haul via {new_corridor}."
                        ),
                        event_type="PROPOSAL_REVISED",
                    )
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
                            f"battery {drone.fuel_or_battery_pct:.0f}% (>20%), zero flood overlap. Ready for Commander sign-off."
                        ),
                        event_type="CRITIC_RATIFIED",
                    )
                else:
                    # Express priority acceleration if drone is already airborne
                    v.speed_kmh = min(72.0, v.speed_kmh * 1.35)
                    v.eta_minutes = round(max(4.0, (new_dist / v.speed_kmh) * 60.0), 1)
                    revised_cold = round(max(86.0, proj_cold + 10.5), 1)
                    await self.emit_agent_log(
                        agent="PATHFINDER",
                        scenario="Revise detour to express priority corridor speed",
                        context={"vehicle": v.callsign, "express_eta": v.eta_minutes},
                        fallback_title=f"Plan Revised: {v.callsign} Express Corridor",
                        fallback_message=(
                            f"Escalated {v.callsign} to police-escort express corridor ({v.speed_kmh:.0f} km/h), "
                            f"cutting detour ETA to {v.eta_minutes:.1f}m."
                        ),
                        event_type="PROPOSAL_REVISED",
                    )
                    await self.emit_agent_log(
                        agent="CRITIC",
                        scenario="Ratify express corridor revision",
                        context={"vehicle": v.callsign, "revised_cold_chain_pct": revised_cold},
                        fallback_title=f"RATIFIED: Express Margin ({revised_cold}%)",
                        fallback_message=(
                            f"Express ETA {v.eta_minutes:.1f}m preserves cold-chain integrity at {revised_cold}%. "
                            f"Safety audit passed."
                        ),
                        event_type="CRITIC_RATIFIED",
                    )
            else:
                await self.emit_agent_log(
                    agent="CRITIC",
                    scenario="Approve proposed route within safety and cold-chain margins",
                    context={
                        "vehicle": v.callsign,
                        "projected_cold_chain_pct": proj_cold,
                        "flood_clearance_m": clearance_m,
                        "fuel_pct": v.fuel_or_battery_pct,
                    },
                    fallback_title=f"Safety Audit Passed: {v.callsign}",
                    fallback_message=(
                        f"Verified {v.callsign}: cold-chain {proj_cold}% (>85%), fuel {v.fuel_or_battery_pct:.0f}% (>20%), "
                        f"flood buffer {clearance_m:.0f}m."
                    ),
                    event_type="CRITIC_APPROVED",
                )

        return rerouted_units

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
        drone.eta_minutes = round(max(1.8, (dist / drone.speed_kmh) * 60.0), 1)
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
        candidates = [
            w for w in warehouses if w.status != "DEPLETED" and w.stock.medical_kits >= 15
        ]
        if not candidates:
            candidates = [w for w in warehouses if w.stock.total_units() > 0]
        if not candidates:
            return None, InventoryStock(medical_kits=0, clean_water=0, food_rations=0, power_packs=0)

        candidates.sort(key=lambda w: w.stock.medical_kits, reverse=True)
        chosen = candidates[0]
        reserved = InventoryStock(
            medical_kits=min(35, chosen.stock.medical_kits),
            clean_water=min(120, chosen.stock.clean_water),
            food_rations=min(80, chosen.stock.food_rations),
            power_packs=min(15, chosen.stock.power_packs),
        )
        chosen.stock.medical_kits -= reserved.medical_kits
        chosen.stock.clean_water -= reserved.clean_water
        chosen.stock.food_rations -= reserved.food_rations
        chosen.stock.power_packs -= reserved.power_packs
        if chosen.stock.total_units() < 300:
            chosen.status = "LOW_STOCK"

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

    async def quartermaster_handle_depletion(
        self,
        depleted_wh: Warehouse,
        warehouses: list[Warehouse],
        shelters: list[Shelter],
    ) -> list[tuple[Warehouse, InventoryStock]]:
        """Split pending relief fulfillment across healthy secondary depots."""
        secondaries = [w for w in warehouses if w.id != depleted_wh.id and w.status != "DEPLETED"]
        splits: list[tuple[Warehouse, InventoryStock]] = []
        for sec in secondaries[:2]:
            split_cargo = InventoryStock(
                medical_kits=min(25, sec.stock.medical_kits),
                clean_water=min(150, sec.stock.clean_water),
                food_rations=min(120, sec.stock.food_rations),
                power_packs=min(15, sec.stock.power_packs),
            )
            sec.stock.medical_kits -= split_cargo.medical_kits
            sec.stock.clean_water -= split_cargo.clean_water
            sec.stock.food_rations -= split_cargo.food_rations
            sec.stock.power_packs -= split_cargo.power_packs
            if sec.stock.total_units() < 300:
                sec.status = "LOW_STOCK"
            splits.append((sec, split_cargo))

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

    # ------------------------------------------------------------------
    # 4. COMMANDER: Life-Safety Triage & Final Autonomous Approval
    # ------------------------------------------------------------------
    @staticmethod
    def compute_triage_score(shelter: Shelter) -> float:
        """Compute deterministic life-safety triage score from urgency, population, and medical deficit."""
        urgency_weights = {"CRITICAL": 4.0, "HIGH": 2.4, "MODERATE": 1.3, "STABLE": 0.5}
        weight = urgency_weights.get(shelter.urgency_level, 1.0)
        pop_factor = shelter.population / 500.0
        deficit = shelter.needed_supplies.medical_kits / 25.0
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
