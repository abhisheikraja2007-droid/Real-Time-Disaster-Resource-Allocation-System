import type { FC } from "react";

export interface ToastItem {
  id: string;
  level: "info" | "success" | "warning" | "error";
  title: string;
  message: string;
  onRetry?: () => void;
}

interface ToastBannerProps {
  toasts: ToastItem[];
  onDismiss: (id: string) => void;
}

const COLORS: Record<ToastItem["level"], { border: string; title: string; bg: string }> = {
  info: { border: "#06B6D4", title: "#06B6D4", bg: "rgba(17, 24, 39, 0.94)" },
  success: { border: "#14B8A6", title: "#14B8A6", bg: "rgba(17, 24, 39, 0.94)" },
  warning: { border: "#EAB308", title: "#EAB308", bg: "rgba(30, 27, 15, 0.95)" },
  error: { border: "#EF4444", title: "#EF4444", bg: "rgba(35, 15, 18, 0.95)" },
};

export function formatActionError(err: any, actionLabel: string): { title: string; message: string } {
  const status = err?.response?.status;
  const serverErr =
    err?.response?.data?.error ||
    err?.response?.data?.detail?.error ||
    err?.response?.data?.detail ||
    err?.message ||
    "Unexpected communication error";

  if (status === 503 || String(serverErr).includes("ECONNREFUSED") || String(serverErr).includes("unreachable")) {
    return {
      title: `${actionLabel} — ML Engine Unreachable`,
      message: "Check whether port 8000 is running and backend port 5000 is active.",
    };
  }
  if (status === 504 || String(serverErr).includes("timed out") || String(serverErr).includes("ECONNABORTED")) {
    return {
      title: `${actionLabel} — Request Timeout`,
      message: "The request exceeded its configured time limit. Retry when ready.",
    };
  }
  if (status === 401 || status === 403) {
    return {
      title: `${actionLabel} — Authorization Failed`,
      message: String(serverErr),
    };
  }
  if (status === 409) {
    return {
      title: `${actionLabel} — Conflict / Stale State`,
      message: String(serverErr),
    };
  }
  return {
    title: `${actionLabel} Error${status ? ` (HTTP ${status})` : ""}`,
    message: String(serverErr),
  };
}

export const ToastBanner: FC<ToastBannerProps> = ({ toasts, onDismiss }) => {
  if (toasts.length === 0) return null;

  return (
    <div
      style={{
        position: "fixed",
        top: 64,
        left: "50%",
        transform: "translateX(-50%)",
        zIndex: 3000,
        display: "flex",
        flexDirection: "column",
        gap: 8,
        width: 440,
        maxWidth: "92vw",
        pointerEvents: "none",
      }}
    >
      {toasts.map((t) => {
        const c = COLORS[t.level];
        return (
          <div
            key={t.id}
            role="alert"
            style={{
              pointerEvents: "auto",
              background: c.bg,
              border: `1px solid ${c.border}`,
              borderRadius: 8,
              padding: "10px 12px",
              boxShadow: "0 8px 24px rgba(0, 0, 0, 0.5)",
              fontSize: 12,
              color: "#F8FAFC",
              backdropFilter: "blur(8px)",
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
              <strong style={{ color: c.title }}>{t.title}</strong>
              <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                {t.onRetry && (
                  <button
                    onClick={t.onRetry}
                    style={{
                      background: "#1E293B",
                      color: "#06B6D4",
                      border: "1px solid #06B6D4",
                      borderRadius: 4,
                      padding: "2px 8px",
                      fontSize: 11,
                      cursor: "pointer",
                    }}
                  >
                    Retry
                  </button>
                )}
                <button
                  onClick={() => onDismiss(t.id)}
                  style={{
                    background: "transparent",
                    color: "#94A3B8",
                    border: "none",
                    cursor: "pointer",
                    fontSize: 12,
                  }}
                >
                  ✕
                </button>
              </div>
            </div>
            <div style={{ color: "#CBD5E1", marginTop: 3 }}>{t.message}</div>
          </div>
        );
      })}
    </div>
  );
};
