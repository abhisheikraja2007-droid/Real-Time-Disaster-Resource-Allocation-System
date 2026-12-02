import type { FC } from "react";
import type { LiveFeedStatus } from "../../store/useDisasterStore";

interface LiveFeedStatusDrawerProps {
  open: boolean;
  liveFeeds: LiveFeedStatus | null;
  lastSuccessfulSync: string | null;
  nextSyncAt: string | null;
  onClose: () => void;
  onSyncNow: () => void;
  syncing: boolean;
}

export const LiveFeedStatusDrawer: FC<LiveFeedStatusDrawerProps> = ({
  open,
  liveFeeds,
  lastSuccessfulSync,
  nextSyncAt,
  onClose,
  onSyncNow,
  syncing,
}) => {
  if (!open) return null;

  const sources = Object.entries(liveFeeds?.sources || {});

  return (
    <div
      style={{
        position: "fixed",
        left: 12,
        top: 68,
        width: 380,
        maxWidth: "92vw",
        background: "rgba(17, 24, 39, 0.96)",
        border: "1px solid #06B6D4",
        borderRadius: 10,
        padding: 16,
        zIndex: 2200,
        color: "#F8FAFC",
        fontSize: 12,
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
        <strong style={{ color: "#06B6D4" }}>LIVE TELEMETRY FEEDS ({liveFeeds?.active_mode || "CONNECTING"})</strong>
        <button
          onClick={onClose}
          style={{ background: "transparent", color: "#94A3B8", border: "none", cursor: "pointer" }}
        >
          ✕
        </button>
      </div>

      <div style={{ fontSize: 11, color: "#94A3B8", marginBottom: 10 }}>
        <div>Last Sync: {lastSuccessfulSync ? new Date(lastSuccessfulSync).toLocaleTimeString() : "Pending"}</div>
        <div>Next Sync: {nextSyncAt ? new Date(nextSyncAt).toLocaleTimeString() : "Paused"}</div>
      </div>

      <button
        onClick={onSyncNow}
        disabled={syncing}
        style={{
          background: "#06B6D4",
          color: "#0B0F17",
          border: "none",
          padding: "5px 10px",
          borderRadius: 5,
          fontWeight: 600,
          fontSize: 11,
          cursor: syncing ? "wait" : "pointer",
          marginBottom: 10,
        }}
      >
        {syncing ? "Syncing Feeds..." : "Force Sync Now"}
      </button>

      {sources.length === 0 ? (
        <div style={{ color: "#94A3B8" }}>Connecting to Open-Meteo, USGS, and GDACS...</div>
      ) : (
        sources.map(([name, s]) => {
          const healthy = s.status === "healthy";
          return (
            <div
              key={name}
              style={{
                background: "#0B0F17",
                border: `1px solid ${healthy ? "#14B8A6" : "#EAB308"}`,
                borderRadius: 6,
                padding: 8,
                marginBottom: 8,
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <strong style={{ textTransform: "uppercase" }}>{name}</strong>
                <span style={{ color: healthy ? "#14B8A6" : "#EAB308", fontWeight: 700 }}>
                  {s.status.toUpperCase()}
                </span>
              </div>
              <div style={{ color: "#94A3B8", fontSize: 11, marginTop: 3 }}>
                Age: {s.cache_age_seconds !== null ? `${Math.round(s.cache_age_seconds)}s` : "N/A"} | Stale:{" "}
                {s.is_stale ? "Yes" : "No"}
              </div>
              {s.last_error && <div style={{ color: "#EF4444", fontSize: 11, marginTop: 2 }}>{s.last_error}</div>}
            </div>
          );
        })
      )}
    </div>
  );
};
