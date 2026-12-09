import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowRight, Bot, Download, ShieldCheck, Sparkles } from "lucide-react";
import { API_BASE } from "../hooks/useSwarmSocket";

const PIPELINE_NODES = [
  {
    key: "SENTINEL",
    short: "SENTINEL",
    activeClass:
      "bg-rose-500/25 border-rose-400 text-rose-200 shadow-[0_0_18px_rgba(244,63,94,0.65)] scale-[1.03]",
    dotClass: "bg-rose-400",
  },
  {
    key: "QUARTERMASTER",
    short: "QUARTER",
    activeClass:
      "bg-emerald-500/25 border-emerald-400 text-emerald-200 shadow-[0_0_18px_rgba(16,185,129,0.65)] scale-[1.03]",
    dotClass: "bg-emerald-400",
  },
  {
    key: "PATHFINDER",
    short: "PATHFIND",
    activeClass:
      "bg-cyan-500/25 border-cyan-400 text-cyan-200 shadow-[0_0_18px_rgba(34,211,238,0.65)] scale-[1.03]",
    dotClass: "bg-cyan-400",
  },
  {
    key: "CRITIC",
    short: "CRITIC",
    activeClass:
      "bg-fuchsia-500/25 border-fuchsia-400 text-fuchsia-200 shadow-[0_0_18px_rgba(217,70,239,0.7)] scale-[1.03]",
    dotClass: "bg-fuchsia-400",
  },
  {
    key: "COMMANDER",
    short: "COMMAND",
    activeClass:
      "bg-amber-500/25 border-amber-400 text-amber-200 shadow-[0_0_18px_rgba(245,158,11,0.65)] scale-[1.03]",
    dotClass: "bg-amber-400",
  },
];

const AGENT_STYLES = {
  SENTINEL: {
    badge: "bg-rose-500/15 text-rose-300 border-rose-500/40",
    border: "border-l-rose-500",
  },
  QUARTERMASTER: {
    badge: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
    border: "border-l-emerald-500",
  },
  PATHFINDER: {
    badge: "bg-cyan-500/15 text-cyan-300 border-cyan-500/40",
    border: "border-l-cyan-400",
  },
  CRITIC: {
    badge: "bg-fuchsia-500/15 text-fuchsia-300 border-fuchsia-500/40",
    border: "border-l-fuchsia-400",
  },
  COMMANDER: {
    badge: "bg-amber-500/15 text-amber-300 border-amber-500/40",
    border: "border-l-amber-400",
  },
};

const FILTERS = ["ALL", "SENTINEL", "QUARTERMASTER", "PATHFINDER", "CRITIC", "COMMANDER"];

function SwarmThoughtStream({
  logs = [],
  activeAgents = {},
  auditLedger = [],
  impact,
  weather,
}) {
  const [filter, setFilter] = useState("ALL");
  const bottomRef = useRef(null);

  const visibleLogs = useMemo(
    () => (filter === "ALL" ? logs : logs.filter((entry) => entry.agent === filter)),
    [filter, logs]
  );

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [visibleLogs.length]);

  const handleExportAudit = useCallback(async () => {
    let payload = null;
    try {
      const res = await fetch(`${API_BASE}/api/audit/ledger`);
      if (res.ok) payload = await res.json();
    } catch (error) {
      if (!(error instanceof TypeError)) throw error;
    }
    if (!payload) {
      payload = {
        system: "SANJEEVANI-5",
        sector: "Hyderabad / Secunderabad",
        hash_algorithm: "SHA-256",
        entry_count: auditLedger.length,
        impact: impact || {},
        weather: weather || {},
        entries: auditLedger,
      };
    }

    const blob = new Blob([JSON.stringify(payload, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "sanjeevani5_audit_ledger.json";
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }, [auditLedger, impact, weather]);
  const handleFilterChange = useCallback((event) => {
    setFilter(event.currentTarget.dataset.filter);
  }, []);

  return (
    <aside aria-label="Swarm Thought Stream and Audit Ledger" className="glass-panel rounded-xl p-3.5 flex flex-col h-full min-h-0 border border-cyan-500/20">
      <div className="flex items-center justify-between gap-2 mb-2.5">
        <div className="flex items-center gap-2 min-w-0">
          <Bot className="h-4 w-4 text-cyan-400 shrink-0" />
          <h2 className="text-xs font-mono font-bold uppercase tracking-wider text-slate-200 truncate">
            Swarm Thought Stream
          </h2>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            onClick={handleExportAudit}
            aria-label="Export SHA-256 Decision Audit Ledger as JSON"
            title="Download SHA-256 Decision Audit Ledger"
            className="flex items-center gap-1 text-[10px] font-mono px-2 py-0.5 rounded bg-amber-500/15 hover:bg-amber-500/25 border border-amber-500/40 text-amber-200 transition-colors"
          >
            <Download className="h-3 w-3" />
            <span>Export Audit JSON</span>
          </button>
          <span className="text-[10px] font-mono text-cyan-300 flex items-center gap-1">
            <Sparkles className="h-3 w-3" />
            WS
          </span>
        </div>
      </div>

      {/* SHA-256 Ledger Integrity Strip */}
      <div className="rounded-md bg-[#090E1A]/90 border border-slate-800/90 px-2.5 py-1 mb-2 flex items-center justify-between text-[10px] font-mono">
        <span className="flex items-center gap-1 text-emerald-300">
          <ShieldCheck className="h-3 w-3 text-emerald-400" />
          SHA-256 Audit Ledger: {auditLedger.length} blocks
        </span>
        <span className="text-slate-500 truncate max-w-[110px]">
          {auditLedger.length > 0
            ? `#${auditLedger[auditLedger.length - 1].decision_hash.slice(0, 10)}`
            : "GENESIS"}
        </span>
      </div>

      {/* Live Swarm Handoff Pipeline Visualizer */}
      <div className="rounded-lg bg-[#090E1A]/95 border border-slate-800/90 px-2 py-2 mb-2.5">
        <div className="text-[9px] font-mono uppercase tracking-wider text-slate-500 mb-1.5 flex items-center justify-between">
          <span>Autonomous Handoff Chain</span>
          <span className="text-slate-400">2s Pulse</span>
        </div>
        <div className="flex items-center justify-between gap-0.5">
          {PIPELINE_NODES.map((node, idx) => {
            const isActive = Boolean(activeAgents?.[node.key]);
            const nextNode = PIPELINE_NODES[idx + 1];
            const linkLit = isActive || Boolean(nextNode && activeAgents?.[nextNode.key]);
            return (
              <React.Fragment key={node.key}>
                <div
                  title={node.key}
                  className={`flex-1 min-w-0 rounded border px-1 py-1 text-center transition-all duration-300 ${
                    isActive
                      ? node.activeClass
                      : "bg-slate-900/75 border-slate-800 text-slate-400"
                  }`}
                >
                  <div className="flex items-center justify-center gap-1">
                    <span
                      className={`h-1.5 w-1.5 rounded-full shrink-0 ${
                        isActive ? `${node.dotClass} animate-ping` : "bg-slate-600"
                      }`}
                    />
                    <span className="text-[8px] font-mono font-bold truncate">
                      {node.short}
                    </span>
                  </div>
                </div>
                {idx < PIPELINE_NODES.length - 1 && (
                  <ArrowRight
                    className={`h-2.5 w-2.5 shrink-0 transition-colors duration-300 ${
                      linkLit ? "text-cyan-400" : "text-slate-700"
                    }`}
                  />
                )}
              </React.Fragment>
            );
          })}
        </div>
      </div>

      {/* Agent Filter Pills */}
      <div role="group" aria-label="Filter logs by agent" className="flex flex-wrap gap-1 mb-3">
        {FILTERS.map((f) => (
          <button
            key={f}
            type="button"
            aria-pressed={filter === f}
            aria-label={`Filter stream by ${f}`}
            data-filter={f}
            onClick={handleFilterChange}
            className={`text-[9px] font-mono px-2 py-0.5 rounded border transition-colors ${
              filter === f
                ? "bg-cyan-500/20 border-cyan-400/50 text-cyan-200"
                : "bg-slate-900/70 border-slate-800 text-slate-400 hover:text-slate-200"
            }`}
          >
            {f}
          </button>
        ))}
      </div>

      {/* Live Feed */}
      <div
        role="log"
        aria-live="polite"
        aria-label="Live Multi-Agent Reasoning Stream"
        className="flex-1 overflow-y-auto space-y-2 pr-1 min-h-0"
      >
        {visibleLogs.length === 0 ? (
          <div className="text-xs text-slate-500 font-mono text-center py-8">
            Awaiting agent telemetry stream...
          </div>
        ) : (
          visibleLogs.map((entry) => {
            const style = AGENT_STYLES[entry.agent] || AGENT_STYLES.COMMANDER;
            return (
              <div
                key={entry.id}
                className={`rounded-lg bg-[#0A101D]/90 border border-slate-800/90 border-l-2 ${style.border} p-2.5 transition-all`}
              >
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span
                    className={`text-[10px] font-mono font-bold px-1.5 py-0.5 rounded border ${style.badge}`}
                  >
                    [{entry.agent}]
                  </span>
                  <div className="flex items-center gap-1.5 font-mono text-[10px] text-slate-500">
                    <span>{entry.ai_mode === "GEMINI_LIVE" ? "GEMINI" : "SWARM"}</span>
                    <span>•</span>
                    <span>{entry.timestamp}</span>
                  </div>
                </div>
                <div className="text-xs font-semibold text-slate-100 mb-0.5">
                  {entry.title}
                </div>
                <p className="text-[11px] text-slate-300 leading-relaxed">
                  {entry.message}
                </p>
              </div>
            );
          })
        )}
        <div ref={bottomRef} />
      </div>
    </aside>
  );
}

export default React.memo(SwarmThoughtStream);
