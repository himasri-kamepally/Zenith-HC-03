import React, { useCallback, useId, useMemo, useState } from "react";
import { AnatomyAtlasFrame } from "./AnatomyAtlasFrame";
import "./AnatomyFocusViewer.css";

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
    cy: 31,
    summary: "CNS or stroke-related hospital stay requiring neurological baseline and red-flag checks.",
    watchpoint: "Check orientation, speech/weakness changes, and BP/anticoagulant adherence.",
  },
  pulmonary: {
    id: "pulmonary",
    label: "Thorax & Lungs",
    organTitle: "Respiratory & Pulmonary System",
    cx: 79,
    cy: 91,
    summary: "Airway or parenchymal respiratory involvement needing post-discharge oxygenation follow-up.",
    watchpoint: "Track dyspnea at rest, inhaler/oxygen adherence, fever, or worsening cough.",
  },
  cardiac: {
    id: "cardiac",
    label: "Heart & Vascular",
    organTitle: "Cardiovascular / Myocardial System",
    cx: 108,
    cy: 101,
    summary: "Cardiac pump or ischaemic vulnerability with fluid-balance and readmission sensitivity.",
    watchpoint: "Monitor resting HR trends, ankle swelling, dyspnoea on exertion, and diuretic dosing.",
  },
  abdomen_surgical: {
    id: "abdomen_surgical",
    label: "Abdomen & Operative Site",
    organTitle: "Hepatobiliary / Abdominal Surgical Region",
    cx: 100,
    cy: 122,
    summary: "Post-operative or abdominal/biliary intervention site requiring wound and infection checks.",
    watchpoint: "Inspect surgical wound dressing, pain progression, oral intake, and fever spikes.",
  },
  renal: {
    id: "renal",
    label: "Renal & Metabolic",
    organTitle: "Kidneys & Fluid-Electrolyte Balance",
    cx: 119,
    cy: 142,
    summary: "Renal clearance impairment or electrolyte instability influencing medication safety.",
    watchpoint: "Verify urine output, serum creatinine follow-up labs, and nephrotoxic drug reconciliation.",
  },
  pelvic: {
    id: "pelvic",
    label: "Pelvic & Obstetric",
    organTitle: "Pelvic / Obstetric Post-Op Site",
    cx: 100,
    cy: 166,
    summary: "Post-caesarean or pelvic surgical site requiring localized healing and lochia/wound review.",
    watchpoint: "Assess incision tenderness, erythema, fever, and postnatal discharge warning signs.",
  },
  ortho_hip: {
    id: "ortho_hip",
    label: "Femur & Orthopaedic",
    organTitle: "Musculoskeletal / Hip & Lower-Limb Fixation",
    cx: 119,
    cy: 202,
    summary: "Orthopaedic fracture fixation or joint recovery carrying DVT and mobility risks.",
    watchpoint: "Check weight-bearing tolerance, surgical incision, calf swelling, and DVT prophylaxis.",
  },
  systemic: {
    id: "systemic",
    label: "Systemic / Febrile",
    organTitle: "Systemic Circulation & Whole-Body Recovery",
    cx: 100,
    cy: 112,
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
  const gradientId = useId();
  const [atlasVisible, setAtlasVisible] = useState(true);
  const [selection, setSelection] = useState<{ context: string; region: AnatomyRegionId } | null>(null);
  const context = `${dxCode ?? ""}/${department ?? ""}/${procedures ?? ""}/${categoryCode ?? ""}`;
  const selectAtlasRegion = useCallback((region: AnatomyRegionId) => setSelection({ context, region }), [context]);
  const active = REGIONS[selection?.context === context ? selection.region : primary.id];
  const isPrimaryView = active.id === primary.id;
  const isSurgical = categoryCode === "SURGICAL_OPERATION";
  const riskPercent = Number.isFinite(riskScore) ? Math.max(0, Math.min(1, riskScore)) * 100 : 0;
  const severityTone = riskScore >= 0.25 || isSurgical
    ? { color: "#B44737", label: isSurgical ? "Operative / High Attention" : "High priority" }
    : riskScore >= 0.12
      ? { color: "#95631E", label: "Moderate attention" }
      : { color: "#3D7569", label: "Routine follow-up" };
  const highlightColor = isPrimaryView ? severityTone.color : "#527E89";
  const selectRegion = (region: AnatomyRegionId) => {
    setSelection(region === active.id ? null : { context, region });
  };
  const markerPositions: Record<AnatomyRegionId, { x: number; y: number; name: string }> = {
    neuro: { x: 145, y: 30, name: "Brain" },
    pulmonary: { x: 45, y: 80, name: "Lungs" },
    cardiac: { x: 155, y: 102, name: "Heart" },
    abdomen_surgical: { x: 43, y: 124, name: "Abdomen" },
    renal: { x: 155, y: 143, name: "Kidneys" },
    pelvic: { x: 43, y: 172, name: "Pelvis" },
    ortho_hip: { x: 152, y: 206, name: "Femur" },
    systemic: { x: 151, y: 67, name: "Systemic" },
  };
  const organ = (region: AnatomyRegionId, base: string) => ({
    fill: active.id === region ? highlightColor : base,
    stroke: active.id === region ? highlightColor : "#657e80",
    opacity: active.id === region ? 0.95 : 0.78,
  });

  return (
    <section className={`panel anatomy-focus${compact ? " anatomy-focus--compact" : ""}${atlasVisible ? " anatomy-focus--atlas" : ""}`}>
      <div className="anatomy-focus__view-switch" role="group" aria-label="Anatomy view">
        <button type="button" aria-pressed={atlasVisible} onClick={() => setAtlasVisible(true)}>3D anatomy atlas</button>
        <button type="button" aria-pressed={!atlasVisible} onClick={() => setAtlasVisible(false)}>2D body map</button>
      </div>
      {atlasVisible ? <AnatomyAtlasFrame primary={primary.id} onSelect={selectAtlasRegion} onFallback={() => setAtlasVisible(false)} /> : <div className="anatomy-map">
        <div className="anatomy-map__heading"><span>Body map</span><span>Anterior</span></div>
        <svg viewBox="0 0 200 290" role="img" aria-label={`Human anatomy map highlighting ${active.label}`}>
          <defs>
            <linearGradient id={`${gradientId}-body`} x1="0" x2="1" y1="0" y2="0">
              <stop offset="0" stopColor="#a9bdba" />
              <stop offset="0.44" stopColor="#eef2ee" />
              <stop offset="0.68" stopColor="#f8faf6" />
              <stop offset="1" stopColor="#9bafad" />
            </linearGradient>
            <radialGradient id={`${gradientId}-halo`}>
              <stop offset="0" stopColor={highlightColor} stopOpacity=".32" />
              <stop offset="1" stopColor={highlightColor} stopOpacity="0" />
            </radialGradient>
          </defs>
          <g fill="none" stroke="#829a98" strokeWidth=".6" opacity=".32">
            <ellipse cx="100" cy="143" rx="69" ry="128" strokeDasharray="2 5" />
            <path d="M100 12V278 M20 92H180 M20 145H180 M20 204H180" strokeDasharray="2 4" />
          </g>
          <ellipse cx="100" cy="279" rx="40" ry="5" fill="#8ca39a" opacity=".2" />
          {/* Front-view schematic with layered anatomical landmarks. */}
          <path d="M100 12 C87 12 81 22 82 35 C82 48 89 54 92 56 L92 61 C80 64 67 65 60 73 C53 84 52 102 48 119 L41 145 Q37 152 39 159 L42 165 Q45 168 48 163 L53 151 L63 118 L68 98 Q72 118 73 133 L69 156 C66 170 68 185 72 200 L77 229 L80 257 L76 269 Q75 275 83 276 L91 276 Q96 275 95 269 L94 246 L96 215 L100 182 L104 215 L106 246 L105 269 Q104 275 109 276 L117 276 Q125 275 124 269 L120 257 L123 229 L128 200 C132 185 134 170 131 156 L127 133 Q128 118 132 98 L137 118 L147 151 L152 163 Q155 168 158 165 L161 159 Q163 152 159 145 L152 119 C148 102 147 84 140 73 C133 65 120 64 108 61 L108 56 C111 54 118 48 118 35 C119 22 113 12 100 12 Z"
            fill={`url(#${gradientId}-body)`} stroke="#738b89" strokeWidth="1.25" strokeLinejoin="round" />
          <g fill="none" stroke="#7f9793" strokeWidth=".85" opacity=".58" strokeLinecap="round">
            <path d="M90 58 Q100 66 110 58 M67 80 Q84 70 100 77 Q116 70 133 80 M71 112 Q84 119 100 116 Q116 119 129 112 M76 151 Q100 162 124 151" />
            <path d="M61 105L51 143 M139 105L149 143 M81 186L86 216L85 251 M119 186L114 216L115 251 M88 228L94 231 M106 231L112 228" />
            <path d="M87 41Q100 48 113 41 M93 50Q100 53 107 50" />
          </g>
          {/* Cerebral hemispheres, trachea and paired lungs. */}
          <g {...organ("neuro", "#adc1b6")} strokeWidth=".7">
            <path d="M99 21 C94 16 87 21 88 27 C84 31 88 38 94 39 Q99 42 100 37 L100 24 Z M101 21 C106 16 113 21 112 27 C116 31 112 38 106 39 Q101 42 100 37 L100 24 Z" />
            <path d="M92 26Q98 28 93 33 M108 26Q102 28 107 33 M96 21L97 25 M104 21L103 25" fill="none" stroke="#fff" strokeOpacity=".62" />
          </g>
          <path d="M100 65V82 M100 81L89 90 M100 81L111 90" fill="none" stroke="#789195" strokeWidth="3" strokeLinecap="round" />
          <g {...organ("pulmonary", "#a2c5cd")} strokeWidth=".9">
            <path d="M94 79 C88 76 80 80 75 89 C70 99 70 110 76 114 Q85 118 94 110 Z" />
            <path d="M106 79 C112 76 120 80 125 89 C130 99 130 110 124 114 Q117 117 108 110 Q104 104 106 96 Z" />
            <path d="M92 85L81 97L76 104 M81 97L87 108 M108 85L119 96L124 105 M119 96L113 108" fill="none" stroke="#f8fbfa" strokeWidth="1" strokeOpacity=".8" />
          </g>
          {/* Great vessels and cardiac chambers. */}
          <g {...organ("systemic", "#b1bab4")} strokeWidth="1.55" fill="none" strokeLinecap="round">
            <path d="M99 78V159 M99 145L84 176L85 242 M99 145L116 176L115 242" />
            <path d="M99 82L67 82L56 122 M101 82L133 82L144 122" opacity=".55" />
          </g>
          <g {...organ("cardiac", "#ca8b83")} strokeWidth=".8">
            <path d="M105 93 L104 86 Q107 80 113 84 L114 90 L110 95 M99 96 Q95 88 101 87 L105 91" fill="none" strokeWidth="3" strokeLinecap="round" />
            <path d="M102 94 C98 88 91 93 94 101 C96 108 103 113 111 114 C115 108 119 102 115 96 C113 91 106 90 102 94 Z" />
            <path d="M104 96 Q105 105 111 110 M97 99 Q104 101 112 97" fill="none" stroke="#fff" strokeOpacity=".73" />
          </g>
          {/* Upper abdomen, kidneys and pelvic structures. */}
          <g {...organ("abdomen_surgical", "#b9ad91")} strokeWidth=".75">
            <path d="M75 117 C86 111 102 113 110 119 L108 129 Q93 137 76 130 Q72 124 75 117 Z" />
            <path d="M113 119 Q124 115 124 124 Q125 134 114 137 Q107 136 112 129 Z" />
            <path d="M85 143 Q85 136 92 136 H108 Q116 136 116 144 V151 Q117 157 109 157 H92 Q84 157 84 151Z" fill="none" strokeWidth="1.9" />
            <path d="M90 142Q99 138 108 145Q111 150 101 151Q91 151 93 146Q96 143 104 147" fill="none" strokeWidth="1.45" />
          </g>
          <g {...organ("renal", "#99aea7")} strokeWidth=".85">
            <path d="M80 134 C72 135 73 148 79 151 C84 153 87 147 84 143 C88 137 85 133 80 134 Z M120 134 C128 135 127 148 121 151 C116 153 113 147 116 143 C112 137 115 133 120 134 Z" />
            <path d="M84 144Q91 147 94 164 M116 144Q109 147 106 164" fill="none" strokeWidth="1.2" />
          </g>
          <g {...organ("pelvic", "#b4c2c8")} strokeWidth=".85">
            <path d="M79 159 Q76 172 88 178 L95 172 L100 181 L105 172 L112 178 Q124 172 121 159 Q110 164 100 161 Q90 164 79 159 Z" />
            <path d="M94 165 Q100 161 106 165 Q108 171 100 174 Q92 171 94 165 Z" fill="#eef1ec" />
          </g>
          <g {...organ("ortho_hip", "#b7c3bf")} strokeWidth=".7">
            <circle cx="87" cy="178" r="4" /><circle cx="113" cy="178" r="4" />
            <path d="M83 181L87 182L91 216Q90 222 85 220L79 187Q79 183 83 181Z M117 181L113 182L109 216Q110 222 115 220L121 187Q121 183 117 181Z" />
            <path d="M85 226L89 226L86 252L83 252Z M115 226L111 226L114 252L117 252Z" opacity=".65" />
          </g>
          {/* Region labels and leaders remain interactive at narrow drawer sizes. */}
          {Object.values(REGIONS).map((region) => {
            const marker = markerPositions[region.id];
            const selected = region.id === active.id;
            const isPrimary = region.id === primary.id;
            const color = selected ? highlightColor : isPrimary ? severityTone.color : "#718b8b";
            const onLeft = marker.x < 100;
            return (
              <g key={region.id} className="anatomy-map__marker" role="button" tabIndex={0}
                aria-label={`Inspect ${region.label}`} aria-pressed={selected}
                onClick={() => selectRegion(region.id)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    selectRegion(region.id);
                  }
                }}>
                {selected && <circle cx={region.cx} cy={region.cy} r="22" fill={`url(#${gradientId}-halo)`} />}
                <path d={`M${region.cx} ${region.cy} L${marker.x} ${marker.y}`} stroke={color} strokeWidth={selected ? 1.45 : .75} opacity={selected ? 1 : .57} fill="none" />
                {selected && <circle cx={region.cx} cy={region.cy} r="7" fill="none" stroke={color} strokeWidth="1.2" strokeDasharray="2 2" />}
                <circle cx={region.cx} cy={region.cy} r={selected ? 3.8 : 2} fill={color} stroke="#fff" strokeWidth=".9" />
                <circle cx={marker.x} cy={marker.y} r={selected ? 8 : 5.6} fill={selected ? color : "#f7faf8"} stroke={color} strokeWidth={selected ? 1.5 : 1.1} />
                <circle cx={marker.x} cy={marker.y} r={selected ? 2.3 : 1.8} fill={selected ? "#fff" : color} />
                <rect x={onLeft ? 0 : marker.x - 10} y={marker.y - 12} width={onLeft ? marker.x + 10 : 200 - marker.x + 10} height="24" fill="transparent" />
                <text x={onLeft ? marker.x - 9 : marker.x + 9} y={marker.y + 3} textAnchor={onLeft ? "end" : "start"}
                  fontSize="7.8" fontWeight={selected ? 700 : 500} fill={selected ? color : "#4e6868"}>{marker.name}</text>
                <title>{region.label}</title>
              </g>
            );
          })}
        </svg>
        <div className="anatomy-map__footer">
          <span>Choose a body region</span>
          {!isPrimaryView && <button type="button" onClick={() => setSelection(null)}>Reset focus</button>}
        </div>
      </div>}
      <div className="anatomy-focus__details">
        <div className="anatomy-focus__eyebrow"><span className="anatomy-focus__dot" style={{ background: highlightColor }} />{isPrimaryView ? "Primary clinical focus" : "Region reference"}</div>
        <h3>{active.organTitle}</h3>
        <div className="anatomy-focus__risk" style={{ borderColor: `${severityTone.color}35`, color: severityTone.color }}>
          <div><span>30-day readmission risk</span><strong>{riskPercent.toFixed(1)}<small>%</small></strong></div>
          <span className="anatomy-focus__priority">{severityTone.label}</span>
          <div className="anatomy-focus__risk-track"><span style={{ width: `${riskPercent}%`, background: severityTone.color }} /></div>
        </div>
        {isPrimaryView && <div className="anatomy-focus__evidence">
          <strong>Recorded evidence</strong>
          <div><span className="anatomy-focus__code mono">{dxCode || "Not coded"}</span>{department && <span>{department}</span>}</div>
          {procedures && <p>Procedure: {procedures}</p>}
          {categoryLabel && <p>{categoryLabel}</p>}
        </div>}
        <p className="anatomy-focus__summary">{active.summary}</p>
        <div className="anatomy-focus__check">
          <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M5 3h10v14H5z M8 6h4 M8 10h4 M8 13h3" fill="none" stroke="currentColor" strokeWidth="1.45" strokeLinecap="round" strokeLinejoin="round" /></svg>
          <div><strong>Clinical check</strong><p>{active.watchpoint}</p></div>
        </div>
        <small className="anatomy-focus__note">Schematic region inferred from recorded clinical information.</small>
      </div>
    </section>
  );
};
