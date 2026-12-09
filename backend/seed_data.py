from __future__ import annotations

from datetime import datetime, timezone
from config import (
    DRONE_SPEED_KMPH,
    HYDERABAD_CENTER_LAT,
    TRUCK_SPEEDS_KMPH,
    VAN_SPEEDS_KMPH,
)
from models import (
    AgentMessage,
    Coordinates,
    Hazard,
    InventoryStock,
    Shelter,
    Vehicle,
    Warehouse,
)

# Hyderabad / Secunderabad regional center
HYDERABAD_CENTER = Coordinates(lat=HYDERABAD_CENTER_LAT, lng=78.4867)

# Outer Ring Road & strategic bypass waypoints for dynamic hazard detouring
ORR_WAYPOINTS: dict[str, Coordinates] = {
    "ORR_WEST_GACHIBOWLI": Coordinates(lat=17.4480, lng=78.3200),
    "ORR_NORTH_MEDCHAL": Coordinates(lat=17.5350, lng=78.4550),
    "ORR_EAST_GHATKESAR": Coordinates(lat=17.4450, lng=78.6150),
    "ORR_SOUTH_SHAMSHABAD": Coordinates(lat=17.2650, lng=78.4550),
    "ORR_SE_LB_NAGAR": Coordinates(lat=17.3220, lng=78.5950),
    "PVNR_EXPRESSWAY": Coordinates(lat=17.3500, lng=78.4150),
    "HIMAYAT_NAGAR_BYPASS": Coordinates(lat=17.4050, lng=78.4820),
}


def build_initial_warehouses() -> list[Warehouse]:
    sec_stock = InventoryStock(medical_kits=180, clean_water=1200, food_rations=950, power_packs=140)
    gac_stock = InventoryStock(medical_kits=140, clean_water=900, food_rations=800, power_packs=120)
    upp_stock = InventoryStock(medical_kits=120, clean_water=1100, food_rations=1050, power_packs=100)

    return [
        Warehouse(
            id="WH-SEC",
            name="Secunderabad Central Depot",
            code="SEC-01",
            location=Coordinates(lat=17.4399, lng=78.4983),
            stock=sec_stock.model_copy(),
            initial_stock=sec_stock.model_copy(),
            status="OPERATIONAL",
        ),
        Warehouse(
            id="WH-GAC",
            name="Gachibowli Logistics Hub",
            code="GAC-02",
            location=Coordinates(lat=17.4401, lng=78.3489),
            stock=gac_stock.model_copy(),
            initial_stock=gac_stock.model_copy(),
            status="OPERATIONAL",
        ),
        Warehouse(
            id="WH-UPP",
            name="Uppal Relief Reserve",
            code="UPP-03",
            location=Coordinates(lat=17.4058, lng=78.5591),
            stock=upp_stock.model_copy(),
            initial_stock=upp_stock.model_copy(),
            status="OPERATIONAL",
        ),
    ]


def build_initial_shelters() -> list[Shelter]:
    return [
        Shelter(
            id="SH-CHA",
            name="Charminar Relief Camp",
            location=Coordinates(lat=17.3616, lng=78.4747),
            population=1450,
            urgency_level="HIGH",
            sos_active=False,
            needed_supplies=InventoryStock(medical_kits=45, clean_water=300, food_rations=250, power_packs=30),
            received_units=120,
            assigned_vehicle_ids=["VEH-TRK-01"],
        ),
        Shelter(
            id="SH-KUK",
            name="Kukatpally Community Shelter",
            location=Coordinates(lat=17.4948, lng=78.3996),
            population=980,
            urgency_level="MODERATE",
            sos_active=False,
            needed_supplies=InventoryStock(medical_kits=30, clean_water=220, food_rations=200, power_packs=20),
            received_units=95,
            assigned_vehicle_ids=["VEH-TRK-03", "VEH-VAN-01"],
        ),
        Shelter(
            id="SH-LBN",
            name="LB Nagar Medical Camp",
            location=Coordinates(lat=17.3457, lng=78.5522),
            population=1820,
            urgency_level="HIGH",
            sos_active=False,
            needed_supplies=InventoryStock(medical_kits=60, clean_water=380, food_rations=300, power_packs=40),
            received_units=150,
            assigned_vehicle_ids=["VEH-TRK-02"],
        ),
        Shelter(
            id="SH-SHA",
            name="Shamshabad Evacuation Center",
            location=Coordinates(lat=17.2403, lng=78.4294),
            population=1150,
            urgency_level="MODERATE",
            sos_active=False,
            needed_supplies=InventoryStock(medical_kits=25, clean_water=250, food_rations=220, power_packs=25),
            received_units=80,
            assigned_vehicle_ids=[],
        ),
    ]


def build_initial_vehicles() -> list[Vehicle]:
    return [
        Vehicle(
            id="VEH-TRK-01",
            callsign="Truck-01",
            vehicle_type="HEAVY_TRUCK",
            location=Coordinates(lat=17.4220, lng=78.4880),
            fuel_or_battery_pct=84.0,
            speed_kmh=TRUCK_SPEEDS_KMPH[0],
            status="EN_ROUTE",
            origin_warehouse_id="WH-SEC",
            target_shelter_id="SH-CHA",
            cargo=InventoryStock(medical_kits=35, clean_water=240, food_rations=180, power_packs=20),
            route=[
                Coordinates(lat=17.4399, lng=78.4983),
                Coordinates(lat=17.4220, lng=78.4880),
                Coordinates(lat=17.4030, lng=78.4765),
                Coordinates(lat=17.3820, lng=78.4755),
                Coordinates(lat=17.3616, lng=78.4747),
            ],
            route_index=1,
            eta_minutes=11.5,
            distance_remaining_km=7.4,
            corridor_label="Tank Bund -> Abids -> Charminar",
        ),
        Vehicle(
            id="VEH-TRK-02",
            callsign="Truck-02",
            vehicle_type="HEAVY_TRUCK",
            location=Coordinates(lat=17.4120, lng=78.3950),
            fuel_or_battery_pct=78.0,
            speed_kmh=TRUCK_SPEEDS_KMPH[1],
            status="EN_ROUTE",
            origin_warehouse_id="WH-GAC",
            target_shelter_id="SH-LBN",
            cargo=InventoryStock(medical_kits=50, clean_water=300, food_rations=220, power_packs=30),
            route=[
                Coordinates(lat=17.4401, lng=78.3489),
                Coordinates(lat=17.4120, lng=78.3950),
                Coordinates(lat=17.3890, lng=78.4420),
                Coordinates(lat=17.3680, lng=78.4980),
                Coordinates(lat=17.3457, lng=78.5522),
            ],
            route_index=1,
            eta_minutes=16.0,
            distance_remaining_km=18.2,
            corridor_label="NH-65 Central Corridor -> LB Nagar",
        ),
        Vehicle(
            id="VEH-TRK-03",
            callsign="Truck-03",
            vehicle_type="HEAVY_TRUCK",
            location=Coordinates(lat=17.4350, lng=78.5150),
            fuel_or_battery_pct=89.0,
            speed_kmh=TRUCK_SPEEDS_KMPH[2],
            status="EN_ROUTE",
            origin_warehouse_id="WH-UPP",
            target_shelter_id="SH-KUK",
            cargo=InventoryStock(medical_kits=20, clean_water=180, food_rations=160, power_packs=15),
            route=[
                Coordinates(lat=17.4058, lng=78.5591),
                Coordinates(lat=17.4350, lng=78.5150),
                Coordinates(lat=17.4590, lng=78.4680),
                Coordinates(lat=17.4790, lng=78.4310),
                Coordinates(lat=17.4948, lng=78.3996),
            ],
            route_index=1,
            eta_minutes=14.2,
            distance_remaining_km=14.1,
            corridor_label="Uppal -> Begumpet -> Kukatpally",
        ),
        Vehicle(
            id="VEH-VAN-01",
            callsign="Van-01",
            vehicle_type="RAPID_VAN",
            location=Coordinates(lat=17.4620, lng=78.4580),
            fuel_or_battery_pct=91.0,
            speed_kmh=VAN_SPEEDS_KMPH[0],
            status="EN_ROUTE",
            origin_warehouse_id="WH-SEC",
            target_shelter_id="SH-KUK",
            cargo=InventoryStock(medical_kits=15, clean_water=60, food_rations=40, power_packs=10),
            route=[
                Coordinates(lat=17.4399, lng=78.4983),
                Coordinates(lat=17.4620, lng=78.4580),
                Coordinates(lat=17.4790, lng=78.4270),
                Coordinates(lat=17.4948, lng=78.3996),
            ],
            route_index=1,
            eta_minutes=7.8,
            distance_remaining_km=7.1,
            corridor_label="Bowenpally Rapid Link",
        ),
        Vehicle(
            id="VEH-VAN-02",
            callsign="Van-02",
            vehicle_type="RAPID_VAN",
            location=Coordinates(lat=17.4401, lng=78.3489),
            fuel_or_battery_pct=96.0,
            speed_kmh=VAN_SPEEDS_KMPH[1],
            status="IDLE",
            origin_warehouse_id="WH-GAC",
            target_shelter_id=None,
            cargo=InventoryStock(medical_kits=0, clean_water=0, food_rations=0, power_packs=0),
            route=[],
            route_index=0,
            eta_minutes=0.0,
            distance_remaining_km=0.0,
            corridor_label="Standby @ Gachibowli Hub",
        ),
        Vehicle(
            id="VEH-DRN-01",
            callsign="Drone-01",
            vehicle_type="MEDICAL_DRONE",
            location=Coordinates(lat=17.4399, lng=78.4983),
            fuel_or_battery_pct=98.0,
            speed_kmh=DRONE_SPEED_KMPH,
            status="IDLE",
            origin_warehouse_id="WH-SEC",
            target_shelter_id=None,
            cargo=InventoryStock(medical_kits=0, clean_water=0, food_rations=0, power_packs=0),
            route=[],
            route_index=0,
            eta_minutes=0.0,
            distance_remaining_km=0.0,
            corridor_label="Airborne Standby @ Secunderabad",
        ),
    ]


def build_initial_hazards() -> list[Hazard]:
    now = datetime.now(timezone.utc).strftime("%H:%M:%S")
    return [
        Hazard(
            id="HAZ-00",
            name="Musi River Low-Water Advisory",
            hazard_type="STORM_SURGE",
            center=Coordinates(lat=17.3725, lng=78.5085),
            radius_m=950,
            severity="MODERATE",
            affected_corridor="Chaderghat Causeway",
            active=True,
            created_at=now,
        )
    ]


def build_initial_logs() -> list[AgentMessage]:
    now = datetime.now(timezone.utc).strftime("%H:%M:%S")
    return [
        AgentMessage(
            id="MSG-BOOT-1",
            timestamp=now,
            agent="SENTINEL",
            title="Regional Weather Sweep Complete",
            message="Monitoring Musi River basin advisory (950m radius near Chaderghat). NH-65 and Tank Bund corridors currently passable.",
            event_type="SYSTEM_INIT",
            ai_mode="HYBRID_FALLBACK",
        ),
        AgentMessage(
            id="MSG-BOOT-2",
            timestamp=now,
            agent="QUARTERMASTER",
            title="Regional Inventory Synchronized",
            message="3 Hyderabad depots online (440 Medical Kits, 3,200 Water units, 2,800 Rations). Outbound manifests locked for active fleet.",
            event_type="SYSTEM_INIT",
            ai_mode="HYBRID_FALLBACK",
        ),
        AgentMessage(
            id="MSG-BOOT-3",
            timestamp=now,
            agent="PATHFINDER",
            title="Fleet Telemetry Locked",
            message="4 ground convoys en route across Hyderabad metro; Van-02 (Gachibowli) and Drone-01 (Secunderabad) staged on rapid standby.",
            event_type="SYSTEM_INIT",
            ai_mode="HYBRID_FALLBACK",
        ),
        AgentMessage(
            id="MSG-BOOT-4",
            timestamp=now,
            agent="COMMANDER",
            title="Swarm Autonomous Command Online",
            message="Triage protocols active across 4 emergency shelters (5,400 residents). Ready for autonomous hazard mitigation and dispatch.",
            event_type="SYSTEM_INIT",
            ai_mode="HYBRID_FALLBACK",
        ),
    ]
