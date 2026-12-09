# SANJEEVANI-5 — 3-Minute Hackathon Pitch Guide

## Pre-Pitch Checklist (Before Judges Arrive)
1. Double-click **`START_SANJEEVANI.bat`** (opens Backend on `:8000`, Frontend on `:5173`, and launches `http://localhost:5173`).
2. Confirm the top-right status pill reads **`SWARM AUTONOMOUS: ONLINE`** (emerald pulse).
3. Click **`Reset Simulation`** if you ran a rehearsal so the Hyderabad map starts clean with 4 moving convoys, 3 operational depots, and 4 shelters.

---

## 3-Minute Pitch Script

### 0:00 – 0:30 | The Problem & Hook
> "When a flash flood hits a dense metro like Hyderabad, relief logistics fail in the first 30 minutes—not from lack of supplies, but because static dispatch spreadsheets can't react when highways flood, depots run dry, and shelters spike into critical SOS simultaneously.  
> **SANJEEVANI-5** is an autonomous, 5-agent disaster logistics command center that detects hazards, reroutes convoys, audits cold-chain safety, splits depot inventory, and dispatches medical drones in real time—without human micromanagement."

### 0:30 – 1:15 | Live Telemetry & Swarm Architecture
*(Click **`Architecture`** in the Top KPI Bar to show the modal while speaking, then close it.)*
> "Under the hood, four specialized AI agents collaborate over an asynchronous event bus and stream their reasoning live over WebSockets:
> 1. **SENTINEL** monitors geofenced flood/hazard zones.
> 2. **QUARTERMASTER** tracks medical kits, water, rations, and power packs across three Hyderabad depots and splits orders when a hub depletes.
> 3. **PATHFINDER** runs geometric route-intersection checks and detours trucks onto Hyderabad's Outer Ring Road—or switches to **Drone-01** if roads are impassable.
> 4. **COMMANDER** resolves competing shelter emergencies using a live life-safety triage score."

### 1:15 – 2:30 | The Live Autonomous Demo
*(Follow the Click Order below—let the 25-second sequence and live map do the talking.)*
> "Let's stress-test the swarm live. Watch the **Swarm Handoff Chain** and **Thought Stream** on the right, and **Truck-02** on the Hyderabad map..."

### 2:30 – 3:00 | Resilience & Close
> "Every decision is powered by **Google Gemini** structured JSON outputs—and backed by a **Zero-Crash Hybrid Fallback** engine with a 2-second timeout so an offline network or API rate limit never drops a mission during a disaster.  
> Autonomous, explainable, and resilient in under 3 seconds. That's **SANJEEVANI-5**."

---

## Exact Live Demo Click Order

1. **Start Clean:** Verify **`SWARM AUTONOMOUS: ONLINE`** in the Top KPI Bar.
2. **Explain Architecture (15s):** Click **`Architecture`** → walk through the 4-agent pipeline → close modal.
3. **Run Auto-Pitch Showcase (25s):** Click **`▶ Run Live Demo Sequence`** in the Top KPI Bar and narrate as it fires automatically:
   - **`t=0s` (Flash Flood):** Hazard circle spawns directly ahead of **Truck-02** → **SENTINEL** alerts → **PATHFINDER** reroutes onto the Outer Ring Road (amber detour polyline) + launches **Drone-01** for urgent medical kits → **COMMANDER** approves.
   - **`t=8s` (Critical SOS):** **Shamshabad Evacuation Center** turns pulsing crimson `SOS` → **QUARTERMASTER** reserves stock → **COMMANDER** computes triage score #1 → **Drone-01** + **Van-02** launch immediately.
   - **`t=16s` (Deplete Warehouse):** **Secunderabad Central Depot** drops to `DEPLETED` → **QUARTERMASTER** splits replenishment across **Gachibowli** and **Uppal** → **PATHFINDER** rebalances outbound staging.
4. **Judge Hands-On Moment:** Click **`Map Drop Mode: Flood Zone`** (left sidebar) → invite a judge to click **anywhere on the Hyderabad map** to drop a custom flood zone and watch **SENTINEL → PATHFINDER → COMMANDER** react immediately.
5. **Reset for Next Judge:** Toggle off Drop Mode and click **`Reset Simulation`**.

---

## Top 5 Judge Q&A Answers tailored to SANJEEVANI-5

1. **Q: How does the routing actually avoid flood zones—is it hardcoded or real geometry?**  
   **A:** It uses real spherical/planar geometry in `backend/agents/swarm.py`. `PATHFINDER` computes point-to-segment minimum distances in meters between each hazard center and every active route polyline segment (`route_intersects_hazard`). When a segment falls inside `radius_m + 180m` safety buffer, it evaluates single- and two-hop Outer Ring Road / PVNR Expressway bypass candidates via Haversine distance (`compute_safe_ground_route`) and picks the shortest hazard-free corridor—or triggers `Drone-01` if all ground routes are blocked.

2. **Q: What happens if your Gemini API key hits a rate limit or loses internet during a disaster?**  
   **A:** `GeminiReasoningClient` (`backend/gemini_client.py`) wraps `google-genai` structured JSON calls (`StructuredAgentDecision`) inside a strict 2.0-second `asyncio.wait_for` timeout. Any timeout, missing key, or API exception seamlessly falls back to our deterministic heuristic reasoning engine (`HYBRID_FALLBACK`), guaranteeing zero crashes and sub-3-second response times.

3. **Q: How does COMMANDER resolve conflicts when two shelters need scarce medical kits at the same time?**  
   **A:** `COMMANDER` computes a deterministic life-safety triage score (`compute_triage_score`: `urgency_weight * (population / 500) + medical_kit_deficit / 25`), ranking `CRITICAL` high-population camps ahead of `MODERATE` queues while `QUARTERMASTER` simultaneously splits remaining inventory across secondary depots.

4. **Q: Why use WebSockets instead of standard REST polling?**  
   **A:** Disaster command centers require instant multi-agent observability. FastAPI broadcasts two real-time frame types over `/ws`: `AGENT_LOG` frames emitted immediately as each agent reasons (driving the 2-second handoff glow in the right sidebar) and 1Hz `STATE_UPDATE` snapshots that glide fleet markers smoothly along polylines.

5. **Q: How would you take this from hackathon prototype to real-world deployment?**  
   **A:** Three direct swap-ins without changing the swarm architecture: replace `seed_data.py` with live OSRM/Google Routes polylines and WMS/NDMA flood feeds for **SENTINEL**, connect **QUARTERMASTER** to hospital/warehouse ERP webhooks, and stream live GPS/MAVLink telemetry into `SimulationManager`.
