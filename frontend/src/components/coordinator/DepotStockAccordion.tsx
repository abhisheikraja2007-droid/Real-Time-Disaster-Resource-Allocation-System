import { useState, type FC } from "react";
import type { DepotState } from "../../store/useDisasterStore";

interface DepotStockAccordionProps {
  depots: DepotState[];
}

export const DepotStockAccordion: FC<DepotStockAccordionProps> = ({ depots }) => {
  const [open, setOpen] = useState(false);

  return (
    <div style={{ marginTop: 12, borderTop: "1px solid #1E293B", paddingTop: 10 }}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        style={{
          width: "100%",
          textAlign: "left",
          background: "transparent",
          border: "none",
          color: "#14B8A6",
          fontSize: 12,
          fontWeight: 700,
          cursor: "pointer",
          padding: 0,
        }}
      >
        {open ? `Depot Stock (${depots.length}) ▴` : `Depot Stock (${depots.length}) ▾`}
      </button>

      {open && (
        <div style={{ marginTop: 8 }}>
          {depots.length === 0 ? (
            <div style={{ color: "#64748B", fontSize: 11 }}>No depot inventory loaded yet.</div>
          ) : (
            depots.map((d) => {
              const lowMed = d.inventory.medical < 10;
              return (
                <div
                  key={d.depot_id}
                  style={{
                    background: "#0B0F17",
                    border: `1px solid ${lowMed ? "#EAB308" : "#1E293B"}`,
                    borderRadius: 6,
                    padding: 8,
                    marginBottom: 6,
                    fontSize: 11,
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between" }}>
                    <strong style={{ color: "#06B6D4" }}>{d.depot_id}</strong>
                    {lowMed && <span style={{ color: "#EAB308", fontSize: 10 }}>Low Medical Stock</span>}
                  </div>
                  <div style={{ color: "#CBD5E1", marginTop: 3 }}>
                    Medical: {d.inventory.medical} | Food/Water: {d.inventory.food_water} | Rescue: {d.inventory.rescue}
                  </div>
                </div>
              );
            })
          )}
        </div>
      )}
    </div>
  );
};
