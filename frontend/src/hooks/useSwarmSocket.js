import { useCallback, useEffect, useRef, useState } from "react";

export const API_BASE =
  import.meta.env.VITE_API_URL ||
  (import.meta.env.DEV ? "http://127.0.0.1:8000" : "");

function resolveWsUrl() {
  if (import.meta.env.VITE_WS_URL) return import.meta.env.VITE_WS_URL;
  if (import.meta.env.DEV) return "ws://127.0.0.1:8000/ws";
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}/ws`;
}

export function useSwarmSocket() {
  const [snapshot, setSnapshot] = useState(null);
  const [logs, setLogs] = useState([]);
  const [connected, setConnected] = useState(false);
  const [pendingAction, setPendingAction] = useState(null);
  const [error, setError] = useState(null);
  const [activeAgents, setActiveAgents] = useState({
    SENTINEL: false,
    QUARTERMASTER: false,
    PATHFINDER: false,
    CRITIC: false,
    COMMANDER: false,
  });

  const wsRef = useRef(null);
  const reconnectTimerRef = useRef(null);
  const agentPulseTimersRef = useRef({});

  const pulseAgent = useCallback((agent) => {
    if (!agent) return;
    setActiveAgents((prev) => ({ ...prev, [agent]: true }));
    if (agentPulseTimersRef.current[agent]) {
      clearTimeout(agentPulseTimersRef.current[agent]);
    }
    agentPulseTimersRef.current[agent] = setTimeout(() => {
      setActiveAgents((prev) => ({ ...prev, [agent]: false }));
    }, 2000);
  }, []);

  const mergeLogs = useCallback((incomingLogs) => {
    setLogs((prev) => {
      const byId = new Map();
      for (const item of prev) byId.set(item.id, item);
      for (const item of incomingLogs) byId.set(item.id, item);
      return Array.from(byId.values()).slice(-80);
    });
  }, []);

  const fetchInitialState = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/state`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setSnapshot(data);
      if (Array.isArray(data.recent_logs)) {
        setLogs(data.recent_logs);
      }
      setError(null);
      return true;
    } catch {
      return false;
    }
  }, []);

  useEffect(() => {
    fetchInitialState();
    let unmounted = false;
    const pollTimer = setInterval(() => {
      if (!unmounted && !wsRef.current) {
        fetchInitialState();
      }
    }, 2500);

    function connect() {
      if (unmounted) return;
      const ws = new WebSocket(resolveWsUrl());
      wsRef.current = ws;

      ws.onopen = () => {
        if (unmounted) return;
        setConnected(true);
        setError(null);
      };

      ws.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data);
          if (payload.type === "STATE_UPDATE" && payload.data) {
            setSnapshot(payload.data);
            if (Array.isArray(payload.data.recent_logs)) {
              mergeLogs(payload.data.recent_logs);
            }
          } else if (payload.type === "AGENT_LOG" && payload.data) {
            mergeLogs([payload.data]);
            pulseAgent(payload.data.agent);
          }
        } catch {
          // Ignore malformed frame
        }
      };

      ws.onclose = () => {
        if (unmounted) return;
        setConnected(false);
        reconnectTimerRef.current = setTimeout(connect, 2000);
      };

      ws.onerror = () => {
        ws.close();
      };
    }

    connect();

    return () => {
      unmounted = true;
      clearInterval(pollTimer);
      if (reconnectTimerRef.current) clearTimeout(reconnectTimerRef.current);
      for (const timer of Object.values(agentPulseTimersRef.current)) {
        clearTimeout(timer);
      }
      if (wsRef.current) wsRef.current.close();
    };
  }, [fetchInitialState, mergeLogs, pulseAgent]);

  const triggerChaos = useCallback(async (endpointKey) => {
    setPendingAction(endpointKey);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/chaos/${endpointKey}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
      });
      if (!res.ok) throw new Error(`Chaos action failed (${res.status})`);
      const result = await res.json();
      if (endpointKey === "reset") {
        await fetchInitialState();
      }
      return result;
    } catch (err) {
      setError(err.message || "Failed to execute chaos action");
      return null;
    } finally {
      setPendingAction(null);
    }
  }, [fetchInitialState]);

  const triggerCustomHazard = useCallback(async (lat, lng) => {
    setPendingAction("custom-hazard");
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/chaos/custom-hazard`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ lat, lng }),
      });
      if (!res.ok) throw new Error(`Custom hazard failed (${res.status})`);
      return await res.json();
    } catch (err) {
      setError(err.message || "Failed to drop custom hazard");
      return null;
    } finally {
      setPendingAction(null);
    }
  }, []);

  const triggerNlSos = useCallback(async (text) => {
    setPendingAction("nl-sos");
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/chaos/nl-sos`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
      if (!res.ok) throw new Error(`Field Radio SOS failed (${res.status})`);
      return await res.json();
    } catch (err) {
      setError(err.message || "Failed to parse Field Radio SOS");
      return null;
    } finally {
      setPendingAction(null);
    }
  }, []);

  return {
    snapshot,
    logs,
    connected,
    pendingAction,
    error,
    activeAgents,
    triggerChaos,
    triggerCustomHazard,
    triggerNlSos,
  };
}
