import { useEffect, useRef, useState, type FC } from "react";

interface ToolsDropdownProps {
  syncingFeeds: boolean;
  operatingMode: string;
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

export const ToolsDropdown: FC<ToolsDropdownProps> = ({
  syncingFeeds,
  operatingMode,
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
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onMouseDown = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onMouseDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onMouseDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  const runItem = (fn: () => void) => {
    fn();
    setOpen(false);
  };

  return (
    <div ref={containerRef} style={{ position: "relative" }}>
      <button
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        style={{
          background: open ? "#1E293B" : "#0B0F17",
          color: "#E2E8F0",
          border: "1px solid #334155",
          padding: "5px 10px",
          borderRadius: 6,
          fontSize: 11,
          fontWeight: 600,
          cursor: "pointer",
        }}
      >
        Tools ▾
      </button>

      {open && (
        <div
          role="menu"
          style={{
            position: "absolute",
            right: 0,
            top: "calc(100% + 6px)",
            width: 230,
            background: "rgba(17, 24, 39, 0.98)",
            border: "1px solid #334155",
            borderRadius: 8,
            padding: 6,
            boxShadow: "0 12px 28px rgba(0,0,0,0.6)",
            zIndex: 2500,
            display: "flex",
            flexDirection: "column",
            gap: 2,
          }}
        >
          <MenuBtn label={syncingFeeds ? "Syncing Live Feeds..." : "Sync Live Feeds"} onClick={() => runItem(onSyncFeeds)} />
          <MenuBtn label="Live Feed Status" onClick={() => runItem(onOpenFeedStatus)} />
          <MenuBtn
            label={`Coordinator Override${activeLocksCount > 0 ? ` (${activeLocksCount})` : ""}`}
            onClick={() => runItem(onOpenOverride)}
          />
          <MenuBtn label="Sandbox / Replay" onClick={() => runItem(onToggleSandbox)} />
          <MenuBtn label="Field Simulator" onClick={() => runItem(onToggleSimulator)} />
          <MenuBtn label={`Switch Mode (${operatingMode})`} onClick={() => runItem(onSwitchMode)} />
          <MenuBtn label="KPI Benchmark" onClick={() => runItem(onOpenBenchmark)} />
          {debugEnabled && (
            <div style={{ borderTop: "1px solid #1E293B", marginTop: 4, paddingTop: 4, fontSize: 10, color: "#64748B", paddingLeft: 8 }}>
              Developer Diagnostics Enabled (?debug=1)
            </div>
          )}
        </div>
      )}
    </div>
  );
};

const MenuBtn: FC<{ label: string; onClick: () => void }> = ({ label, onClick }) => (
  <button
    role="menuitem"
    type="button"
    onClick={onClick}
    style={{
      textAlign: "left",
      background: "transparent",
      color: "#E2E8F0",
      border: "none",
      padding: "6px 8px",
      borderRadius: 5,
      fontSize: 12,
      cursor: "pointer",
    }}
  >
    {label}
  </button>
);
