import React, { useEffect } from "react";
import {
  ArrowRight,
  Cpu,
  GitBranch,
  Layers,
  Radar,
  Route,
  Scale,
  ShieldAlert,
  Warehouse,
  X,
  Zap,
} from "lucide-react";

const AGENTS = [
  {
    name: "SENTINEL",
    role: "Hazard & Weather Agent",
    icon: Radar,
    color: "border-rose-500/40 bg-rose-500/10 text-rose-300",
    iconColor: "text-rose-400",
    detail:
      "Ingests live Open-Meteo weather + dynamic flood expansion polygons and emits HAZARD_DETECTED alerts.",
  },
  {
    name: "QUARTERMASTER",
    role: "Inventory & Depot Agent",
    icon: Warehouse,
    color: "border-emerald-500/40 bg-emerald-500/10 text-emerald-300",
    iconColor: "text-emerald-400",
    detail:
      "Matches SOS shelter deficits across 3 Hyderabad depots and splits orders when primary hubs deplete.",
  },
  {
    name: "PATHFINDER",
    role: "Routing & Contract-Net",
    icon: Route,
    color: "border-cyan-500/40 bg-cyan-500/10 text-cyan-300",
    iconColor: "text-cyan-400",
    detail:
      "Runs Contract-Net fleet bidding, Outer Ring Road detouring, and revises plans with Drone-01 airlifts.",
  },
  {
    name: "CRITIC",
    role: "Safety & Cold-Chain Auditor",
    icon: Scale,
    color: "border-fuchsia-500/40 bg-fuchsia-500/10 text-fuchsia-300",
    iconColor: "text-fuchsia-400",
    detail:
      "Adversarially audits flood buffer, fuel >20%, and insulin cold-chain >85%, issuing VETO until revised.",
  },
  {
    name: "COMMANDER",
    role: "Triage & Audit Ledger",
    icon: ShieldAlert,
    color: "border-amber-500/40 bg-amber-500/10 text-amber-300",
    iconColor: "text-amber-400",
    detail:
      "Computes life-safety triage scores, ratifies vetted plans, and seals decisions into a SHA-256 hash chain.",
  },
];

const TECH_PILLARS = [
  {
    title: "5-Agent Reflexion Debate Loop",
    icon: Zap,
    accent: "text-fuchsia-400",
    desc: "PATHFINDER proposals face adversarial CRITIC audit (Propose -> Veto -> Revise -> Ratify) before COMMANDER signs off.",
  },
  {
    title: "Cold-Chain & Ghost Counterfactual",
    icon: GitBranch,
    accent: "text-emerald-400",
    desc: "Ambient-temp insulin decay & precipitation flood expansion paired with live Ghost Static routes showing avoided collisions.",
  },
  {
    title: "Gemini JSON + Hybrid Fallback",
    icon: Cpu,
    accent: "text-amber-400",
    desc: "google-genai Pydantic reasoning + NL Field Radio SOS parsing with a 2.0s timeout and deterministic fallback engine.",
  },
];

export default function ArchitectureModal({ open, onClose }) {
  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-[1000] bg-black/75 backdrop-blur-md flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="arch-modal-title"
        className="glass-panel rounded-2xl max-w-5xl w-full border border-cyan-500/35 p-5 md:p-6 shadow-[0_0_50px_rgba(6,182,212,0.2)] max-h-[90vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-4 pb-4 border-b border-slate-800">
          <div className="flex items-center gap-3">
            <div className="h-10 w-10 rounded-xl bg-cyan-500/15 border border-cyan-400/40 flex items-center justify-center">
              <Layers className="h-5 w-5 text-cyan-300" />
            </div>
            <div>
              <h2
                id="arch-modal-title"
                className="text-base md:text-lg font-mono font-bold text-white tracking-wide"
              >
                SANJEEVANI-5 // 5-AGENT ADVERSARIAL ARCHITECTURE
              </h2>
              <p className="text-xs text-slate-400">
                Autonomous Disaster Logistics, Cold-Chain Safety Audit &amp; Counterfactual Benchmark
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close Architecture Modal"
            className="rounded-lg p-1.5 bg-slate-900/90 border border-slate-700 text-slate-400 hover:text-white hover:border-cyan-400/50 transition-colors"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* 5-Agent Swarm Flow */}
        <div className="mt-5">
          <div className="text-[11px] font-mono uppercase tracking-wider text-cyan-300 mb-3">
            1. Collaborative 5-Agent Reflexion Pipeline
          </div>
          <div className="grid grid-cols-1 md:grid-cols-5 gap-2.5 items-stretch">
            {AGENTS.map((agent, idx) => {
              const Icon = agent.icon;
              return (
                <div key={agent.name} className="relative flex items-stretch gap-1.5">
                  <div
                    className={`flex-1 rounded-xl border p-3 flex flex-col justify-between bg-[#0A101D]/90 ${agent.color}`}
                  >
                    <div>
                      <div className="flex items-center justify-between gap-1 mb-1.5">
                        <span className="text-[11px] font-mono font-bold">[{agent.name}]</span>
                        <Icon className={`h-3.5 w-3.5 shrink-0 ${agent.iconColor}`} />
                      </div>
                      <div className="text-[11px] font-semibold text-slate-200 mb-1">
                        {agent.role}
                      </div>
                      <p className="text-[10.5px] text-slate-400 leading-relaxed">
                        {agent.detail}
                      </p>
                    </div>
                  </div>
                  {idx < AGENTS.length - 1 && (
                    <div className="hidden md:flex items-center justify-center -mr-1.5 z-10">
                      <ArrowRight className="h-3.5 w-3.5 text-cyan-400/80" />
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        {/* Tech Stack Highlights */}
        <div className="mt-5">
          <div className="text-[11px] font-mono uppercase tracking-wider text-cyan-300 mb-3">
            2. Core Real-Time Architecture Highlights
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {TECH_PILLARS.map((pillar) => {
              const Icon = pillar.icon;
              return (
                <div
                  key={pillar.title}
                  className="rounded-xl bg-[#0A101D]/90 border border-slate-800 p-3.5"
                >
                  <div className="flex items-center gap-2 mb-1.5">
                    <Icon className={`h-4 w-4 ${pillar.accent}`} />
                    <h3 className="text-xs font-mono font-bold text-slate-100">
                      {pillar.title}
                    </h3>
                  </div>
                  <p className="text-[11px] text-slate-400 leading-relaxed">
                    {pillar.desc}
                  </p>
                </div>
              );
            })}
          </div>
        </div>

        {/* Footer */}
        <div className="mt-5 pt-3 border-t border-slate-800/80 flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-slate-400">
          <span>SECTOR: HYDERABAD / SECUNDERABAD (17.3850, 78.4867)</span>
          <span>STACK: FASTAPI • WEBSOCKETS • REACT • OSM LEAFLET • GEMINI API</span>
        </div>
      </div>
    </div>
  );
}
