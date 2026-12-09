import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import ArchitectureModal from "./components/ArchitectureModal";
import ChaosControlPanel from "./components/ChaosControlPanel";
import SwarmThoughtStream from "./components/SwarmThoughtStream";
import TacticalMap from "./components/TacticalMap";
import TopKpiBar from "./components/TopKpiBar";
import { useSwarmSocket } from "./hooks/useSwarmSocket";

const DEMO_DURATION_MS = 25000;
const EMPTY_COLLECTIONS = Object.freeze({
  warehouses: [],
  shelters: [],
  vehicles: [],
  hazards: [],
  ghostRoutes: [],
  auditLedger: [],
});

class DashboardErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, message: "" };
  }

  static getDerivedStateFromError(err) {
    return { hasError: true, message: err?.message || "Unexpected UI error" };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen bg-[#090D16] text-slate-100 flex items-center justify-center p-6">
          <div className="glass-panel rounded-xl border border-rose-500/40 p-6 max-w-lg w-full space-y-3">
            <h1 className="text-base font-mono font-bold text-rose-300">
              SANJEEVANI-5 // UI RECOVERY MODE
            </h1>
            <p className="text-xs text-slate-300 font-mono">{this.state.message}</p>
            <button
              type="button"
              onClick={() => window.location.reload()}
              className="px-3 py-1.5 rounded-lg bg-cyan-500/20 border border-cyan-400/50 text-xs font-mono text-cyan-200"
            >
              Reload Dashboard
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

export default function App() {
  return (
    <DashboardErrorBoundary>
      <DashboardShell />
    </DashboardErrorBoundary>
  );
}

function DashboardShell() {
  const {
    snapshot,
    logs,
    connected,
    pendingAction,
    error,
    activeAgents,
    triggerChaos,
    triggerCustomHazard,
    triggerNlSos,
  } = useSwarmSocket();

  const [dropMode, setDropMode] = useState(false);
  const [archModalOpen, setArchModalOpen] = useState(false);
  const [demoRunning, setDemoRunning] = useState(false);
  const [demoElapsedMs, setDemoElapsedMs] = useState(0);
  const [demoStepLabel, setDemoStepLabel] = useState("");
  const demoTimersRef = useRef([]);

  const stopDemoSequence = useCallback(() => {
    for (const timer of demoTimersRef.current) {
      clearTimeout(timer);
      clearInterval(timer);
    }
    demoTimersRef.current = [];
    setDemoRunning(false);
    setDemoElapsedMs(0);
    setDemoStepLabel("");
  }, []);

  useEffect(() => stopDemoSequence, [stopDemoSequence]);

  const startDemoSequence = useCallback(() => {
    stopDemoSequence();
    setDemoRunning(true);
    setDemoElapsedMs(0);
    setDemoStepLabel("Step 1/3: Flash Flood");

    const startedAt = Date.now();
    // t=0s: Inject Flash Flood
    triggerChaos("flash-flood");

    // t=8s: Trigger Critical SOS (Drone-01 dispatch)
    const t8 = setTimeout(() => {
      setDemoStepLabel("Step 2/3: Critical SOS");
      triggerChaos("critical-sos");
    }, 8000);

    // t=16s: Deplete Primary Warehouse (Order Split)
    const t16 = setTimeout(() => {
      setDemoStepLabel("Step 3/3: Depot Depleted");
      triggerChaos("deplete-warehouse");
    }, 16000);

    // t=25s: Sequence complete
    const t25 = setTimeout(() => {
      stopDemoSequence();
    }, DEMO_DURATION_MS);

    const ticker = setInterval(() => {
      setDemoElapsedMs(Math.min(DEMO_DURATION_MS, Date.now() - startedAt));
    }, 250);

    demoTimersRef.current = [t8, t16, t25, ticker];
  }, [stopDemoSequence, triggerChaos]);

  const handleToggleDemo = useCallback(() => {
    if (demoRunning) {
      stopDemoSequence();
    } else {
      startDemoSequence();
    }
  }, [demoRunning, startDemoSequence, stopDemoSequence]);

  const handleChaosAction = useCallback(
    async (actionKey) => {
      if (actionKey === "reset" && demoRunning) {
        stopDemoSequence();
      }
      return triggerChaos(actionKey);
    },
    [demoRunning, stopDemoSequence, triggerChaos]
  );

  const handleMapDropHazard = useCallback(
    async (lat, lng) => {
      await triggerCustomHazard(lat, lng);
    },
    [triggerCustomHazard]
  );

  const handleToggleDropMode = useCallback(() => {
    setDropMode((prev) => !prev);
  }, []);
  const handleOpenArchitecture = useCallback(() => setArchModalOpen(true), []);
  const handleCloseArchitecture = useCallback(() => setArchModalOpen(false), []);
  const demoProgress = useMemo(
    () => (demoElapsedMs / DEMO_DURATION_MS) * 100,
    [demoElapsedMs]
  );
  const collections = useMemo(
    () => ({
      warehouses: snapshot?.warehouses ?? EMPTY_COLLECTIONS.warehouses,
      shelters: snapshot?.shelters ?? EMPTY_COLLECTIONS.shelters,
      vehicles: snapshot?.vehicles ?? EMPTY_COLLECTIONS.vehicles,
      hazards: snapshot?.hazards ?? EMPTY_COLLECTIONS.hazards,
      ghostRoutes: snapshot?.ghost_routes ?? EMPTY_COLLECTIONS.ghostRoutes,
      auditLedger: snapshot?.audit_ledger ?? EMPTY_COLLECTIONS.auditLedger,
    }),
    [snapshot]
  );

  return (
    <div className="min-h-screen lg:h-screen w-full lg:overflow-hidden bg-[#090D16] text-slate-100 flex flex-col p-3 gap-3">
      <TopKpiBar
        kpis={snapshot?.kpis}
        weather={snapshot?.weather}
        connected={connected}
        demoRunning={demoRunning}
        demoProgress={demoProgress}
        demoStepLabel={demoStepLabel}
        demoElapsedSec={demoElapsedMs / 1000}
        onToggleDemo={handleToggleDemo}
        onOpenArchitecture={handleOpenArchitecture}
      />

      <ArchitectureModal
        open={archModalOpen}
        onClose={handleCloseArchitecture}
      />

      {!connected && !snapshot && (
        <div
          role="status"
          aria-live="polite"
          className="rounded-lg bg-amber-500/15 border border-amber-500/40 px-3 py-2 text-xs font-mono text-amber-200 flex items-center justify-between gap-2"
        >
          <span>
            Connecting to SANJEEVANI-5 backend (http://127.0.0.1:8000)...             Ensure both Backend and Frontend windows from START_SANJEEVANI.bat are running.
          </span>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-lg bg-rose-500/15 border border-rose-500/40 px-3 py-1.5 text-xs font-mono text-rose-200"
        >
          Telemetry Alert: {error}
        </div>
      )}

      <main aria-label="SANJEEVANI-5 Tactical Operations Grid" className="flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-12 gap-3">
        {/* Left Sidebar: Chaos Controls + Impact + Field Radio + Inventory + Fleet */}
        <div className="lg:col-span-3 min-h-0 h-full">
          <ChaosControlPanel
            warehouses={collections.warehouses}
            vehicles={collections.vehicles}
            impact={snapshot?.impact}
            pendingAction={pendingAction}
            dropMode={dropMode}
            onToggleDropMode={handleToggleDropMode}
            onTriggerChaos={handleChaosAction}
            onTriggerNlSos={triggerNlSos}
          />
        </div>

        {/* Center Panel: Live Tactical Map */}
        <div className="lg:col-span-6 min-h-0 h-full">
          <TacticalMap
            warehouses={collections.warehouses}
            shelters={collections.shelters}
            vehicles={collections.vehicles}
            hazards={collections.hazards}
            ghostRoutes={collections.ghostRoutes}
            dropMode={dropMode}
            onDropHazard={handleMapDropHazard}
          />
        </div>

        {/* Right Sidebar: Live Swarm Handoff + Thought Stream */}
        <div className="lg:col-span-3 min-h-0 h-full">
          <SwarmThoughtStream
            logs={logs}
            activeAgents={activeAgents}
            auditLedger={collections.auditLedger}
            impact={snapshot?.impact}
            weather={snapshot?.weather}
          />
        </div>
      </main>
    </div>
  );
}
