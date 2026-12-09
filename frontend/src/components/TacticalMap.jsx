import React, { useMemo } from "react";
import L from "leaflet";
import {
  Circle,
  MapContainer,
  Marker,
  Polyline,
  Popup,
  TileLayer,
  useMapEvents,
} from "react-leaflet";

const HYDERABAD_CENTER = [17.385, 78.4867];
const MAP_CONTAINER_STYLE = { height: "100%", width: "100%", minHeight: "460px" };

function makeWarehouseIcon(status) {
  const isDepleted = status === "DEPLETED";
  const borderColor = isDepleted ? "#F43F5E" : "#3B82F6";
  const bg = isDepleted ? "rgba(244,63,94,0.22)" : "rgba(59,130,246,0.25)";

  return L.divIcon({
    className: "",
    iconSize: [30, 30],
    iconAnchor: [15, 15],
    html: `
      <div style="width:30px;height:30px;border-radius:8px;background:${bg};border:2px solid ${borderColor};display:flex;align-items:center;justify-content:center;box-shadow:0 0 14px ${borderColor}66;">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="${borderColor}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M22 8.35V20a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V8.35A2 2 0 0 1 3.26 6.5l8-3.2a2 2 0 0 1 1.48 0l8 3.2A2 2 0 0 1 22 8.35Z"/>
          <path d="M6 18h12"/><path d="M6 14h12"/>
        </svg>
      </div>
    `,
  });
}

function makeShelterIcon(sosActive, urgency) {
  const isSos = sosActive || urgency === "CRITICAL";
  const color = isSos ? "#F43F5E" : "#10B981";
  const bg = isSos ? "rgba(244,63,94,0.28)" : "rgba(16,185,129,0.22)";

  return L.divIcon({
    className: "",
    iconSize: [34, 34],
    iconAnchor: [17, 17],
    html: `
      <div style="position:relative;width:34px;height:34px;display:flex;align-items:center;justify-content:center;">
        ${
          isSos
            ? `<div class="sos-pulse-ring" style="position:absolute;inset:-4px;border-radius:9999px;border:2px solid #F43F5E;background:rgba(244,63,94,0.18);"></div>`
            : ""
        }
        <div style="position:relative;width:28px;height:28px;border-radius:9999px;background:${bg};border:2px solid ${color};display:flex;align-items:center;justify-content:center;box-shadow:0 0 14px ${color}77;">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="${color}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">
            <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10"/>
            ${isSos ? '<path d="M12 8v4"/><path d="M12 16h.01"/>' : '<path d="m9 12 2 2 4-4"/>'}
          </svg>
        </div>
      </div>
    `,
  });
}

function makeVehicleIcon(vehicle) {
  const isDrone = vehicle.vehicle_type === "MEDICAL_DRONE";
  const isRerouting = vehicle.status === "REROUTING";
  const isIdle = vehicle.status === "IDLE";
  const color = isDrone ? "#FBBF24" : isRerouting ? "#F59E0B" : isIdle ? "#64748B" : "#22D3EE";
  const bg = isDrone
    ? "rgba(251,191,36,0.25)"
    : isRerouting
    ? "rgba(245,158,11,0.25)"
    : "rgba(15,23,42,0.92)";

  const svg = isDrone
    ? `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="${color}" stroke-width="2.2"><path d="M12 2v20M2 12h20M6 6l12 12M18 6 6 12"/></svg>`
    : `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="${color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 18V6a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2v11a1 1 0 0 0 1 1h2"/><path d="M15 18H9"/><path d="M19 18h2a1 1 0 0 0 1-1v-3.65a1 1 0 0 0-.22-.624l-3.48-4.35A1 1 0 0 0 17.52 8H14"/><circle cx="17" cy="18" r="2"/><circle cx="7" cy="18" r="2"/></svg>`;

  return L.divIcon({
    className: "",
    iconSize: [74, 34],
    iconAnchor: [16, 16],
    html: `
      <div style="display:flex;align-items:center;gap:4px;">
        <div style="width:28px;height:28px;border-radius:9999px;background:${bg};border:2px solid ${color};display:flex;align-items:center;justify-content:center;box-shadow:0 0 14px ${color}80;">
          ${svg}
        </div>
        <span style="font-family:'JetBrains Mono',monospace;font-size:10px;font-weight:700;color:${color};background:rgba(9,13,22,0.88);border:1px solid ${color}55;padding:1px 5px;border-radius:4px;white-space:nowrap;">
          ${vehicle.callsign}
        </span>
      </div>
    `,
  });
}

function makeGhostCollisionIcon(callsign) {
  return L.divIcon({
    className: "",
    iconSize: [145, 28],
    iconAnchor: [12, 14],
    html: `
      <div style="display:flex;align-items:center;gap:4px;">
        <div style="width:22px;height:22px;border-radius:9999px;background:rgba(15,23,42,0.92);border:2px solid #F87171;display:flex;align-items:center;justify-content:center;box-shadow:0 0 10px rgba(248,113,113,0.65);">
          <span style="color:#F87171;font-family:'JetBrains Mono',monospace;font-size:12px;font-weight:700;">✕</span>
        </div>
        <span style="font-family:'JetBrains Mono',monospace;font-size:9px;font-weight:700;color:#FCA5A5;background:rgba(15,23,42,0.9);border:1px solid rgba(248,113,113,0.55);padding:1px 5px;border-radius:4px;white-space:nowrap;">
          STATIC: ${callsign} STRANDED
        </span>
      </div>
    `,
  });
}

const MapDropHandler = React.memo(function MapDropHandler({ dropMode, onDropHazard }) {
  const handleMapClick = React.useCallback(
    (event) => {
      if (!dropMode || !onDropHazard) return;
      onDropHazard(event.latlng.lat, event.latlng.lng);
    },
    [dropMode, onDropHazard]
  );

  useMapEvents({
    click: handleMapClick,
  });
  return null;
});

function TacticalMap({
  warehouses = [],
  shelters = [],
  vehicles = [],
  hazards = [],
  ghostRoutes = [],
  dropMode = false,
  onDropHazard,
}) {
  const activeHazards = useMemo(() => hazards.filter((h) => h.active), [hazards]);
  const activeRoutes = useMemo(
    () =>
      vehicles
        .filter((v) => v.status !== "IDLE" && v.route && v.route.length >= 2)
        .map((v) => {
          const positions = [
            [v.location.lat, v.location.lng],
            ...v.route.slice(v.route_index + 1).map((pt) => [pt.lat, pt.lng]),
          ];
          const isDrone = v.vehicle_type === "MEDICAL_DRONE";
          return {
            id: v.id,
            positions,
            color: isDrone ? "#FBBF24" : v.rerouted ? "#F59E0B" : "#22D3EE",
            weight: isDrone ? 2.5 : 3,
            dashArray: isDrone ? "6 6" : v.rerouted ? "8 5" : undefined,
          };
        })
        .filter((route) => route.positions.length >= 2),
    [vehicles]
  );

  // Icon keys include visual inputs only, avoiding Leaflet icon rebuilds on telemetry-only updates.
  const warehouseIconKey = warehouses
    .map((warehouse) => `${warehouse.id}:${warehouse.status}`)
    .join("|");
  const warehouseIcons = useMemo(() => {
    const map = {};
    for (const w of warehouses) map[w.id] = makeWarehouseIcon(w.status);
    return map;
  }, [warehouseIconKey]);

  const shelterIconKey = shelters
    .map((shelter) => `${shelter.id}:${shelter.sos_active}:${shelter.urgency_level}`)
    .join("|");
  const shelterIcons = useMemo(() => {
    const map = {};
    for (const s of shelters) map[s.id] = makeShelterIcon(s.sos_active, s.urgency_level);
    return map;
  }, [shelterIconKey]);

  // Key vehicle icons only on callsign/type/status so 1s coordinate ticks glide smoothly
  const vehicleIconKey = vehicles
    .map((v) => `${v.id}:${v.callsign}:${v.vehicle_type}:${v.status}`)
    .join("|");

  const vehicleIcons = useMemo(() => {
    const map = {};
    for (const v of vehicles) map[v.id] = makeVehicleIcon(v);
    return map;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [vehicleIconKey]);

  const ghostIconKey = ghostRoutes
    .map((ghost) => `${ghost.id}:${ghost.vehicle_callsign}`)
    .join("|");
  const ghostIcons = useMemo(() => {
    const map = {};
    for (const g of ghostRoutes) map[g.id] = makeGhostCollisionIcon(g.vehicle_callsign);
    return map;
  }, [ghostIconKey]);

  return (
    <section
      aria-label="Interactive Hyderabad Tactical Map"
      className={`glass-panel rounded-xl overflow-hidden relative h-full min-h-[420px] border transition-colors ${
        dropMode ? "border-cyan-400/70 shadow-[0_0_25px_rgba(34,211,238,0.18)]" : "border-cyan-500/20"
      }`}
    >
      {dropMode && (
        <div className="pointer-events-none absolute top-3 left-1/2 -translate-x-1/2 z-[450] rounded-full bg-cyan-950/90 border border-cyan-400/70 px-3.5 py-1 text-[11px] font-mono font-semibold text-cyan-200 shadow-[0_0_20px_rgba(34,211,238,0.35)] flex items-center gap-2 whitespace-nowrap">
          <span className="h-2 w-2 rounded-full bg-cyan-400 animate-ping" />
          DROP MODE ARMED — CLICK MAP TO SPAWN FLOOD ZONE
        </div>
      )}

      <MapContainer
        center={HYDERABAD_CENTER}
        zoom={11}
        scrollWheelZoom={true}
        style={MAP_CONTAINER_STYLE}
        className={`h-full w-full z-0 ${dropMode ? "drop-mode-active" : ""}`}
      >
        <MapDropHandler dropMode={dropMode} onDropHazard={onDropHazard} />
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />

        {/* Pulsing Hazard / Flood Zones */}
        {activeHazards.map((h) => (
            <Circle
              key={h.id}
              center={[h.center.lat, h.center.lng]}
              radius={h.radius_m}
              pathOptions={{
                color: h.severity === "CRITICAL" ? "#EF4444" : "#F59E0B",
                fillColor: h.severity === "CRITICAL" ? "#EF4444" : "#F59E0B",
                weight: 2,
                className: "hazard-circle-pulse",
              }}
            >
              <Popup>
                <div className="text-xs space-y-1 min-w-[180px]">
                  <div className="font-mono font-bold text-rose-400">{h.name}</div>
                  <div className="text-slate-300">
                    Type: <span className="font-mono">{h.hazard_type}</span>
                  </div>
                  <div className="text-slate-300">
                    Severity: <span className="font-mono text-rose-300">{h.severity}</span>
                  </div>
                  <div className="text-slate-300">
                    Radius: <span className="font-mono">{h.radius_m}m</span>
                    {h.expansion_rate_m_per_min > 0 && (
                      <span className="text-amber-300"> (+{h.expansion_rate_m_per_min}m/min)</span>
                    )}
                  </div>
                  <div className="text-slate-400 text-[11px]">{h.affected_corridor}</div>
                </div>
              </Popup>
            </Circle>
          ))}

        {/* Counterfactual Static Baseline Ghost Routes */}
        {ghostRoutes.map((g) => (
          <React.Fragment key={g.id}>
            {g.route && g.route.length >= 2 && (
              <Polyline
                positions={g.route.map((pt) => [pt.lat, pt.lng])}
                pathOptions={{
                  color: "#94A3B8",
                  weight: 2,
                  opacity: 0.65,
                  dashArray: "4 8",
                }}
              />
            )}
            <Marker
              position={[g.collision_point.lat, g.collision_point.lng]}
              icon={ghostIcons[g.id]}
            >
              <Popup>
                <div className="text-xs space-y-1 min-w-[200px]">
                  <div className="font-mono font-bold text-rose-400">{g.label}</div>
                  <div className="text-slate-300 text-[11px]">
                    Counterfactual static routing fails to adapt to {g.hazard_id}, stranding{" "}
                    <span className="font-mono">{g.vehicle_callsign}</span> inside the flood polygon.
                  </div>
                </div>
              </Popup>
            </Marker>
          </React.Fragment>
        ))}

        {/* Active Delivery Polylines */}
        {activeRoutes.map((route) => (
          <Polyline
            key={`route-${route.id}`}
            positions={route.positions}
            pathOptions={{
              color: route.color,
              weight: route.weight,
              opacity: 0.85,
              dashArray: route.dashArray,
            }}
          />
        ))}

        {/* Warehouse Markers */}
        {warehouses.map((w) => (
          <Marker
            key={w.id}
            position={[w.location.lat, w.location.lng]}
            icon={warehouseIcons[w.id]}
          >
            <Popup>
              <div className="text-xs space-y-1.5 min-w-[200px]">
                <div className="font-bold text-blue-300">{w.name}</div>
                <div className="font-mono text-[11px] text-slate-400">
                  {w.code} • {w.status}
                </div>
                <div className="grid grid-cols-2 gap-1 pt-1 font-mono text-[11px]">
                  <div>Med Kits: {w.stock.medical_kits}</div>
                  <div>Water: {w.stock.clean_water}</div>
                  <div>Rations: {w.stock.food_rations}</div>
                  <div>Power: {w.stock.power_packs}</div>
                </div>
              </div>
            </Popup>
          </Marker>
        ))}

        {/* Shelter Markers */}
        {shelters.map((s) => (
          <Marker
            key={s.id}
            position={[s.location.lat, s.location.lng]}
            icon={shelterIcons[s.id]}
          >
            <Popup>
              <div className="text-xs space-y-1.5 min-w-[210px]">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-emerald-300">{s.name}</span>
                  {s.sos_active && (
                    <span className="px-1.5 py-0.5 rounded bg-rose-500/25 text-rose-300 font-mono text-[10px]">
                      SOS
                    </span>
                  )}
                </div>
                <div className="text-slate-300">
                  Population: <span className="font-mono">{s.population.toLocaleString()}</span> •{" "}
                  <span className="font-mono text-amber-300">{s.urgency_level}</span>
                </div>
                <div className="text-slate-400 text-[11px] font-mono">
                  Needed Med Kits: {s.needed_supplies.medical_kits} | Water:{" "}
                  {s.needed_supplies.clean_water}
                </div>
                <div className="text-emerald-300 text-[11px] font-mono">
                  Delivered: {s.received_units} units
                </div>
              </div>
            </Popup>
          </Marker>
        ))}

        {/* Live Animated Fleet Vehicles */}
        {vehicles.map((v) => (
          <Marker
            key={v.id}
            position={[v.location.lat, v.location.lng]}
            icon={vehicleIcons[v.id]}
          >
            <Popup>
              <div className="text-xs space-y-1.5 min-w-[210px]">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-bold text-cyan-300">{v.callsign}</span>
                  <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-200">
                    {v.status}
                  </span>
                </div>
                <div className="text-slate-300 text-[11px]">{v.corridor_label}</div>
                <div className="grid grid-cols-2 gap-1 font-mono text-[11px] text-slate-300">
                  <div>ETA: {v.eta_minutes > 0 ? `${v.eta_minutes}m` : "Standby"}</div>
                  <div>Fuel/Bat: {Math.round(v.fuel_or_battery_pct)}%</div>
                  <div>Med Cargo: {v.cargo.medical_kits}</div>
                  <div>Cold-Chain: {(v.cold_chain_integrity_pct ?? 100).toFixed(0)}%</div>
                </div>
              </div>
            </Popup>
          </Marker>
        ))}
      </MapContainer>

      {/* Floating Map Tactical Legend */}
      <div
        role="region"
        aria-label="Map Legend"
        className="pointer-events-none absolute bottom-3 left-3 z-[400] glass-panel rounded-lg px-3 py-2 text-[10px] font-mono flex flex-wrap items-center gap-3 border border-slate-700/80"
      >
        <LegendItem color="bg-blue-500" label="Depot" />
        <LegendItem color="bg-emerald-500" label="Shelter" />
        <LegendItem color="bg-rose-500 animate-pulse" label="SOS / Hazard" />
        <LegendItem color="bg-cyan-400" label="Ground Fleet" />
        <LegendItem color="bg-amber-400" label="Detour / Drone" />
        <LegendItem color="bg-slate-400" label="Static Ghost" />
      </div>
    </section>
  );
}

export default React.memo(TacticalMap);

const LegendItem = React.memo(function LegendItem({ color, label }) {
  return (
    <div className="flex items-center gap-1.5 text-slate-300">
      <span className={`h-2.5 w-2.5 rounded-full ${color}`} />
      <span>{label}</span>
    </div>
  );
});
