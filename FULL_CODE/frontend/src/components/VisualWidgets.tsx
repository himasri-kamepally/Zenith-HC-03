import React from "react";

export const BrandLogo: React.FC = () => (
  <svg width="30" height="30" viewBox="0 0 32 32" fill="none" aria-hidden="true">
    <rect width="32" height="32" rx="9" fill="url(#hc03_grad)" />
    <path
      d="M7 16.5H11.2L13.6 10.5L17.4 22L20.1 14.2L22 16.5H25"
      stroke="#FFFFFF"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
    <defs>
      <linearGradient id="hc03_grad" x1="0" y1="0" x2="32" y2="32" gradientUnits="userSpaceOnUse">
        <stop stopColor="#0A7E8C" />
        <stop offset="1" stopColor="#05525C" />
      </linearGradient>
    </defs>
  </svg>
);

export const CapacityRing: React.FC<{
  selected: number;
  capacity: number;
  label?: string;
}> = ({ selected, capacity, label = "Weekly Capacity" }) => {
  const pct = capacity > 0 ? Math.min(1, selected / capacity) : 0;
  const r = 42;
  const circ = 2 * Math.PI * r;
  const offset = circ * (1 - pct);

  return (
    <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
      <svg width="104" height="104" viewBox="0 0 104 104" aria-label={`${selected} of ${capacity} outreach slots filled`}>
        <circle cx="52" cy="52" r={r} fill="none" stroke="rgba(10, 126, 140, 0.12)" strokeWidth="9" />
        <circle
          cx="52"
          cy="52"
          r={r}
          fill="none"
          stroke="url(#ring_grad)"
          strokeWidth="9"
          strokeLinecap="round"
          strokeDasharray={circ}
          strokeDashoffset={offset}
          transform="rotate(-90 52 52)"
          style={{ transition: "stroke-dashoffset 0.6s cubic-bezier(0.22, 1, 0.36, 1)" }}
        />
        <text x="52" y="49" textAnchor="middle" fontSize="20" fontWeight="700" fill="#1d1d1f" className="num">
          {selected}
        </text>
        <text x="52" y="65" textAnchor="middle" fontSize="11" fontWeight="600" fill="#636366">
          of {capacity}
        </text>
        <defs>
          <linearGradient id="ring_grad" x1="0" y1="0" x2="104" y2="104" gradientUnits="userSpaceOnUse">
            <stop stopColor="#0D9488" />
            <stop offset="1" stopColor="#076975" />
          </linearGradient>
        </defs>
      </svg>
      <div>
        <div style={{ fontSize: 11.5, fontWeight: 700, color: "var(--accent)", textTransform: "uppercase", letterSpacing: "0.04em" }}>
          {label}
        </div>
        <div style={{ fontSize: 15, fontWeight: 700, marginTop: 2 }}>
          {Math.round(pct * 100)}% Allocated
        </div>
        <div style={{ fontSize: 12, color: "var(--ink-muted)", marginTop: 2 }}>
          {Math.max(0, capacity - selected)} slots open
        </div>
      </div>
    </div>
  );
};

export const RiskSpectrumBar: React.FC<{
  bins: { bin: string; cnt: number }[];
}> = ({ bins }) => {
  const total = Math.max(1, bins.reduce((a, b) => a + b.cnt, 0));
  const palette = ["#047857", "#0a7e8c", "#d97706", "#c81e1e"];
  return (
    <div>
      <div style={{ display: "flex", height: 10, borderRadius: 999, overflow: "hidden", background: "rgba(0,0,0,0.06)", gap: 2 }}>
        {bins.map((b, i) => (
          <div
            key={b.bin}
            title={`${b.bin}: ${b.cnt} patients`}
            style={{
              width: `${(b.cnt / total) * 100}%`,
              background: palette[i % palette.length],
              transition: "width 0.4s ease",
            }}
          />
        ))}
      </div>
      <div style={{ display: "flex", gap: 14, flexWrap: "wrap", marginTop: 10 }}>
        {bins.map((b, i) => (
          <div key={b.bin} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12 }}>
            <span style={{ width: 8, height: 8, borderRadius: 99, background: palette[i % palette.length], display: "inline-block" }} />
            <span style={{ color: "var(--ink-secondary)" }}>{b.bin}:</span>
            <strong className="num">{b.cnt}</strong>
          </div>
        ))}
      </div>
    </div>
  );
};
