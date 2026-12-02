import axios from "axios";
import { useEffect, useState, type FC } from "react";
import { MapContainer, Marker, TileLayer, useMapEvents } from "react-leaflet";
import { RoleSwitcher } from "../components/layout/RoleSwitcher";
import { getSocket } from "../services/socket";
import { GEO_CONFIG, type DispatchDecision } from "../types/contracts";

const BACKEND_URL =
  import.meta.env.VITE_API_URL || import.meta.env.VITE_BACKEND_URL || "http://127.0.0.1:5000";

const PinSelector: FC<{ onSelect: (lat: number, lng: number) => void }> = ({ onSelect }) => {
  useMapEvents({
    click(e) {
      onSelect(Number(e.latlng.lat.toFixed(6)), Number(e.latlng.lng.toFixed(6)));
    },
  });
  return null;
};

const HELP_TYPES = [
  { id: "MEDICAL", label: "Medical", desc: "Injuries, trauma, urgent care" },
  { id: "RESCUE", label: "Trapped / Rescue", desc: "Stranded in floodwater or building" },
  { id: "FLOOD", label: "Food & Water", desc: "Essential drinking water or rations" },
  { id: "SHELTER", label: "Shelter", desc: "Safe evacuation or shelter needed" },
] as const;

export const SOSPage: FC = () => {
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [lat, setLat] = useState<number>(GEO_CONFIG.centerLat);
  const [lng, setLng] = useState<number>(GEO_CONFIG.centerLng);
  const [accuracy, setAccuracy] = useState<number | null>(null);
  const [gpsMessage, setGpsMessage] = useState("Tap 'Use My Current Location' or tap the map to place your pin.");
  const [category, setCategory] = useState<"MEDICAL" | "RESCUE" | "FLOOD" | "SHELTER">("RESCUE");
  const [note, setNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [receipt, setReceipt] = useState<{
    incident_id: string;
    status: string;
    assignedVehicle?: string;
    etaMins?: number;
  } | null>(null);

  useEffect(() => {
    if (!receipt) return;
    const socket = getSocket();
    const onDispatch = (dec: DispatchDecision) => {
      if (dec?.vehicle_id && dec?.eta_sec) {
        setReceipt((prev) =>
          prev
            ? {
                ...prev,
                status: "RESCUE UNIT ASSIGNED",
                assignedVehicle: dec.vehicle_id,
                etaMins: Math.max(1, Math.round(dec.eta_sec / 60)),
              }
            : prev
        );
      }
    };
    socket.on("dispatch:created", onDispatch);
    return () => {
      socket.off("dispatch:created", onDispatch);
    };
  }, [receipt?.incident_id]);

  const handleGetGps = () => {
    if (!navigator.geolocation) {
      setGpsMessage("GPS unavailable on this browser. Please tap the map to select your location.");
      return;
    }
    setGpsMessage("Requesting location permission (only shared when you send SOS)...");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLat(Number(pos.coords.latitude.toFixed(6)));
        setLng(Number(pos.coords.longitude.toFixed(6)));
        setAccuracy(Math.round(pos.coords.accuracy));
        setGpsMessage(`Location found (±${Math.round(pos.coords.accuracy)}m accuracy).`);
      },
      () => {
        setGpsMessage("Location permission denied or timed out. Please tap the map to place your pin.");
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
    );
  };

  const handleSubmit = async () => {
    if (submitting) return;
    setSubmitting(true);
    setError(null);
    const idKey = `citizen_sos_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
    const desc = note.trim() || `${category} assistance requested via Citizen SOS`;
    try {
      const res = await axios.post(`${BACKEND_URL}/api/sos`, {
        description: desc,
        category,
        location: { latitude: lat, longitude: lng, accuracy_meters: accuracy },
        source: "CITIZEN_WEB",
        submitted_at: new Date().toISOString(),
        idempotency_key: idKey,
      });
      setReceipt({
        incident_id: res.data.incident_id,
        status: "ALLOCATION IN PROGRESS",
      });
    } catch (err: any) {
      setError(err?.response?.data?.error || err?.message || "Unable to send SOS. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div style={{ minHeight: "100vh", background: "#F8FAFC", color: "#0F172A", padding: 12, boxSizing: "border-box" }}>
      <div style={{ maxWidth: 520, margin: "0 auto" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8, marginBottom: 12 }}>
          <strong style={{ color: "#DC2626", fontSize: 16 }}>EMERGENCY SOS</strong>
          <RoleSwitcher currentPath="/sos" />
        </div>

        {receipt ? (
          <div
            role="status"
            style={{
              background: "#FFFFFF",
              border: "2px solid #0D9488",
              borderRadius: 12,
              padding: 20,
              boxShadow: "0 4px 16px rgba(0,0,0,0.08)",
            }}
          >
            <div style={{ fontSize: 18, fontWeight: 700, color: "#0F766E" }}>
              {receipt.assignedVehicle ? "RESCUE UNIT ASSIGNED" : "YOUR REQUEST HAS BEEN RECEIVED"}
            </div>
            <p style={{ color: "#334155", marginTop: 8, fontSize: 14 }}>
              {receipt.assignedVehicle
                ? `Vehicle ${receipt.assignedVehicle} is on the way. Estimated arrival: ${receipt.etaMins} minutes.`
                : "Help is being coordinated. The response team is reviewing available resources."}
            </p>
            <div style={{ background: "#F1F5F9", borderRadius: 8, padding: 12, fontSize: 13, marginTop: 12 }}>
              <div><strong>Incident Reference:</strong> {receipt.incident_id}</div>
              <div style={{ marginTop: 4 }}><strong>Status:</strong> {receipt.status}</div>
            </div>
            <button
              type="button"
              onClick={() => {
                setReceipt(null);
                setStep(1);
                setNote("");
              }}
              style={{
                marginTop: 16,
                width: "100%",
                padding: 12,
                background: "#0F172A",
                color: "#FFFFFF",
                border: "none",
                borderRadius: 8,
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              Submit Another Request
            </button>
          </div>
        ) : (
          <div style={{ background: "#FFFFFF", border: "1px solid #E2E8F0", borderRadius: 12, padding: 16, boxShadow: "0 4px 16px rgba(0,0,0,0.06)" }}>
            <div style={{ display: "flex", gap: 6, marginBottom: 14 }}>
              {[1, 2, 3].map((s) => (
                <div
                  key={s}
                  style={{
                    flex: 1,
                    height: 6,
                    borderRadius: 99,
                    background: step >= s ? "#DC2626" : "#E2E8F0",
                  }}
                />
              ))}
            </div>

            {step === 1 && (
              <div>
                <h2 style={{ fontSize: 18, margin: "0 0 8px", color: "#0F172A" }}>Where do you need help?</h2>
                <p style={{ fontSize: 13, color: "#475569", margin: "0 0 10px" }}>{gpsMessage}</p>
                <button
                  type="button"
                  onClick={handleGetGps}
                  style={{
                    width: "100%",
                    padding: "12px 14px",
                    background: "#0284C7",
                    color: "#FFFFFF",
                    border: "none",
                    borderRadius: 8,
                    fontSize: 14,
                    fontWeight: 700,
                    cursor: "pointer",
                    marginBottom: 10,
                  }}
                >
                  Use My Current Location
                </button>
                <div style={{ height: 220, borderRadius: 8, overflow: "hidden", border: "1px solid #CBD5E1", marginBottom: 10 }}>
                  <MapContainer center={[lat, lng]} zoom={13} style={{ height: "100%", width: "100%" }}>
                    <TileLayer
                      attribution="&copy; OpenStreetMap contributors"
                      url={import.meta.env.VITE_MAP_TILE_URL || "https://tile.openstreetmap.org/{z}/{x}/{y}.png"}
                    />
                    <PinSelector
                      onSelect={(la, ln) => {
                        setLat(la);
                        setLng(ln);
                        setAccuracy(null);
                        setGpsMessage(`Pin placed at ${la}, ${ln}`);
                      }}
                    />
                    <Marker position={[lat, lng]} />
                  </MapContainer>
                </div>
                <div style={{ fontSize: 12, color: "#64748B", marginBottom: 12 }}>
                  Selected coordinates: {lat}, {lng} {accuracy ? `(±${accuracy}m)` : ""}
                </div>
                <button
                  type="button"
                  onClick={() => setStep(2)}
                  style={{
                    width: "100%",
                    padding: 13,
                    background: "#0F172A",
                    color: "#FFFFFF",
                    border: "none",
                    borderRadius: 8,
                    fontSize: 15,
                    fontWeight: 700,
                    cursor: "pointer",
                  }}
                >
                  Next: Emergency Type →
                </button>
              </div>
            )}

            {step === 2 && (
              <div>
                <h2 style={{ fontSize: 18, margin: "0 0 12px", color: "#0F172A" }}>What kind of help do you need?</h2>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10, marginBottom: 12 }}>
                  {HELP_TYPES.map((t) => {
                    const selected = category === t.id;
                    return (
                      <button
                        key={t.id}
                        type="button"
                        onClick={() => setCategory(t.id)}
                        style={{
                          textAlign: "left",
                          padding: 12,
                          borderRadius: 8,
                          border: `2px solid ${selected ? "#DC2626" : "#CBD5E1"}`,
                          background: selected ? "#FEF2F2" : "#FFFFFF",
                          color: "#0F172A",
                          cursor: "pointer",
                        }}
                      >
                        <div style={{ fontWeight: 700, fontSize: 14 }}>{t.label}</div>
                        <div style={{ fontSize: 11, color: "#475569", marginTop: 3 }}>{t.desc}</div>
                      </button>
                    );
                  })}
                </div>
                <input
                  type="text"
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="Optional note (e.g., People trapped on the first floor)"
                  style={{
                    width: "100%",
                    boxSizing: "border-box",
                    padding: 11,
                    border: "1px solid #CBD5E1",
                    borderRadius: 8,
                    fontSize: 14,
                    marginBottom: 12,
                  }}
                />
                <div style={{ display: "flex", gap: 8 }}>
                  <button
                    type="button"
                    onClick={() => setStep(1)}
                    style={{ padding: "12px 16px", background: "#E2E8F0", color: "#0F172A", border: "none", borderRadius: 8, fontWeight: 600, cursor: "pointer" }}
                  >
                    ← Back
                  </button>
                  <button
                    type="button"
                    onClick={() => setStep(3)}
                    style={{ flex: 1, padding: 13, background: "#0F172A", color: "#FFFFFF", border: "none", borderRadius: 8, fontSize: 15, fontWeight: 700, cursor: "pointer" }}
                  >
                    Next: Review & Send →
                  </button>
                </div>
              </div>
            )}

            {step === 3 && (
              <div>
                <h2 style={{ fontSize: 18, margin: "0 0 12px", color: "#0F172A" }}>Confirm & Send SOS</h2>
                <div style={{ background: "#F1F5F9", borderRadius: 8, padding: 12, fontSize: 13, marginBottom: 12 }}>
                  <div><strong>Help Needed:</strong> {HELP_TYPES.find((h) => h.id === category)?.label}</div>
                  <div style={{ marginTop: 4 }}><strong>Location:</strong> {lat}, {lng}</div>
                  {note.trim() && <div style={{ marginTop: 4 }}><strong>Note:</strong> {note.trim()}</div>}
                </div>
                {error && (
                  <div role="alert" style={{ background: "#FEF2F2", border: "1px solid #DC2626", color: "#991B1B", padding: 10, borderRadius: 8, fontSize: 13, marginBottom: 12 }}>
                    {error}
                  </div>
                )}
                <div style={{ display: "flex", gap: 8 }}>
                  <button
                    type="button"
                    onClick={() => setStep(2)}
                    style={{ padding: "12px 16px", background: "#E2E8F0", color: "#0F172A", border: "none", borderRadius: 8, fontWeight: 600, cursor: "pointer" }}
                  >
                    ← Back
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleSubmit()}
                    disabled={submitting}
                    style={{
                      flex: 1,
                      padding: 14,
                      background: submitting ? "#94A3B8" : "#DC2626",
                      color: "#FFFFFF",
                      border: "none",
                      borderRadius: 8,
                      fontSize: 16,
                      fontWeight: 700,
                      cursor: submitting ? "wait" : "pointer",
                    }}
                  >
                    {submitting ? "SENDING..." : "SEND SOS"}
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
