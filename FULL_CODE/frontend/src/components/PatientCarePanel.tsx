import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";

type Kind = "instruction" | "task" | "medication" | "appointment" | "message";

interface CareItem {
  id: string;
  kind: Kind;
  title: string;
  instructions: string;
  schedule: string;
  scheduled_at: string | null;
  daily: boolean;
}

interface Plan {
  patient_name: string;
  care_team: string;
  hospital_phone: string;
  items: CareItem[];
  published_at?: string;
}

interface PatientCare {
  care_plan: Partial<Plan>;
  contact_requests: {
    request_id: string;
    kind: "callback" | "concern";
    message: string;
    status: "received" | "in_review" | "resolved";
    received_at: string;
  }[];
}

const kinds: Record<Kind, string> = {
  instruction: "Discharge instruction", task: "Care task", medication: "Medication",
  appointment: "Appointment", message: "Hospital message",
};
const blankPlan: Plan = { patient_name: "", care_team: "", hospital_phone: "", items: [] };

function dateInput(time: string | null): string {
  if (!time) return "";
  const date = new Date(time);
  if (Number.isNaN(date.valueOf())) return "";
  return new Date(date.valueOf() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}

export function PatientCarePanel({ enrollmentId }: { enrollmentId: string }) {
  const { hasPermission } = useAuth();
  const { pushToast } = useToast();
  const queryClient = useQueryClient();
  const endpoint = `/api/v1/wearables/enrollments/${encodeURIComponent(enrollmentId)}`;
  const queryKey = ["patient-care", enrollmentId];
  const [draft, setDraft] = useState<Plan>();
  const care = useQuery({
    queryKey,
    queryFn: () => apiRequest<PatientCare>(`${endpoint}/patient-care`),
    refetchInterval: 30_000,
  });
  const plan = draft ?? { ...blankPlan, ...care.data?.care_plan };
  const setItem = (id: string, patch: Partial<CareItem>) =>
    setDraft({ ...plan, items: plan.items.map((item) => item.id === id ? { ...item, ...patch } : item) });
  const publish = useMutation({
    mutationFn: (plan: Plan) => apiRequest(`${endpoint}/patient-care`, {
      method: "PUT", body: JSON.stringify(plan),
    }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey });
      setDraft(undefined);
      pushToast("Published in Lumera", "ok");
    },
    onError: (error: Error) => pushToast(error.message, "error"),
  });
  const update = useMutation({
    mutationFn: ({ id, status }: { id: string; status: "in_review" | "resolved" }) =>
      apiRequest(`${endpoint}/contact-requests/${encodeURIComponent(id)}`, {
        method: "PATCH", body: JSON.stringify({ status }),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey }),
    onError: (error: Error) => pushToast(error.message, "error"),
  });

  return (
    <details className="panel" style={{ marginTop: 12 }}>
      <summary style={{ cursor: "pointer", fontWeight: 650 }}>Lumera care plan and patient requests</summary>
      {care.isPending && <p>Loading patient care…</p>}
      {care.isError && <p role="alert">{care.error.message}</p>}
      {care.data && <>
        <h4>Patient requests</h4>
        {care.data.contact_requests.length === 0 && <p className="panel-sub">No patient requests received.</p>}
        {care.data.contact_requests.map((request) => (
          <div key={request.request_id} className="panel" style={{ padding: 10, marginBottom: 8 }}>
            <strong>{request.kind === "callback" ? "Callback request" : "Recovery concern"}</strong>
            <div className="panel-sub">{new Date(request.received_at).toLocaleString()} · {request.status.replace("_", " ")}</div>
            {request.message && <p style={{ whiteSpace: "pre-wrap" }}>{request.message}</p>}
            {hasPermission("workflow:write") && request.status !== "resolved" && (
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                {request.status === "received" && <button type="button" className="btn" disabled={update.isPending}
                  onClick={() => update.mutate({ id: request.request_id, status: "in_review" })}>Mark in review</button>}
                <button type="button" className="btn" disabled={update.isPending}
                  onClick={() => update.mutate({ id: request.request_id, status: "resolved" })}>Mark resolved</button>
              </div>
            )}
          </div>
        ))}
        <h4>Patient-facing care plan</h4>
        {plan.published_at && <p className="panel-sub">Published {new Date(plan.published_at).toLocaleString()}</p>}
        {hasPermission("intervention:approve") ? (
          <form onSubmit={(event) => { event.preventDefault(); publish.mutate(plan); }}>
            <fieldset disabled={publish.isPending} style={{ border: 0, padding: 0, display: "grid", gap: 10 }}>
              <label>Patient display name <input className="input" maxLength={100} value={plan.patient_name}
                onChange={(e) => setDraft({ ...plan, patient_name: e.target.value })} /></label>
              <label>Assigned care team <input className="input" maxLength={160} value={plan.care_team}
                onChange={(e) => setDraft({ ...plan, care_team: e.target.value })} /></label>
              <label>Hospital telephone <input className="input" type="tel" maxLength={32} value={plan.hospital_phone}
                onChange={(e) => setDraft({ ...plan, hospital_phone: e.target.value })} /></label>
              {plan.items.map((item) => (
                <fieldset key={item.id} style={{ display: "grid", gap: 8, borderColor: "var(--hairline)", borderRadius: 8 }}>
                  <legend>{item.title || "New care item"}</legend>
                  <label>Type <select className="input" value={item.kind}
                    onChange={(e) => setItem(item.id, { kind: e.target.value as Kind })}>
                    {Object.entries(kinds).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                  </select></label>
                  <label>Title <input className="input" required maxLength={120} value={item.title}
                    onChange={(e) => setItem(item.id, { title: e.target.value })} /></label>
                  <label>Hospital instructions <textarea className="input" rows={2} maxLength={1200} value={item.instructions}
                    onChange={(e) => setItem(item.id, { instructions: e.target.value })} /></label>
                  <label>Schedule as shown to the patient <input className="input" maxLength={240} value={item.schedule}
                    onChange={(e) => setItem(item.id, { schedule: e.target.value })} /></label>
                  <label>Scheduled date and time <input className="input" type="datetime-local"
                    value={dateInput(item.scheduled_at)}
                    onChange={(e) => setItem(item.id, { scheduled_at: e.target.value ? new Date(e.target.value).toISOString() : null })} /></label>
                  {(item.kind === "task" || item.kind === "medication") && (
                    <label><input type="checkbox" checked={item.daily}
                      onChange={(e) => setItem(item.id, { daily: e.target.checked })} /> Repeats daily</label>
                  )}
                  <button type="button" className="btn"
                    onClick={() => setDraft({ ...plan, items: plan.items.filter((entry) => entry.id !== item.id) })}>Remove from draft</button>
                </fieldset>
              ))}
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                <button type="button" className="btn" disabled={plan.items.length >= 100}
                  onClick={() => setDraft({ ...plan, items: [...plan.items, {
                    id: crypto.randomUUID(), kind: "instruction", title: "", instructions: "",
                    schedule: "", scheduled_at: null, daily: false,
                  }] })}>Add care item</button>
                <button type="submit" className="btn btn-primary" disabled={!draft}>Publish to patient</button>
              </div>
            </fieldset>
          </form>
        ) : (
          plan.items.length > 0 ? <ul>{plan.items.map((item) => <li key={item.id}>{item.title} · {kinds[item.kind]}</li>)}</ul>
            : <p className="panel-sub">No plan has been published.</p>
        )}
      </>}
    </details>
  );
}
