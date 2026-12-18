import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  FileUp,
  Info,
  PlugZap,
  Server,
  UserPlus,
} from "lucide-react";
import { apiRequest, ApiError, getStoredToken } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { PatientIntelligenceDrawer } from "../components/PatientIntelligenceDrawer";

const TARGET_FIELD_LABELS: Record<string, string> = {
  encounter_id: "Encounter / IPD ID",
  patient_id: "Patient UHID / MRN",
  admit_date: "Admission Date*",
  discharge_date: "Discharge Date*",
  age: "Age (18-120)*",
  sex: "Sex (M/F/Other)*",
  payer_type: "Payer / Insurance",
  admission_type: "Admission Type",
  department: "Clinical Department*",
  primary_dx_code: "Primary ICD-10 Code*",
  primary_dx_desc: "Primary Diagnosis Text",
  secondary_dx_codes: "Secondary ICD-10 Codes",
  n_secondary_dx: "Secondary Dx Count",
  procedures: "Inpatient Procedures",
  length_of_stay_days: "Length of Stay (Days)",
  prior_admissions_6m: "Prior Admits (6m)",
  prior_admissions_12m: "Prior Admits (12m)",
  prior_ed_visits_12m: "Prior ED Visits (12m)",
  days_since_last_discharge: "Days Since Last Stay",
  discharge_disposition: "Discharge Disposition*",
  n_discharge_medications: "Discharge Meds Count",
  followup_scheduled: "Follow-up Scheduled (Y/N)",
  hb_g_dl: "Haemoglobin (g/dL)",
  creatinine_mg_dl: "Creatinine (mg/dL)",
  sodium_mmol_l: "Sodium (mmol/L)",
  potassium_mmol_l: "Potassium (mmol/L)",
  albumin_g_dl: "Albumin (g/dL)",
  hba1c_pct: "HbA1c (%)",
  wbc_10e9_l: "WBC (10^9/L)",
};

const QUICK_DX_PRESETS = [
  { code: "I50.0", label: "I50.0 — Heart Failure", dept: "General Medicine" },
  { code: "N18.5", label: "N18.5 — Chronic Kidney Disease", dept: "Nephrology" },
  { code: "J44.1", label: "J44.1 — COPD Exacerbation", dept: "Pulmonology" },
  { code: "E11.9", label: "E11.9 — Type 2 Diabetes", dept: "General Medicine" },
  { code: "I21.9", label: "I21.9 — Acute Coronary Syndrome", dept: "Cardiology" },
];

function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

async function fetchAuthedBlob(url: string, filename: string): Promise<void> {
  const tok = getStoredToken();
  const res = await fetch(url, {
    headers: tok ? { Authorization: `Bearer ${tok}` } : {},
  });
  if (!res.ok) {
    throw new Error(`Download failed (${res.status})`);
  }
  const blob = await res.blob();
  downloadBlob(blob, filename);
}

export const AddPatientsPage: React.FC<{ onWeekSelect?: (wk: string) => void }> = ({ onWeekSelect }) => {
  const { hasPermission } = useAuth();
  const { pushToast } = useToast();
  const qc = useQueryClient();

  const [tab, setTab] = useState<"single" | "bulk" | "api">("single");
  const [drawerEnc, setDrawerEnc] = useState<string | null>(null);

  // ---------------- Single Patient Guided Form State ----------------
  const [encounterId, setEncounterId] = useState("");
  const [patientId, setPatientId] = useState("");
  const [age, setAge] = useState(66);
  const [sex, setSex] = useState("M");
  const [payerType, setPayerType] = useState("PM-JAY (Ayushman Bharat)");
  const [admissionType, setAdmissionType] = useState("Emergency");
  const [department, setDepartment] = useState("General Medicine");
  const [admitDate, setAdmitDate] = useState("2025-11-24");
  const [dischargeDate, setDischargeDate] = useState("2025-11-29");
  const [primaryDxCode, setPrimaryDxCode] = useState("I50.0");
  const [secondaryDxCodes, setSecondaryDxCodes] = useState("E11.9,N18.3");
  const [procedures, setProcedures] = useState("IV loop diuretics");
  const [prior6m, setPrior6m] = useState(1);
  const [prior12m, setPrior12m] = useState(2);
  const [priorEd12m, setPriorEd12m] = useState(1);
  const [daysSinceLast, setDaysSinceLast] = useState<string>("45");
  const [medsCount, setMedsCount] = useState(8);
  const [disposition, setDisposition] = useState("Home");
  const [followup, setFollowup] = useState("N");
  const [enrollRecovery, setEnrollRecovery] = useState(false);

  // Optional Labs (blank = genuine missingness, never invented)
  const [hb, setHb] = useState("10.4");
  const [cr, setCr] = useState("1.55");
  const [na, setNa] = useState("135");
  const [k, setK] = useState("4.3");
  const [alb, setAlb] = useState("");
  const [hba1c, setHba1c] = useState("");
  const [wbc, setWbc] = useState("");

  const [singleResult, setSingleResult] = useState<any | null>(null);

  // ---------------- Bulk Import State ----------------
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [columnMapping, setColumnMapping] = useState<Record<string, string | null>>({});
  const [previewData, setPreviewData] = useState<any | null>(null);
  const [commitResult, setCommitResult] = useState<any | null>(null);
  const [skipInvalid, setSkipInvalid] = useState(true);

  const canWrite = hasPermission("onboarding:write");

  const batchesQ = useQuery({
    queryKey: ["onboarding-batches"],
    queryFn: () => apiRequest<{ items: any[] }>("/api/v1/onboarding/batches?limit=15"),
  });

  const calcLosDays = (() => {
    try {
      const a = new Date(admitDate).getTime();
      const d = new Date(dischargeDate).getTime();
      if (!Number.isNaN(a) && !Number.isNaN(d) && d >= a) {
        return Math.max(1, Math.round((d - a) / 86_400_000));
      }
    } catch {
      /* ignore */
    }
    return null;
  })();

  const optNum = (s: string) => {
    const t = s.trim();
    if (!t) return null;
    const v = Number(t);
    return Number.isFinite(v) ? v : null;
  };

  const singleMut = useMutation({
    mutationFn: () =>
      apiRequest<any>("/api/v1/onboarding/register", {
        method: "POST",
        body: JSON.stringify({
          encounter_id: encounterId.trim() || null,
          patient_id: patientId.trim() || null,
          admit_date: admitDate,
          discharge_date: dischargeDate,
          age,
          sex,
          payer_type: payerType,
          admission_type: admissionType,
          department,
          primary_dx_code: primaryDxCode.trim(),
          secondary_dx_codes: secondaryDxCodes.trim() || null,
          procedures: procedures.trim() || null,
          prior_admissions_6m: prior6m,
          prior_admissions_12m: Math.max(prior6m, prior12m),
          prior_ed_visits_12m: priorEd12m,
          days_since_last_discharge: optNum(daysSinceLast),
          discharge_disposition: disposition,
          n_discharge_medications: medsCount,
          followup_scheduled: followup || null,
          hb_g_dl: optNum(hb),
          creatinine_mg_dl: optNum(cr),
          sodium_mmol_l: optNum(na),
          potassium_mmol_l: optNum(k),
          albumin_g_dl: optNum(alb),
          hba1c_pct: optNum(hba1c),
          wbc_10e9_l: optNum(wbc),
          enroll_for_recovery: enrollRecovery,
        }),
      }),
    onSuccess: (res) => {
      setSingleResult(res);
      qc.invalidateQueries({ queryKey: ["weeks"] });
      qc.invalidateQueries({ queryKey: ["patients"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      qc.invalidateQueries({ queryKey: ["onboarding-batches"] });
      const wk = res.weeks_touched?.[0];
      if (wk && onWeekSelect) onWeekSelect(wk);
      pushToast(`Patient ${res.patients?.[0]?.encounter_id} registered & scored cleanly.`, "ok");
    },
    onError: (err) => pushToast(err instanceof ApiError ? err.detail : "Registration failed", "error"),
  });

  const previewMut = useMutation({
    mutationFn: async ({ file, mapping }: { file: File; mapping?: Record<string, string | null> }) => {
      const fd = new FormData();
      fd.append("file", file);
      if (mapping && Object.keys(mapping).length > 0) {
        fd.append("column_mapping", JSON.stringify(mapping));
      }
      const tok = getStoredToken();
      const res = await fetch("/api/v1/onboarding/preview", {
        method: "POST",
        headers: tok ? { Authorization: `Bearer ${tok}` } : {},
        body: fd,
      });
      const json = await res.json();
      if (!res.ok) throw new Error(json.detail || `Preview failed (${res.status})`);
      return json;
    },
    onSuccess: (data) => {
      setPreviewData(data);
      setCommitResult(null);
      if (data.column_mapping?.applied_mapping) {
        setColumnMapping(data.column_mapping.applied_mapping);
      }
      pushToast(`Validated ${data.total_rows} uploaded rows (${data.valid_count} valid, ${data.invalid_count} invalid).`, "ok");
    },
    onError: (e: Error) => pushToast(e.message, "error"),
  });

  const commitMut = useMutation({
    mutationFn: async () => {
      if (!selectedFile) throw new Error("Choose a CSV or Excel file first.");
      const fd = new FormData();
      fd.append("file", selectedFile);
      if (Object.keys(columnMapping).length > 0) {
        fd.append("column_mapping", JSON.stringify(columnMapping));
      }
      fd.append("skip_invalid", String(skipInvalid));
      const tok = getStoredToken();
      const res = await fetch("/api/v1/onboarding/commit", {
        method: "POST",
        headers: tok ? { Authorization: `Bearer ${tok}` } : {},
        body: fd,
      });
      const json = await res.json();
      if (!res.ok) throw new Error(json.detail || `Import failed (${res.status})`);
      return json;
    },
    onSuccess: (res) => {
      setCommitResult(res);
      qc.invalidateQueries({ queryKey: ["weeks"] });
      qc.invalidateQueries({ queryKey: ["patients"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      qc.invalidateQueries({ queryKey: ["onboarding-batches"] });
      const wk = res.weeks_touched?.[res.weeks_touched.length - 1];
      if (wk && onWeekSelect) onWeekSelect(wk);
      pushToast(`Predicted & onboarded ${res.valid_rows} synthetic discharge records (${res.inference_ms} ms).`, "ok");
    },
    onError: (e: Error) => pushToast(e.message, "error"),
  });

  const handleFilePicked = (f: File | null) => {
    setSelectedFile(f);
    setPreviewData(null);
    setCommitResult(null);
    setColumnMapping({});
    if (f && canWrite) {
      previewMut.mutate({ file: f });
    }
  };

  const singlePat = singleResult?.patients?.[0];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {/* Plain-English Orientation Banner */}
      <div className="glass-accent rounded-[14px] px-4 py-3 flex items-center justify-between gap-3 flex-wrap">
        <div style={{ fontSize: 13.5 }}>
          <strong>Add new synthetic patient discharges</strong> without touching raw spreadsheets manually. All records pass
          through the exact 95-feature preprocessing &amp; calibrated <span className="mono">h3_prod_v1.1.0</span> pipeline.
        </div>
        <span className="badge badge-teal">Synthetic Prototype Data Only · Never Retrains Frozen Model</span>
      </div>

      {!canWrite && (
        <div className="banner banner-danger" role="alert">
          <AlertTriangle size={16} />
          <div>
            Your current role can inspect onboarding history, while registering or importing patients requires{" "}
            <strong>Care Coordinator</strong>, <strong>Clinical Reviewer</strong>, or <strong>Admin</strong> sign-in.
          </div>
        </div>
      )}

      {/* Pathway Selector */}
      <div className="segmented" role="tablist" aria-label="Patient data onboarding pathways">
        <button type="button" className={`segmented-btn ${tab === "single" ? "active" : ""}`} onClick={() => setTab("single")}>
          <UserPlus size={14} /> Individual Discharge Form
        </button>
        <button type="button" className={`segmented-btn ${tab === "bulk" ? "active" : ""}`} onClick={() => setTab("bulk")}>
          <FileSpreadsheet size={14} /> Bulk CSV / Excel Import
        </button>
        <button type="button" className={`segmented-btn ${tab === "api" ? "active" : ""}`} onClick={() => setTab("api")}>
          <Server size={14} /> Hospital System API (HIS / EHR)
        </button>
      </div>

      {/* ============================ PATHWAY 1: SINGLE PATIENT ============================ */}
      {tab === "single" && (
        <div className="grid-asym-bottom" style={{ alignItems: "start" }}>
          <div className="panel" style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <div className="panel-header" style={{ marginBottom: 0 }}>
              <div>
                <h2 className="panel-title">Guided Patient Discharge Form</h2>
                <div className="panel-sub">
                  Fields marked <span style={{ color: "var(--danger)" }}>*</span> are required. Leave labs blank if not ordered—missing values are preserved honestly.
                </div>
              </div>
              {calcLosDays !== null && (
                <span className="badge badge-neutral mono">Auto LOS: {calcLosDays} day(s)</span>
              )}
            </div>

            {/* Section A: Demographics & Admission */}
            <div>
              <div style={{ fontSize: 12, fontWeight: 700, textTransform: "uppercase", color: "var(--accent)", marginBottom: 8 }}>
                1. Patient &amp; Admission Details
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(175px, 1fr))", gap: 10 }}>
                <label style={{ fontSize: 12, fontWeight: 600 }}>
                  Encounter ID (auto if blank)
                  <input className="input mono" style={{ width: "100%", marginTop: 3 }} placeholder="e.g. IPD-SYN-1001" value={encounterId} onChange={(e) => setEncounterId(e.target.value)} />
                </label>
                <label style={{ fontSize: 12, fontWeight: 600 }}>
                  Patient UHID (auto if blank)
                  <input className="input mono" style={{ width: "100%", marginTop: 3 }} placeholder="e.g. UHID-SYN-1001" value={patientId} onChange={(e) => setPatientId(e.target.value)} />
                </label>
                <label style={{ fontSize: 12, fontWeight: 600 }}>
                  Age (18-120)*
                  <input type="number" min={18} max={120} className="input mono" style={{ width: "100%", marginTop: 3 }} value={age} onChange={(e) => setAge(Number(e.target.value))} />
                </label>
                <label style={{ fontSize: 12, fontWeight: 600 }}>
                  Sex*
                  <select className="select" style={{ width: "100%", marginTop: 3 }} value={sex} onChange={(e) => setSex(e.target.value)}>
                    <option value="M">Male (M)</option>
                    <option value="F">Female (F)</option>
                    <option value="Other">Other</option>
                  </select>
                </label>
                <label style={{ fontSize: 12, fontWeight: 600 }}>
                  Department*
                  <select className="select" style={{ width: "100%", marginTop: 3 }} value={department} onChange={(e) => setDepartment(e.target.value)}>
                    {["General Medicine", "Cardiology", "Nephrology", "Pulmonology", "Surgery", "Orthopaedics", "Obstetrics & Gynaecology", "Oncology", "Neurology"].map((d) => (
                      <option key={d} value={d}>{d}</option>
                    ))}
                  </select>
                </label>
                <label style={{ fontSize: 12, fontWeight: 600 }}>
                  Admission Type
                  <select className="select" style={{ width: "100%", marginTop: 3 }} value={admissionType} onChange={(e) => setAdmissionType(e.target.value)}>
                    <option value="Emergency">Emergency</option>
                    <option value="Elective">Elective</option>
                    <option value="Transfer">Transfer</option>
                  </select>
                </label>
                <label style={{ fontSize: 12, fontWeight: 600 }}>
                  Payer / Scheme
                  <select className="select" style={{ width: "100%", marginTop: 3 }} value={payerType} onChange={(e) => setPayerType(e.target.value)}>
                    {["PM-JAY (Ayushman Bharat)", "Self-pay", "CGHS/ESIS", "Employer/Corporate", "Private insurance"].map((p) => (
                      <option key={p} value={p}>{p}</option>
                    ))}
                  </select>
                </label>
                <label style={{ fontSize: 12, fontWeight: 600 }}>
                  Admit Date*
                  <input type="date" className="input mono" style={{ width: "100%", marginTop: 3 }} value={admitDate} onChange={(e) => setAdmitDate(e.target.value)} />
                </label>
                <label style={{ fontSize: 12, fontWeight: 600 }}>
                  Discharge Date*
                  <input type="date" className="input mono" style={{ width: "100%", marginTop: 3 }} value={dischargeDate} onChange={(e) => setDischargeDate(e.target.value)} />
                </label>
              </div>
            </div>

            {/* Section B: Diagnoses & History */}
            <div style={{ borderTop: "1px solid var(--hairline)", paddingTop: 12 }}>
              <div style={{ fontSize: 12, fontWeight: 700, textTransform: "uppercase", color: "var(--accent)", marginBottom: 6 }}>
                2. Diagnoses &amp; Prior Hospital History
              </div>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 8 }}>
                {QUICK_DX_PRESETS.map((pr) => (
                  <button
                    key={pr.code}
                    type="button"
                    className={`btn btn-sm ${primaryDxCode === pr.code ? "btn-primary" : ""}`}
                    onClick={() => { setPrimaryDxCode(pr.code); setDepartment(pr.dept); }}
                  >
                    {pr.label}
                  </button>
                ))}
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(175px, 1fr))", gap: 10 }}>
                <label style={{ fontSize: 12, fontWeight: 600 }}>
                  Primary ICD-10 / Abbr*
                  <input className="input mono" style={{ width: "100%", marginTop: 3 }} value={primaryDxCode} onChange={(e) => setPrimaryDxCode(e.target.value)} />
                </label>
                <label style={{ fontSize: 12, fontWeight: 600 }}>
                  Secondary ICD-10 Codes
                  <input className="input mono" style={{ width: "100%", marginTop: 3 }} placeholder="Comma separated, e.g. E11.9,I10" value={secondaryDxCodes} onChange={(e) => setSecondaryDxCodes(e.target.value)} />
                </label>
                <label style={{ fontSize: 12, fontWeight: 600 }}>
                  Inpatient Procedures (Optional)
                  <input className="input" style={{ width: "100%", marginTop: 3 }} value={procedures} onChange={(e) => setProcedures(e.target.value)} />
                </label>
                <label style={{ fontSize: 12, fontWeight: 600 }}>
                  Prior Admits (6m)
                  <input type="number" min={0} className="input mono" style={{ width: "100%", marginTop: 3 }} value={prior6m} onChange={(e) => setPrior6m(Number(e.target.value))} />
                </label>
                <label style={{ fontSize: 12, fontWeight: 600 }}>
                  Prior Admits (12m)
                  <input type="number" min={0} className="input mono" style={{ width: "100%", marginTop: 3 }} value={prior12m} onChange={(e) => setPrior12m(Number(e.target.value))} />
                </label>
                <label style={{ fontSize: 12, fontWeight: 600 }}>
                  Prior ED Visits (12m)
                  <input type="number" min={0} className="input mono" style={{ width: "100%", marginTop: 3 }} value={priorEd12m} onChange={(e) => setPriorEd12m(Number(e.target.value))} />
                </label>
                <label style={{ fontSize: 12, fontWeight: 600 }}>
                  Days Since Last Stay (blank=none)
                  <input className="input mono" style={{ width: "100%", marginTop: 3 }} placeholder="Blank if no prior" value={daysSinceLast} onChange={(e) => setDaysSinceLast(e.target.value)} />
                </label>
              </div>
            </div>

            {/* Section C: Laboratory Results (Optional) */}
            <div style={{ borderTop: "1px solid var(--hairline)", paddingTop: 12 }}>
              <div style={{ fontSize: 12, fontWeight: 700, textTransform: "uppercase", color: "var(--accent)", marginBottom: 8 }}>
                3. Discharge Laboratory Results (Optional — Blank Stays Missing)
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(145px, 1fr))", gap: 10 }}>
                <label style={{ fontSize: 12, fontWeight: 600 }}>Hb (g/dL) <input className="input mono" style={{ width: "100%", marginTop: 3 }} placeholder="Optional" value={hb} onChange={(e) => setHb(e.target.value)} /></label>
                <label style={{ fontSize: 12, fontWeight: 600 }}>Creatinine (mg/dL) <input className="input mono" style={{ width: "100%", marginTop: 3 }} placeholder="Optional" value={cr} onChange={(e) => setCr(e.target.value)} /></label>
                <label style={{ fontSize: 12, fontWeight: 600 }}>Sodium (mmol/L) <input className="input mono" style={{ width: "100%", marginTop: 3 }} placeholder="Optional" value={na} onChange={(e) => setNa(e.target.value)} /></label>
                <label style={{ fontSize: 12, fontWeight: 600 }}>Potassium (mmol/L) <input className="input mono" style={{ width: "100%", marginTop: 3 }} placeholder="Optional" value={k} onChange={(e) => setK(e.target.value)} /></label>
                <label style={{ fontSize: 12, fontWeight: 600 }}>Albumin (g/dL) <input className="input mono" style={{ width: "100%", marginTop: 3 }} placeholder="Optional" value={alb} onChange={(e) => setAlb(e.target.value)} /></label>
                <label style={{ fontSize: 12, fontWeight: 600 }}>HbA1c (%) <input className="input mono" style={{ width: "100%", marginTop: 3 }} placeholder="Optional" value={hba1c} onChange={(e) => setHba1c(e.target.value)} /></label>
                <label style={{ fontSize: 12, fontWeight: 600 }}>WBC (10^9/L) <input className="input mono" style={{ width: "100%", marginTop: 3 }} placeholder="Optional" value={wbc} onChange={(e) => setWbc(e.target.value)} /></label>
              </div>
            </div>

            {/* Section D: Medications & Discharge */}
            <div style={{ borderTop: "1px solid var(--hairline)", paddingTop: 12 }}>
              <div style={{ fontSize: 12, fontWeight: 700, textTransform: "uppercase", color: "var(--accent)", marginBottom: 8 }}>
                4. Medications &amp; Discharge Plan
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(185px, 1fr))", gap: 10 }}>
                <label style={{ fontSize: 12, fontWeight: 600 }}>
                  Discharge Medications Count
                  <input type="number" min={0} className="input mono" style={{ width: "100%", marginTop: 3 }} value={medsCount} onChange={(e) => setMedsCount(Number(e.target.value))} />
                </label>
                <label style={{ fontSize: 12, fontWeight: 600 }}>
                  Discharge Disposition*
                  <select className="select" style={{ width: "100%", marginTop: 3 }} value={disposition} onChange={(e) => setDisposition(e.target.value)}>
                    <option value="Home">Home</option>
                    <option value="Home with self-care advice">Home with self-care advice</option>
                    <option value="Home Health Care">Home Health Care</option>
                    <option value="LAMA / DAMA (left against medical advice)">LAMA / DAMA (left against medical advice)</option>
                    <option value="Transferred to skilled facility">Transferred to skilled facility</option>
                  </select>
                </label>
                <label style={{ fontSize: 12, fontWeight: 600 }}>
                  Follow-up Appointment
                  <select className="select" style={{ width: "100%", marginTop: 3 }} value={followup} onChange={(e) => setFollowup(e.target.value)}>
                    <option value="N">Not Scheduled (N)</option>
                    <option value="Y">Scheduled (Y)</option>
                    <option value="">Blank / Unrecorded</option>
                  </select>
                </label>
              </div>
              <label style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 12, fontSize: 13 }}>
                <input type="checkbox" checked={enrollRecovery} onChange={(e) => setEnrollRecovery(e.target.checked)} />
                Generate time-limited Recovery Monitoring enrollment code immediately after prediction
              </label>
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end", gap: 10 }}>
              <button
                type="button"
                className="btn btn-primary"
                disabled={!canWrite || singleMut.isPending}
                onClick={() => singleMut.mutate()}
              >
                <UserPlus size={15} /> {singleMut.isPending ? "Running ML Inference & Saving..." : "Register Patient & Predict Readmission Risk"}
              </button>
            </div>
          </div>

          {/* Right Result Card */}
          <div className="panel" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <h3 className="panel-title">Prediction &amp; Recommended Care Action</h3>
            {!singlePat ? (
              <div className="panel-sub">
                Complete the discharge form and submit to calculate calibrated <span className="mono">h3_prod_v1.1.0</span>{" "}
                readmission risk, TreeSHAP risk factors, and persist the patient into their discharge week queue.
              </div>
            ) : (
              <>
                <div className="glass-accent rounded-[14px] p-4">
                  <div className="mono" style={{ fontSize: 11.5, color: "var(--ink-secondary)" }}>
                    {singlePat.encounter_id} · Week {singlePat.discharge_week_start}
                  </div>
                  <div style={{ fontSize: 30, fontWeight: 700, color: singlePat.calibrated_risk_score >= 0.2 ? "#C96A52" : "#287C78", marginTop: 4 }}>
                    {(singlePat.calibrated_risk_score * 100).toFixed(1)}%
                  </div>
                  <div style={{ fontSize: 12.5, color: "var(--ink-secondary)" }}>
                    30-day unplanned risk · Model <span className="mono">{singlePat.model_version}</span>
                  </div>
                  <div style={{ fontSize: 11.5, color: "var(--ink-muted)", marginTop: 4 }}>
                    Recommended Action: <strong>{singlePat.primary_intervention}</strong>
                  </div>
                </div>

                <div>
                  <div style={{ fontSize: 12.5, fontWeight: 600, marginBottom: 4 }}>Top Model Risk Contributors (Non-Causal)</div>
                  <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12.5, color: "var(--ink-secondary)" }}>
                    {(singlePat.risk_increasing_drivers ?? []).slice(0, 4).map((d: any, idx: number) => (
                      <li key={idx}>
                        {d.readable} (<span className="mono">+{d.shap_log_odds_raw_model}</span>)
                      </li>
                    ))}
                  </ul>
                </div>

                {singleResult.recovery_enrollment_code && (
                  <div className="glass-subtle rounded-[10px] p-3">
                    <div style={{ fontSize: 12, fontWeight: 600 }}>Mobile App Enrollment Code</div>
                    <div className="mono" style={{ fontSize: 20, fontWeight: 700, color: "var(--accent)", marginTop: 2 }}>
                      {singleResult.recovery_enrollment_code.enrollment_code}
                    </div>
                  </div>
                )}

                <button type="button" className="btn btn-primary btn-sm" onClick={() => setDrawerEnc(singlePat.encounter_id)}>
                  Open Full Patient Journey <ArrowRight size={14} />
                </button>
              </>
            )}
          </div>
        </div>
      )}

      {/* ============================ PATHWAY 2: BULK IMPORT ============================ */}
      {tab === "bulk" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div className="panel">
            <div className="panel-header">
              <div>
                <h2 className="panel-title">Bulk Synthetic Discharge Upload (CSV &amp; Excel .xlsx)</h2>
                <div className="panel-sub">
                  Upload hundreds of discharge records cleanly. Automatic header suggestions, date/unit checks, and missing-value rules match training.
                </div>
              </div>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() =>
                    fetchAuthedBlob("/api/v1/onboarding/template.csv", "hc03_discharge_onboarding_template.csv").catch((e) =>
                      pushToast(e.message, "error")
                    )
                  }
                >
                  <Download size={13} /> Sample CSV Template
                </button>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() =>
                    fetchAuthedBlob("/api/v1/onboarding/template.xlsx", "hc03_discharge_onboarding_template.xlsx").catch((e) =>
                      pushToast(e.message, "error")
                    )
                  }
                >
                  <Download size={13} /> Sample Excel (.xlsx)
                </button>
              </div>
            </div>

            <div style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "center" }}>
              <label className="btn" style={{ cursor: "pointer" }}>
                <FileUp size={15} /> {selectedFile ? `Selected: ${selectedFile.name}` : "Choose CSV or Excel (.xlsx) File"}
                <input
                  type="file"
                  accept=".csv,.xlsx,.xlsm"
                  style={{ display: "none" }}
                  disabled={!canWrite}
                  onChange={(e) => handleFilePicked(e.target.files?.[0] || null)}
                />
              </label>

              {selectedFile && (
                <button
                  type="button"
                  className="btn btn-sm"
                  disabled={previewMut.isPending}
                  onClick={() => previewMut.mutate({ file: selectedFile, mapping: columnMapping })}
                >
                  {previewMut.isPending ? "Validating & Formatting..." : "Re-run Validation Preview"}
                </button>
              )}

              {previewData && previewData.valid_count > 0 && (
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={!canWrite || commitMut.isPending}
                  onClick={() => commitMut.mutate()}
                >
                  <CheckCircle2 size={15} />{" "}
                  {commitMut.isPending
                    ? "Running Batch ML Inference..."
                    : `Predict & Import ${previewData.valid_count} Valid Record(s)`}
                </button>
              )}
            </div>

            {previewData && (
              <div style={{ marginTop: 12, display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
                <span className="badge badge-neutral">Total rows: {previewData.total_rows}</span>
                <span className="badge badge-ok">Valid: {previewData.valid_count}</span>
                <span className={`badge ${previewData.invalid_count > 0 ? "badge-danger" : "badge-neutral"}`}>
                  Invalid: {previewData.invalid_count}
                </span>
                <span className="badge badge-teal">
                  ICD-10 mapped: {previewData.cleaning_summary?.icd10_mapped_rows ?? 0}
                </span>
                <span className="badge badge-neutral">
                  Duplicates checked: {previewData.duplication_summary?.high_confidence_pairs ?? 0}
                </span>
                {previewData.invalid_count > 0 && (
                  <>
                    <label style={{ fontSize: 12.5, display: "flex", alignItems: "center", gap: 5 }}>
                      <input type="checkbox" checked={skipInvalid} onChange={(e) => setSkipInvalid(e.target.checked)} />
                      Skip invalid rows on import
                    </label>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() =>
                        downloadBlob(
                          new Blob([previewData.validation_error_report_csv], { type: "text/csv" }),
                          "hc03_validation_errors.csv"
                        )
                      }
                    >
                      <Download size={13} /> Download Validation Error Report
                    </button>
                  </>
                )}
              </div>
            )}
          </div>

          {/* Column Mapping Editor */}
          {previewData?.column_mapping && (
            <details className="panel" open={previewData.column_mapping.missing_mandatory_targets?.length > 0}>
              <summary style={{ cursor: "pointer", fontWeight: 600, fontSize: 13.5 }}>
                Column Mapping Suggestions ({previewData.column_mapping.source_columns.length} columns detected
                {previewData.column_mapping.missing_mandatory_targets?.length > 0
                  ? ` · ${previewData.column_mapping.missing_mandatory_targets.length} mandatory field(s) missing`
                  : " · All mandatory fields mapped"})
              </summary>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))", gap: 8, marginTop: 12 }}>
                {previewData.column_mapping.source_columns.map((src: string) => {
                  const mapped = columnMapping[src] ?? previewData.column_mapping.applied_mapping?.[src] ?? "";
                  const conf = previewData.column_mapping.mapping_confidence?.[src] || "unmapped";
                  return (
                    <div key={src} className="glass-subtle rounded-[10px] p-2.5" style={{ fontSize: 12 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
                        <strong className="mono">{src}</strong>
                        <span className={`badge ${conf === "exact" ? "badge-ok" : conf === "synonym" ? "badge-teal" : "badge-neutral"}`}>
                          {conf}
                        </span>
                      </div>
                      <select
                        className="select"
                        style={{ width: "100%", fontSize: 12 }}
                        value={mapped || ""}
                        onChange={(e) => setColumnMapping((prev) => ({ ...prev, [src]: e.target.value || null }))}
                      >
                        <option value="">-- Ignore / Unmapped --</option>
                        {Object.entries(TARGET_FIELD_LABELS).map(([k, lbl]) => (
                          <option key={k} value={k}>
                            {lbl} ({k})
                          </option>
                        ))}
                      </select>
                    </div>
                  );
                })}
              </div>
            </details>
          )}

          {/* Row Validation Preview Table */}
          {previewData && (
            <div className="panel" style={{ padding: "16px 0 8px" }}>
              <div style={{ padding: "0 20px 10px" }}>
                <h3 className="panel-title">Upload Preview (First {previewData.preview_rows?.length ?? 0} Rows)</h3>
              </div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Row</th>
                      <th>Encounter ID</th>
                      <th>Discharge Date</th>
                      <th>Department</th>
                      <th>ICD-10</th>
                      <th>Age</th>
                      <th>Validation Status &amp; Notes</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(previewData.preview_rows ?? []).map((pr: any) => (
                      <tr key={pr.row_number}>
                        <td className="mono">#{pr.row_number}</td>
                        <td className="mono">{pr.encounter_id}</td>
                        <td className="mono">{pr.discharge_date || "—"}</td>
                        <td>{pr.department || "—"}</td>
                        <td className="mono">{pr.primary_dx_norm || pr.primary_dx_code || "—"}</td>
                        <td className="num">{pr.age ?? "—"}</td>
                        <td>
                          <span className={`badge ${pr.status === "valid" ? "badge-ok" : pr.status === "warning" ? "badge-warn" : "badge-danger"}`}>
                            {pr.status}
                          </span>{" "}
                          <span style={{ fontSize: 12, color: pr.status === "invalid" ? "var(--danger)" : "var(--ink-secondary)" }}>
                            {[...(pr.errors ?? []), ...(pr.warnings ?? [])].join(" · ")}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Committed Batch Predictions Table */}
          {commitResult && (
            <div className="panel" style={{ padding: "16px 0 8px" }}>
              <div style={{ padding: "0 20px 10px", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
                <div>
                  <h3 className="panel-title">Imported Cohort ML Predictions ({commitResult.valid_rows} saved)</h3>
                  <div className="panel-sub">
                    Weeks updated: <span className="mono">{(commitResult.weeks_touched || []).join(", ")}</span> · Model{" "}
                    <span className="mono">{commitResult.model_version}</span>
                  </div>
                </div>
              </div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Encounter</th>
                      <th>Discharge Week</th>
                      <th>Department</th>
                      <th>Calibrated Risk</th>
                      <th>Recommended Action</th>
                      <th>Inspect</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(commitResult.patients ?? []).map((p: any) => (
                      <tr key={p.encounter_id}>
                        <td className="mono">{p.encounter_id}</td>
                        <td className="mono">{p.discharge_week_start}</td>
                        <td>{p.department}</td>
                        <td>
                          <span className={`badge ${p.calibrated_risk_score >= 0.2 ? "badge-danger" : "badge-teal"}`}>
                            {(p.calibrated_risk_score * 100).toFixed(1)}%
                          </span>
                        </td>
                        <td>{p.primary_intervention}</td>
                        <td>
                          <button type="button" className="btn btn-sm" onClick={() => setDrawerEnc(p.encounter_id)}>
                            Care Story
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* ============================ PATHWAY 3: HIS API ============================ */}
      {tab === "api" && (
        <div className="grid-2">
          <div className="panel">
            <div className="panel-header">
              <div>
                <h2 className="panel-title">Authenticated HIS / EHR Ingestion API</h2>
                <div className="panel-sub">Documented REST integration pathway for hospital discharge feeds</div>
              </div>
              <PlugZap size={18} color="var(--accent)" />
            </div>
            <div className="glass-subtle rounded-[10px] p-3" style={{ fontSize: 12.5, marginBottom: 12 }}>
              <Info size={14} style={{ display: "inline", verticalAlign: "middle", marginRight: 6 }} />
              <strong>Honest Integration Boundary:</strong> This REST endpoint (<span className="mono">POST /api/v1/integrations/discharges</span>)
              is implemented and verified in automated tests; it is not connected to an external hospital EHR in this synthetic hackathon prototype.
            </div>
            <pre className="mono" style={{ fontSize: 11.5, background: "var(--paper-subtle)", padding: 12, borderRadius: 8, overflowX: "auto" }}>
{`POST /api/v1/integrations/discharges
Authorization: Bearer <JWT with onboarding:write>
Content-Type: application/json

{
  "source_system": "hospital_his_v2",
  "records": [{
    "encounter_id": "IPD-HIS-9001",
    "patient_id": "UHID-HIS-9001",
    "admit_date": "2025-11-24",
    "discharge_date": "2025-11-28",
    "age": 69, "sex": "F",
    "department": "General Medicine",
    "primary_dx_code": "I50.0",
    "discharge_disposition": "Home",
    "n_discharge_medications": 9
  }]
}`}
            </pre>
          </div>

          <div className="panel">
            <h3 className="panel-title">Recent Onboarding Batches</h3>
            {(batchesQ.data?.items ?? []).length === 0 ? (
              <div className="panel-sub" style={{ marginTop: 8 }}>No custom patient registrations or bulk uploads committed yet in this database.</div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 10 }}>
                {(batchesQ.data?.items ?? []).map((b: any) => (
                  <div key={b.batch_id} className="glass-subtle rounded-[10px] p-3" style={{ fontSize: 12.5 }}>
                    <div style={{ display: "flex", justifyContent: "space-between" }}>
                      <strong className="mono">{b.batch_id}</strong>
                      <span className="badge badge-teal">{b.source_pathway}</span>
                    </div>
                    <div style={{ color: "var(--ink-secondary)", marginTop: 4 }}>
                      File/Source: {b.filename} · Valid: <strong>{b.valid_rows}</strong>/{b.total_rows} · By {b.submitted_by}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      <PatientIntelligenceDrawer encounterId={drawerEnc} onClose={() => setDrawerEnc(null)} />
    </div>
  );
};
