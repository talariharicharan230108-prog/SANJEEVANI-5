from __future__ import annotations

from typing import Any, Literal
from pydantic import AliasChoices, BaseModel, Field

from weather_service import WeatherTelemetry


class Coordinates(BaseModel):
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)


class InventoryStock(BaseModel):
    medical_kits: int = Field(ge=0)
    clean_water: int = Field(ge=0)
    food_rations: int = Field(ge=0)
    power_packs: int = Field(ge=0)

    def total_units(self) -> int:
        return self.medical_kits + self.clean_water + self.food_rations + self.power_packs


class Warehouse(BaseModel):
    id: str
    name: str
    code: str
    location: Coordinates
    stock: InventoryStock
    initial_stock: InventoryStock
    status: Literal["OPERATIONAL", "LOW_STOCK", "DEPLETED"] = "OPERATIONAL"


class Shelter(BaseModel):
    id: str
    name: str
    location: Coordinates
    population: int
    urgency_level: Literal["CRITICAL", "HIGH", "MODERATE", "STABLE"]
    sos_active: bool = False
    needed_supplies: InventoryStock
    received_units: int = 0
    assigned_vehicle_ids: list[str] = Field(default_factory=list)


VehicleType = Literal["HEAVY_TRUCK", "RAPID_VAN", "MEDICAL_DRONE"]
VehicleStatus = Literal["EN_ROUTE", "REROUTING", "IDLE", "DELIVERING", "RETURNING"]


class Vehicle(BaseModel):
    id: str
    callsign: str
    vehicle_type: VehicleType
    location: Coordinates
    fuel_or_battery_pct: float = Field(ge=0.0, le=100.0)
    speed_kmh: float
    status: VehicleStatus
    origin_warehouse_id: str | None = None
    target_shelter_id: str | None = None
    cargo: InventoryStock
    route: list[Coordinates] = Field(default_factory=list)
    route_index: int = 0
    eta_minutes: float = 0.0
    distance_remaining_km: float = 0.0
    rerouted: bool = False
    corridor_label: str = "Direct Corridor"
    cold_chain_integrity_pct: float = Field(default=100.0, ge=0.0, le=100.0)


HazardSeverity = Literal["CRITICAL", "HIGH", "MODERATE"]


class Hazard(BaseModel):
    id: str
    name: str
    hazard_type: Literal["FLASH_FLOOD", "ROADBLOCK", "STORM_SURGE"]
    center: Coordinates
    radius_m: int = Field(ge=100, le=50000)
    severity: HazardSeverity
    affected_corridor: str
    active: bool = True
    created_at: str
    expansion_rate_m_per_min: float = 0.0


AgentRole = Literal["SENTINEL", "QUARTERMASTER", "PATHFINDER", "CRITIC", "COMMANDER"]


class AgentMessage(BaseModel):
    id: str
    timestamp: str
    agent: AgentRole
    title: str
    message: str
    event_type: str
    ai_mode: Literal["GEMINI_LIVE", "HYBRID_FALLBACK"] = "HYBRID_FALLBACK"
    metadata: dict[str, Any] = Field(default_factory=dict)


class KpiMetrics(BaseModel):
    active_missions: int
    supplies_delivered_units: int
    active_hazards: int
    avg_response_time_min: float
    system_status: str = "SWARM AUTONOMOUS: ONLINE"
    ai_engine_mode: Literal["GEMINI_LIVE", "HYBRID_FALLBACK"] = "HYBRID_FALLBACK"


class CustomHazardRequest(BaseModel):
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)


class NlSosRequest(BaseModel):
    text: str = Field(
        min_length=3,
        max_length=500,
        pattern=r".*\S.*",
        validation_alias=AliasChoices("text", "message"),
    )


class ParsedNlSos(BaseModel):
    """Structured extraction schema for natural-language Field Radio SOS reports."""

    location_name: str = Field(min_length=2, max_length=120)
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    urgency: Literal["CRITICAL", "HIGH", "MODERATE"]
    population_affected: int = Field(ge=10, le=10000)
    medical_kits: int = Field(ge=0, le=200)
    clean_water: int = Field(ge=0, le=1000)
    food_rations: int = Field(ge=0, le=1000)
    power_packs: int = Field(ge=0, le=200)
    summary: str


class ImpactMetrics(BaseModel):
    """Real-time comparative impact metrics vs. a static dispatch baseline."""

    response_time_saved_min: float = 0.0
    hazards_evaded: int = 0
    negotiation_rounds: int = 0


class AuditLedgerEntry(BaseModel):
    """Cryptographically hash-chained record of an autonomous COMMANDER decision."""

    index: int
    timestamp: str
    agent: AgentRole
    event_type: str
    title: str
    decision_summary: str
    confidence_score: float
    prev_hash: str
    decision_hash: str


class GhostRoute(BaseModel):
    """Counterfactual unadapted static-dispatch route shown colliding with a hazard."""

    id: str
    vehicle_callsign: str
    route: list[Coordinates]
    collision_point: Coordinates
    hazard_id: str
    label: str = "STATIC DISPATCH: STRANDED IN HAZARD"


class SimulationSnapshot(BaseModel):
    warehouses: list[Warehouse]
    shelters: list[Shelter]
    vehicles: list[Vehicle]
    hazards: list[Hazard]
    ghost_routes: list[GhostRoute] = Field(default_factory=list)
    kpis: KpiMetrics
    impact: ImpactMetrics
    weather: WeatherTelemetry
    audit_ledger: list[AuditLedgerEntry]
    recent_logs: list[AgentMessage]
    tick_count: int
