import React, { useRef } from "react";
import { motion, useScroll, useSpring, useTransform, type MotionValue } from "framer-motion";
import { prefersReducedMotion } from "./reactbits/MotionPrimitives";

const HISTOGRAM_BARS = [16, 26, 44, 62, 78, 56, 42, 30, 22, 14, 10];

const SHAP_ILLUSTRATIVE = [
  { label: "Previous admissions", pct: "74%", dir: "raises estimate", color: "#9E3B3B" },
  { label: "Length of stay", pct: "54%", dir: "raises estimate", color: "#8B6228" },
  { label: "Laboratory values", pct: "38%", dir: "raises estimate", color: "#98AA9D" },
  { label: "Planned follow-up", pct: "26%", dir: "lowers estimate", color: "#697C70" },
];

const FAIRNESS_GROUPS = [
  { label: "Age", shades: ["#B3C9D6", "#98AA9D", "#697C70", "#56685D"] },
  { label: "Sex", shades: ["#B3C9D6", "#697C70"] },
  { label: "Payer", shades: ["#B3C9D6", "#98AA9D", "#697C70"] },
];

export const ScrollFlowBackdrop: React.FC = () => {
  const reduced = prefersReducedMotion();
  const { scrollYProgress } = useScroll();
  const smooth = useSpring(scrollYProgress, { stiffness: 85, damping: 24, restDelta: 0.001 });

  const shiftX1 = useTransform(smooth, [0, 1], reduced ? [0, 0] : [-120, 220]);
  const shiftY1 = useTransform(smooth, [0, 1], reduced ? [0, 0] : [-60, 180]);
  const orbScale = useTransform(smooth, [0, 0.5, 1], reduced ? [1, 1, 1] : [1, 1.18, 1.05]);

  return (
    <div
      aria-hidden="true"
      style={{
        position: "fixed",
        inset: 0,
        pointerEvents: "none",
        zIndex: 1,
        overflow: "hidden",
      }}
    >
      {/* Richer layered botanical gradients that shift gently with scroll (no background lines) */}
      <motion.div
        style={{
          position: "absolute",
          inset: "-12%",
          scale: orbScale,
          x: shiftX1,
          y: shiftY1,
          background:
            "radial-gradient(640px circle at 82% 18%, rgba(179, 201, 214, 0.42), transparent 62%), radial-gradient(580px circle at 16% 68%, rgba(152, 170, 157, 0.34), transparent 64%), radial-gradient(520px circle at 54% 92%, rgba(105, 124, 112, 0.22), transparent 66%)",
        }}
      />
    </div>
  );
};

export const HeroForecastVisual: React.FC = () => {
  const reduced = prefersReducedMotion();

  return (
    <motion.div
      className="glass-panel"
      initial={reduced ? undefined : { opacity: 0, y: 20 }}
      animate={reduced ? undefined : { opacity: 1, y: 0 }}
      transition={{ duration: 0.6, delay: 0.14 }}
      whileHover={reduced ? undefined : { y: -4 }}
      style={{
        padding: "16px 18px",
        maxWidth: 460,
        marginLeft: "auto",
        width: "100%",
        borderRadius: 14,
        background: "linear-gradient(165deg, rgba(255, 255, 255, 0.84) 0%, rgba(235, 241, 242, 0.72) 100%)",
        border: "1px solid rgba(105, 124, 112, 0.24)",
        boxShadow: "0 20px 40px -24px rgba(45, 53, 54, 0.16)",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
        <span className="mono" style={{ fontSize: 10, fontWeight: 600, color: "var(--moss)", letterSpacing: "0.08em" }}>
          LUMERA // DISCHARGE TRIAGE
        </span>
        <span className="badge badge-teal mono" style={{ fontSize: 9.5, padding: "2px 8px" }}>
          ● h3_prod_v1.0.0
        </span>
      </div>

      {/* Compact Rectangular Risk Bands */}
      <div
        style={{
          padding: "10px 12px",
          marginBottom: 8,
          borderRadius: 10,
          background: "rgba(255, 255, 255, 0.72)",
          border: "1px solid rgba(45, 53, 54, 0.08)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 6 }}>
          <span style={{ fontSize: 11.5, fontWeight: 600, color: "var(--soot)" }}>30-Day Risk Bands</span>
          <span className="mono" style={{ fontSize: 9.5, color: "var(--ink-muted)" }}>CALIBRATED</span>
        </div>

        <div style={{ display: "flex", height: 7, borderRadius: 4, overflow: "hidden", gap: 2, marginBottom: 6 }}>
          <div style={{ flex: 58, background: "#B3C9D6" }} />
          <div style={{ flex: 28, background: "#98AA9D" }} />
          <div style={{ flex: 14, background: "#B85D43" }} />
        </div>

        <div className="mono" style={{ display: "flex", justifyContent: "space-between", fontSize: 9.5, color: "var(--ink-secondary)" }}>
          <span>Low &lt;12%</span>
          <span>Mod 12–25%</span>
          <span style={{ color: "#B85D43", fontWeight: 600 }}>High ≥25%</span>
        </div>
      </div>

      {/* Compact Rectangular Weekly Outreach Cap */}
      <div
        style={{
          padding: "10px 12px",
          marginBottom: 8,
          borderRadius: 10,
          background: "rgba(255, 255, 255, 0.72)",
          border: "1px solid rgba(45, 53, 54, 0.08)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 6 }}>
          <span style={{ fontSize: 11.5, fontWeight: 600, color: "var(--soot)" }}>Weekly Outreach Queue</span>
          <span className="mono" style={{ fontSize: 10, fontWeight: 600, color: "#B85D43" }}>50 / wk cap</span>
        </div>
        <div style={{ height: 6, borderRadius: 4, background: "rgba(45, 53, 54, 0.08)", overflow: "hidden" }}>
          <motion.div
            initial={reduced ? undefined : { width: 0 }}
            animate={reduced ? undefined : { width: "24%" }}
            transition={{ duration: 0.9, delay: 0.3, ease: "easeOut" }}
            style={{ height: "100%", background: "linear-gradient(90deg, #697C70, #B85D43)" }}
          />
        </div>
      </div>

      {/* Compact Rectangular Footer Strip */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 6 }}>
        {[
          { k: "TRAIN", v: "20,044" },
          { k: "COHORT", v: "5,486" },
          { k: "SIGNALS", v: "95 Feats" },
        ].map((item) => (
          <div
            key={item.k}
            style={{
              padding: "6px 8px",
              textAlign: "center",
              borderRadius: 8,
              background: "rgba(255, 255, 255, 0.62)",
              border: "1px solid rgba(45, 53, 54, 0.07)",
            }}
          >
            <div className="mono" style={{ fontSize: 8.5, color: "var(--ink-muted)" }}>{item.k}</div>
            <div style={{ fontSize: 11.5, fontWeight: 600, color: "var(--soot)", marginTop: 1 }}>{item.v}</div>
          </div>
        ))}
      </div>
    </motion.div>
  );
};

function ScrollBarItem({
  height,
  index,
  progress,
  reduced,
}: {
  height: number;
  index: number;
  progress: MotionValue<number>;
  reduced: boolean;
}) {
  const start = index * 0.04;
  const end = Math.min(1, start + 0.45);
  const scaleY = useTransform(progress, [start, end], reduced ? [1, 1] : [0.06, 1]);

  return (
    <motion.div
      style={{
        flex: 1,
        height: `${height}%`,
        borderRadius: "8px 8px 3px 3px",
        transformOrigin: "bottom",
        scaleY,
        background:
          index >= 8
            ? "linear-gradient(180deg, #B85D43 0%, #98AA9D 100%)"
            : "linear-gradient(180deg, #697C70 0%, #B3C9D6 100%)",
      }}
    />
  );
}

export const ScrollRiskHistogram: React.FC = () => {
  const ref = useRef<HTMLDivElement>(null);
  const reduced = prefersReducedMotion();
  const { scrollYProgress } = useScroll({
    target: ref,
    offset: ["start 90%", "center 48%"],
  });
  const smooth = useSpring(scrollYProgress, { stiffness: 110, damping: 24, restDelta: 0.001 });

  return (
    <div ref={ref} style={{ position: "relative", height: 148, paddingBottom: 8 }}>
      <div style={{ display: "flex", alignItems: "flex-end", gap: 8, height: "100%" }}>
        {HISTOGRAM_BARS.map((h, i) => (
          <ScrollBarItem key={i} height={h} index={i} progress={smooth} reduced={reduced} />
        ))}
      </div>
    </div>
  );
};

function ScrollDriverRow({
  row,
  index,
  progress,
  reduced,
}: {
  row: (typeof SHAP_ILLUSTRATIVE)[number];
  index: number;
  progress: MotionValue<number>;
  reduced: boolean;
}) {
  const start = index * 0.1;
  const end = Math.min(1, start + 0.52);
  const scaleX = useTransform(progress, [start, end], reduced ? [1, 1] : [0.05, 1]);

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5, marginBottom: 5 }}>
        <span style={{ fontWeight: 500 }}>{row.label}</span>
        <span style={{ color: "var(--ink-muted)" }}>{row.dir}</span>
      </div>
      <div style={{ height: 7, borderRadius: 99, background: "rgba(45, 53, 54, 0.08)", overflow: "hidden" }}>
        <motion.div
          style={{
            width: row.pct,
            height: "100%",
            borderRadius: 99,
            background: row.color,
            transformOrigin: "left",
            scaleX,
          }}
        />
      </div>
    </div>
  );
}

export const ScrollDriverBars: React.FC = () => {
  const ref = useRef<HTMLDivElement>(null);
  const reduced = prefersReducedMotion();
  const { scrollYProgress } = useScroll({
    target: ref,
    offset: ["start 88%", "center 48%"],
  });
  const smooth = useSpring(scrollYProgress, { stiffness: 110, damping: 24, restDelta: 0.001 });

  return (
    <div ref={ref} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      {SHAP_ILLUSTRATIVE.map((row, idx) => (
        <ScrollDriverRow key={row.label} row={row} index={idx} progress={smooth} reduced={reduced} />
      ))}
    </div>
  );
};

function ScrollFairnessSegment({
  color,
  delayOffset,
  progress,
  reduced,
}: {
  color: string;
  delayOffset: number;
  progress: MotionValue<number>;
  reduced: boolean;
}) {
  const scaleX = useTransform(
    progress,
    [delayOffset, Math.min(1, delayOffset + 0.45)],
    reduced ? [1, 1] : [0.08, 1]
  );

  return (
    <motion.div
      style={{
        flex: 1,
        height: 14,
        borderRadius: 99,
        background: color,
        transformOrigin: "left",
        scaleX,
      }}
    />
  );
}

export const ScrollFairnessBars: React.FC = () => {
  const ref = useRef<HTMLDivElement>(null);
  const reduced = prefersReducedMotion();
  const { scrollYProgress } = useScroll({
    target: ref,
    offset: ["start 90%", "center 52%"],
  });
  const smooth = useSpring(scrollYProgress, { stiffness: 110, damping: 24, restDelta: 0.001 });

  return (
    <div ref={ref} style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      {FAIRNESS_GROUPS.map((g, gi) => (
        <div key={g.label} style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span style={{ width: 42, fontSize: 12, color: "var(--ink-muted)" }}>{g.label}</span>
          <div style={{ flex: 1, display: "flex", gap: 6 }}>
            {g.shades.map((c, idx) => (
              <ScrollFairnessSegment
                key={idx}
                color={c}
                delayOffset={gi * 0.1 + idx * 0.06}
                progress={smooth}
                reduced={reduced}
              />
            ))}
          </div>
        </div>
      ))}
    </div>
  );
};
