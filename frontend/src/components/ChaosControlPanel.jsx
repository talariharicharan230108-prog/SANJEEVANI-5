import React, { useState } from "react";
import {
  AlertOctagon,
  BatteryCharging,
  CloudRain,
  Crosshair,
  Flame,
  Navigation,
  PackageX,
  Radio,
  RotateCcw,
  Send,
  TrendingUp,
  Warehouse,
  Zap,
} from "lucide-react";

const NL_SOS_PRESETS = [
  {
    label: "Begumpet Flood + Insulin",
    text: "Bridge flooded near Begumpet, 250 stranded need insulin & water",
  },
  {
    label: "Banjara Hills Outage",
    text: "Power outage at Banjara Hills clinic, 120 patients need power packs & med kits",
  },
];

const CHAOS_BUTTONS = [
  {
    key: "flash-flood",
    label: "Inject Flash Flood",
    subtitle: "Spawn hazard on active route -> trigger <3s reroute",
    icon: CloudRain,
    style:
      "border-rose-500/40 bg-rose-500/10 hover:bg-rose-500/20 text-rose-200 shadow-[0_0_16px_rgba(244,63,94,0.12)]",
    iconColor: "text-rose-400",
  },
  {
    key: "critical-sos",
    label: "Trigger Critical SOS",
    subtitle: "Escalate shelter emergency -> Commander triage + Drone",
    icon: AlertOctagon,
    style:
      "border-amber-500/40 bg-amber-500/10 hover:bg-amber-500/20 text-amber-200 shadow-[0_0_16px_rgba(245,158,11,0.12)]",
    iconColor: "text-amber-400",
  },
  {
    key: "deplete-warehouse",
    label: "Deplete Warehouse",
    subtitle: "Zero out depot stock -> Quartermaster order split",
    icon: PackageX,
    style:
      "border-orange-500/40 bg-orange-500/10 hover:bg-orange-500/20 text-orange-200",
    iconColor: "text-orange-400",
  },
  {
    key: "reset",
    label: "Reset Simulation",
    subtitle: "Restore Hyderabad seed telemetry & logs",
    icon: RotateCcw,
    style:
      "border-cyan-500/35 bg-cyan-500/10 hover:bg-cyan-500/20 text-cyan-200",
    iconColor: "text-cyan-400",
  },
];

export default function ChaosControlPanel({
  warehouses = [],
  vehicles = [],
  impact,
  pendingAction,
  dropMode = false,
  onToggleDropMode,
  onTriggerChaos,
  onTriggerNlSos,
}) {
  const [radioText, setRadioText] = useState("");

  const handleRadioSubmit = async (e) => {
    e.preventDefault();
    const cleaned = radioText.trim();
    if (!cleaned || !onTriggerNlSos || pendingAction) return;
    const res = await onTriggerNlSos(cleaned);
    if (res) setRadioText("");
  };
  return (
    <aside aria-label="Chaos Controls, Impact Metrics, and Fleet Telemetry" className="flex flex-col gap-3 h-full min-h-0 overflow-y-auto pr-0.5">
      {/* Chaos Control Deck */}
      <section className="glass-panel rounded-xl p-3.5 border border-rose-500/20">
        <div className="flex items-center justify-between mb-2.5">
          <div className="flex items-center gap-2">
            <Flame className="h-4 w-4 text-rose-400" />
            <h2 className="text-xs font-mono font-bold uppercase tracking-wider text-slate-200">
              Chaos Control Deck
            </h2>
          </div>
          <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-rose-500/15 text-rose-300 border border-rose-500/30">
            LIVE DEMO
          </span>
        </div>

        <div className="grid grid-cols-1 gap-2">
          {/* Interactive Click-to-Drop Flood Zone Toggle */}
          <button
            type="button"
            onClick={onToggleDropMode}
            aria-pressed={dropMode}
            aria-label="Toggle Map Drop Mode to click anywhere on the map and spawn a flood zone"
            className={`w-full text-left rounded-lg border px-3 py-2.5 transition-all duration-150 flex items-start gap-2.5 active:scale-[0.99] ${
              dropMode
                ? "border-cyan-400 bg-cyan-500/20 text-cyan-100 shadow-[0_0_20px_rgba(34,211,238,0.28)]"
                : "border-cyan-500/35 bg-slate-900/75 hover:bg-cyan-500/10 text-slate-200"
            }`}
          >
            <Crosshair
              className={`h-4 w-4 mt-0.5 shrink-0 ${
                dropMode ? "text-cyan-300 animate-pulse" : "text-cyan-400"
              }`}
            />
            <div className="min-w-0 flex-1">
              <div className="text-xs font-semibold tracking-wide flex items-center justify-between gap-2">
                <span>Map Drop Mode: Flood Zone</span>
                <span
                  className={`text-[9px] font-mono px-1.5 py-0.5 rounded border ${
                    dropMode
                      ? "bg-cyan-400/25 border-cyan-300/60 text-cyan-100"
                      : "bg-slate-800 border-slate-700 text-slate-400"
                  }`}
                >
                  {dropMode ? "ARMED" : "OFF"}
                </span>
              </div>
              <div className="text-[11px] text-slate-400 leading-snug mt-0.5">
                {dropMode
                  ? "Click anywhere on the map to spawn a flood zone."
                  : "Enable to click map & drop live flood hazards."}
              </div>
            </div>
          </button>

          {CHAOS_BUTTONS.map((btn) => {
            const Icon = btn.icon;
            const isLoading = pendingAction === btn.key;
            return (
              <button
                key={btn.key}
                type="button"
                disabled={Boolean(pendingAction)}
                aria-label={`${btn.label}: ${btn.subtitle}`}
                onClick={() => onTriggerChaos(btn.key)}
                className={`w-full text-left rounded-lg border px-3 py-2.5 transition-all duration-150 flex items-start gap-2.5 disabled:opacity-50 disabled:cursor-wait active:scale-[0.99] ${btn.style}`}
              >
                <Icon className={`h-4 w-4 mt-0.5 shrink-0 ${btn.iconColor} ${isLoading ? "animate-spin" : ""}`} />
                <div className="min-w-0 flex-1">
                  <div className="text-xs font-semibold tracking-wide flex items-center justify-between">
                    <span>{btn.label}</span>
                    {isLoading && (
                      <span className="text-[10px] font-mono uppercase opacity-80">EXEC...</span>
                    )}
                  </div>
                  <div className="text-[11px] text-slate-400 leading-snug mt-0.5">
                    {btn.subtitle}
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      </section>

      {/* Swarm Impact vs. Static Baseline */}
      <section className="glass-panel rounded-xl p-3 border border-emerald-500/25">
        <div className="flex items-center justify-between gap-2 mb-2">
          <div className="flex items-center gap-1.5">
            <TrendingUp className="h-3.5 w-3.5 text-emerald-400" />
            <h2 className="text-[11px] font-mono font-bold uppercase tracking-wider text-slate-200">
              Swarm Impact vs. Static
            </h2>
          </div>
          <span className="text-[9px] font-mono text-emerald-300 bg-emerald-500/15 border border-emerald-500/30 px-1.5 py-0.5 rounded">
            CNET LIVE
          </span>
        </div>
        <div className="grid grid-cols-3 gap-1.5 text-center font-mono">
          <div className="rounded-lg bg-[#0A101D]/90 border border-slate-800 py-1.5 px-1">
            <div className="text-[9px] text-slate-400 uppercase">Time Saved</div>
            <div className="text-xs font-bold text-emerald-300">
              +{(impact?.response_time_saved_min ?? 0).toFixed(1)}m
            </div>
          </div>
          <div className="rounded-lg bg-[#0A101D]/90 border border-slate-800 py-1.5 px-1">
            <div className="text-[9px] text-slate-400 uppercase">Evaded</div>
            <div className="text-xs font-bold text-cyan-300">
              {impact?.hazards_evaded ?? 0}
            </div>
          </div>
          <div className="rounded-lg bg-[#0A101D]/90 border border-slate-800 py-1.5 px-1">
            <div className="text-[9px] text-slate-400 uppercase">CNET Bids</div>
            <div className="text-xs font-bold text-amber-300">
              {impact?.negotiation_rounds ?? 0}
            </div>
          </div>
        </div>
      </section>

      {/* Field Radio / Citizen NL-SOS Ingest */}
      <section className="glass-panel rounded-xl p-3 border border-cyan-500/25">
        <div className="flex items-center gap-2 mb-2">
          <Radio className="h-3.5 w-3.5 text-cyan-400" />
          <h2 className="text-[11px] font-mono font-bold uppercase tracking-wider text-slate-200">
            Field Radio SOS Ingest
          </h2>
        </div>

        <form onSubmit={handleRadioSubmit} className="flex gap-1.5 mb-2">
          <label htmlFor="nl-sos-input" className="sr-only">
            Field Radio SOS Message
          </label>
          <input
            id="nl-sos-input"
            type="text"
            value={radioText}
            onChange={(e) => setRadioText(e.target.value)}
            aria-label="Field Radio SOS message input"
            placeholder="e.g. Flood near Begumpet, need insulin..."
            className="flex-1 min-w-0 rounded-lg bg-[#0A101D] border border-slate-700/90 px-2.5 py-1.5 text-[11px] text-slate-100 placeholder:text-slate-500 focus:outline-none focus:border-cyan-400"
          />
          <button
            type="submit"
            disabled={!radioText.trim() || Boolean(pendingAction)}
            title="Dispatch NL-SOS"
            aria-label="Send Field Radio SOS report to swarm"
            className="shrink-0 rounded-lg bg-cyan-500/20 hover:bg-cyan-500/30 border border-cyan-400/50 px-2.5 py-1.5 text-cyan-200 disabled:opacity-40 transition-colors flex items-center gap-1 text-[11px] font-mono font-semibold"
          >
            <Send className="h-3 w-3" />
          </button>
        </form>

        <div className="flex flex-wrap gap-1.5">
          {NL_SOS_PRESETS.map((preset) => (
            <button
              key={preset.label}
              type="button"
              aria-label={`Fill Field Radio SOS preset: ${preset.text}`}
              onClick={() => setRadioText(preset.text)}
              className="text-[10px] font-mono px-2 py-1 rounded bg-slate-900/90 hover:bg-cyan-500/15 border border-slate-700/80 hover:border-cyan-400/40 text-slate-300 transition-colors"
            >
              {preset.label}
            </button>
          ))}
        </div>
      </section>

      {/* Regional Depot Inventory */}
      <section className="glass-panel rounded-xl p-3.5">
        <div className="flex items-center gap-2 mb-2.5">
          <Warehouse className="h-4 w-4 text-blue-400" />
          <h2 className="text-xs font-mono font-bold uppercase tracking-wider text-slate-200">
            Depot Inventory ({warehouses.length})
          </h2>
        </div>

        <div className="space-y-2.5">
          {warehouses.map((wh) => {
            const totalNow =
              wh.stock.medical_kits +
              wh.stock.clean_water +
              wh.stock.food_rations +
              wh.stock.power_packs;
            const totalInit =
              wh.initial_stock.medical_kits +
              wh.initial_stock.clean_water +
              wh.initial_stock.food_rations +
              wh.initial_stock.power_packs;
            const pct = totalInit > 0 ? Math.round((totalNow / totalInit) * 100) : 0;

            const badgeClass =
              wh.status === "DEPLETED"
                ? "bg-rose-500/20 text-rose-300 border-rose-500/40"
                : wh.status === "LOW_STOCK"
                ? "bg-amber-500/20 text-amber-300 border-amber-500/40"
                : "bg-emerald-500/15 text-emerald-300 border-emerald-500/35";

            return (
              <div
                key={wh.id}
                className="rounded-lg bg-[#0A101D]/85 border border-slate-800/90 p-2.5"
              >
                <div className="flex items-center justify-between gap-2 mb-1.5">
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-slate-100 truncate">
                      {wh.name}
                    </div>
                    <div className="text-[10px] font-mono text-slate-400">{wh.code}</div>
                  </div>
                  <span
                    className={`text-[9px] font-mono px-1.5 py-0.5 rounded border shrink-0 ${badgeClass}`}
                  >
                    {wh.status}
                  </span>
                </div>

                <div className="w-full h-1.5 rounded-full bg-slate-800 overflow-hidden mb-2">
                  <div
                    className={`h-full transition-all duration-300 ${
                      pct === 0 ? "bg-rose-500" : pct < 40 ? "bg-amber-400" : "bg-blue-400"
                    }`}
                    style={{ width: `${pct}%` }}
                  />
                </div>

                <div className="grid grid-cols-4 gap-1 text-[10px] font-mono text-center">
                  <div className="rounded bg-slate-900/90 py-1 px-1">
                    <div className="text-slate-500">MED</div>
                    <div className="text-cyan-300 font-semibold">{wh.stock.medical_kits}</div>
                  </div>
                  <div className="rounded bg-slate-900/90 py-1 px-1">
                    <div className="text-slate-500">H2O</div>
                    <div className="text-blue-300 font-semibold">{wh.stock.clean_water}</div>
                  </div>
                  <div className="rounded bg-slate-900/90 py-1 px-1">
                    <div className="text-slate-500">FOOD</div>
                    <div className="text-emerald-300 font-semibold">{wh.stock.food_rations}</div>
                  </div>
                  <div className="rounded bg-slate-900/90 py-1 px-1">
                    <div className="text-slate-500">PWR</div>
                    <div className="text-amber-300 font-semibold">{wh.stock.power_packs}</div>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* Active Fleet Telemetry */}
      <section className="glass-panel rounded-xl p-3.5">
        <div className="flex items-center gap-2 mb-2.5">
          <Navigation className="h-4 w-4 text-cyan-400" />
          <h2 className="text-xs font-mono font-bold uppercase tracking-wider text-slate-200">
            Fleet Units ({vehicles.length})
          </h2>
        </div>

        <div className="space-y-1.5">
          {vehicles.map((v) => {
            const isDrone = v.vehicle_type === "MEDICAL_DRONE";
            const statusColor =
              v.status === "REROUTING"
                ? "text-amber-300 border-amber-500/40 bg-amber-500/15"
                : v.status === "EN_ROUTE"
                ? "text-cyan-300 border-cyan-500/35 bg-cyan-500/15"
                : "text-slate-400 border-slate-700 bg-slate-800/70";

            return (
              <div
                key={v.id}
                className="rounded-lg bg-[#0A101D]/80 border border-slate-800/80 px-2.5 py-2 flex items-center justify-between gap-2"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    {isDrone && <Zap className="h-3 w-3 text-amber-400 shrink-0" />}
                    <span className="text-xs font-mono font-semibold text-slate-100">
                      {v.callsign}
                    </span>
                    <span className={`text-[9px] font-mono px-1.5 py-0.5 rounded border ${statusColor}`}>
                      {v.status}
                    </span>
                  </div>
                  <div className="text-[10px] text-slate-400 truncate mt-0.5">
                    {v.corridor_label}
                  </div>
                </div>

                <div className="text-right shrink-0 font-mono">
                  <div className="text-[11px] text-cyan-300">
                    {v.eta_minutes > 0 ? `${v.eta_minutes.toFixed(1)}m` : "STBY"}
                  </div>
                  <div className="text-[10px] text-slate-500 flex items-center justify-end gap-1">
                    {v.cargo?.medical_kits > 0 && (
                      <span
                        className={
                          (v.cold_chain_integrity_pct ?? 100) < 85
                            ? "text-rose-400"
                            : "text-fuchsia-300"
                        }
                        title="Cold-Chain Integrity"
                      >
                        {Math.round(v.cold_chain_integrity_pct ?? 100)}%°
                      </span>
                    )}
                    <span className="flex items-center gap-0.5">
                      <BatteryCharging className="h-2.5 w-2.5" />
                      {Math.round(v.fuel_or_battery_pct)}%
                    </span>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </section>
    </aside>
  );
}
