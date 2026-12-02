import type { FC } from "react";
import { RoleSwitcher } from "./RoleSwitcher";
import { ToolsDropdown } from "./ToolsDropdown";

interface CleanHeaderProps {
  connected: boolean;
  operatingMode: "LIVE_REAL_TIME" | "SCENARIO_REPLAY" | "SANDBOX";
  activeZonesCount: number;
  readyVehiclesCount: number;
  totalVehiclesCount: number;
  syncingFeeds: boolean;
  activeLocksCount: number;
  debugEnabled: boolean;
  onSyncFeeds: () => void;
  onOpenFeedStatus: () => void;
  onOpenOverride: () => void;
  onOpenBenchmark: () => void;
  onToggleSandbox: () => void;
  onToggleSimulator: () => void;
  onSwitchMode: () => void;
}

export const CleanHeader: FC<CleanHeaderProps> = ({
  connected,
  operatingMode,
  activeZonesCount,
  readyVehiclesCount,
  totalVehiclesCount,
  syncingFeeds,
  activeLocksCount,
  debugEnabled,
  onSyncFeeds,
  onOpenFeedStatus,
  onOpenOverride,
  onOpenBenchmark,
  onToggleSandbox,
  onToggleSimulator,
  onSwitchMode,
}) => {
  const isLive = connected && operatingMode === "LIVE_REAL_TIME";
  const statusLabel = !connected ? "RECONNECTING" : operatingMode === "LIVE_REAL_TIME" ? "LIVE" : "REPLAY";
  const statusColor = !connected ? "#EF4444" : isLive ? "#14B8A6" : "#EAB308";

  return (
    <header
      style={{
        position: "absolute",
        top: 8,
        left: 12,
        right: 12,
        height: 50,
        zIndex: 1200,
        background: "rgba(17, 24, 39, 0.92)",
        backdropFilter: "blur(10px)",
        border: "1px solid #1E293B",
        borderRadius: 10,
        padding: "0 14px",
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        gap: 12,
      }}
    >
      {/* Element 1: System Identity & Live Status */}
      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
        <strong style={{ color: "#F8FAFC", fontSize: 13, letterSpacing: 0.4 }}>
          DISASTER RESPONSE COMMAND CENTER
        </strong>
        <span
          aria-live="polite"
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 5,
            fontSize: 10,
            fontWeight: 700,
            padding: "2px 8px",
            borderRadius: 99,
            border: `1px solid ${statusColor}`,
            color: statusColor,
            background: "#0B0F17",
          }}
        >
          <span
            style={{
              width: 6,
              height: 6,
              borderRadius: "50%",
              background: statusColor,
            }}
          />
          {statusLabel}
        </span>
      </div>

      {/* Element 2: Incident & Fleet Summary */}
      <div
        style={{
          fontSize: 12,
          color: "#CBD5E1",
          background: "#0B0F17",
          border: "1px solid #1E293B",
          borderRadius: 99,
          padding: "4px 12px",
          fontWeight: 500,
        }}
      >
        {activeZonesCount} Active Zones • {readyVehiclesCount}/{totalVehiclesCount} Vehicles Ready
      </div>

      {/* Element 3 & 4: Role Switcher & Tools Dropdown */}
      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
        <RoleSwitcher currentPath="/" />
        <ToolsDropdown
          syncingFeeds={syncingFeeds}
          operatingMode={operatingMode}
          activeLocksCount={activeLocksCount}
          debugEnabled={debugEnabled}
          onSyncFeeds={onSyncFeeds}
          onOpenFeedStatus={onOpenFeedStatus}
          onOpenOverride={onOpenOverride}
          onOpenBenchmark={onOpenBenchmark}
          onToggleSandbox={onToggleSandbox}
          onToggleSimulator={onToggleSimulator}
          onSwitchMode={onSwitchMode}
        />
      </div>
    </header>
  );
};
