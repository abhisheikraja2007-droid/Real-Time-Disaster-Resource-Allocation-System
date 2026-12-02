import { useState, type FC } from "react";
import type { Socket } from "socket.io-client";
import type { ZoneState } from "../../types/contracts";

interface FieldSimulatorDrawerProps {
  open: boolean;
  socket: Socket;
  zones: ZoneState[];
  onClose: () => void;
  onForecastUpdate: (zoneId: string) => Promise<void>;
}

const PRESETS = [
  "15 people trapped in flooded Velachery school",
  "Medical emergency: 6 trauma patients need ambulance",
  "Bridge collapse blocking arterial road in Adyar",
];

export const FieldSimulatorDrawer: FC<FieldSimulatorDrawerProps> = ({
  open,
  socket,
  zones = [],
  onClose,
  onForecastUpdate,
}) => {
  const [sosText, setSosText] = useState(PRESETS[0]);
  const [lat, setLat] = useState("12.9815");
  const [lng, setLng] = useState("80.2180");
  const [edgeId, setEdgeId] = useState("edge_106");
  const [roadStatus, setRoadStatus] = useState<"blocked" | "degraded" | "open">("blocked");
  const [selectedZone, setSelectedZone] = useState(zones?.[0]?.zone_id || "");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  if (!open) return null;

  const submitSos = () => {
    const id = `sim_sos_${Date.now()}`;
    socket.emit("sos:submit", {
      id,
      lat: Number(lat),
      lng: Number(lng),
      raw_text: sosText,
      timestamp: new Date().toISOString(),
      source: "citizen",
      status: "received",
    });
    setStatusMsg(`Submitted SOS ${id}`);
  };

  const submitRoad = () => {
    const eventId = `sim_road_${Date.now()}`;
    socket.emit("road:event", {
      event_id: eventId,
      edge_id: edgeId,
      event_type: roadStatus === "open" ? "road_cleared" : "road_closure",
      severity: roadStatus === "blocked" ? "critical" : "medium",
      status: roadStatus,
      risk_multiplier: roadStatus === "blocked" ? 5.0 : 2.2,
    });
    setStatusMsg(`Submitted road event ${eventId} (${edgeId}: ${roadStatus})`);
  };

  return (
    <div
      style={{
        position: "fixed",
        bottom: 16,
        left: "50%",
        transform: "translateX(-50%)",
        width: 520,
        maxWidth: "94vw",
        background: "rgba(17, 24, 39, 0.96)",
        border: "1px solid #EAB308",
        borderRadius: 8,
        padding: 14,
        zIndex: 1800,
        fontSize: 12,
        color: "#F8FAFC",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
        <strong style={{ color: "#EAB308" }}>SIMULATION / FIELD EVENT INJECTOR (TESTING ONLY)</strong>
        <button
          onClick={onClose}
          style={{ background: "transparent", color: "#94A3B8", border: "none", cursor: "pointer" }}
        >
          ✕
        </button>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
        <div>
          <div style={{ color: "#06B6D4", fontWeight: 600, marginBottom: 4 }}>SOS Incident Injection</div>
          <select
            value={sosText}
            onChange={(e) => setSosText(e.target.value)}
            style={{ width: "100%", padding: 5, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155", marginBottom: 4 }}
          >
            {PRESETS.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
          <div style={{ display: "flex", gap: 4, marginBottom: 4 }}>
            <input value={lat} onChange={(e) => setLat(e.target.value)} style={{ width: "50%", padding: 4, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155" }} />
            <input value={lng} onChange={(e) => setLng(e.target.value)} style={{ width: "50%", padding: 4, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155" }} />
          </div>
          <button
            onClick={submitSos}
            style={{ background: "#06B6D4", color: "#0B0F17", border: "none", padding: "4px 10px", borderRadius: 4, fontWeight: 600, cursor: "pointer" }}
          >
            Inject SOS
          </button>
        </div>

        <div>
          <div style={{ color: "#F97316", fontWeight: 600, marginBottom: 4 }}>Roadblock & Forecast Trigger</div>
          <div style={{ display: "flex", gap: 4, marginBottom: 4 }}>
            <input value={edgeId} onChange={(e) => setEdgeId(e.target.value)} style={{ width: "55%", padding: 4, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155" }} />
            <select value={roadStatus} onChange={(e) => setRoadStatus(e.target.value as any)} style={{ width: "45%", padding: 4, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155" }}>
              <option value="blocked">blocked</option>
              <option value="degraded">degraded</option>
              <option value="open">open</option>
            </select>
          </div>
          <div style={{ display: "flex", gap: 6 }}>
            <button
              onClick={submitRoad}
              style={{ background: "#F97316", color: "#0B0F17", border: "none", padding: "4px 10px", borderRadius: 4, fontWeight: 600, cursor: "pointer" }}
            >
              Inject Road Event
            </button>
            {(selectedZone || zones[0]?.zone_id) && (
              <button
                onClick={() => onForecastUpdate(selectedZone || zones[0].zone_id)}
                style={{ background: "#14B8A6", color: "#0B0F17", border: "none", padding: "4px 10px", borderRadius: 4, fontWeight: 600, cursor: "pointer" }}
              >
                Run Forecast
              </button>
            )}
          </div>
        </div>
      </div>

      {statusMsg && <div style={{ color: "#14B8A6", marginTop: 8, fontSize: 11 }}>{statusMsg}</div>}
    </div>
  );
};
