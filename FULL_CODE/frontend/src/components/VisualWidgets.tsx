import React, { useState } from "react";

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
}> = ({ selected, capacity, label = "Unique patient outreach capacity" }) => {
  const pct = capacity > 0 ? Math.min(1, selected / capacity) : 0;
  const remaining = Math.max(0, capacity - selected);
  const r = 38;
  const circ = 2 * Math.PI * r;
  const offset = circ * (1 - pct);

  return (
    <div style={{ display: "flex", alignItems: "center", gap: 18 }}>
      <svg width="92" height="92" viewBox="0 0 92 92" aria-label={`${selected} of ${capacity} outreach slots filled`} style={{ flexShrink: 0 }}>
        <circle cx="46" cy="46" r={r} fill="none" stroke="rgba(152, 170, 157, 0.25)" strokeWidth="7" />
        <circle
          cx="46"
          cy="46"
          r={r}
          fill="none"
          stroke="#697C70"
          strokeWidth="7"
          strokeLinecap="round"
          strokeDasharray={circ}
          strokeDashoffset={offset}
          transform="rotate(-90 46 46)"
          style={{ transition: "stroke-dashoffset 0.55s ease" }}
        />
        <text x="46" y="44" textAnchor="middle" fontSize="18" fontWeight="700" fill="#2D3536" className="num">
          {selected}
        </text>
        <text x="46" y="58" textAnchor="middle" fontSize="10.5" fontWeight="500" fill="#697C70">
          of {capacity}
        </text>
      </svg>
      <div style={{ flex: 1 }}>
        <div style={{ fontSize: 12, fontWeight: 600, color: "var(--ink-muted)" }}>{label}</div>
        <div style={{ fontSize: 16, fontWeight: 600, marginTop: 2, color: "var(--soot)" }}>
          {Math.round(pct * 100)}% allocated ({selected}/{capacity})
        </div>
        <div style={{ fontSize: 12.5, color: "var(--ink-secondary)", marginTop: 2 }}>
          {remaining} open {remaining === 1 ? "slot" : "slots"} remaining · patient-level ranking
        </div>
      </div>
    </div>
  );
};

/** Full-width 26-week discharge volume histogram with Y/X axes and interactive hover tooltip */
export const WeeklyTrendChart: React.FC<{
  weeks: {
    week: string;
    n_encounters?: number;
    n_unique_entities: number;
    n_escalations: number;
    mean_calibrated_risk: number;
  }[];
  selectedWeek: string;
}> = ({ weeks, selectedWeek }) => {
  const [hovered, setHovered] = useState<(typeof weeks)[number] | null>(null);

  if (!weeks || weeks.length === 0) return null;

  const getCount = (wk: (typeof weeks)[number]) => wk.n_encounters ?? wk.n_unique_entities;
  const maxVal = Math.max(10, ...weeks.map(getCount));
  const yMax = Math.ceil(maxVal / 50) * 50;

  const W = 680;
  const H = 260;
  const padL = 40;
  const padR = 14;
  const padT = 16;
  const padB = 34;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const step = plotW / weeks.length;
  const barW = Math.max(10, Math.floor(step * 0.68));

  const yTicks = [0, Math.round(yMax / 2), yMax];

  return (
    <div style={{ width: "100%", position: "relative" }}>
      {hovered && (
        <div
          className="glass-subtle mono"
          style={{
            position: "absolute",
            top: 4,
            right: 8,
            padding: "6px 10px",
            fontSize: 11,
            color: "var(--soot)",
            zIndex: 5,
            pointerEvents: "none",
          }}
        >
          <strong>{hovered.week}</strong> · {getCount(hovered)} encounters · {hovered.n_unique_entities} unique pts ·{" "}
          {hovered.n_escalations} escalations · {(hovered.mean_calibrated_risk * 100).toFixed(1)}% mean
        </div>
      )}

      <svg
        viewBox={`0 0 ${W} ${H}`}
        style={{ width: "100%", height: "auto", display: "block" }}
        role="img"
        aria-label="26-week discharge volume chart"
      >
        {/* Y-axis grid lines & labels */}
        {yTicks.map((tick) => {
          const y = padT + plotH - (tick / yMax) * plotH;
          return (
            <g key={tick}>
              <line x1={padL} y1={y} x2={W - padR} y2={y} stroke="rgba(45, 53, 54, 0.09)" strokeWidth="1" />
              <text x={padL - 8} y={y + 4} textAnchor="end" fontSize="10.5" fill="#626E6F" className="mono">
                {tick}
              </text>
            </g>
          );
        })}

        {/* Bars */}
        {weeks.map((wk, idx) => {
          const val = getCount(wk);
          const barH = Math.max(4, Math.round((val / yMax) * plotH));
          const x = padL + idx * step + (step - barW) / 2;
          const y = padT + plotH - barH;
          const isSel = wk.week === selectedWeek;
          const isHov = hovered?.week === wk.week;

          return (
            <g
              key={wk.week}
              onMouseEnter={() => setHovered(wk)}
              onMouseLeave={() => setHovered(null)}
              style={{ cursor: "pointer" }}
            >
              <rect
                x={x}
                y={y}
                width={barW}
                height={barH}
                rx="3"
                fill={isSel ? "#697C70" : isHov ? "#98AA9D" : "#B3C9D6"}
                opacity={isSel || isHov ? 1 : 0.85}
                style={{ transition: "fill 0.2s ease, opacity 0.2s ease" }}
              >
                <title>
                  {wk.week}: {val} encounters ({wk.n_unique_entities} unique patients), {wk.n_escalations} escalations
                </title>
              </rect>
              {idx % 4 === 0 || idx === weeks.length - 1 ? (
                <text
                  x={x + barW / 2}
                  y={H - 12}
                  textAnchor="middle"
                  fontSize="10"
                  fill={isSel ? "#2D3536" : "#626E6F"}
                  fontWeight={isSel ? 700 : 400}
                  className="mono"
                >
                  {wk.week.slice(5)}
                </text>
              ) : null}
            </g>
          );
        })}
      </svg>

      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, color: "var(--ink-muted)", marginTop: 4 }}>
        <span>Y-axis: Weekly discharge encounters</span>
        <span>X-axis: Discharge week (MM-DD) · Selected week highlighted in Moss</span>
      </div>
    </div>
  );
};

/** Properly sized vertical histogram for selected-week predicted risk distribution */
export const RiskHistogramChart: React.FC<{
  bins: { bin: string; cnt: number }[];
  totalLabel?: string;
}> = ({ bins, totalLabel }) => {
  const [hovered, setHovered] = useState<{ bin: string; cnt: number; pct: string } | null>(null);
  if (!bins || bins.length === 0) return null;

  const total = Math.max(1, bins.reduce((a, b) => a + b.cnt, 0));
  const maxCnt = Math.max(10, ...bins.map((b) => b.cnt));
  const palette = ["#B3C9D6", "#98AA9D", "#697C70", "#8B6228", "#9E3B3B"];

  return (
    <div style={{ width: "100%" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", minHeight: 20, marginBottom: 8 }}>
        <span className="mono" style={{ fontSize: 11, color: "var(--ink-muted)" }}>
          {hovered ? `${hovered.bin}: ${hovered.cnt} encounters (${hovered.pct}%)` : totalLabel || `${total} encounters`}
        </span>
        <span className="mono" style={{ fontSize: 10, color: "var(--ink-muted)" }}>
          Count &amp; % share
        </span>
      </div>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: `repeat(${bins.length}, minmax(0, 1fr))`,
          gap: 10,
          alignItems: "end",
          height: 138,
          padding: "12px 8px 6px",
          borderRadius: 10,
          background: "rgba(179, 201, 214, 0.12)",
          border: "1px solid var(--hairline)",
        }}
      >
        {bins.map((b, i) => {
          const hPct = Math.max(6, Math.round((b.cnt / maxCnt) * 100));
          const share = ((b.cnt / total) * 100).toFixed(1);
          return (
            <div
              key={b.bin}
              onMouseEnter={() => setHovered({ bin: b.bin, cnt: b.cnt, pct: share })}
              onMouseLeave={() => setHovered(null)}
              style={{
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                justifyContent: "flex-end",
                height: "100%",
                cursor: "pointer",
              }}
              title={`${b.bin}: ${b.cnt} encounters (${share}%)`}
            >
              <span className="mono" style={{ fontSize: 10.5, fontWeight: 600, color: "var(--soot)", marginBottom: 4 }}>
                {b.cnt}
              </span>
              <div
                style={{
                  width: "100%",
                  maxWidth: 44,
                  height: `${hPct}%`,
                  borderRadius: "6px 6px 2px 2px",
                  background: palette[i % palette.length],
                  transition: "height 0.35s ease, opacity 0.2s ease",
                }}
              />
            </div>
          );
        })}
      </div>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: `repeat(${bins.length}, minmax(0, 1fr))`,
          gap: 10,
          marginTop: 6,
          textAlign: "center",
        }}
      >
        {bins.map((b) => (
          <div key={b.bin} className="mono" style={{ fontSize: 10.5, color: "var(--ink-secondary)" }}>
            {b.bin}
          </div>
        ))}
      </div>

      <div style={{ fontSize: 11, color: "var(--ink-muted)", marginTop: 8 }}>
        Prototype triage bands (12% / 25%) are operational display tiers, separate from these 5 histogram bins.
      </div>
    </div>
  );
};
