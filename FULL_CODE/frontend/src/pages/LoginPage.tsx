import React, { Suspense, lazy, useRef, useState } from "react";
import { motion, useInView, useReducedMotion, useScroll, useSpring, useTransform } from "framer-motion";
import { ArrowRight, Check, Activity, ShieldCheck, Cpu, Watch, GitBranch, Smartphone } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../api/client";
import { BrandLogo } from "../components/VisualWidgets";

const Scene3D = lazy(() => import("../components/Scene3D"));

const DEMO_ROLES = [
  { username: "coordinator", title: "Maya", role: "Care coordinator", desc: "Builds Monday call lists, resolves duplicates, and balances nurse/pharmacist assignments." },
  { username: "nurse1", title: "Nurse Priya", role: "Ward nurse", desc: "Reviews discharge summaries, conducts outreach calls, and schedules outpatient follow-ups." },
  { username: "pharmacist1", title: "Dr. Arjun", role: "Hospital pharmacist", desc: "Performs medication reconciliation for polypharmacy discharges and high-risk regimens." },
  { username: "reviewer", title: "Dr. Rao", role: "Clinical reviewer", desc: "Reviews safety escalations, signs off on weekly call lists, and inspects audit records." },
  { username: "admin", title: "Hospital admin", role: "Operations administrator", desc: "Adjusts weekly outreach capacity, team availability, and configuration snapshots." },
];

const CAPABILITIES = [
  {
    num: "01",
    title: "Calibrated Discharge Prediction",
    desc: "Frozen CatBoostClassifier (h3_prod_v1.0.0) trained on 20,044 synthetic discharges with 95 discharge-only features and zero target leakage.",
    stat: "0.4923 vs 0.4046 baseline",
    bars: [68, 78, 86, 94],
    accent: false,
  },
  {
    num: "02",
    title: "Index-Prior Probability Calibration",
    desc: "Log-odds intercept shift aligns predicted readmission odds to target index prevalence without altering patient rank ordering.",
    stat: "ECE 0.0147 (-64.8%)",
    bars: [88, 62, 41, 24],
    accent: true,
  },
  {
    num: "03",
    title: "Nurse-Actionable TreeSHAP",
    desc: "Raw log-odds attributions paired with observable patient facts, missing-lab alerts, and statistical-only caveats.",
    stat: "5,486 explanations ready",
    bars: [54, 72, 61, 83],
    accent: false,
  },
  {
    num: "04",
    title: "Wearable & Check-in Continuity",
    desc: "Native Android companion app verified on Fire-Boltt FB BSW052 BLE and Health Connect; feeds a separate operational priority layer.",
    stat: "Frozen risk unchanged",
    bars: [44, 58, 77, 90],
    accent: true,
  },
  {
    num: "05",
    title: "Staff-Aware Agentic Replanning",
    desc: "Deterministic 13-tool orchestrator adapts safely when a pharmacist becomes unavailable (DEFERRED-PHARMACIST) within the 50/week cap.",
    stat: "SHA-256 audit logged",
    bars: [70, 64, 85, 96],
    accent: false,
  },
];

export const LoginPage: React.FC = () => {
  const { login } = useAuth();
  const [username, setUsername] = useState("coordinator");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const reducedMotion = Boolean(useReducedMotion());
  const heroRef = useRef<HTMLElement>(null);
  const heroInView = useInView(heroRef, { amount: 0.1 });

  const previewRef = useRef<HTMLElement>(null);
  const { scrollYProgress } = useScroll({ target: previewRef, offset: ["start end", "end start"] });
  const smoothScroll = useSpring(scrollYProgress, { stiffness: 120, damping: 24, restDelta: 0.001 });
  const previewRotateX = useTransform(smoothScroll, [0, 0.5, 1], reducedMotion ? [0, 0, 0] : [10, 0, -4]);
  const previewScale = useTransform(smoothScroll, [0, 0.5, 1], reducedMotion ? [1, 1, 1] : [0.94, 1, 0.98]);
  const previewY = useTransform(smoothScroll, [0, 0.5, 1], reducedMotion ? [0, 0, 0] : [28, 0, -14]);

  const handleEnter = async (selectedUser = username) => {
    setError(null);
    setLoading(true);
    try {
      await login(selectedUser, "");
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to connect to local hospital backend.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="bg-page bg-grain min-h-screen text-[#18324A] relative overflow-x-clip">
      {/* 1. Floating Pill Navigation (glass-nav) */}
      <div className="sticky top-4 z-30 px-4 sm:px-8 pt-4">
        <header className="glass-nav max-w-6xl mx-auto rounded-full px-5 py-2.5 flex items-center justify-between gap-4 flex-wrap">
          <div className="flex items-center gap-3">
            <BrandLogo size={30} />
            <div>
              <div className="font-semibold text-[14px] leading-tight text-[#18324A]">Chandrapuri District Hospital</div>
              <div className="text-[11.5px] text-[#526575]">HC-03 Readmission &amp; Continuity Workbench</div>
            </div>
          </div>

          <nav aria-label="Landing sections" className="hidden md:flex items-center gap-6 text-[13.5px] font-medium text-[#526575]">
            <a href="#capabilities" className="hover:text-[#18324A] transition-colors">Capabilities</a>
            <a href="#preview" className="hover:text-[#18324A] transition-colors">Platform</a>
            <a href="#roadmap" className="hover:text-[#18324A] transition-colors">Roadmap</a>
            <a href="#roles" className="hover:text-[#18324A] transition-colors">Staff roles</a>
          </nav>

          <button
            type="button"
            className="btn btn-primary rounded-full px-5 py-2 text-[13px]"
            onClick={() => handleEnter(username)}
            disabled={loading}
          >
            {loading ? "Entering..." : "Enter Dashboard"} <ArrowRight size={14} />
          </button>
        </header>
      </div>

      {/* 2. Hero Section (min-h-[92vh]) with Lazy R3F Core */}
      <section ref={heroRef} className="relative min-h-[88vh] flex items-center px-5 sm:px-8 py-12 overflow-hidden">
        <Suspense fallback={null}>
          <Scene3D inView={heroInView} reducedMotion={reducedMotion} />
        </Suspense>

        <div className="relative z-10 max-w-6xl mx-auto w-full grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          {/* Left Hero Editorial Copy */}
          <motion.div
            initial={reducedMotion ? false : { opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45 }}
            className="lg:col-span-7 flex flex-col gap-5"
          >
            <div className="inline-flex items-center gap-2 self-start rounded-full glass-subtle px-3.5 py-1.5 text-[12px] font-medium text-[#287C78]">
              <span className="w-2 h-2 rounded-full bg-[#287C78]" />
              ZENITH&apos;26 HC-03 · Offline Synthetic Clinical Prototype
            </div>

            <h1 className="font-editorial text-[clamp(44px,6vw,70px)] leading-[0.98] font-normal text-[#18324A] m-0">
              Predict risk earlier.{" "}
              <span className="italic text-terracotta-gradient">Make every call count.</span>
            </h1>

            <p className="text-[16px] leading-relaxed text-[#526575] max-w-xl m-0">
              Fifty outreach calls a week across two ward nurses and one pharmacist. We turn calibrated discharge predictions and post-discharge recovery signals into one clinician-reviewed Monday morning call list.
            </p>

            {error && (
              <div className="banner banner-danger mb-0" role="alert">
                {error}
              </div>
            )}

            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleEnter(username);
              }}
              className="flex flex-wrap items-end gap-3 pt-1"
            >
              <label className="flex flex-col gap-1 text-[12.5px] font-medium text-[#526575]">
                Enter Workbench as Role
                <select
                  aria-label="Enter Workbench as Role"
                  className="select min-w-[240px]"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                >
                  {DEMO_ROLES.map((r) => (
                    <option key={r.username} value={r.username}>
                      {r.title} — {r.role}
                    </option>
                  ))}
                </select>
              </label>

              <button type="submit" className="btn btn-primary h-[39px] px-5" disabled={loading}>
                {loading ? "Opening..." : "Open care workbench"} <ArrowRight size={14} />
              </button>

              <a href="#preview" className="btn h-[39px] px-4 glass-panel">
                Inspect workflow
              </a>
            </form>
          </motion.div>

          {/* Right Snapshot Brief Card */}
          <motion.div
            initial={reducedMotion ? false : { opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, delay: 0.08 }}
            className="lg:col-span-5"
          >
            <div className="glass-panel rounded-[22px] p-6 flex flex-col gap-5">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <div className="text-[12px] font-medium text-[#526575]">Chandrapuri Snapshot Brief</div>
                  <div className="font-editorial text-[26px] leading-tight text-[#18324A] mt-0.5">
                    Monday Outreach Envelope
                  </div>
                </div>
                <span className="badge badge-teal">CatBoost h3_prod_v1.0.0</span>
              </div>

              {/* Circular SVG Gauge + Animated Signal Waveform */}
              <div className="flex items-center gap-5">
                <svg width="96" height="96" viewBox="0 0 96 96" aria-hidden="true" className="shrink-0">
                  <circle cx="48" cy="48" r="38" fill="none" stroke="rgba(24, 50, 74, 0.09)" strokeWidth="8" />
                  <circle
                    cx="48"
                    cy="48"
                    r="38"
                    fill="none"
                    stroke="#287C78"
                    strokeWidth="8"
                    strokeLinecap="round"
                    strokeDasharray={2 * Math.PI * 38}
                    strokeDashoffset={2 * Math.PI * 38 * 0.24}
                    transform="rotate(-90 48 48)"
                  />
                  <text x="48" y="47" textAnchor="middle" fontSize="20" fontWeight="700" fill="#18324A" className="num">
                    50
                  </text>
                  <text x="48" y="62" textAnchor="middle" fontSize="11" fill="#526575">
                    calls/wk
                  </text>
                </svg>

                <div className="flex-1 min-w-0">
                  <div className="text-[12px] font-medium text-[#526575] mb-1.5">
                    Post-discharge continuity signal
                  </div>
                  <svg viewBox="0 0 220 46" className="w-full h-[46px]" aria-hidden="true">
                    <path
                      d="M4 28 L34 28 L46 28 L55 11 L66 39 L77 18 L86 28 L128 28 L138 19 L147 34 L158 14 L168 28 L216 28"
                      fill="none"
                      stroke="#287C78"
                      strokeWidth="2.2"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                    <circle cx="158" cy="14" r="3.5" fill="#C96A52" />
                  </svg>
                  <div className="text-[11.5px] text-[#526575] mt-1">
                    Frozen discharge score preserved · Operational queue adapted
                  </div>
                </div>
              </div>

              {/* 3-Column glass-subtle Metric Strip (No nested backdrop blur) */}
              <div className="grid grid-cols-3 gap-2.5">
                <div className="glass-subtle rounded-[12px] p-3">
                  <div className="text-[11px] text-[#526575]">Test Cohort</div>
                  <div className="text-[18px] font-semibold num text-[#18324A] mt-0.5">5,486</div>
                </div>
                <div className="glass-subtle rounded-[12px] p-3">
                  <div className="text-[11px] text-[#526575]">Holdout Score</div>
                  <div className="text-[18px] font-semibold num text-[#287C78] mt-0.5">0.4923</div>
                </div>
                <div className="glass-subtle rounded-[12px] p-3">
                  <div className="text-[11px] text-[#526575]">ECE Error</div>
                  <div className="text-[18px] font-semibold num text-[#C96A52] mt-0.5">0.0147</div>
                </div>
              </div>
            </div>
          </motion.div>
        </div>
      </section>

      {/* 3. Capabilities / Intelligence Section (01-05) */}
      <section id="capabilities" className="max-w-6xl mx-auto px-5 sm:px-8 py-14">
        <div className="mb-8 max-w-2xl">
          <div className="text-[12px] font-semibold uppercase tracking-wider text-[#287C78]">
            Clinical Intelligence Pipeline
          </div>
          <h2 className="font-editorial text-[36px] leading-tight text-[#18324A] mt-1 mb-2 font-normal">
            Built for transparent scoring, calibrated priorities, and <span className="italic text-[#287C78]">human oversight.</span>
          </h2>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {CAPABILITIES.map((cap) => (
            <div
              key={cap.num}
              className={`${cap.accent ? "glass-accent" : "glass-panel"} rounded-[18px] p-5 flex flex-col justify-between gap-4`}
            >
              <div>
                <div className="flex items-center justify-between gap-2 mb-3">
                  <span className="mono text-[12px] font-semibold text-[#C96A52]">{cap.num}</span>
                  <span className="badge badge-neutral mono text-[11px]">{cap.stat}</span>
                </div>
                <h3 className="text-[16px] font-semibold text-[#18324A] mb-1.5 mt-0">{cap.title}</h3>
                <p className="text-[13px] text-[#526575] m-0 leading-relaxed">{cap.desc}</p>
              </div>
              <div className="flex items-end gap-1.5 h-8 pt-2 border-t border-[#DCE5E8]" aria-hidden="true">
                {cap.bars.map((val, idx) => (
                  <div
                    key={idx}
                    className="flex-1 rounded-t"
                    style={{
                      height: `${Math.max(20, val)}%`,
                      background: idx === cap.bars.length - 1 ? "#287C78" : "#B9D7E8",
                    }}
                  />
                ))}
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* 4. Platform Preview Section with Spring Scroll Tilt */}
      <section ref={previewRef} id="preview" className="max-w-6xl mx-auto px-5 sm:px-8 py-12">
        <div className="text-center max-w-2xl mx-auto mb-8">
          <div className="text-[12px] font-semibold uppercase tracking-wider text-[#287C78]">Unified Workflow</div>
          <h2 className="font-editorial text-[36px] leading-tight text-[#18324A] mt-1 mb-2 font-normal">
            Predict before discharge. Monitor after. Adapt safely.
          </h2>
        </div>

        {/* 4-Step Horizontal Pathway */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 mb-8">
          {[
            { icon: Cpu, label: "1. Discharge Scoring", detail: "95 clean features + duplicate collapse" },
            { icon: Activity, label: "2. 50-Patient Queue", detail: "Nurse & pharmacist capacity check" },
            { icon: Watch, label: "3. Recovery Signals", detail: "FB BSW052 BLE + synthetic drift" },
            { icon: ShieldCheck, label: "4. Reviewer Sign-Off", detail: "DEFERRED-PHARMACIST & SHA-256 log" },
          ].map((step) => {
            const Icon = step.icon;
            return (
              <div key={step.label} className="glass-subtle rounded-[14px] p-4 flex items-start gap-3">
                <span className="p-2 rounded-lg bg-[#E3EFF5] text-[#287C78] shrink-0">
                  <Icon size={16} />
                </span>
                <div>
                  <div className="text-[13px] font-semibold text-[#18324A]">{step.label}</div>
                  <div className="text-[12px] text-[#526575] mt-0.5">{step.detail}</div>
                </div>
              </div>
            );
          })}
        </div>

        {/* 3D Perspective-Tilted Dashboard Preview */}
        <div style={{ perspective: 1100 }}>
          <motion.div
            style={{
              rotateX: previewRotateX,
              scale: previewScale,
              y: previewY,
            }}
            className="glass-panel rounded-[22px] p-6"
          >
            <div className="flex items-center justify-between gap-4 pb-4 border-b border-[#DCE5E8] flex-wrap">
              <div>
                <div className="text-[12px] text-[#526575]">Representative Monday Morning Triage Sheet (Simulated Preview)</div>
                <div className="text-[16px] font-semibold text-[#18324A]">Week 2025-11-24 · Top 50 Outreach Queue</div>
              </div>
              <span className="badge badge-ok">2 Nurses · 1 Pharmacist · 50 Cap Enforced</span>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-4">
              <div className="glass-subtle rounded-[14px] p-4">
                <div className="text-[12px] text-[#526575]">Clinical Discharge Context</div>
                <div className="text-[14px] font-semibold text-[#18324A] mt-1">COPD / CHF · 11 Meds</div>
                <div className="text-[12.5px] text-[#526575] mt-1">Missing follow-up · 2 prior admits (6m)</div>
              </div>
              <div className="glass-subtle rounded-[14px] p-4">
                <div className="text-[12px] text-[#526575]">Calibrated Discharge Risk</div>
                <div className="text-[22px] font-semibold num text-[#C96A52] mt-1">56.32%</div>
                <div className="text-[12px] text-[#526575]">Frozen CatBoost (never overwritten)</div>
              </div>
              <div className="glass-subtle rounded-[14px] p-4">
                <div className="text-[12px] text-[#526575]">Agent Proposed Coordination</div>
                <div className="text-[14px] font-semibold text-[#287C78] mt-1">Escalated Nurse Outreach</div>
                <div className="text-[12px] text-[#526575] mt-1">Requires human clinical reviewer sign-off</div>
              </div>
            </div>
          </motion.div>
        </div>
      </section>

      {/* 5. Planned Future Capability Section (Explicitly Non-Active) */}
      <section id="roadmap" className="max-w-6xl mx-auto px-5 sm:px-8 py-10">
        <div className="mb-5 flex items-center justify-between flex-wrap gap-3">
          <div>
            <h2 className="font-editorial text-[32px] leading-tight text-[#18324A] m-0 font-normal">
              Future Integration Architecture
            </h2>
            <p className="text-[13px] text-[#526575] m-0 mt-1">
              Modular extension interfaces prepared in code without overclaiming active production support.
            </p>
          </div>
          <span className="badge badge-warn">Planned integration — Not active</span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="glass-panel rounded-[18px] p-5 flex items-start gap-3.5">
            <span className="p-2.5 rounded-xl bg-[#E3EFF5] text-[#18324A] shrink-0">
              <Smartphone size={18} />
            </span>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h3 className="text-[15px] font-semibold text-[#18324A] m-0">Apple HealthKit iOS Adapter</h3>
                <span className="badge badge-neutral text-[11px]">Planned integration — Not active</span>
              </div>
              <p className="text-[13px] text-[#526575] mt-1.5 mb-0">
                `HealthKitContractStub` defines parity with our Android `WearableAdapter` interface. Only Android BLE and Health Connect are implemented in this prototype.
              </p>
            </div>
          </div>

          <div className="glass-panel rounded-[18px] p-5 flex items-start gap-3.5">
            <span className="p-2.5 rounded-xl bg-[#E3EFF5] text-[#18324A] shrink-0">
              <GitBranch size={18} />
            </span>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h3 className="text-[15px] font-semibold text-[#18324A] m-0">Validated Longitudinal Readmission Model</h3>
                <span className="badge badge-neutral text-[11px]">Planned integration — Not active</span>
              </div>
              <p className="text-[13px] text-[#526575] mt-1.5 mb-0">
                Dynamic time-varying risk requires prospective labeled wearable cohorts. Current post-discharge priority points remain unvalidated operational heuristics.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* 6. Staff Roles Section */}
      <section id="roles" className="max-w-6xl mx-auto px-5 sm:px-8 py-10">
        <div className="mb-5">
          <h2 className="font-editorial text-[32px] leading-tight text-[#18324A] m-0 font-normal">
            Enter as any hospital role
          </h2>
          <p className="text-[13px] text-[#526575] m-0 mt-1">
            Role-based permissions enforce approval gates, configuration safety, and audit logging.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
          {DEMO_ROLES.map((r) => (
            <button
              key={r.username}
              type="button"
              onClick={() => handleEnter(r.username)}
              className="glass-panel rounded-[16px] p-4 text-left flex flex-col justify-between gap-3 cursor-pointer"
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-[15px] text-[#18324A]">{r.title}</span>
                  <span className="badge badge-teal">{r.role}</span>
                </div>
                <p className="text-[12.5px] text-[#526575] mt-2 mb-0 leading-relaxed">{r.desc}</p>
              </div>
              <div className="text-[12px] font-semibold text-[#287C78] inline-flex items-center gap-1">
                {username === r.username && <Check size={13} />} Enter workbench <ArrowRight size={13} />
              </div>
            </button>
          ))}
        </div>
      </section>

      {/* 7. Final CTA Banner (glass-accent) & Responsible-Use Disclaimer Footer */}
      <section className="max-w-5xl mx-auto px-5 sm:px-8 pt-6 pb-14">
        <div className="glass-accent rounded-[22px] p-8 text-center flex flex-col items-center gap-4">
          <h2 className="font-editorial text-[34px] leading-tight text-[#18324A] m-0 font-normal">
            Ready to review Monday&apos;s outreach priorities?
          </h2>
          <p className="text-[14px] text-[#526575] max-w-xl m-0">
            All hospital stays, discharge predictions, and synthetic wearable drift streams run locally offline with zero external API keys.
          </p>
          <button
            type="button"
            className="btn btn-primary rounded-full px-6 py-2.5 text-[13.5px]"
            onClick={() => handleEnter(username)}
            disabled={loading}
          >
            Enter Care Workbench <ArrowRight size={14} />
          </button>
        </div>

        <footer className="mt-8 text-center text-[12px] text-[#526575] leading-relaxed">
          CLINICAL DECISION SUPPORT PROTOTYPE ONLY — Uses synthetic ZENITH&apos;26 HC-03 data exclusively. Not clinically validated or regulatory-cleared; never replaces physician judgment, prescribing authority, or emergency triage.
        </footer>
      </section>
    </div>
  );
};
