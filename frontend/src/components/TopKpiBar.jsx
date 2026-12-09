import React, { useMemo } from "react";
import {
  AlertTriangle,
  Clock,
  CloudSun,
  Cpu,
  Layers,
  PackageCheck,
  Radio,
  ShieldCheck,
  Square,
  Truck,
} from "lucide-react";

function TopKpiBar({
  kpis,
  weather,
  connected,
  demoRunning = false,
  demoProgress = 0,
  demoStepLabel = "",
  demoElapsedSec = 0,
  onToggleDemo,
  onOpenArchitecture,
}) {
  const activeMissions = kpis?.active_missions ?? 0;
  const delivered = kpis?.supplies_delivered_units ?? 0;
  const activeHazards = kpis?.active_hazards ?? 0;
  const avgResponse = kpis?.avg_response_time_min ?? 0;
  const aiMode = kpis?.ai_engine_mode ?? "HYBRID_FALLBACK";
  const deliveredLabel = useMemo(
    () => `${delivered.toLocaleString()} u`,
    [delivered]
  );
  const avgResponseLabel = useMemo(() => `${avgResponse.toFixed(1)}m`, [avgResponse]);
  const weatherLabel = useMemo(
    () =>
      weather
        ? `${weather.temperature_c}°C • ${weather.wind_speed_kmh}km/h`
        : "29.4°C",
    [weather]
  );

  return (
    <header
      aria-label="SANJEEVANI-5 Mission Control Telemetry"
      className="glass-panel rounded-xl px-4 py-2.5 flex flex-wrap items-center justify-between gap-x-4 gap-y-2.5 border border-cyan-500/20"
    >
      {/* Brand Title */}
      <div className="flex items-center gap-3 shrink-0">
        <div className="h-9 w-9 rounded-lg bg-cyan-500/15 border border-cyan-400/40 flex items-center justify-center shadow-[0_0_20px_rgba(34,211,238,0.2)] shrink-0">
          <ShieldCheck className="h-5 w-5 text-cyan-400" />
        </div>
        <div className="whitespace-nowrap">
          <div className="flex items-center gap-2">
            <h1 className="text-base font-bold tracking-wider text-white font-mono">
              SANJEEVANI-5
            </h1>
            <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-cyan-500/15 text-cyan-300 border border-cyan-500/30">
              HYDERABAD
            </span>
          </div>
          <p className="text-[11px] text-slate-400 tracking-wide hidden 2xl:block">
            Autonomous Emergency Response &amp; Supply Chain Command
          </p>
        </div>
      </div>

      {/* KPI Pills */}
      <div role="region" aria-label="Operational KPIs" className="flex flex-wrap items-center gap-2 shrink-0">
        <KpiCard
          Icon={Truck}
          iconClass="h-4 w-4 text-cyan-400"
          label="Missions"
          value={activeMissions}
          accent="text-cyan-300"
        />
        <KpiCard
          Icon={PackageCheck}
          iconClass="h-4 w-4 text-emerald-400"
          label="Delivered"
          value={deliveredLabel}
          accent="text-emerald-300"
        />
        <KpiCard
          Icon={AlertTriangle}
          iconClass="h-4 w-4 text-rose-400"
          label="Hazards"
          value={activeHazards}
          accent={activeHazards > 1 ? "text-rose-400" : "text-amber-300"}
        />
        <KpiCard
          Icon={Clock}
          iconClass="h-4 w-4 text-amber-400"
          label="Avg ETA"
          value={avgResponseLabel}
          accent="text-amber-300"
        />
      </div>

      {/* Auto-Pitch Demo, Architecture & System Status */}
      <div className="flex flex-wrap items-center gap-2 shrink-0">
        <button
          type="button"
          onClick={onToggleDemo}
          aria-label={demoRunning ? "Stop automated 25-second live demo sequence" : "Run automated 25-second live demo sequence"}
          className={`relative overflow-hidden shrink-0 whitespace-nowrap flex items-center gap-2 px-3 py-1.5 rounded-lg border text-xs font-mono font-semibold transition-all active:scale-[0.99] ${
            demoRunning
              ? "bg-amber-500/15 border-amber-400/60 text-amber-200 shadow-[0_0_18px_rgba(245,158,11,0.22)]"
              : "bg-cyan-500/15 border-cyan-400/50 hover:bg-cyan-500/25 text-cyan-200 shadow-[0_0_16px_rgba(34,211,238,0.18)]"
          }`}
        >
          {demoRunning ? (
            <>
              <Square className="h-3.5 w-3.5 text-amber-300 fill-amber-300/40 shrink-0" />
              <span>
                Stop Demo ({Math.min(25, Math.floor(demoElapsedSec))}s/25s)
              </span>
              {demoStepLabel && (
                <span className="hidden md:inline text-[10px] text-amber-300/90">
                  • {demoStepLabel}
                </span>
              )}
              <span
                className="absolute bottom-0 left-0 h-0.5 bg-amber-400 transition-all duration-200"
                style={{ width: `${Math.min(100, Math.max(0, demoProgress))}%` }}
              />
            </>
          ) : (
            <span>&#9654; Run Live Demo Sequence</span>
          )}
        </button>

        <button
          type="button"
          onClick={onOpenArchitecture}
          aria-label="Open System Architecture overview modal"
          className="shrink-0 whitespace-nowrap flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-slate-700/80 bg-slate-900/80 hover:bg-slate-800/90 hover:border-cyan-400/50 text-xs font-mono font-semibold text-slate-200 transition-colors"
        >
          <Layers className="h-3.5 w-3.5 text-cyan-400 shrink-0" />
          <span>Architecture</span>
        </button>

        <div className="hidden xl:flex shrink-0 whitespace-nowrap items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-slate-900/80 border border-slate-700/70 text-[11px] font-mono">
          <CloudSun className="h-3.5 w-3.5 text-sky-400 shrink-0" />
          <span className="text-sky-300 font-semibold">HYD METEO</span>
          <span className="text-slate-300">
            {weatherLabel}
          </span>
          {weather?.source === "OPEN_METEO_LIVE" && (
            <span className="text-[9px] px-1 py-0.5 rounded bg-sky-500/20 text-sky-300 border border-sky-500/30">
              LIVE
            </span>
          )}
        </div>

        <div className="hidden xl:flex shrink-0 whitespace-nowrap items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-slate-900/80 border border-slate-700/70 text-[11px] font-mono">
          <Cpu className="h-3.5 w-3.5 text-cyan-400 shrink-0" />
          <span className="text-slate-300">
            {aiMode === "GEMINI_LIVE" ? "GEMINI LIVE" : "HYBRID HEURISTIC"}
          </span>
        </div>

        <div
          role="status"
          aria-live="polite"
          aria-label={connected ? "Swarm autonomous system online" : "Reconnecting to swarm backend"}
          className={`shrink-0 whitespace-nowrap flex items-center gap-2 px-3 py-1.5 rounded-lg border text-xs font-mono font-semibold ${
            connected
              ? "bg-emerald-500/10 border-emerald-500/40 text-emerald-300"
              : "bg-amber-500/10 border-amber-500/40 text-amber-300"
          }`}
        >
          <span className="relative flex h-2.5 w-2.5 shrink-0">
            <span
              className={`animate-ping absolute inline-flex h-full w-full rounded-full opacity-75 ${
                connected ? "bg-emerald-400" : "bg-amber-400"
              }`}
            />
            <span
              className={`relative inline-flex rounded-full h-2.5 w-2.5 ${
                connected ? "bg-emerald-400" : "bg-amber-400"
              }`}
            />
          </span>
          <Radio className="h-3.5 w-3.5 shrink-0" />
          <span>{connected ? "SWARM AUTONOMOUS: ONLINE" : "RECONNECTING..."}</span>
        </div>
      </div>
    </header>
  );
}

export default React.memo(TopKpiBar);

const KpiCard = React.memo(function KpiCard({
  Icon,
  iconClass,
  label,
  value,
  accent,
}) {
  return (
    <div className="shrink-0 whitespace-nowrap rounded-lg bg-[#0A101D]/90 border border-slate-800/90 px-2.5 py-1.5 flex items-center gap-2">
      <div className="h-7 w-7 rounded-md bg-slate-900 border border-slate-800 flex items-center justify-center shrink-0">
        <Icon className={iconClass} />
      </div>
      <div>
        <div className="text-[10px] uppercase tracking-wider text-slate-400 leading-none mb-0.5">
          {label}
        </div>
        <div className={`text-sm font-bold font-mono leading-none ${accent}`}>
          {value}
        </div>
      </div>
    </div>
  );
});
