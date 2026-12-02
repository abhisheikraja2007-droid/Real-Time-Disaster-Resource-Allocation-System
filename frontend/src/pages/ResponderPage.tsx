import axios from "axios";
import { useEffect, useState, type FC } from "react";
import { MapContainer, Marker, Polyline, TileLayer } from "react-leaflet";
import { RoleSwitcher } from "../components/layout/RoleSwitcher";
import { getSocket } from "../services/socket";
import { GEO_CONFIG, type DispatchDecision } from "../types/contracts";
import { formatZoneLabel } from "../utils/formatters";

const BACKEND_URL =
  import.meta.env.VITE_API_URL || import.meta.env.VITE_BACKEND_URL || "http://127.0.0.1:5000";

export const ResponderPage: FC = () => {
  const [assignment, setAssignment] = useState<DispatchDecision | null>(null);
  const [delivered, setDelivered] = useState(false);
  const [roadFormOpen, setRoadFormOpen] = useState(false);
  const [edgeId, setEdgeId] = useState("edge_106");
  const [roadStatus, setRoadStatus] = useState<"blocked" | "degraded">("blocked");
  const [reason, setReason] = useState("FLOODING");
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    axios
      .get(`${BACKEND_URL}/api/live/status`)
      .then((res) => {
        const decs = res.data?.snapshot?.decisions || [];
        if (decs.length > 0) setAssignment(decs[0]);
      })
      .catch(() => {});

    const socket = getSocket();
    const onDispatch = (dec: DispatchDecision) => {
      if (dec?.vehicle_id) {
        setAssignment(dec);
        setDelivered(false);
      }
    };
    socket.on("dispatch:created", onDispatch);
    return () => {
      socket.off("dispatch:created", onDispatch);
    };
  }, []);

  const handleConfirmDelivery = () => {
    if (!assignment || delivered) return;
    const socket = getSocket();
    socket.emit("vehicle:status_update", { vehicle_id: assignment.vehicle_id, status: "idle" });
    setDelivered(true);
    setFeedback(`Delivery confirmed for ${assignment.vehicle_id}.`);
  };

  const handleRoadblockSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const res = await axios.post(`${BACKEND_URL}/api/responder/roadblock`, {
        edge_id: edgeId.trim(),
        status: roadStatus,
        reason: reason.trim(),
        source: "FIELD_RESPONDER",
        reported_at: new Date().toISOString(),
      });
      setFeedback(`Roadblock reported (${res.data.edge_id}: ${roadStatus}).`);
      setRoadFormOpen(false);
    } catch (err: any) {
      setError(err?.response?.data?.error || err?.message || "Roadblock report failed");
    } finally {
      setSubmitting(false);
    }
  };

  const routePositions: [number, number][] =
    assignment?.route_coords?.map((c) => [c.lat, c.lng]) || [];
  const destCoord = routePositions.length > 0 ? routePositions[routePositions.length - 1] : null;
  const destLocality = destCoord
    ? formatZoneLabel(assignment?.to_zone, destCoord[0], destCoord[1])
    : "Chennai Sector";

  return (
    <div style={{ minHeight: "100vh", background: "#0B0F17", color: "#F8FAFC", padding: 12, boxSizing: "border-box" }}>
      <div style={{ maxWidth: 520, margin: "0 auto" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8, marginBottom: 12 }}>
          <strong style={{ color: "#06B6D4", fontSize: 15 }}>FIELD RESPONDER</strong>
          <RoleSwitcher currentPath="/responder" />
        </div>

        <div style={{ background: "#111827", border: "1px solid #1E293B", borderRadius: 10, padding: 14, marginBottom: 12 }}>
          <div style={{ fontSize: 11, fontWeight: 700, color: "#94A3B8", marginBottom: 6 }}>CURRENT ASSIGNMENT</div>
          {assignment ? (
            <div style={{ fontSize: 13 }}>
              <div style={{ fontSize: 16, fontWeight: 700, color: "#14B8A6" }}>{assignment.vehicle_id}</div>
              <div style={{ marginTop: 6 }}><strong>PICKUP:</strong> {assignment.from_depot}</div>
              <div style={{ marginTop: 3 }}><strong>DESTINATION:</strong> {destLocality}</div>
              <div style={{ marginTop: 3 }}>
                <strong>CARGO:</strong> Medical {assignment.payload.medical} • Food/Water {assignment.payload.food_water} • Rescue {assignment.payload.rescue}
              </div>
              <div style={{ marginTop: 3 }}>
                <strong>ETA:</strong> {Math.max(1, Math.round(assignment.eta_sec / 60))} minutes |{" "}
                <strong>STATUS:</strong> {delivered ? "DELIVERED" : "EN ROUTE"}
              </div>
            </div>
          ) : (
            <div style={{ color: "#94A3B8", fontSize: 14, padding: "8px 0" }}>No active assignment</div>
          )}
        </div>

        <div style={{ height: 220, borderRadius: 10, overflow: "hidden", border: "1px solid #1E293B", marginBottom: 12 }}>
          <MapContainer
            center={destCoord || [GEO_CONFIG.centerLat, GEO_CONFIG.centerLng]}
            zoom={13}
            style={{ height: "100%", width: "100%" }}
          >
            <TileLayer
              attribution="&copy; OpenStreetMap contributors"
              url={import.meta.env.VITE_MAP_TILE_URL || "https://tile.openstreetmap.org/{z}/{x}/{y}.png"}
              className="tactical-osm-tiles"
            />
            {routePositions.length > 0 && (
              <Polyline positions={routePositions} pathOptions={{ color: "#06B6D4", weight: 4 }} />
            )}
            {destCoord && <Marker position={destCoord} />}
          </MapContainer>
        </div>

        {feedback && (
          <div role="status" style={{ background: "#042F2E", border: "1px solid #14B8A6", color: "#99F6E4", padding: 10, borderRadius: 8, fontSize: 12, marginBottom: 10 }}>
            {feedback}
          </div>
        )}
        {error && (
          <div role="alert" style={{ background: "#450A0A", border: "1px solid #EF4444", color: "#FCA5A5", padding: 10, borderRadius: 8, fontSize: 12, marginBottom: 10 }}>
            {error}
          </div>
        )}

        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <button
            type="button"
            disabled={!assignment || delivered}
            onClick={handleConfirmDelivery}
            style={{
              width: "100%",
              padding: 14,
              background: !assignment || delivered ? "#334155" : "#14B8A6",
              color: !assignment || delivered ? "#94A3B8" : "#0B0F17",
              border: "none",
              borderRadius: 8,
              fontSize: 15,
              fontWeight: 700,
              cursor: !assignment || delivered ? "default" : "pointer",
            }}
          >
            {delivered ? "DELIVERY CONFIRMED" : "CONFIRM DELIVERY"}
          </button>

          <button
            type="button"
            onClick={() => setRoadFormOpen((v) => !v)}
            style={{
              width: "100%",
              padding: 13,
              background: "#1E293B",
              color: "#F97316",
              border: "1px solid #F97316",
              borderRadius: 8,
              fontSize: 14,
              fontWeight: 700,
              cursor: "pointer",
            }}
          >
            REPORT ROAD BLOCKED
          </button>
        </div>

        {roadFormOpen && (
          <form
            onSubmit={handleRoadblockSubmit}
            style={{ marginTop: 12, background: "#111827", border: "1px solid #334155", borderRadius: 10, padding: 14, display: "flex", flexDirection: "column", gap: 8 }}
          >
            <input
              required
              value={edgeId}
              onChange={(e) => setEdgeId(e.target.value)}
              placeholder="Road edge ID (e.g., edge_106)"
              style={{ width: "100%", boxSizing: "border-box", padding: 9, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155", borderRadius: 6 }}
            />
            <select
              value={roadStatus}
              onChange={(e) => setRoadStatus(e.target.value as any)}
              style={{ width: "100%", padding: 9, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155", borderRadius: 6 }}
            >
              <option value="blocked">BLOCKED (Impassable)</option>
              <option value="degraded">DEGRADED (Waterlogged / Slow)</option>
            </select>
            <input
              required
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Reason (e.g., FLOODING)"
              style={{ width: "100%", boxSizing: "border-box", padding: 9, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155", borderRadius: 6 }}
            />
            <button
              type="submit"
              disabled={submitting}
              style={{ background: "#F97316", color: "#0B0F17", border: "none", padding: 11, borderRadius: 6, fontWeight: 700, cursor: "pointer" }}
            >
              {submitting ? "Submitting..." : "Submit Roadblock Report"}
            </button>
          </form>
        )}
      </div>
    </div>
  );
};
