import React from "react";

/** Lumera geometric mark: 3 overlapping discs in Botanical Light palette */
export const BrandLogo: React.FC<{ size?: number }> = ({ size = 30 }) => (
  <svg width={size} height={size} viewBox="0 0 32 32" fill="none" aria-hidden="true">
    <circle cx="13" cy="14" r="7.5" fill="#98AA9D" fillOpacity="0.65" />
    <circle cx="19.5" cy="14" r="7.5" fill="#B3C9D6" fillOpacity="0.72" />
    <circle cx="16.2" cy="19.5" r="7.5" fill="#697C70" fillOpacity="0.82" />
    <circle cx="16.2" cy="15.8" r="2.2" fill="#F2EFE2" />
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
        <circle cx="48" cy="48" r={r} fill="none" stroke="rgba(152, 170, 157, 0.25)" strokeWidth="7" />
        <circle
          cx="48"
          cy="48"
          r={r}
          fill="none"
          stroke="#697C70"
          strokeWidth="7"
          strokeLinecap="round"
          strokeDasharray={circ}
          strokeDashoffset={offset}
          transform="rotate(-90 48 48)"
          style={{ transition: "stroke-dashoffset 0.55s ease" }}
        />
        <text x="48" y="46" textAnchor="middle" fontSize="18" fontWeight="600" fill="#2D3536" className="num">
          {selected}
        </text>
        <text x="48" y="61" textAnchor="middle" fontSize="11" fontWeight="500" fill="#697C70">
          of {capacity}
        </text>
      </svg>
      <div>
        <div style={{ fontSize: 12, fontWeight: 600, color: "var(--ink-muted)" }}>{label}</div>
        <div style={{ fontSize: 16, fontWeight: 600, marginTop: 2, color: "var(--soot)" }}>{Math.round(pct * 100)}% allocated</div>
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
  const palette = ["#B3C9D6", "#98AA9D", "#697C70", "#8B6228", "#9E3B3B"];
  return (
    <div>
      <div style={{ display: "flex", height: 9, borderRadius: 6, overflow: "hidden", background: "rgba(45, 53, 54, 0.08)", gap: 2 }}>
        {bins.map((b, i) => (
          <div
            key={b.bin}
            title={`${b.bin}: ${b.cnt} patients`}
            style={{ width: `${(b.cnt / total) * 100}%`, background: palette[i % palette.length], transition: "width 0.4s ease" }}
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
      <svg viewBox={`0 0 ${w} ${h}`} style={{ width: "100%", height: "auto", display: "block" }} role="img" aria-label="26-week discharge volume chart">
        {[0.25, 0.5, 0.75, 1].map((frac) => {
          const y = Math.round(h - 24 - frac * (h - 40));
          return (
            <line key={frac} x1="0" y1={y} x2={w} y2={y} stroke="rgba(45, 53, 54, 0.08)" strokeWidth="1" />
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
                fill={isSel ? "#697C70" : "#B3C9D6"}
              >
                <title>{`${wk.week}: ${wk.n_unique_entities} unique patients, ${wk.n_escalations} escalations`}</title>
              </rect>
              {idx % 5 === 0 || isSel ? (
                <text x={x + barW / 2} y={h - 6} textAnchor="middle" fontSize="10" fill={isSel ? "#2D3536" : "#626E6F"} className="mono">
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
