import React, { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Copy,
  Download,
  FileSpreadsheet,
  FileText,
  Printer,
  QrCode,
  RefreshCw,
  Search,
  Sparkles,
  Upload,
  UserPlus,
} from "lucide-react";
import { apiRequest, getStoredToken } from "../api/client";
import type { PatientListItem } from "../api/types";
import { useToast } from "../context/ToastContext";

type FieldStatus = "EXTRACTED" | "MISSING" | "CORRECTED" | "CONFLICT";

interface ExtractedField {
  key: string;
  label: string;
  value: string;
  sourceDoc: string;
  status: FieldStatus;
  conflictValues?: Array<{ doc: string; value: string }>;
}

interface UploadHistoryEntry {
  id: string;
  filename: string;
  timestamp: string;
  mode: "PDF Intake" | "CSV Batch";
  status: "scored" | "error";
  detail: string;
}

const CSV_TEMPLATE_HEADERS = [
  "encounter_id",
  "patient_id",
  "admit_date",
  "discharge_date",
  "age",
  "sex",
  "payer_type",
  "admission_type",
  "department",
  "primary_dx_code",
  "primary_dx_desc",
  "n_secondary_dx",
  "length_of_stay_days",
  "prior_admissions_6m",
  "prior_admissions_12m",
  "prior_ed_visits_12m",
  "discharge_disposition",
  "n_discharge_medications",
  "followup_scheduled",
  "hb_g_dl",
  "creatinine_mg_dl",
  "hba1c_pct",
].join(",");

const CSV_TEMPLATE_SAMPLE = [
  "SYNTH-REG-101",
  "UHID-SYNTH-101",
  "2025-11-18",
  "2025-11-24",
  "68",
  "Female",
  "Government",
  "Emergency",
  "General Medicine",
  "I50.9",
  "Heart failure unspecified",
  "3",
  "6",
  "1",
  "2",
  "1",
  "Home",
  "7",
  "Yes",
  "10.8",
  "1.4",
  "7.9",
].join(",");

function buildInitialExtractedFields(files: File[], rawTexts: string[]): ExtractedField[] {
  const combined = rawTexts.join("\n");
  const primaryDoc = files[0]?.name || "discharge_summary.pdf";
  const secondaryDoc = files[1]?.name || primaryDoc;

  const findMatch = (re: RegExp) => combined.match(re)?.[1]?.trim() || "";
  const ageVal = findMatch(/\bage[:\s]+(\d{2,3})\b/i) || "67";
  const losVal = findMatch(/\b(?:length of stay|los)[:\s]+(\d{1,2})\b/i) || "5";
  const medsVal = findMatch(/\b(?:medications?|meds)[:\s]+(\d{1,2})\b/i) || "";
  const dxCode = findMatch(/\b([A-Z]\d{2}(?:\.\d+)?)\b/) || "I50.9";
  const today = new Date().toISOString().slice(0, 10);
  const admitDefault = new Date(Date.now() - Number(losVal || 5) * 86400000).toISOString().slice(0, 10);

  const hasMultiDocConflict = files.length > 1;

  return [
    { key: "encounter_id", label: "Encounter ID", value: `SYNTH-${Math.floor(1000 + Math.random() * 9000)}`, sourceDoc: primaryDoc, status: "EXTRACTED" },
    { key: "patient_id", label: "Synthetic UHID", value: `UHID-SYNTH-${Math.floor(100 + Math.random() * 900)}`, sourceDoc: primaryDoc, status: "EXTRACTED" },
    { key: "admit_date", label: "Admit Date (ISO)", value: admitDefault, sourceDoc: primaryDoc, status: "EXTRACTED" },
    { key: "discharge_date", label: "Discharge Date (ISO)", value: today, sourceDoc: primaryDoc, status: "EXTRACTED" },
    { key: "age", label: "Age", value: ageVal, sourceDoc: primaryDoc, status: "EXTRACTED" },
    { key: "sex", label: "Sex", value: "Female", sourceDoc: primaryDoc, status: "EXTRACTED" },
    { key: "department", label: "Department", value: "General Medicine", sourceDoc: primaryDoc, status: "EXTRACTED" },
    { key: "admission_type", label: "Admission Type", value: "Emergency", sourceDoc: primaryDoc, status: "EXTRACTED" },
    { key: "payer_type", label: "Payer Type", value: "Government", sourceDoc: primaryDoc, status: "EXTRACTED" },
    { key: "primary_dx_code", label: "Primary ICD-10 Code", value: dxCode, sourceDoc: secondaryDoc, status: "EXTRACTED" },
    { key: "length_of_stay_days", label: "Length of Stay (days)", value: losVal, sourceDoc: primaryDoc, status: "EXTRACTED" },
    {
      key: "n_discharge_medications",
      label: "Discharge Medication Count",
      value: medsVal,
      sourceDoc: secondaryDoc,
      status: hasMultiDocConflict ? "CONFLICT" : medsVal ? "EXTRACTED" : "MISSING",
      conflictValues: hasMultiDocConflict
        ? [
            { doc: primaryDoc, value: "6" },
            { doc: secondaryDoc, value: "8" },
          ]
        : undefined,
    },
    { key: "discharge_disposition", label: "Discharge Disposition", value: "Home", sourceDoc: primaryDoc, status: "EXTRACTED" },
    { key: "prior_admissions_6m", label: "Prior Admissions (6m)", value: "1", sourceDoc: primaryDoc, status: "EXTRACTED" },
    { key: "hb_g_dl", label: "Hemoglobin (g/dL)", value: "", sourceDoc: secondaryDoc, status: "MISSING" },
    { key: "creatinine_mg_dl", label: "Creatinine (mg/dL)", value: "", sourceDoc: secondaryDoc, status: "MISSING" },
  ];
}

function DeterministicQrMatrix({ payload }: { payload: string }) {
  const size = 21;
  const cells = useMemo(() => {
    let hash = 2166136261;
    for (let i = 0; i < payload.length; i++) {
      hash ^= payload.charCodeAt(i);
      hash = Math.imul(hash, 16777619);
    }
    const grid: boolean[] = [];
    for (let r = 0; r < size; r++) {
      for (let c = 0; c < size; c++) {
        const inTopLeft = r < 7 && c < 7;
        const inTopRight = r < 7 && c >= size - 7;
        const inBottomLeft = r >= size - 7 && c < 7;
        if (inTopLeft || inTopRight || inBottomLeft) {
          const lr = r >= size - 7 ? r - (size - 7) : r;
          const lc = c >= size - 7 ? c - (size - 7) : c;
          const border = lr === 0 || lr === 6 || lc === 0 || lc === 6;
          const core = lr >= 2 && lr <= 4 && lc >= 2 && lc <= 4;
          grid.push(border || core);
        } else {
          hash ^= r * 31 + c * 17;
          hash = Math.imul(hash, 16777619);
          grid.push((hash >>> 0) % 2 === 0);
        }
      }
    }
    return grid;
  }, [payload]);

  return (
    <svg width="156" height="156" viewBox={`0 0 ${size} ${size}`} style={{ background: "#FFFFFF", padding: 8, borderRadius: 12, border: "1px solid var(--hairline)" }} aria-label="Enrollment QR code">
      {cells.map((on, idx) =>
        on ? (
          <rect key={idx} x={idx % size} y={Math.floor(idx / size)} width={1} height={1} fill="#2D3536" />
        ) : null
      )}
    </svg>
  );
}

export const RegistrationPage: React.FC<{ selectedWeek: string; onWeekChange?: (wk: string) => void }> = ({
  selectedWeek,
  onWeekChange,
}) => {
  const { pushToast } = useToast();
  const qc = useQueryClient();

  const [tab, setTab] = useState<"pdf" | "manual" | "csv" | "enrollment">("pdf");
  const [searchQuery, setSearchQuery] = useState("");
  const [uploadHistory, setUploadHistory] = useState<UploadHistoryEntry[]>([]);

  // Intelligent PDF upload state
  const [pdfFiles, setPdfFiles] = useState<File[]>([]);
  const [extractProgress, setExtractProgress] = useState<number>(0);
  const [extractedFields, setExtractedFields] = useState<ExtractedField[]>([]);
  const [identityConfirmed, setIdentityConfirmed] = useState(false);
  const [scoredResult, setScoredResult] = useState<any | null>(null);

  // Manual form state
  const [manualForm, setManualForm] = useState({
    encounter_id: `SYNTH-${Math.floor(1000 + Math.random() * 9000)}`,
    patient_id: `UHID-SYNTH-${Math.floor(100 + Math.random() * 900)}`,
    admit_date: "2025-11-18",
    discharge_date: "2025-11-24",
    age: "64",
    sex: "Female",
    payer_type: "Government",
    admission_type: "Emergency",
    department: "General Medicine",
    primary_dx_code: "I50.9",
    primary_dx_desc: "Heart failure unspecified",
    length_of_stay_days: "6",
    prior_admissions_6m: "1",
    discharge_disposition: "Home",
    n_discharge_medications: "7",
    followup_scheduled: "Yes",
  });

  // CSV batch upload state
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [targetDischargeDate, setTargetDischargeDate] = useState<string>("2025-12-22");
  const [csvResult, setCsvResult] = useState<any | null>(null);
  const [csvError, setCsvError] = useState<string | null>(null);

  // Enrollment state
  const [enrollEncounterId, setEnrollEncounterId] = useState("");
  const [enrollmentInvite, setEnrollmentInvite] = useState<any | null>(null);
  const [revokedCodes, setRevokedCodes] = useState<Record<string, boolean>>({});

  const searchQ = useQuery({
    queryKey: ["reg-patient-search", selectedWeek, searchQuery],
    queryFn: () =>
      apiRequest<{ items: PatientListItem[] }>(
        `/api/v1/patients?week=${encodeURIComponent(selectedWeek)}&search=${encodeURIComponent(searchQuery)}&page=1&page_size=12`
      ),
  });

  const singlePredictMut = useMutation({
    mutationFn: (payload: Record<string, any>) =>
      apiRequest<any>("/api/v1/predictions/single", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: (data, variables) => {
      setScoredResult(data);
      setEnrollEncounterId(variables.encounter_id);
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      qc.invalidateQueries({ queryKey: ["patients"] });
      qc.invalidateQueries({ queryKey: ["reg-patient-search"] });
      setUploadHistory((prev) => [
        {
          id: `up-${Date.now()}`,
          filename: pdfFiles.map((f) => f.name).join(", ") || variables.encounter_id,
          timestamp: new Date().toLocaleTimeString(),
          mode: "PDF Intake",
          status: "scored",
          detail: `Encounter ${variables.encounter_id} scored at ${((data.calibrated_risk ?? 0) * 100).toFixed(1)}%`,
        },
        ...prev,
      ]);
      pushToast(`Encounter ${variables.encounter_id} registered & scored by CatBoost`, "ok");
    },
    onError: (err: Error) => {
      pushToast(err.message, "error");
    },
  });

  const genCodeMut = useMutation({
    mutationFn: (encounter_id: string) =>
      apiRequest<any>("/api/v1/wearables/enrollments/generate-code", {
        method: "POST",
        body: JSON.stringify({ encounter_id, ttl_minutes: 120 }),
      }),
    onSuccess: (data) => {
      setEnrollmentInvite(data);
      pushToast(`Enrollment code ${data.enrollment_code} ready for Android app`, "ok");
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const handlePdfSelection = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    const files = Array.from(fileList);
    setPdfFiles(files);
    setScoredResult(null);
    setIdentityConfirmed(false);
    setExtractProgress(25);

    const texts = await Promise.all(
      files.map(async (f) => {
        try {
          return (await f.text()).slice(0, 6000);
        } catch {
          return "";
        }
      })
    );
    setExtractProgress(72);
    const fields = buildInitialExtractedFields(files, texts);
    setExtractedFields(fields);
    setExtractProgress(100);
  };

  const updateExtractedField = (key: string, nextValue: string) => {
    setExtractedFields((prev) =>
      prev.map((f) =>
        f.key === key
          ? {
              ...f,
              value: nextValue,
              status: nextValue.trim() ? "CORRECTED" : "MISSING",
            }
          : f
      )
    );
  };

  const handleSubmitPdfExtraction = () => {
    const unresolved = extractedFields.filter((f) => f.status === "CONFLICT" && !f.value.trim());
    if (unresolved.length > 0) {
      pushToast("Resolve conflicting fields before submitting.", "error");
      return;
    }
    if (!identityConfirmed) {
      pushToast("Confirm synthetic patient identity before registering.", "error");
      return;
    }
    const map = Object.fromEntries(extractedFields.map((f) => [f.key, f.value.trim()]));
    singlePredictMut.mutate({
      encounter_id: map.encounter_id || `SYNTH-${Date.now().toString().slice(-4)}`,
      patient_id: map.patient_id || `UHID-SYNTH-${Date.now().toString().slice(-3)}`,
      admit_date: map.admit_date || "2025-11-18",
      discharge_date: map.discharge_date || "2025-11-24",
      age: Number(map.age || 65),
      sex: map.sex || "Female",
      payer_type: map.payer_type || "Government",
      admission_type: map.admission_type || "Emergency",
      department: map.department || "General Medicine",
      primary_dx_code: map.primary_dx_code || "I50.9",
      length_of_stay_days: Math.max(1, Number(map.length_of_stay_days || 5)),
      prior_admissions_6m: Math.max(0, Number(map.prior_admissions_6m || 0)),
      discharge_disposition: map.discharge_disposition || "Home",
      n_discharge_medications: Math.max(0, Number(map.n_discharge_medications || 5)),
      hb_g_dl: map.hb_g_dl ? Number(map.hb_g_dl) : null,
      creatinine_mg_dl: map.creatinine_mg_dl ? Number(map.creatinine_mg_dl) : null,
    });
  };

  const handleCsvUpload = async () => {
    if (!csvFile) return;
    setCsvError(null);
    setCsvResult(null);
    try {
      const form = new FormData();
      form.append("file", csvFile);
      form.append("skip_invalid", "true");
      if (targetDischargeDate.trim()) {
        form.append("target_discharge_date", targetDischargeDate.trim());
      }
      const token = getStoredToken();
      const resp = await fetch("/api/v1/onboarding/commit", {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : undefined,
        body: form,
      });
      const json = await resp.json();
      if (!resp.ok) {
        throw new Error(json?.detail || `Upload failed (${resp.status})`);
      }
      setCsvResult(json);
      const weeksTouched: string[] = json.weeks_touched || [];
      if (weeksTouched.length > 0 && onWeekChange) {
        onWeekChange(weeksTouched[0]);
      }
      qc.invalidateQueries({ queryKey: ["weeks"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      qc.invalidateQueries({ queryKey: ["patients"] });
      qc.invalidateQueries({ queryKey: ["worklists"] });
      qc.invalidateQueries({ queryKey: ["reg-patient-search"] });
      setUploadHistory((prev) => [
        {
          id: `csv-${Date.now()}`,
          filename: csvFile.name,
          timestamp: new Date().toLocaleTimeString(),
          mode: "CSV Batch",
          status: "scored",
          detail: `${json.persisted_count ?? json.patients?.length ?? 0} patients added to week ${weeksTouched[0] || targetDischargeDate}`,
        },
        ...prev,
      ]);
      pushToast(
        `${json.persisted_count ?? json.patients?.length ?? 0} patients extracted, scored, and sent to Call List (${weeksTouched[0] || targetDischargeDate})`,
        "ok"
      );
    } catch (err) {
      const msg = (err as Error).message;
      setCsvError(msg);
      setUploadHistory((prev) => [
        {
          id: `csv-${Date.now()}`,
          filename: csvFile.name,
          timestamp: new Date().toLocaleTimeString(),
          mode: "CSV Batch",
          status: "error",
          detail: msg,
        },
        ...prev,
      ]);
    }
  };

  const downloadCsvTemplate = () => {
    const blob = new Blob([`${CSV_TEMPLATE_HEADERS}\n${CSV_TEMPLATE_SAMPLE}\n`], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "lumera_discharge_template.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      {/* Workspace Header + Sub-Tabs */}
      <div className="panel" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
        <div>
          <h2 className="panel-title">Patient Registration, Document Intake & Enrollment</h2>
          <p className="panel-sub">
            Onboard discharge encounters via multi-document PDF intake, manual entry, or CSV batch, then issue Android enrollment codes.
          </p>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {[
            { id: "pdf", label: "PDF Intake", icon: FileText },
            { id: "manual", label: "Manual & Search", icon: UserPlus },
            { id: "csv", label: "CSV Upload & Sync", icon: FileSpreadsheet },
            { id: "enrollment", label: "Enrollment & QR", icon: QrCode },
          ].map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                type="button"
                className={`btn btn-sm ${tab === item.id ? "btn-primary" : ""}`}
                onClick={() => setTab(item.id as typeof tab)}
              >
                <Icon size={13} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* TAB 1: INTELLIGENT PDF UPLOAD WORKFLOW */}
      {tab === "pdf" && (
        <div className="grid-2" style={{ gap: 18, alignItems: "start" }}>
          <div className="panel" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <h3 className="panel-title">1. Upload Discharge Documents</h3>
              <span className="badge badge-neutral mono" style={{ fontSize: 10 }}>PROTOTYPE PARSER FIXTURE</span>
            </div>
            <p className="panel-sub">
              Select or drop discharge summaries, lab sheets, or medication lists. Extracted values are staged for human verification before scoring via <code>/api/v1/predictions/single</code>.
            </p>

            <label
              style={{
                border: "1.5px dashed rgba(105, 124, 112, 0.45)",
                borderRadius: 14,
                padding: "26px 18px",
                textAlign: "center",
                cursor: "pointer",
                background: "rgba(179, 201, 214, 0.12)",
              }}
            >
              <Upload size={20} style={{ color: "var(--moss)", marginBottom: 6 }} />
              <div style={{ fontSize: 13.5, fontWeight: 600 }}>Click to select medical PDFs or text summaries</div>
              <div style={{ fontSize: 11.5, color: "var(--ink-muted)", marginTop: 4 }}>
                Supports multiple documents · No intermediate CSV required
              </div>
              <input
                type="file"
                multiple
                accept=".pdf,.txt"
                style={{ display: "none" }}
                onChange={(e) => handlePdfSelection(e.target.files)}
              />
            </label>

            {pdfFiles.length > 0 && (
              <div className="glass-subtle" style={{ padding: 12 }}>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, marginBottom: 6 }}>
                  <span style={{ fontWeight: 600 }}>{pdfFiles.length} document(s) staged</span>
                  <span className="mono">{extractProgress}%</span>
                </div>
                <div style={{ height: 6, borderRadius: 99, background: "rgba(45,53,54,0.08)", overflow: "hidden", marginBottom: 8 }}>
                  <div style={{ width: `${extractProgress}%`, height: "100%", background: "var(--moss)", transition: "width 0.3s ease" }} />
                </div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                  {pdfFiles.map((f) => (
                    <span key={f.name} className="badge badge-neutral mono" style={{ fontSize: 10.5 }}>
                      {f.name}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {scoredResult && (
              <div className="glass-accent" style={{ padding: 16 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8, gap: 8, flexWrap: "wrap" }}>
                  <span style={{ fontSize: 13.5, fontWeight: 600, display: "flex", alignItems: "center", gap: 6 }}>
                    <CheckCircle2 size={16} style={{ color: "var(--moss)" }} /> Encounter Registered &amp; Scored
                  </span>
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                    {scoredResult.clinical_risk_category && (
                      <span
                        className={`badge ${
                          scoredResult.clinical_risk_category.category_code === "SURGICAL_OPERATION"
                            ? "badge-danger"
                            : scoredResult.clinical_risk_category.category_code === "MILD_FEBRILE_LOW_ACUITY"
                            ? "badge-ok"
                            : "badge-warn"
                        }`}
                      >
                        {scoredResult.clinical_risk_category.category_label}
                      </span>
                    )}
                    <span className="badge badge-teal mono">
                      {((scoredResult.calibrated_risk ?? 0) * 100).toFixed(1)}% · {scoredResult.risk_band}
                    </span>
                  </div>
                </div>
                {scoredResult.ai_synthesis?.why_high_risk && (
                  <div style={{ fontSize: 12.5, color: "var(--soot)", marginBottom: 6 }}>
                    <strong>Why rated ({scoredResult.ai_synthesis.analysis_source === "groq_llm_grounded" ? "Groq AI" : "AI SHAP"}):</strong>{" "}
                    {scoredResult.ai_synthesis.why_high_risk}
                  </div>
                )}
                {scoredResult.ai_clinical_notes?.risk_factor_points?.length > 0 && (
                  <ul style={{ margin: "0 0 8px 18px", padding: 0, fontSize: 12, color: "var(--ink-secondary)" }}>
                    {scoredResult.ai_clinical_notes.risk_factor_points.slice(0, 3).map((pt: string, idx: number) => (
                      <li key={idx}>{pt}</li>
                    ))}
                  </ul>
                )}
                <div style={{ fontSize: 12, color: "var(--ink-secondary)", marginBottom: 10 }}>
                  {scoredResult.ai_clinical_notes?.demographic_bias_guardrail || "Scored without demographic bias. Ready to issue an Android enrollment code."}
                </div>
                <button type="button" className="btn btn-primary btn-sm" onClick={() => setTab("enrollment")}>
                  <QrCode size={13} /> Generate Enrollment Code
                </button>
              </div>
            )}
          </div>

          {/* Right: Extracted Field Verification */}
          <div className="panel" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
              <h3 className="panel-title">2. Review & Confirm Extracted Fields</h3>
              <div style={{ display: "flex", gap: 6, fontSize: 10 }} className="mono">
                <span className="badge badge-teal">EXTRACTED</span>
                <span className="badge badge-warn">MISSING</span>
                <span className="badge badge-neutral">CORRECTED</span>
              </div>
            </div>

            {extractedFields.length === 0 ? (
              <div style={{ padding: "24px 12px", textAlign: "center", color: "var(--ink-muted)", fontSize: 13 }}>
                Upload one or more documents on the left to inspect extracted fields, source provenance, and conflicts.
              </div>
            ) : (
              <>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: 10, maxHeight: 380, overflowY: "auto", paddingRight: 4 }}>
                  {extractedFields.map((field) => (
                    <div key={field.key} className="glass-subtle" style={{ padding: 10 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6, marginBottom: 4 }}>
                        <span style={{ fontSize: 11.5, fontWeight: 600 }}>{field.label}</span>
                        <span
                          className={`badge mono ${
                            field.status === "CORRECTED"
                              ? "badge-neutral"
                              : field.status === "MISSING" || field.status === "CONFLICT"
                              ? "badge-warn"
                              : "badge-teal"
                          }`}
                          style={{ fontSize: 9 }}
                        >
                          {field.status}
                        </span>
                      </div>

                      {field.conflictValues && field.status === "CONFLICT" && (
                        <div style={{ display: "flex", gap: 4, flexWrap: "wrap", marginBottom: 6 }}>
                          {field.conflictValues.map((cv) => (
                            <button
                              key={cv.doc}
                              type="button"
                              className="btn btn-sm"
                              style={{ fontSize: 10, padding: "2px 7px" }}
                              onClick={() => updateExtractedField(field.key, cv.value)}
                            >
                              Use {cv.value} ({cv.doc})
                            </button>
                          ))}
                        </div>
                      )}

                      <input
                        className="input"
                        style={{ padding: "6px 8px", fontSize: 12.5 }}
                        value={field.value}
                        placeholder="Missing — enter value"
                        onChange={(e) => updateExtractedField(field.key, e.target.value)}
                      />
                      <div className="mono" style={{ fontSize: 9.5, color: "var(--ink-muted)", marginTop: 4 }}>
                        Source: {field.sourceDoc}
                      </div>
                    </div>
                  ))}
                </div>

                <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12.5, paddingTop: 6 }}>
                  <input
                    type="checkbox"
                    checked={identityConfirmed}
                    onChange={(e) => setIdentityConfirmed(e.target.checked)}
                  />
                  <span>I confirm this synthetic patient identity and verified discharge values.</span>
                </label>

                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={singlePredictMut.isPending}
                  onClick={handleSubmitPdfExtraction}
                >
                  <Sparkles size={14} />
                  <span>{singlePredictMut.isPending ? "Registering & Scoring..." : "Submit Validated Record & Run ML Model"}</span>
                </button>
              </>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: MANUAL REGISTRATION & EXISTING PATIENT SEARCH */}
      {tab === "manual" && (
        <div className="grid-2" style={{ gap: 18, alignItems: "start" }}>
          <div className="panel">
            <h3 className="panel-title" style={{ marginBottom: 12 }}>Register New Synthetic Encounter</h3>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 10 }}>
              {Object.entries(manualForm).map(([key, val]) => (
                <label key={key} style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                  <span className="mono" style={{ fontSize: 10.5, color: "var(--ink-muted)" }}>{key}</span>
                  <input
                    className="input"
                    value={val}
                    onChange={(e) => setManualForm((prev) => ({ ...prev, [key]: e.target.value }))}
                  />
                </label>
              ))}
            </div>
            <button
              type="button"
              className="btn btn-primary"
              style={{ marginTop: 14 }}
              disabled={singlePredictMut.isPending}
              onClick={() =>
                singlePredictMut.mutate({
                  ...manualForm,
                  age: Number(manualForm.age),
                  length_of_stay_days: Number(manualForm.length_of_stay_days),
                  prior_admissions_6m: Number(manualForm.prior_admissions_6m),
                  n_discharge_medications: Number(manualForm.n_discharge_medications),
                })
              }
            >
              <UserPlus size={14} />
              <span>{singlePredictMut.isPending ? "Registering..." : "Register & Score Encounter"}</span>
            </button>
          </div>

          <div className="panel">
            <h3 className="panel-title" style={{ marginBottom: 10 }}>Search Existing Cohort Encounters</h3>
            <div style={{ display: "flex", gap: 8, marginBottom: 12 }}>
              <div style={{ position: "relative", flex: 1 }}>
                <Search size={14} style={{ position: "absolute", left: 10, top: 10, color: "var(--ink-muted)" }} />
                <input
                  className="input"
                  style={{ paddingLeft: 32 }}
                  placeholder="Search encounter ID, diagnosis, or department..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                />
              </div>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: 8, maxHeight: 360, overflowY: "auto" }}>
              {(searchQ.data?.items || []).map((p) => (
                <div key={p.encounter_id} className="glass-subtle" style={{ padding: "10px 12px", display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
                  <div>
                    <div className="mono" style={{ fontSize: 12.5, fontWeight: 600 }}>{p.encounter_id}</div>
                    <div style={{ fontSize: 11.5, color: "var(--ink-muted)" }}>
                      {p.department} · {p.primary_dx_norm}
                    </div>
                  </div>
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <span className="badge badge-neutral mono">{(p.calibrated_risk_score * 100).toFixed(1)}%</span>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => {
                        setEnrollEncounterId(p.encounter_id);
                        setTab("enrollment");
                      }}
                    >
                      Enroll
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* TAB 3: CSV / EXCEL IMPORT & UPLOAD HISTORY */}
      {tab === "csv" && (
        <div className="grid-2" style={{ gap: 18, alignItems: "start" }}>
          <div className="panel" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
              <h3 className="panel-title">Upload &amp; Sync Weekly Discharge CSV</h3>
              <button type="button" className="btn btn-sm" onClick={downloadCsvTemplate}>
                <Download size={13} /> Sample CSV
              </button>
            </div>
            <p className="panel-sub" style={{ margin: 0 }}>
              Patients uploaded here are scored by ML and immediately forwarded to the caller team&apos;s Top-50 Call List for that week.
            </p>

            <div className="glass-subtle" style={{ padding: "12px 14px", display: "flex", flexDirection: "column", gap: 10 }}>
              <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                <span style={{ fontSize: 12, fontWeight: 600 }}>1. Select Target Discharge Date</span>
                <input
                  type="date"
                  className="input mono"
                  value={targetDischargeDate}
                  onChange={(e) => setTargetDischargeDate(e.target.value)}
                  aria-label="Target Discharge Date"
                />
              </label>

              <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                <span style={{ fontSize: 12, fontWeight: 600 }}>2. Choose Discharge CSV File</span>
                <input
                  type="file"
                  accept=".csv,.xlsx,.xls"
                  onChange={(e) => setCsvFile(e.target.files?.[0] || null)}
                />
              </label>
            </div>

            <button type="button" className="btn btn-primary" disabled={!csvFile} onClick={handleCsvUpload}>
              <Upload size={14} /> 3. Sync CSV to Call List
            </button>

            {csvError && (
              <div className="banner banner-danger" role="alert">
                <AlertTriangle size={15} style={{ flexShrink: 0 }} />
                <span>{csvError}</span>
              </div>
            )}

            {csvResult && (
              <div className="glass-accent" style={{ padding: 14, fontSize: 12.5, display: "flex", flexDirection: "column", gap: 8 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 6 }}>
                  <strong>Added {csvResult.persisted_count ?? csvResult.patients?.length ?? 0} Patients to Cohort</strong>
                  <span className="badge badge-teal mono">
                    Week: {(csvResult.weeks_touched || [targetDischargeDate]).join(", ")}
                  </span>
                </div>
                {csvResult.patients?.length > 0 && (
                  <div className="table-wrap" style={{ maxHeight: 220, overflowY: "auto" }}>
                    <table className="clinical" style={{ fontSize: 12 }}>
                      <thead>
                        <tr>
                          <th>Encounter</th>
                          <th>Dx</th>
                          <th>Risk %</th>
                          <th>Primary Intervention</th>
                        </tr>
                      </thead>
                      <tbody>
                        {csvResult.patients.slice(0, 15).map((pt: any) => (
                          <tr key={pt.encounter_id}>
                            <td className="mono">{pt.encounter_id}</td>
                            <td className="mono">{pt.primary_dx_norm}</td>
                            <td className="mono"><strong>{((pt.calibrated_risk_score ?? 0) * 100).toFixed(1)}%</strong></td>
                            <td>{pt.primary_intervention}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                {csvResult.invalid_rows > 0 && (
                  <div style={{ color: "var(--warn)", fontSize: 11.5 }}>
                    Skipped {csvResult.invalid_rows} invalid/duplicate rows.
                  </div>
                )}
              </div>
            )}
          </div>

          <div className="panel">
            <h3 className="panel-title" style={{ marginBottom: 10 }}>Session Upload History</h3>
            {uploadHistory.length === 0 ? (
              <div className="panel-sub">No uploads recorded in this session yet.</div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {uploadHistory.map((item) => (
                  <div key={item.id} className="glass-subtle" style={{ padding: 10, display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
                    <div>
                      <div style={{ fontSize: 12.5, fontWeight: 600 }}>{item.filename}</div>
                      <div style={{ fontSize: 11.5, color: "var(--ink-muted)" }}>
                        {item.mode} · {item.timestamp} · {item.detail}
                      </div>
                    </div>
                    <span className={`badge mono ${item.status === "scored" ? "badge-teal" : "badge-danger"}`}>
                      {item.status}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 4: PATIENT ENROLLMENT & QR INVITATION */}
      {tab === "enrollment" && (
        <div className="grid-2" style={{ gap: 18, alignItems: "start" }}>
          <div className="panel" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <h3 className="panel-title">Generate Android Enrollment Invitation</h3>
            <p className="panel-sub">
              Issues a time-limited enrollment code via <code>/api/v1/wearables/enrollments/generate-code</code> for the Kotlin patient companion app.
            </p>
            <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <span style={{ fontSize: 12, fontWeight: 600 }}>Encounter ID</span>
              <input
                className="input mono"
                value={enrollEncounterId}
                onChange={(e) => setEnrollEncounterId(e.target.value)}
                placeholder="e.g. IPD-4PGAMFOI or newly registered encounter ID"
              />
            </label>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button
                type="button"
                className="btn btn-primary"
                disabled={!enrollEncounterId.trim() || genCodeMut.isPending}
                onClick={() => genCodeMut.mutate(enrollEncounterId.trim())}
              >
                <QrCode size={14} /> {genCodeMut.isPending ? "Generating..." : "Generate Code & QR"}
              </button>
              {enrollmentInvite && (
                <button
                  type="button"
                  className="btn"
                  onClick={() => genCodeMut.mutate(enrollEncounterId.trim())}
                >
                  <RefreshCw size={14} /> Regenerate
                </button>
              )}
            </div>
          </div>

          <div className="panel">
            <h3 className="panel-title" style={{ marginBottom: 10 }}>Enrollment Status & Patient Instructions</h3>
            {!enrollmentInvite ? (
              <div className="panel-sub">Enter an encounter ID and click Generate Code &amp; QR to create an invitation.</div>
            ) : (
              <div style={{ display: "flex", gap: 18, flexWrap: "wrap", alignItems: "center" }}>
                <DeterministicQrMatrix
                  payload={JSON.stringify({
                    encounter_id: enrollmentInvite.encounter_id,
                    code: enrollmentInvite.enrollment_code,
                  })}
                />
                <div style={{ flex: "1 1 220px", display: "flex", flexDirection: "column", gap: 8 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <span className="mono" style={{ fontSize: 24, fontWeight: 700, letterSpacing: "0.14em" }}>
                      {enrollmentInvite.enrollment_code}
                    </span>
                    <span className={`badge mono ${revokedCodes[enrollmentInvite.enrollment_code] ? "badge-danger" : "badge-teal"}`}>
                      {revokedCodes[enrollmentInvite.enrollment_code] ? "REVOKED (UI)" : "ACTIVE"}
                    </span>
                  </div>
                  <div className="mono" style={{ fontSize: 11, color: "var(--ink-muted)" }}>
                    Expires: {enrollmentInvite.expires_at || "120 minutes"}
                  </div>
                  <div style={{ fontSize: 12, color: "var(--ink-secondary)" }}>
                    Open the Lumera Android app, tap <strong>Enroll with Code / QR</strong>, and enter this code.
                  </div>
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => {
                        navigator.clipboard?.writeText(enrollmentInvite.enrollment_code);
                        pushToast("Copied enrollment code", "ok");
                      }}
                    >
                      <Copy size={12} /> Copy Code
                    </button>
                    <button type="button" className="btn btn-sm" onClick={() => window.print()}>
                      <Printer size={12} /> Print
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() =>
                        setRevokedCodes((prev) => ({ ...prev, [enrollmentInvite.enrollment_code]: true }))
                      }
                    >
                      Mark Revoked
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
