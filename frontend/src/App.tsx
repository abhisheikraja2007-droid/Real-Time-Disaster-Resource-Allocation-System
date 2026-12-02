import { useEffect } from "react";
import { CircleMarker, MapContainer, Polyline, Popup, TileLayer } from "react-leaflet";
import { getSocket } from "./services/socket";
import { useDisasterStore } from "./store/useDisasterStore";
import { GEO_CONFIG } from "./types/contracts";

export function App() {
  const { connected, simTick, spikeActive, incidents, zones, decisions, lastError } =
    useDisasterStore();

  useEffect(() => {
    getSocket();
  }, []);

  const socket = getSocket();

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100vh", background: "#0B0F17" }}>
      <header
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          padding: "12px 20px",
          background: "#111827",
          borderBottom: "1px solid #1E293B",
        }}
      >
        <div>
          <strong style={{ color: "#06B6D4", fontSize: 16 }}>
            DISASTER RESOURCE ALLOCATION — PHASE 0
          </strong>
          <span style={{ marginLeft: 12, fontSize: 12, color: connected ? "#14B8A6" : "#EAB308" }}>
            {connected ? "● SOCKET CONNECTED" : "○ DISCONNECTED"}
          </span>
          <span style={{ marginLeft: 12, fontSize: 12, color: spikeActive ? "#EAB308" : "#94A3B8" }}>
            Tick: {simTick}/60 {spikeActive ? "⚠ SEVERITY SPIKE" : ""}
          </span>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <button
            onClick={() => socket.emit("simulation:start")}
            style={{
              background: "#06B6D4",
              color: "#0B0F17",
              border: "none",
              padding: "6px 12px",
              borderRadius: 6,
              fontWeight: 600,
              cursor: "pointer",
            }}
          >
            Start Sim
          </button>
          <button
            onClick={() => socket.emit("simulation:stop")}
            style={{
              background: "#1E293B",
              color: "#F8FAFC",
              border: "1px solid #334155",
              padding: "6px 12px",
              borderRadius: 6,
              cursor: "pointer",
            }}
          >
            Stop
          </button>
          <button
            onClick={() => socket.emit("simulation:reset")}
            style={{
              background: "#1E293B",
              color: "#EAB308",
              border: "1px solid #334155",
              padding: "6px 12px",
              borderRadius: 6,
              cursor: "pointer",
            }}
          >
            Reset
          </button>
        </div>
      </header>

      {lastError && (
        <div style={{ background: "#451A03", color: "#EAB308", padding: "6px 20px", fontSize: 12 }}>
          {lastError}
        </div>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "1fr 340px", flex: 1, minHeight: 0 }}>
        <MapContainer
          center={[GEO_CONFIG.centerLat, GEO_CONFIG.centerLng]}
          zoom={12}
          style={{ height: "100%", width: "100%" }}
        >
          <TileLayer
            attribution="&copy; OpenStreetMap contributors"
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          {zones.map((z) => (
            <CircleMarker
              key={z.zone_id}
              center={[z.center_lat, z.center_lng]}
              radius={Math.max(8, Math.min(24, z.urgency_score / 4))}
              pathOptions={{ color: z.urgency_score > 70 ? "#EAB308" : "#06B6D4", fillOpacity: 0.45 }}
            >
              <Popup>
                <div>
                  <strong>Zone {z.zone_id}</strong>
                  <div>Urgency: {z.urgency_score}</div>
                  <div>Incidents: {z.incident_count}</div>
                </div>
              </Popup>
            </CircleMarker>
          ))}
          {decisions.map((d) => (
            <Polyline
              key={d.allocation_id}
              positions={d.route_coords.map((c) => [c.lat, c.lng])}
              pathOptions={{ color: "#14B8A6", weight: 3 }}
            />
          ))}
        </MapContainer>

        <aside
          style={{
            background: "#111827",
            borderLeft: "1px solid #1E293B",
            padding: 16,
            overflowY: "auto",
          }}
        >
          <div style={{ fontSize: 12, color: "#94A3B8", marginBottom: 12 }}>
            Zones: <strong style={{ color: "#06B6D4" }}>{zones.length}</strong> | Incidents:{" "}
            <strong style={{ color: "#14B8A6" }}>{incidents.length}</strong> | Dispatches:{" "}
            <strong style={{ color: "#EAB308" }}>{decisions.length}</strong>
          </div>
          <h3 style={{ fontSize: 13, color: "#06B6D4", margin: "12px 0 8px" }}>
            Latest SOS Incidents
          </h3>
          {incidents.slice(0, 12).map((inc) => (
            <div
              key={inc.id}
              style={{
                background: "#0B0F17",
                border: "1px solid #1E293B",
                borderRadius: 6,
                padding: 8,
                marginBottom: 8,
                fontSize: 12,
              }}
            >
              <div style={{ color: "#14B8A6", fontWeight: 600 }}>
                {inc.id} ({inc.source})
              </div>
              <div style={{ color: "#E2E8F0", marginTop: 2 }}>{inc.raw_text}</div>
            </div>
          ))}
        </aside>
      </div>
    </div>
  );
}

export default App;
