import React from "react";

interface BarItem {
  label: string;
  value: number;
  hint?: string;
}

export const SimpleBars: React.FC<{ items: BarItem[]; color?: string }> = ({
  items,
  color = "var(--teal-600)",
}) => {
  const max = Math.max(1, ...items.map((i) => i.value));
  if (items.length === 0) {
    return <div style={{ color: "var(--text-muted)", fontSize: 12.5 }}>No records for selected cohort.</div>;
  }
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 7 }} role="list">
      {items.map((item) => {
        const pct = Math.round((item.value / max) * 100);
        return (
          <div key={item.label} role="listitem" style={{ display: "grid", gridTemplateColumns: "minmax(150px, 235px) 1fr 48px", alignItems: "center", gap: 8, fontSize: 12 }}>
            <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", color: "var(--text-secondary)" }} title={item.label}>
              {item.label}
            </span>
            <div style={{ height: 10, background: "#eef2f6", borderRadius: 2, overflow: "hidden" }} aria-hidden="true">
              <div style={{ width: `${pct}%`, height: "100%", background: color }} />
            </div>
            <span className="mono" style={{ textAlign: "right", fontWeight: 600 }}>
              {item.value}
            </span>
          </div>
        );
      })}
    </div>
  );
};
