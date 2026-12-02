import type { FC } from "react";
import type { LiveFeedStatus } from "../../store/useDisasterStore";

interface CalmStateOverlayProps {
  activeIncidentsCount: number;
  readyVehiclesCount: number;
  liveFeeds: LiveFeedStatus | null;
  connected: boolean;
  onExpandIncidents: () => void;
  onExpandFleet: () => void;
}

export const CalmStateOverlay: FC<CalmStateOverlayProps> = ({
  activeIncidentsCount,
  readyVehiclesCount,
  liveFeeds,
  connected,
  onExpandIncidents,
  onExpandFleet,
}) => {
  const sources = Object.values(liveFeeds?.sources || {});
  const total = sources.length;
  const healthy = sources.filter((s) => s.status === "healthy").length;
  const anyStale = sources.some((s) => s.is_stale);

  let statusHeadline = "Connecting to live monitoring feeds...";
  let statusColor = "#EAB308";

  if (!connected) {
    statusHeadline = "Connection interrupted. Reconnecting to live telemetry...";
    statusColor = "#EF4444";
  } else if (total > 0 && healthy === total && !anyStale) {
    statusHeadline = "Live feeds connected. All monitored zones currently normal.";
    statusColor = "#14B8A6";
  } else if (total > 0 && healthy > 0) {
    statusHeadline = `${healthy} of ${total} feeds connected. One provider temporarily unavailable.`;
    statusColor = "#EAB308";
  }

  return (
    <>
      <button
        type="button"
        onClick={onExpandIncidents}
        style={{
          position: "absolute",
          top: 72,
          left: 14,
          zIndex: 1000,
          background: "rgba(17, 24, 39, 0.90)",
          color: "#E2E8F0",
          border: "1px solid #1E293B",
          borderRadius: 99,
          padding: "7px 14px",
          fontSize: 12,
          fontWeight: 600,
          cursor: "pointer",
          backdropFilter: "blur(8px)",
        }}
      >
        {activeIncidentsCount} Active Incidents
      </button>

      <button
        type="button"
        onClick={onExpandFleet}
        style={{
          position: "absolute",
          top: 72,
          right: 14,
          zIndex: 1000,
          background: "rgba(17, 24, 39, 0.90)",
          color: "#14B8A6",
          border: "1px solid #1E293B",
          borderRadius: 99,
          padding: "7px 14px",
          fontSize: 12,
          fontWeight: 600,
          cursor: "pointer",
          backdropFilter: "blur(8px)",
        }}
      >
        Fleet Ready ({readyVehiclesCount})
      </button>

      <div
        role="status"
        style={{
          position: "absolute",
          bottom: 20,
          left: "50%",
          transform: "translateX(-50%)",
          zIndex: 1000,
          background: "rgba(17, 24, 39, 0.92)",
          border: `1px solid ${statusColor}`,
          borderRadius: 10,
          padding: "10px 18px",
          textAlign: "center",
          backdropFilter: "blur(10px)",
          maxWidth: "90vw",
        }}
      >
        <div style={{ fontSize: 11, fontWeight: 700, color: statusColor, letterSpacing: 0.6 }}>
          MONITORING CHENNAI
        </div>
        <div style={{ fontSize: 12, color: "#E2E8F0", marginTop: 2 }}>{statusHeadline}</div>
      </div>
    </>
  );
};
