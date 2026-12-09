from __future__ import annotations

from dataclasses import dataclass
from typing import Final

EARTH_RADIUS_KM: Final[float] = 6371.0
METERS_PER_DEGREE: Final[float] = 111_320.0
HYDERABAD_CENTER_LAT: Final[float] = 17.385
DEFAULT_AMBIENT_TEMP_C: Final[float] = 29.4
NO_HAZARD_CLEARANCE_M: Final[float] = 9999.0
DEFAULT_SIMULATION_TICK_INTERVAL_SEC: Final[float] = 1.0
WEATHER_CACHE_TTL_SEC: Final[float] = 60.0
FLOOD_BUFFER_M: Final[float] = 180.0
FLOOD_BUFFER_KM: Final[float] = FLOOD_BUFFER_M / 1000.0
COLD_CHAIN_MIN_INTEGRITY_PCT: Final[float] = 85.0
COLD_CHAIN_MIN_INTEGRITY: Final[float] = COLD_CHAIN_MIN_INTEGRITY_PCT
TRUCK_SPEEDS_KMPH: Final[tuple[float, float, float]] = (46.0, 50.0, 48.0)
CONVOY_SPEED_KMPH: Final[float] = TRUCK_SPEEDS_KMPH[1]
VAN_SPEEDS_KMPH: Final[tuple[float, float]] = (62.0, 64.0)
DRONE_SPEED_KMPH: Final[float] = 92.0
TRIAGE_URGENCY_WEIGHTS: Final[dict[str, float]] = {
    "CRITICAL": 4.0,
    "HIGH": 2.4,
    "MODERATE": 1.3,
    "STABLE": 0.5,
}


@dataclass(frozen=True)
class SimulationConfig:
    """Typed thresholds and physical constants for simulation behavior."""

    weather_cache_ttl_sec: float = WEATHER_CACHE_TTL_SEC
    flood_buffer_m: float = FLOOD_BUFFER_M
    cold_chain_min_integrity_pct: float = COLD_CHAIN_MIN_INTEGRITY_PCT
    cold_chain_max_eta_min: float = 11.0
    fuel_reserve_min_pct: float = 20.0
    minimum_ground_speed_kmph: float = 25.0
    minimum_drone_eta_min: float = 1.8
    minimum_reroute_eta_min: float = 3.0
    min_hazard_clearance_m: float = 450.0
    cold_chain_guard_medical_kits: int = 25
    hazard_expansion_interval_ticks: int = 5
    max_hazard_radius_m: int = 4500
    minimum_hazard_expansion_step_m: int = 3
    cold_chain_ambient_reference_c: float = 26.0
    cold_chain_ambient_factor_per_c: float = 0.06
    minimum_projected_cold_chain_pct: float = 30.0
    drone_cold_chain_decay_pct_per_min: float = 0.45
    ground_cold_chain_decay_pct_per_min: float = 1.45
    express_speed_cap_kmph: float = 72.0
    express_speed_multiplier: float = 1.35
    express_eta_floor_min: float = 4.0
    drone_revision_cold_chain_floor_pct: float = 92.0
    express_revision_cold_chain_floor_pct: float = 86.0
    express_revision_cold_chain_bonus_pct: float = 10.5
    express_drone_power_packs: int = 5
    low_stock_threshold_units: int = 300
    sos_min_stock_medical_kits: int = 15
    sos_medical_kits_reserve: int = 35
    sos_clean_water_reserve: int = 120
    sos_food_rations_reserve: int = 80
    sos_power_packs_reserve: int = 15
    depletion_split_count: int = 2
    depletion_medical_kits_reserve: int = 25
    depletion_clean_water_reserve: int = 150
    depletion_food_rations_reserve: int = 120
    depletion_power_packs_reserve: int = 15
    visual_time_acceleration: float = 6.0
    weather_refresh_interval_ticks: int = 60
    minimum_tick_vehicle_speed_kmph: float = 20.0
    fuel_depletion_floor_pct: float = 12.0
    drone_fuel_drain_pct_per_tick: float = 0.08
    ground_fuel_drain_pct_per_tick: float = 0.03
    cold_chain_tick_reference_c: float = 25.0
    cold_chain_tick_ambient_floor: float = 0.7
    cold_chain_tick_ambient_factor_per_c: float = 0.08
    drone_cold_chain_decay_pct_per_tick: float = 0.04
    ground_cold_chain_decay_pct_per_tick: float = 0.09
    rerouted_cold_chain_delay_factor: float = 1.45
    cold_chain_integrity_floor_pct: float = 40.0
    delivery_segment_tolerance_km: float = 0.05
    delivery_completion_tolerance_km: float = 0.15
    minimum_delivery_sos_medical_kits: int = 10
    hazard_expansion_base_rate_m_per_min: float = 18.0
    hazard_expansion_precip_factor: float = 12.0
    injected_hazard_base_rate_m_per_min: float = 22.0
    injected_hazard_precip_factor: float = 14.0
    default_hazard_radius_m: int = 2400
    custom_hazard_radius_m: int = 2200
    minimum_warehouse_mission_stock_units: int = 200
    nearby_shelter_match_radius_km: float = 1.2
    bid_fuel_score_weight: float = 0.4
    bid_eta_score_ceiling: float = 50.0
    bid_eta_penalty_per_min: float = 2.2
    bid_hazard_risk_penalty: float = 25.0
    bid_drone_bonus: float = 15.0
    bid_idle_bonus: float = 10.0
    triage_default_urgency_weight: float = 1.0
    triage_population_divisor: float = 500.0
    triage_medical_deficit_divisor: float = 25.0


SIMULATION_CONFIG: Final[SimulationConfig] = SimulationConfig()
