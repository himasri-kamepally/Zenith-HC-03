import React from "react";

/** Flat architectural clinical mark (zero gradients, zero glows) */
export const BrandLogo: React.FC = () => (
  <svg width="28" height="28" viewBox="0 0 28 28" fill="none" aria-hidden="true">
    <rect width="28" height="28" rx="7" fill="#0F5E59" />
    <path
      d="M6.5 14.5H10L12.2 9.2L15.4 18.8L17.8 12.6L19.4 14.5H21.5"
      stroke="#FFFFFF"
      strokeWidth="1.9"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
  </svg>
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
        <circle cx="48" cy="48" r={r} fill="none" stroke="rgba(15, 94, 89, 0.12)" strokeWidth="7" />
        <circle
          cx="48"
          cy="48"
          r={r}
          fill="none"
          stroke="#0F5E59"
          strokeWidth="7"
          strokeLinecap="round"
          strokeDasharray={circ}
          strokeDashoffset={offset}
          transform="rotate(-90 48 48)"
          style={{ transition: "stroke-dashoffset 0.5s ease" }}
        />
        <text x="48" y="46" textAnchor="middle" fontSize="18" fontWeight="600" fill="#1a1917" className="num">
          {selected}
        </text>
        <text x="48" y="61" textAnchor="middle" fontSize="11" fontWeight="500" fill="#57544e">
          of {capacity}
        </text>
      </svg>
      <div>
        <div style={{ fontSize: 12, fontWeight: 500, color: "var(--ink-muted)" }}>{label}</div>
        <div style={{ fontSize: 16, fontWeight: 600, marginTop: 2 }}>{Math.round(pct * 100)}% allocated</div>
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
  const palette = ["#1a1917", "#6e6a63", "#0f5e59", "#8a4408", "#9f1c1c"];
  return (
    <div>
      <div style={{ display: "flex", height: 8, borderRadius: 4, overflow: "hidden", background: "rgba(26,25,23,0.06)", gap: 2 }}>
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
            <span style={{ width: 8, height: 8, borderRadius: 2, background: palette[i % palette.length], display: "inline-block" }} />
            <span style={{ color: "var(--ink-secondary)" }}>{b.bin}</span>
            <strong className="num" style={{ fontWeight: 600 }}>{b.cnt}</strong>
          </div>
        ))}
      </div>
    </div>
  );
};

/** Real backend 26-week discharge & readmission-risk trend SVG chart */
export const WeeklyTrendChart: React.FC<{
  weeks: { week: string; n_unique_entities: number; n_escalations: number; mean_calibrated_risk: number }[];
  selectedWeek: string;
}> = ({ weeks, selectedWeek }) => {
  if (!weeks || weeks.length === 0) return null;
  const maxPts = Math.max(1, ...weeks.map((w) => w.n_unique_entities));
  const w = 640;
  const h = 148;
  const barW = Math.max(8, Math.floor((w - 24) / weeks.length) - 4);

  return (
    <div style={{ overflowX: "auto" }}>
      <svg viewBox={`0 0 ${w} ${h}`} style={{ width: "100%", height: "auto", display: "block" }} role="img" aria-label="26-week hospital discharge volume chart">
        {[0.25, 0.5, 0.75, 1].map((frac) => {
          const y = Math.round(h - 24 - frac * (h - 40));
          return (
            <line key={frac} x1="0" y1={y} x2={w} y2={y} stroke="rgba(26,25,23,0.06)" strokeWidth="1" />
          );
        })}
        {weeks.map((wk, idx) => {
          const x = 12 + idx * ((w - 24) / weeks.length);
          const barH = Math.max(4, Math.round((wk.n_unique_entities / maxPts) * (h - 44)));
          const y = h - 24 - barH;
          const isSel = wk.week === selectedWeek;
          return (
            <g key={wk.week}>
              <rect
                x={x}
                y={y}
                width={barW}
                height={barH}
                rx="3"
                fill={isSel ? "#0F5E59" : "rgba(26, 25, 23, 0.16)"}
              >
                <title>{`${wk.week}: ${wk.n_unique_entities} unique patients, ${wk.n_escalations} safety escalations`}</title>
              </rect>
              {idx % 5 === 0 || isSel ? (
                <text x={x + barW / 2} y={h - 6} textAnchor="middle" fontSize="10" fill={isSel ? "#0F5E59" : "#6e6a63"} className="mono">
                  {wk.week.slice(5)}
                </text>
              ) : null}
            </g>
          );
        })}
      </svg>
    </div>
  );
};
