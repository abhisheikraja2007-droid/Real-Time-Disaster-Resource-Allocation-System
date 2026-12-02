import type { FC } from "react";

interface RoleSwitcherProps {
  currentPath?: string;
}

const ROLES = [
  { label: "Coordinator", path: "/" },
  { label: "Citizen SOS", path: "/sos" },
  { label: "Responder", path: "/responder" },
] as const;

export const RoleSwitcher: FC<RoleSwitcherProps> = ({ currentPath = "/" }) => {
  return (
    <nav
      aria-label="Role Switcher"
      style={{
        display: "inline-flex",
        background: "#0B0F17",
        border: "1px solid #1E293B",
        borderRadius: 8,
        padding: 2,
        gap: 2,
      }}
    >
      {ROLES.map((r) => {
        const active = currentPath === r.path;
        return (
          <a
            key={r.path}
            href={r.path}
            aria-current={active ? "page" : undefined}
            style={{
              padding: "4px 9px",
              borderRadius: 6,
              fontSize: 11,
              fontWeight: active ? 600 : 500,
              textDecoration: "none",
              color: active ? "#0B0F17" : "#94A3B8",
              background: active ? "#06B6D4" : "transparent",
            }}
          >
            {r.label}
          </a>
        );
      })}
    </nav>
  );
};
