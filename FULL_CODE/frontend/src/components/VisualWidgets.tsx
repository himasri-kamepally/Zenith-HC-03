import React from "react";
import { Info } from "lucide-react";

/** Lumera-inspired geometric logo mark: three overlapping glass discs */
export const BrandLogo: React.FC<{ size?: number }> = ({ size = 30 }) => (
  <svg width={size} height={size} viewBox="0 0 32 32" fill="none" aria-hidden="true">
    <circle cx="12.5" cy="17" r="7.5" fill="#18324A" fillOpacity="0.88" />
    <circle cx="19.5" cy="17" r="7.5" fill="#287C78" fillOpacity="0.84" />
    <circle cx="16" cy="11.5" r="6.8" fill="#B9D7E8" fillOpacity="0.82" stroke="#FFFFFF" strokeWidth="1.2" />
  </svg>
);

export const InfoTooltip: React.FC<{ label: string }> = ({ label }) => (
  <span
    title={label}
    aria-label={label}
    style={{
      display: "inline-flex",
      alignItems: "center",
      justifyContent: "center",
      color: "var(--ink-secondary)",
      cursor: "help",
      flexShrink: 0,
    }}
  >
    <Info size={13.5} />
  </span>
);

export const CapacityRing: React.FC<{
  selected: number;
  capacity: number;
  label?: string;
}> = ({ selected, capacity, label = "Weekly outreach capacity" }) => {
  const pct = capacity > 0 ? Math.min(1, selected / capacity) : 0;
  const r = 40;
  const circ = 2 * Math.PI * r;
  const offset = circ * (1 - pct);

  return (
    <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
      <svg width="96" height="96" viewBox="0 0 96 96" aria-label={`${selected} of ${capacity} outreach slots filled`}>
        <circle cx="48" cy="48" r={r} fill="none" stroke="rgba(24, 50, 74, 0.10)" strokeWidth="7.5" />
        <circle
          cx="48"
          cy="48"
          r={r}
          fill="none"
          stroke="#287C78"
          strokeWidth="7.5"
          strokeLinecap="round"
          strokeDasharray={circ}
          strokeDashoffset={offset}
          transform="rotate(-90 48 48)"
          style={{ transition: "stroke-dashoffset 0.5s ease" }}
        />
        <text x="48" y="46" textAnchor="middle" fontSize="18" fontWeight="700" fill="#18324A" className="num">
          {selected}
        </text>
        <text x="48" y="61" textAnchor="middle" fontSize="11" fontWeight="500" fill="#526575">
          of {capacity}
        </text>
      </svg>
      <div>
        <div style={{ fontSize: 12, fontWeight: 500, color: "var(--ink-secondary)" }}>{label}</div>
        <div style={{ fontSize: 16, fontWeight: 600, marginTop: 2, color: "#18324A" }}>{Math.round(pct * 100)}% allocated</div>
        <div style={{ fontSize: 12.5, color: "var(--ink-secondary)", marginTop: 2 }}>
          {Math.max(0, capacity - selected)} open slots remaining
        </div>
      </div>
    </div>
  );
};

export const RiskSpectrumBar: React.FC<{
  bins: { bin: string; cnt: number }[];
}> = ({ bins }) => {
  const total = Math.max(1, bins.reduce((a, b) => a + b.cnt, 0));
  const palette = ["#18324A", "#526575", "#287C78", "#A9C6B8", "#C96A52"];
  return (
    <div>
      <div style={{ display: "flex", height: 9, borderRadius: 99, overflow: "hidden", background: "rgba(24,50,74,0.08)", gap: 2 }}>
        {bins.map((b, i) => (
          <div
            key={b.bin}
            title={`${b.bin}: ${b.cnt} patients`}
            style={{ width: `${(b.cnt / total) * 100}%`, background: palette[i % palette.length] }}
          />
        ))}
      </div>
      <div style={{ display: "flex", gap: 16, flexWrap: "wrap", marginTop: 10 }}>
        {bins.map((b, i) => (
          <div key={b.bin} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12.5 }}>
            <span style={{ width: 8, height: 8, borderRadius: 99, background: palette[i % palette.length], display: "inline-block" }} />
            <span style={{ color: "var(--ink-secondary)" }}>{b.bin}</span>
            <strong className="num" style={{ fontWeight: 600, color: "#18324A" }}>{b.cnt}</strong>
          </div>
        ))}
      </div>
    </div>
  );
};
