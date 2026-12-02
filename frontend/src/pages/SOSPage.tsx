import axios from "axios";
import { useState, type FC } from "react";
import { MapContainer, Marker, TileLayer, useMapEvents } from "react-leaflet";
import { GEO_CONFIG } from "../types/contracts";

const BACKEND_URL = import.meta.env.VITE_BACKEND_URL || "http://127.0.0.1:5000";

const PinSelector: FC<{ onSelect: (lat: number, lng: number) => void }> = ({ onSelect }) => {
  useMapEvents({
    click(e) {
      onSelect(Number(e.latlng.lat.toFixed(6)), Number(e.latlng.lng.toFixed(6)));
    },
  });
  return null;
};

export const SOSPage: FC = () => {
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState<"FLOOD" | "MEDICAL" | "RESCUE" | "FIRE" | "SHELTER" | "OTHER">("FLOOD");
  const [peopleAffected, setPeopleAffected] = useState<string>("1");
  const [lat, setLat] = useState<number>(GEO_CONFIG.centerLat);
  const [lng, setLng] = useState<number>(GEO_CONFIG.centerLng);
  const [accuracy, setAccuracy] = useState<number | null>(null);
  const [gpsStatus, setGpsStatus] = useState<string>("Click 'Use Current GPS Location' or tap the map to pin location.");
  const [submitting, setSubmitting] = useState(false);
  const [receipt, setReceipt] = useState<{ incident_id: string; status: string; correlation_id: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleGetGps = () => {
    if (!navigator.geolocation) {
      setGpsStatus("Geolocation is not supported by this browser. Tap the map or enter coordinates manually.");
      return;
    }
    setGpsStatus("Requesting GPS permission (location is only sent when you submit)...");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLat(Number(pos.coords.latitude.toFixed(6)));
        setLng(Number(pos.coords.longitude.toFixed(6)));
        setAccuracy(Math.round(pos.coords.accuracy));
        setGpsStatus(`GPS acquired (±${Math.round(pos.coords.accuracy)}m accuracy).`);
      },
      (err) => {
        setGpsStatus(`GPS unavailable (${err.message}). Please tap the map or enter coordinates manually.`);
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (description.trim().length < 4) {
      setError("Please describe the emergency (at least 4 characters).");
      return;
    }
    setSubmitting(true);
    setError(null);
    const idKey = `web_sos_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
    try {
      const res = await axios.post(`${BACKEND_URL}/api/sos`, {
        description: description.trim(),
        category,
        location: { latitude: lat, longitude: lng, accuracy_meters: accuracy },
        people_affected: Number(peopleAffected) > 0 ? Number(peopleAffected) : null,
        source: "CITIZEN_WEB",
        submitted_at: new Date().toISOString(),
        idempotency_key: idKey,
      });
      setReceipt({
        incident_id: res.data.incident_id,
        status: res.data.status,
        correlation_id: res.data.correlation_id,
      });
      setDescription("");
    } catch (err: any) {
      setError(err?.response?.data?.error || err?.message || "Failed to submit SOS report");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div style={{ minHeight: "100vh", background: "#0B0F17", color: "#F8FAFC", padding: 16 }}>
      <div style={{ maxWidth: 680, margin: "0 auto", background: "#111827", border: "1px solid #1E293B", borderRadius: 10, padding: 18 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
          <strong style={{ color: "#EF4444", fontSize: 16 }}>CITIZEN EMERGENCY SOS PORTAL</strong>
          <a href="/" style={{ color: "#06B6D4", fontSize: 12, textDecoration: "none" }}>
            ← Command Center
          </a>
        </div>

        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div>
            <label style={{ display: "block", fontSize: 12, color: "#94A3B8", marginBottom: 4 }}>
              Emergency Description
            </label>
            <textarea
              required
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="e.g., 15 people trapped on second floor due to rising floodwater"
              style={{ width: "100%", padding: 10, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155", borderRadius: 6, fontSize: 14 }}
            />
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
            <div>
              <label style={{ display: "block", fontSize: 12, color: "#94A3B8", marginBottom: 4 }}>Category</label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value as any)}
                style={{ width: "100%", padding: 10, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155", borderRadius: 6 }}
              >
                <option value="FLOOD">Flood / Waterlogging</option>
                <option value="MEDICAL">Medical Emergency</option>
                <option value="RESCUE">Trapped / Rescue</option>
                <option value="FIRE">Fire</option>
                <option value="SHELTER">Shelter / Food / Water</option>
                <option value="OTHER">Other</option>
              </select>
            </div>
            <div>
              <label style={{ display: "block", fontSize: 12, color: "#94A3B8", marginBottom: 4 }}>
                People Affected
              </label>
              <input
                type="number"
                min={1}
                value={peopleAffected}
                onChange={(e) => setPeopleAffected(e.target.value)}
                style={{ width: "100%", padding: 10, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155", borderRadius: 6 }}
              />
            </div>
          </div>

          <div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
              <span style={{ fontSize: 12, color: "#94A3B8" }}>Location ({lat}, {lng})</span>
              <button
                type="button"
                onClick={handleGetGps}
                style={{ background: "#06B6D4", color: "#0B0F17", border: "none", padding: "8px 12px", borderRadius: 6, fontWeight: 600, fontSize: 12, cursor: "pointer" }}
              >
                Use Current GPS Location
              </button>
            </div>
            <div style={{ fontSize: 11, color: "#EAB308", marginBottom: 6 }}>{gpsStatus}</div>
            <div style={{ height: 220, borderRadius: 8, overflow: "hidden", border: "1px solid #334155" }}>
              <MapContainer center={[lat, lng]} zoom={13} style={{ height: "100%", width: "100%" }}>
                <TileLayer
                  attribution="&copy; OpenStreetMap contributors"
                  url={import.meta.env.VITE_MAP_TILE_URL || "https://tile.openstreetmap.org/{z}/{x}/{y}.png"}
                  className="tactical-osm-tiles"
                />
                <PinSelector
                  onSelect={(la, ln) => {
                    setLat(la);
                    setLng(ln);
                    setAccuracy(null);
                    setGpsStatus(`Manual map pin selected (${la}, ${ln}).`);
                  }}
                />
                <Marker position={[lat, lng]} />
              </MapContainer>
            </div>
          </div>

          {error && (
            <div role="alert" style={{ background: "#450A0A", border: "1px solid #EF4444", color: "#FCA5A5", padding: 10, borderRadius: 6, fontSize: 12 }}>
              {error}
            </div>
          )}

          {receipt && (
            <div role="status" style={{ background: "#042F2E", border: "1px solid #14B8A6", color: "#99F6E4", padding: 10, borderRadius: 6, fontSize: 12 }}>
              <strong>SOS Received ({receipt.status})</strong>
              <div>Incident ID: {receipt.incident_id} | Correlation: {receipt.correlation_id}</div>
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            style={{
              background: submitting ? "#334155" : "#EF4444",
              color: "#FFFFFF",
              border: "none",
              padding: "12px 16px",
              borderRadius: 8,
              fontSize: 15,
              fontWeight: 700,
              cursor: submitting ? "wait" : "pointer",
            }}
          >
            {submitting ? "Submitting SOS..." : "SUBMIT EMERGENCY SOS"}
          </button>
        </form>
      </div>
    </div>
  );
};
