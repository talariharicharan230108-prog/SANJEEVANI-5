# SANJEEVANI-5
[![Deploy SANJEEVANI-5 to Cloud Run](https://github.com/talariharicharan230108-prog/SANJEEVANI-5/actions/workflows/deploy-cloud-run.yml/badge.svg)](https://github.com/talariharicharan230108-prog/SANJEEVANI-5/actions/workflows/deploy-cloud-run.yml)

**Autonomous Emergency Response & Supply Chain Logistics Multi-Agent Swarm**

SANJEEVANI-5 is a real-time, full-stack disaster relief command center centered on the **Hyderabad / Secunderabad, India** metropolitan sector (`17.3850, 78.4867`). Five collaborative AI agents—**SENTINEL**, **QUARTERMASTER**, **PATHFINDER**, **CRITIC**, and **COMMANDER**—communicate over an asynchronous event bus with an adversarial Reflexion debate loop (`Propose → Veto → Revise → Ratify`) and stream live reasoning and telemetry over WebSockets to a dark-mode Mission Control Leaflet interface.

---

## 1. Problem Statement Traceability Matrix

| Prompt Requirement | Module / File | Class / Function | Implemented Behavior |
| :--- | :--- | :--- | :--- |
| **Monitor weather conditions & disaster hazards** | `backend/agents/swarm.py`<br>`backend/weather_service.py`<br>`backend/simulation.py` | `SwarmOrchestrator.sentinel_evaluate_flash_flood`<br>`fetch_hyderabad_weather`<br>`SimulationManager._spawn_hazard_and_react` | Ingests live Open-Meteo telemetry, drives precipitation-based flood expansion, creates geofenced `Hazard` polygons, and emits `HAZARD_DETECTED`. |
| **Track vehicle locations, fuel/battery & cold-chain state** | `backend/simulation.py`<br>`backend/seed_data.py` | `SimulationManager.tick_once`<br>`build_initial_vehicles` | Advances 6 fleet units (`Truck-01..03`, `Van-01..02`, `Drone-01`) every 1s along polylines, updating GPS coordinates, ETA, fuel/battery, and ambient cold-chain thermal decay. |
| **Identify available supplies & manage depot stock** | `backend/agents/swarm.py`<br>`backend/seed_data.py` | `SwarmOrchestrator.quartermaster_handle_sos`<br>`SwarmOrchestrator.quartermaster_handle_depletion` | Tracks itemized stock (`medical_kits`, `clean_water`, `food_rations`, `power_packs`) across 3 depots and splits orders when a hub depletes. |
| **Determine safe delivery routes & airborne fallback** | `backend/agents/swarm.py` | `route_intersects_hazard`<br>`SwarmOrchestrator.compute_safe_ground_route`<br>`SwarmOrchestrator.evaluate_contract_net_bids`<br>`SwarmOrchestrator.dispatch_drone` | Performs point-to-segment flood checks, runs Contract-Net bidding, plots Outer Ring Road detours, and launches `Drone-01` airlifts. |
| **Adversarial safety & cold-chain audit (Reflexion)** | `backend/agents/swarm.py`<br>`backend/simulation.py` | `SwarmOrchestrator.critic_audit_proposal`<br>`GhostRoute` | `[CRITIC]` audits flood clearance, fuel >20%, and insulin cold-chain >85%, issuing `[VETO]` to trigger revision; tracks counterfactual static `GhostRoute` collisions. |
| **Autonomously coordinate relief orders & audit ledger** | `backend/agents/swarm.py`<br>`backend/simulation.py` | `SwarmOrchestrator.compute_triage_score`<br>`SwarmOrchestrator.commander_authorize_decision`<br>`SimulationManager._append_audit_entry` | Computes life-safety triage scores, ratifies vetted dispatches, and seals every `[COMMANDER]` decision into a SHA-256 hash chain. |
| **Collaborative network of specialized AI agents** | `backend/agents/swarm.py`<br>`backend/gemini_client.py` | `EventBus`, `SwarmOrchestrator`<br>`GeminiReasoningClient.generate_reasoning` | Coordinates 5 distinct agents using `google-genai` structured JSON (`StructuredAgentDecision`, `ParsedNlSos`) with seamless `HYBRID_FALLBACK` resilience. |

---

## 2. System Architecture

```mermaid
graph TD
    UI["Mission Control Frontend<br/>(React + Tailwind + Leaflet OpenStreetMap Dark)"]
    WS["FastAPI WebSocket /ws<br/>& Chaos REST API"]
    SIM["SimulationManager<br/>(1Hz Tick, Cold-Chain Decay, Ghost Routes, SHA-256 Ledger)"]
    BUS["Async EventBus &<br/>SwarmOrchestrator"]

    S["[SENTINEL]<br/>Open-Meteo + Flood Geofencing"]
    Q["[QUARTERMASTER]<br/>Depot Stock & Order Splitting"]
    P["[PATHFINDER]<br/>Haversine Detour & CNET Bidding"]
    CR["[CRITIC]<br/>Cold-Chain & Safety Veto Loop"]
    C["[COMMANDER]<br/>Triage & SHA-256 Approval"]

    LLM["GeminiReasoningClient<br/>(google-genai Structured JSON)"]
    FB["Zero-Crash Hybrid Fallback<br/>(Deterministic Heuristic Engine)"]

    UI <-->|"STATE_UPDATE + AGENT_LOG"| WS
    WS <--> SIM
    SIM <--> BUS
    BUS --> S
    BUS --> Q
    BUS --> P
    P <-->|"Propose / Veto / Revise / Ratify"| CR
    BUS --> C
    S & Q & P & CR & C --> LLM
    LLM -.->|"Timeout > 2.0s / Missing Key / Rate Limit"| FB
```

---

## 3. Autonomous `<3s` Reflexion Rerouting Sequence

```mermaid
sequenceDiagram
    actor Operator as Judge / Chaos Deck
    participant API as FastAPI (/api/chaos/flash-flood)
    participant SENTINEL as [SENTINEL]
    participant PATHFINDER as [PATHFINDER]
    participant CRITIC as [CRITIC]
    participant COMMANDER as [COMMANDER]
    participant WS as WebSocket (/ws) -> Map UI

    Operator->>API: Trigger Flash Flood / Map Drop Hazard
    API->>WS: Record Counterfactual Ghost Static Route (Collision Marker)
    API->>SENTINEL: Spawn Expanding Flood Polygon & Check Intersections
    SENTINEL->>WS: Broadcast AGENT_LOG [HAZARD_DETECTED]
    API->>PATHFINDER: Propose Outer Ring Road Detour
    PATHFINDER->>WS: Broadcast AGENT_LOG [ROUTE_REROUTED]
    PATHFINDER->>CRITIC: Audit Flood Clearance, Fuel >20%, Cold-Chain >85%
    CRITIC->>WS: Broadcast AGENT_LOG [CRITIC_VETO] (Thermal Decay Risk)
    PATHFINDER->>PATHFINDER: Revise -> Split Cold-Chain Med Kits onto Drone-01
    PATHFINDER->>WS: Broadcast AGENT_LOG [PROPOSAL_REVISED]
    CRITIC->>WS: Broadcast AGENT_LOG [CRITIC_RATIFIED]
    API->>COMMANDER: Authorize Ratified Plan & Append SHA-256 Block
    COMMANDER->>WS: Broadcast AGENT_LOG [COMMAND_APPROVED]
    API->>WS: Push Updated STATE_UPDATE (Detour, Drone-01, Ghost Route)
```

---

## 4. Mathematical & Algorithmic Highlights

### 4.1 Point-to-Segment Hazard Intersection (`agents/swarm.py`)
`route_intersects_hazard` projects each remaining route segment $(A, B)$ and hazard center $P$ into a local equirectangular meter frame centered at Hyderabad ($17.385^\circ\text{ N}$), clamps the orthogonal projection parameter $t \in [0, 1]$, and verifies whether the minimum distance is within `hazard.radius_m + 180` meters safety clearance.

### 4.2 Outer Ring Road Bypass & Drone Fallback
When a ground corridor intersects an active hazard, `compute_safe_ground_route` evaluates 1-hop and 2-hop bypass candidate polylines across `ORR_WAYPOINTS` (`ORR_WEST_GACHIBOWLI`, `ORR_NORTH_MEDCHAL`, `ORR_EAST_GHATKESAR`, `ORR_SOUTH_SHAMSHABAD`, `ORR_SE_LB_NAGAR`, `PVNR_EXPRESSWAY`, `HIMAYAT_NAGAR_BYPASS`), ranks hazard-free routes by cumulative `haversine_km`, and selects the shortest safe detour. If all ground paths are blocked (or medical cargo urgency requires immediate relief), `dispatch_drone` launches `Drone-01` along a direct airborne corridor.

### 4.3 Commander Life-Safety Triage Score
`SwarmOrchestrator.compute_triage_score` prioritizes competing shelter SOS demands deterministically:

$$\text{TriageScore} = \text{round}\left(w_{\text{urgency}} \cdot \frac{\text{population}}{500} + \frac{\text{medical\_kits\_needed}}{25},\; 2\right)$$

where $w_{\text{urgency}} \in \{\text{CRITICAL}: 4.0,\; \text{HIGH}: 2.4,\; \text{MODERATE}: 1.3,\; \text{STABLE}: 0.5\}$.

---

## 5. Differentiating Engineering Features

1. **Live Real-World Weather Ingestion (`backend/weather_service.py`):**
   - Fetches real-time Hyderabad temperature, wind speed, precipitation, and WMO condition codes from the **Open-Meteo API** (`fetch_hyderabad_weather`) on startup and every 60 seconds, with silent `FALLBACK_SENSOR` resilience when offline.
   - Feeds live meteorological telemetry into **SENTINEL** and renders a live `HYD METEO` pill in `TopKpiBar.jsx`.
2. **Natural-Language Field Radio / Citizen SOS Ingest (`POST /api/chaos/nl-sos`):**
   - Operators or judges can submit free-form radio reports (e.g., *"Bridge flooded near Begumpet, 250 stranded need insulin & water"*) via the left-sidebar **Field Radio SOS Ingest** panel.
   - `GeminiReasoningClient.parse_nl_sos` extracts `{ location_name, lat, lng, urgency, population_affected, supplies, summary }` using Gemini structured JSON (or Hyderabad landmark/keyword heuristic fallback) and spawns a live SOS marker on the map.
3. **Contract-Net Bidding & Swarm vs. Static Impact Analytics (`evaluate_contract_net_bids`):**
   - `PATHFINDER` runs explicit Contract-Net Protocol utility bidding across available fleet units (scoring ETA, fuel/battery %, drone capability, and flood hazard risk) before `COMMANDER` awards dispatch.
   - Tracks real-time **Response Time Saved**, **Hazards Autonomously Evaded**, and **Negotiation Rounds** against a static dispatch baseline.
4. **SHA-256 Tamper-Evident Decision Audit Ledger (`GET /api/audit/ledger`):**
   - Every `[COMMANDER]` authorization is cryptographically hash-chained (`prev_hash | timestamp | event_type | title | decision_summary | confidence_score` → SHA-256 `decision_hash`) in `SimulationManager._append_audit_entry`.
   - Operators can download the verifiable ledger (`sanjeevani5_audit_ledger.json`) directly from the **Export Audit JSON** button in `SwarmThoughtStream.jsx`.
5. **5th Agent `[CRITIC]` Adversarial Reflexion Loop & Cold-Chain Physics:**
   - Medical deliveries track real-time `cold_chain_integrity_pct` decaying with ambient Open-Meteo temperature and reroute delays, while flood radii expand dynamically with precipitation.
   - `SwarmOrchestrator.critic_audit_proposal` enforces **Propose → Veto → Revise → Ratify**, vetoing high-latency detours that breach 85% cold-chain or 450m flood buffers and forcing `Drone-01` airlift revision.
6. **Live "Ghost Static Baseline" Counterfactual Benchmark (`GhostRoute`):**
   - Whenever a flash flood or custom hazard reroutes an active vehicle, the legacy static route is rendered on the Leaflet map as a dashed grey polyline terminating at a `STATIC: <unit> STRANDED` collision marker.

---

## 6. Zero-Crash Resilience & Hybrid Fallback Mode
`GeminiReasoningClient` (`backend/gemini_client.py`) enforces structured JSON output using `google-genai` (`response_schema=StructuredAgentDecision`) wrapped inside a strict **`2.0s` `asyncio.wait_for` timeout**. If `GEMINI_API_KEY` is absent, invalid, rate-limited, or exceeds 2.0 seconds, execution seamlessly switches to **`HYBRID_FALLBACK`**, producing realistic, telemetry-grounded tactical reasoning with zero demo interruption.

---

## 7. API Endpoints & Automated Tests

### REST & WebSocket Endpoints (`backend/main.py`)
- `GET /health` — Service health and active AI engine mode (`GEMINI_LIVE` / `HYBRID_FALLBACK`)
- `GET /api/state` — Full `SimulationSnapshot` (depots, shelters, fleet, hazards, KPIs, impact, weather, audit ledger)
- `GET /api/audit/ledger` — Full SHA-256 tamper-evident COMMANDER decision ledger
- `POST /api/chaos/flash-flood` — Injects a flash flood ahead of an active truck
- `POST /api/chaos/custom-hazard` — Drops a flood polygon at custom `{ lat, lng }` coordinates
- `POST /api/chaos/critical-sos` — Triggers a critical shelter SOS with Contract-Net bidding & drone dispatch
- `POST /api/chaos/nl-sos` — Parses natural-language Field Radio SOS text and dispatches multi-agent relief
- `POST /api/chaos/deplete-warehouse` — Exhausts a primary depot and triggers secondary order splitting
- `POST /api/chaos/reset` — Restores baseline Hyderabad telemetry
- `WS /ws` — Real-time `STATE_UPDATE` (1Hz) and instant `AGENT_LOG` stream

### One-Click Windows Launch
Double-click **`START_SANJEEVANI.bat`** in the repository root, then open **`http://127.0.0.1:5173`** (or **`http://localhost:5173`**).  
Interactive Swagger API docs are served at **`http://127.0.0.1:8000/docs`**.

### Google Cloud Run Single-Container Deployment (`Dockerfile`)
FastAPI automatically mounts compiled Vite assets (`/assets` and `/`) when `./static` or `../frontend/dist` is present without interfering with `/api/*`, `/ws`, `/health`, or `/docs`:
```bash
gcloud run deploy sanjeevani-5 --source . --region asia-south1 --allow-unauthenticated
```

### Automated Cloud Run Deployment (GitHub Actions)
Pushing to `main` runs `.github/workflows/deploy-cloud-run.yml`, which builds the Dockerfile and deploys the full React + FastAPI application to Cloud Run in `asia-south1`. The workflow also supports manual runs from the GitHub Actions tab.

Configure these repository secrets or variables for Workload Identity Federation:
- `GCP_WORKLOAD_IDENTITY_PROVIDER`
- `GCP_SERVICE_ACCOUNT`

Set the `GCP_PROJECT_ID` repository variable if the project ID cannot be inferred from the configured identity. The Google Cloud project must have Cloud Run, Cloud Build, and Artifact Registry APIs enabled, and the service account must have the permissions required to deploy Cloud Run services from source. After a successful run, the Actions summary shows the live service URL.

### Manual Setup & Pytest Verification (`backend/tests/test_swarm.py`)
Tests verified in `backend/tests/test_swarm.py`:
- `test_hazard_intersection_and_reroute`
- `test_warehouse_depletion_order_split`
- `test_commander_triage_priority`
- `test_hybrid_fallback_resilience`
- `test_nl_sos_parsing_and_dispatch`
- `test_open_meteo_offline_fallback`
- `test_sha256_audit_chain_integrity`
- `test_critic_veto_and_self_correction`
- `test_ghost_baseline_collision_tracking`
- `test_input_validation_constraints`

```bash
# Backend
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
pytest -v tests/test_swarm.py
uvicorn main:app --host 0.0.0.0 --port 8000

# Frontend (second terminal)
cd frontend
npm install
npm run dev
```

See [PITCH_GUIDE.md](PITCH_GUIDE.md) for the 3-minute live demo script and judge Q&A.
