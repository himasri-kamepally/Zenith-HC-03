import React, { useMemo, useState } from "react";

export type AnatomyRegionId =
  | "neuro"
  | "cardiac"
  | "pulmonary"
  | "abdomen_surgical"
  | "renal"
  | "pelvic"
  | "ortho_hip"
  | "systemic";

export interface AnatomyRegionSpec {
  id: AnatomyRegionId;
  label: string;
  organTitle: string;
  cx: number;
  cy: number;
  summary: string;
  watchpoint: string;
}

const REGIONS: Record<AnatomyRegionId, AnatomyRegionSpec> = {
  neuro: {
    id: "neuro",
    label: "Brain & Neuro",
    organTitle: "Cerebrovascular / Neurological System",
    cx: 100,
    cy: 30,
    summary: "CNS or stroke-related hospital stay requiring neurological baseline and red-flag checks.",
    watchpoint: "Check orientation, speech/weakness changes, and BP/anticoagulant adherence.",
  },
  pulmonary: {
    id: "pulmonary",
    label: "Thorax & Lungs",
    organTitle: "Respiratory & Pulmonary System",
    cx: 81,
    cy: 84,
    summary: "Airway or parenchymal respiratory involvement needing post-discharge oxygenation follow-up.",
    watchpoint: "Track dyspnea at rest, inhaler/oxygen adherence, fever, or worsening cough.",
  },
  cardiac: {
    id: "cardiac",
    label: "Heart & Vascular",
    organTitle: "Cardiovascular / Myocardial System",
    cx: 108,
    cy: 89,
    summary: "Cardiac pump or ischaemic vulnerability with fluid-balance and readmission sensitivity.",
    watchpoint: "Monitor resting HR trends, ankle swelling, dyspnoea on exertion, and diuretic dosing.",
  },
  abdomen_surgical: {
    id: "abdomen_surgical",
    label: "Abdomen & Operative Site",
    organTitle: "Hepatobiliary / Abdominal Surgical Region",
    cx: 100,
    cy: 125,
    summary: "Post-operative or abdominal/biliary intervention site requiring wound and infection checks.",
    watchpoint: "Inspect surgical wound dressing, pain progression, oral intake, and fever spikes.",
  },
  renal: {
    id: "renal",
    label: "Renal & Metabolic",
    organTitle: "Kidneys & Fluid-Electrolyte Balance",
    cx: 79,
    cy: 121,
    summary: "Renal clearance impairment or electrolyte instability influencing medication safety.",
    watchpoint: "Verify urine output, serum creatinine follow-up labs, and nephrotoxic drug reconciliation.",
  },
  pelvic: {
    id: "pelvic",
    label: "Pelvic & Obstetric",
    organTitle: "Pelvic / Obstetric Post-Op Site",
    cx: 100,
    cy: 155,
    summary: "Post-caesarean or pelvic surgical site requiring localized healing and lochia/wound review.",
    watchpoint: "Assess incision tenderness, erythema, fever, and postnatal discharge warning signs.",
  },
  ortho_hip: {
    id: "ortho_hip",
    label: "Femur & Orthopaedic",
    organTitle: "Musculoskeletal / Hip & Lower-Limb Fixation",
    cx: 121,
    cy: 168,
    summary: "Orthopaedic fracture fixation or joint recovery carrying DVT and mobility risks.",
    watchpoint: "Check weight-bearing tolerance, surgical incision, calf swelling, and DVT prophylaxis.",
  },
  systemic: {
    id: "systemic",
    label: "Systemic / Febrile",
    organTitle: "Systemic Circulation & Whole-Body Recovery",
    cx: 100,
    cy: 106,
    summary: "Generalized febrile or multi-system infectious state evaluated across whole-body stability.",
    watchpoint: "Confirm temperature resolution, hydration, and completion of prescribed oral therapy.",
  },
};

export function resolveAnatomyFocus({
  dxCode,
  department,
  procedures,
  categoryCode,
}: {
  dxCode?: string | null;
  department?: string | null;
  procedures?: string | null;
  categoryCode?: string | null;
}): AnatomyRegionSpec {
  const dx = String(dxCode || "").trim().toUpperCase();
  const cat3 = dx.slice(0, 3);
  const dept = String(department || "").toLowerCase();
  const proc = String(procedures || "").toLowerCase();

  if (["S72", "S82", "S42", "M17", "M16"].includes(cat3) || dept.includes("orthop") || proc.includes("fixation")) {
    return REGIONS.ortho_hip;
  }
  if (["O82", "O85", "O86", "O72", "O14"].includes(cat3) || dept.includes("obstet") || proc.includes("caesarean") || proc.includes("lscs")) {
    return REGIONS.pelvic;
  }
  if (
    ["T81", "K35", "K80", "K81", "K75", "K85"].includes(cat3) ||
    dept.includes("surg") ||
    proc.includes("lapar") ||
    proc.includes("appendic") ||
    proc.includes("cholecyst") ||
    proc.includes("debridement") ||
    categoryCode === "SURGICAL_OPERATION"
  ) {
    return REGIONS.abdomen_surgical;
  }
  if (["I50", "I21", "I20", "I25", "I10", "I48"].includes(cat3) || dept.includes("cardi")) {
    return REGIONS.cardiac;
  }
  if (["J18", "J44", "J45", "J96"].includes(cat3) || dept.includes("pulm") || proc.includes("nebuli")) {
    return REGIONS.pulmonary;
  }
  if (["N17", "N18", "N19", "N20"].includes(cat3) || dept.includes("nephr")) {
    return REGIONS.renal;
  }
  if (["I61", "I63", "I64", "I69", "G40"].includes(cat3) || dept.includes("neuro")) {
    return REGIONS.neuro;
  }
  return REGIONS.systemic;
}

interface AnatomyFocusViewerProps {
  dxCode?: string | null;
  department?: string | null;
  procedures?: string | null;
  categoryCode?: string | null;
  categoryLabel?: string | null;
  riskScore: number;
  compact?: boolean;
}

export const AnatomyFocusViewer: React.FC<AnatomyFocusViewerProps> = ({
  dxCode,
  department,
  procedures,
  categoryCode,
  categoryLabel,
  riskScore,
  compact = false,
}) => {
  const primary = useMemo(
    () => resolveAnatomyFocus({ dxCode, department, procedures, categoryCode }),
    [dxCode, department, procedures, categoryCode]
  );
  const [selectedId, setSelectedId] = useState<AnatomyRegionId | null>(null);
  const active = REGIONS[selectedId || primary.id];
  const isPrimaryView = active.id === primary.id;

  const isSurgical = categoryCode === "SURGICAL_OPERATION";
  const severityTone =
    riskScore >= 0.25 || isSurgical
      ? { color: "#B84735", bg: "rgba(201, 106, 82, 0.14)", label: isSurgical ? "Operative / High Attention" : "High Severity" }
      : riskScore >= 0.12
      ? { color: "#A46B1E", bg: "rgba(180, 123, 43, 0.14)", label: "Moderate Attention" }
      : { color: "#287C78", bg: "rgba(40, 124, 120, 0.14)", label: "Mild / Routine Care" };

  return (
    <div
      className="panel"
      style={{
        padding: compact ? "12px 14px" : "16px 18px",
        display: "grid",
        gridTemplateColumns: compact ? "156px minmax(0, 1fr)" : "185px minmax(0, 1fr)",
        gap: 14,
        alignItems: "center",
        background: "linear-gradient(135deg, rgba(255,255,255,0.88) 0%, rgba(235,242,243,0.78) 100%)",
      }}
    >
      {/* Interactive Anatomical Diagram */}
      <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 6 }}>
        <svg
          viewBox="0 0 200 235"
          role="img"
          aria-label={`Human anatomy map highlighting ${active.label}`}
          style={{
            width: "100%",
            maxWidth: compact ? 150 : 180,
            height: "auto",
            borderRadius: 12,
            background: "rgba(24, 50, 74, 0.035)",
            border: "1px solid var(--hairline)",
          }}
        >
          <defs>
            <radialGradient id="lumeraFocusGlow" cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor={severityTone.color} stopOpacity="0.48" />
              <stop offset="100%" stopColor={severityTone.color} stopOpacity="0" />
            </radialGradient>
          </defs>

          {/* Subtle anatomical grid lines */}
          <line x1="100" y1="8" x2="100" y2="226" stroke="rgba(24,50,74,0.08)" strokeDasharray="3 3" />
          <line x1="20" y1="90" x2="180" y2="90" stroke="rgba(24,50,74,0.06)" strokeDasharray="2 3" />
          <line x1="20" y1="130" x2="180" y2="130" stroke="rgba(24,50,74,0.06)" strokeDasharray="2 3" />

          {/* Human Silhouette */}
          <g fill="rgba(255,255,255,0.82)" stroke="#526575" strokeWidth="1.4" strokeLinejoin="round">
            {/* Head & Neck */}
            <ellipse cx="100" cy="30" rx="17" ry="20" />
            <path d="M92,49 L92,58 L108,58 L108,49" />
            {/* Torso + Shoulders + Arms */}
            <path d="M92,58 L62,64 C52,66 47,74 44,92 L37,138 C36,143 43,144 45,139 L56,96 L62,92 L65,136 L61,164 L66,222 L83,222 L91,170 L100,170 L109,170 L117,222 L134,222 L139,164 L135,136 L138,92 L144,96 L155,139 C157,144 164,143 163,138 L156,92 C153,74 148,66 138,64 L108,58 Z" />
          </g>

          {/* Organ Landmarks */}
          {/* Brain */}
          <ellipse cx="100" cy="27" rx="11" ry="8" fill="rgba(169, 198, 184, 0.35)" stroke="#6C858E" strokeWidth="0.9" />
          {/* Lungs */}
          <path d="M95,72 C84,71 73,79 73,95 C73,103 82,106 94,104 Z" fill="rgba(185, 215, 232, 0.52)" stroke="#5A839C" strokeWidth="0.9" />
          <path d="M105,72 C116,71 127,79 127,95 C127,103 118,106 106,104 Z" fill="rgba(185, 215, 232, 0.52)" stroke="#5A839C" strokeWidth="0.9" />
          {/* Heart */}
          <path d="M100,82 C104,76 114,80 112,90 C110,97 101,100 100,101 C99,100 94,95 95,87 C95,82 98,80 100,82 Z" fill="rgba(201, 106, 82, 0.42)" stroke="#A84E36" strokeWidth="1" />
          {/* Liver / Upper Abdomen & Surgical Region */}
          <path d="M77,114 C90,110 112,110 123,116 C125,127 118,137 100,138 C82,138 74,127 77,114 Z" fill="rgba(169, 198, 184, 0.38)" stroke="#5E7B71" strokeWidth="0.9" />
          {/* Kidneys */}
          <ellipse cx="79" cy="121" rx="4.5" ry="7.5" fill="rgba(148, 163, 184, 0.4)" stroke="#526575" strokeWidth="0.8" />
          <ellipse cx="121" cy="121" rx="4.5" ry="7.5" fill="rgba(148, 163, 184, 0.4)" stroke="#526575" strokeWidth="0.8" />
          {/* Pelvic / Obstetric Region */}
          <ellipse cx="100" cy="154" rx="16" ry="9" fill="rgba(185, 215, 232, 0.35)" stroke="#5A839C" strokeWidth="0.8" />
          {/* Hip / Femur Joint */}
          <line x1="121" y1="160" x2="124" y2="210" stroke="#7A8A99" strokeWidth="3.2" strokeLinecap="round" opacity="0.5" />

          {/* Interactive Organ Nodes */}
          {Object.values(REGIONS).map((reg) => {
            const selected = reg.id === active.id;
            const isPrimary = reg.id === primary.id;
            return (
              <g
                key={reg.id}
                onClick={() => setSelectedId(reg.id === selectedId ? null : reg.id)}
                style={{ cursor: "pointer" }}
              >
                {selected && (
                  <>
                    <circle cx={reg.cx} cy={reg.cy} r="22" fill="url(#lumeraFocusGlow)" />
                    <circle
                      cx={reg.cx}
                      cy={reg.cy}
                      r="13"
                      fill="none"
                      stroke={severityTone.color}
                      strokeWidth="1.5"
                      strokeDasharray="3 2"
                    >
                      <animateTransform
                        attributeName="transform"
                        type="rotate"
                        from={`0 ${reg.cx} ${reg.cy}`}
                        to={`360 ${reg.cx} ${reg.cy}`}
                        dur="8s"
                        repeatCount="indefinite"
                      />
                    </circle>
                    <line
                      x1={reg.cx}
                      y1={reg.cy}
                      x2={reg.cx > 100 ? reg.cx + 26 : reg.cx - 26}
                      y2={Math.max(18, reg.cy - 14)}
                      stroke={severityTone.color}
                      strokeWidth="1.3"
                    />
                  </>
                )}
                <circle
                  cx={reg.cx}
                  cy={reg.cy}
                  r={selected ? 5.5 : isPrimary ? 4.5 : 3.2}
                  fill={selected ? severityTone.color : isPrimary ? severityTone.color : "#64748B"}
                  stroke="#FFFFFF"
                  strokeWidth="1.4"
                  opacity={selected || isPrimary ? 1 : 0.65}
                />
                <title>{reg.label}</title>
              </g>
            );
          })}
        </svg>
        <div style={{ fontSize: 10.5, color: "var(--ink-muted)", textAlign: "center" }}>
          Click any body marker to inspect ·{" "}
          {!isPrimaryView && (
            <button
              type="button"
              onClick={() => setSelectedId(null)}
              style={{ background: "none", border: 0, padding: 0, color: "var(--teal-700)", cursor: "pointer", fontWeight: 600, fontSize: 10.5 }}
            >
              Reset focus
            </button>
          )}
        </div>
      </div>

      {/* Clinical & Severity Explanation Column */}
      <div style={{ display: "flex", flexDirection: "column", gap: 8, minWidth: 0 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
          <span className="mono" style={{ fontSize: 10.5, fontWeight: 700, color: severityTone.color, letterSpacing: "0.05em" }}>
            ANATOMY PINPOINT · {active.label.toUpperCase()}
          </span>
          <span
            className="badge mono"
            style={{ background: severityTone.bg, color: severityTone.color, border: `1px solid ${severityTone.color}33`, fontSize: 10.5 }}
          >
            {severityTone.label} · {(riskScore * 100).toFixed(1)}%
          </span>
        </div>

        <div style={{ fontSize: 13.5, fontWeight: 700, color: "var(--soot)" }}>{active.organTitle}</div>

        <div style={{ fontSize: 12, color: "var(--ink-secondary)", lineHeight: 1.45 }}>
          {isPrimaryView ? (
            <>
              <strong>Recorded Evidence:</strong>{" "}
              <span className="mono">{dxCode || "Not coded"}</span>
              {department ? ` · ${department}` : ""}
              {procedures ? ` · Procedure: ${procedures}` : ""}
              {categoryLabel ? ` (${categoryLabel})` : ""}.{" "}
              {active.summary}
            </>
          ) : (
            active.summary
          )}
        </div>

        <div
          style={{
            padding: "7px 10px",
            borderRadius: 8,
            background: "rgba(255,255,255,0.75)",
            border: "1px solid var(--hairline)",
            fontSize: 11.5,
            color: "var(--soot)",
          }}
        >
          <strong>Clinical Check:</strong> {active.watchpoint}
        </div>
      </div>
    </div>
  );
};
