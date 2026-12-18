import React, { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion, useScroll, useSpring, useTransform } from "framer-motion";
import {
  Activity,
  AlertTriangle,
  ArrowDown,
  ArrowRight,
  Bell,
  HeartPulse,
  Lightbulb,
  PhoneCall,
  Smartphone,
  UserCheck,
  Watch,
} from "lucide-react";
import { roleHomePath, useAuth } from "../context/AuthContext";
import { BrandLogo } from "../components/VisualWidgets";
import Grainient from "../components/reactbits/Grainient";
import { BlurReveal, prefersReducedMotion, SplitTextReveal } from "../components/reactbits/MotionPrimitives";
import {
  HeroForecastVisual,
  ScrollDriverBars,
  ScrollFairnessBars,
  ScrollFlowBackdrop,
  ScrollRiskHistogram,
} from "../components/ScrollVisuals";

export const LoginPage: React.FC = () => {
  const { user, enterOfflineRole } = useAuth();
  const navigate = useNavigate();
  const pathwayRef = useRef<HTMLDivElement>(null);

  const [error, setError] = useState<string | null>(null);
  const [backendDown, setBackendDown] = useState(false);
  const [loading, setLoading] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const reduced = prefersReducedMotion();
  const canObserve = typeof IntersectionObserver !== "undefined";

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 24);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const { scrollYProgress } = useScroll({
    target: pathwayRef,
    offset: ["start end", "center center"],
  });
  const smoothPathway = useSpring(scrollYProgress, { stiffness: 120, damping: 24, restDelta: 0.001 });
  const pathwayScale = useTransform(smoothPathway, [0, 1], reduced ? [1, 1] : [0.95, 1]);
  const pathwayY = useTransform(smoothPathway, [0, 1], reduced ? [0, 0] : [24, 0]);

  const handleEnterDashboard = async () => {
    if (user) {
      navigate(roleHomePath(user.role));
      return;
    }
    navigate("/signin");
  };

  const handleOfflinePreview = () => {
    enterOfflineRole("coordinator");
    navigate("/dashboard");
  };

  const reveal = (delay = 0) =>
    reduced || !canObserve
      ? {}
      : {
          initial: { opacity: 0, y: 28, scale: 0.94 },
          whileInView: { opacity: 1, y: 0, scale: 1 },
          viewport: { once: true, amount: 0.14 },
          transition: { type: "spring" as const, stiffness: 220, damping: 22, delay },
        };

  return (
    <div
      id="top"
      className="bg-dot-grain"
      style={{
        minHeight: "100vh",
        position: "relative",
        color: "var(--soot)",
        backgroundColor: "#F2EFE2",
        backgroundImage:
          "radial-gradient(rgba(45, 53, 54, 0.045) 1px, transparent 0), linear-gradient(180deg, #F2EFE2 0%, #E7EFEA 28%, #E5EFF1 58%, #EAEFE8 82%, #F2EFE2 100%)",
        backgroundSize: "24px 24px, 100% 100%",
        overflowX: "clip",
      }}
    >
      {/* Scroll-Driven Botanical Flow Lines & Gradient Blooms */}
      <ScrollFlowBackdrop />

      {/* Floating Top Navigation (2nd image alignment) */}
      <header
        className="glass-nav"
        style={{
          position: "fixed",
          top: 14,
          left: "50%",
          transform: "translateX(-50%)",
          width: "min(1200px, calc(100% - 32px))",
          borderRadius: 999,
          zIndex: 50,
          boxShadow: scrolled ? "0 16px 38px -18px rgba(45, 53, 54, 0.16), inset 0 1px 0 rgba(255,255,255,0.92)" : undefined,
        }}
      >
        <div style={{ padding: "8px 10px 8px 20px", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 16 }}>
          <a href="#top" style={{ display: "flex", alignItems: "center", gap: 10, textDecoration: "none" }}>
            <BrandLogo size={26} />
            <span className="mono" style={{ fontWeight: 700, fontSize: 13.5, color: "var(--soot)", letterSpacing: "0.14em" }}>
              LUMERA
            </span>
          </a>

          <nav className="botanical-nav-links mono" aria-label="Landing navigation" style={{ fontSize: 11.5, letterSpacing: "0.08em" }}>
            <a href="#top" className="botanical-nav-link">HOME</a>
            <a href="#intelligence" className="botanical-nav-link">INTELLIGENCE</a>
            <a href="#platform" className="botanical-nav-link">PLATFORM</a>
            <a href="#connected-care" className="botanical-nav-link">CONNECTED CARE</a>
          </nav>

          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={handleEnterDashboard}
            disabled={loading}
            style={{ padding: "7px 16px" }}
          >
            <ArrowRight size={13} />
            <span>{loading ? "Opening..." : "Workspace"}</span>
          </button>
        </div>
      </header>

      {/* SCREEN 1: HERO (Seamless Botanical greenish-sage/mist Grainient background matching lower sections) */}
      <section
        style={{
          minHeight: "100vh",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          padding: "88px 28px 18px",
          position: "relative",
          zIndex: 2,
          overflow: "hidden",
          background: "transparent",
          color: "var(--soot)",
        }}
      >
        {/* Live ReactBits Grainient WebGL2 Background using existing Botanical Palette (Plaster, Mist, Eucalyptus, Moss) */}
        <div
          aria-hidden="true"
          style={{
            position: "absolute",
            inset: 0,
            zIndex: 0,
            pointerEvents: "none",
            opacity: 0.78,
            WebkitMaskImage: "linear-gradient(to bottom, black 82%, transparent 100%)",
            maskImage: "linear-gradient(to bottom, black 82%, transparent 100%)",
          }}
        >
          <Grainient
            colors={["#F2EFE2", "#DCE6DF", "#B3C9D6", "#98AA9D", "#697C70"]}
            angle={55}
            flow={0.85}
            silk={0.35}
            grainAmount={0.07}
            contrast={0.95}
            saturation={0.92}
          />
        </div>

        <div className="botanical-container" style={{ position: "relative", zIndex: 2, marginTop: "auto", marginBottom: "auto", width: "100%" }}>
          <div className="grid-2" style={{ gap: 40, alignItems: "center" }}>
            {/* Left: Clean editorial headline + Dual CTA pills */}
            <div>
              <h1
                style={{
                  margin: "0 0 28px",
                  fontFamily: "'Instrument Serif', Georgia, serif",
                  fontSize: "clamp(36px, 4.4vw, 58px)",
                  fontWeight: 400,
                  lineHeight: 1.06,
                  letterSpacing: "-0.02em",
                  color: "var(--soot)",
                  maxWidth: 540,
                }}
              >
                <SplitTextReveal text="Explore post-discharge risk through calibrated clinical intelligence." delay={0.05} />
              </h1>

              <BlurReveal delayMs={220}>
                <div style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "center" }}>
                  <a
                    href="#intelligence"
                    className="btn btn-primary"
                    style={{
                      padding: "12px 22px",
                      fontSize: 12,
                      letterSpacing: "0.08em",
                    }}
                  >
                    <ArrowDown size={14} />
                    <span className="mono" style={{ fontWeight: 600 }}>EXPLORE INTELLIGENCE</span>
                  </a>
                  <button
                    type="button"
                    className="glass-panel"
                    onClick={handleEnterDashboard}
                    disabled={loading}
                    style={{
                      padding: "10px 18px",
                      borderRadius: 999,
                      cursor: "pointer",
                      display: "inline-flex",
                      flexDirection: "column",
                      alignItems: "flex-start",
                      textAlign: "left",
                    }}
                  >
                    <span style={{ fontSize: 12.5, fontWeight: 600, color: "var(--soot)" }}>5,486 Encounters</span>
                    <span className="mono" style={{ fontSize: 10.5, color: "var(--ink-muted)" }}>95 Signals · 50/wk Cap</span>
                  </button>
                </div>
              </BlurReveal>

              {error && (
                <div className="banner banner-danger" role="alert" style={{ marginTop: 18, justifyContent: "space-between", alignItems: "center", flexWrap: "wrap" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <AlertTriangle size={16} style={{ flexShrink: 0 }} />
                    <span>{error}</span>
                  </div>
                  {backendDown && (
                    <button type="button" className="btn btn-sm" onClick={handleOfflinePreview}>
                      Open Read-Only Offline Preview <ArrowRight size={13} />
                    </button>
                  )}
                </div>
              )}
            </div>

            {/* Right: 30-Day Risk Trajectory & Uncertainty Fan Visual */}
            <HeroForecastVisual />
          </div>
        </div>

        {/* Giant Full-Width Display Wordmark aligned with container (PlayIQ scale) */}
        <div className="botanical-container" style={{ position: "relative", zIndex: 2, marginTop: 12, width: "100%" }}>
          <div
            style={{
              fontSize: "clamp(78px, 19.5vw, 268px)",
              fontWeight: 800,
              lineHeight: 0.78,
              letterSpacing: "-0.048em",
              textAlign: "left",
              userSelect: "none",
              width: "100%",
              whiteSpace: "nowrap",
            }}
          >
            <span style={{ color: "var(--soot)" }}>LUM</span>
            <span style={{ color: "#B85D43" }}>ERA</span>
          </div>
          <div
            className="mono"
            style={{
              display: "flex",
              justifyContent: "space-between",
              gap: 16,
              flexWrap: "wrap",
              fontSize: 10.5,
              letterSpacing: "0.14em",
              color: "var(--ink-secondary)",
              marginTop: 18,
              paddingTop: 12,
              borderTop: "1px solid var(--hairline)",
            }}
          >
            <span>DISCHARGE ANALYSIS</span>
            <span>FEATURE ENGINEERING</span>
            <span>MODEL EVALUATION</span>
            <span>50-PATIENT PRIORITY</span>
          </div>
        </div>
      </section>

      {/* SCREEN 2 & 3: INTELLIGENCE (01 Predictive + 02 Explainable) */}
      <section id="intelligence" style={{ padding: "88px 28px 40px", position: "relative", zIndex: 2 }}>
        <div className="botanical-container">
          <motion.div {...reveal(0)} style={{ marginBottom: 48 }}>
            <div className="mono" style={{ fontSize: 11, fontWeight: 600, letterSpacing: "0.12em", color: "var(--ink-muted)", marginBottom: 8 }}>
              INTELLIGENCE
            </div>
            <h2 className="font-display" style={{ margin: 0, fontSize: "clamp(36px, 4.5vw, 56px)", fontWeight: 400, lineHeight: 1.04 }}>
              Five quiet capabilities,{" "}
              <span style={{ fontStyle: "italic", color: "var(--moss)" }}>one clearer view.</span>
            </h2>
          </motion.div>

          {/* 01 PREDICTIVE INTELLIGENCE */}
          <div className="grid-2" style={{ gap: 48, alignItems: "center", marginBottom: 84 }}>
            <motion.div {...reveal(0)}>
              <div className="mono" style={{ fontSize: 11, fontWeight: 600, letterSpacing: "0.1em", color: "var(--ink-muted)", marginBottom: 10 }}>
                01 &nbsp; PREDICTIVE INTELLIGENCE
              </div>
              <h3 className="font-display" style={{ margin: "0 0 14px", fontSize: "clamp(28px, 3.4vw, 42px)", fontWeight: 400, lineHeight: 1.08 }}>
                An estimate of 30-day unplanned readmission risk for every discharge.
              </h3>
              <p style={{ margin: 0, fontSize: 14.5, color: "var(--ink-secondary)", lineHeight: 1.65 }}>
                A calibrated model reads each encounter and returns a probability a care team can reason about, not a black-box score.
              </p>
            </motion.div>

            <motion.div className="glass-panel" {...reveal(0.1)} style={{ padding: 26, position: "relative" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 18 }}>
                <span style={{ fontSize: 13.5, fontWeight: 600 }}>Risk distribution</span>
                <span className="badge badge-neutral mono" style={{ fontSize: 10 }}>ILLUSTRATIVE</span>
              </div>
              <ScrollRiskHistogram />
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11.5, color: "var(--ink-muted)", marginTop: 6 }}>
                <span>Lower</span>
                <span>Predicted probability</span>
                <span>Higher</span>
              </div>

              <div className="glass-panel" style={{ position: "absolute", left: -14, bottom: -16, padding: "10px 16px" }}>
                <div style={{ fontSize: 10.5, color: "var(--ink-muted)" }}>Horizon</div>
                <div className="font-display" style={{ fontSize: 20, color: "var(--moss)" }}>30 days</div>
              </div>
            </motion.div>
          </div>

          {/* 02 EXPLAINABLE RISK */}
          <div className="grid-2" style={{ gap: 48, alignItems: "center", marginBottom: 84 }}>
            <motion.div className="glass-panel" {...reveal(0)} style={{ padding: 26 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 18 }}>
                <span style={{ fontSize: 13.5, fontWeight: 600 }}>Why this estimate</span>
                <span className="badge badge-neutral mono" style={{ fontSize: 10 }}>ILLUSTRATIVE</span>
              </div>
              <ScrollDriverBars />
              <div style={{ marginTop: 16, paddingTop: 12, borderTop: "1px solid var(--hairline)", fontSize: 11.5, color: "var(--ink-muted)" }}>
                Drivers describe statistical associations, not proof of causation.
              </div>
            </motion.div>

            <motion.div {...reveal(0.1)}>
              <div className="mono" style={{ fontSize: 11, fontWeight: 600, letterSpacing: "0.1em", color: "var(--ink-muted)", marginBottom: 10 }}>
                02 &nbsp; EXPLAINABLE RISK
              </div>
              <h3 className="font-display" style={{ margin: "0 0 14px", fontSize: "clamp(28px, 3.4vw, 42px)", fontWeight: 400, lineHeight: 1.08 }}>
                Each number arrives with its reasons.
              </h3>
              <p style={{ margin: 0, fontSize: 14.5, color: "var(--ink-secondary)", lineHeight: 1.65 }}>
                Individual risk drivers show which features moved an estimate up or down, so care teams can question a prediction rather than simply accept it.
              </p>
            </motion.div>
          </div>

          {/* SCREEN 4: 03 (50) + 04 FAIRNESS + 05 CARE COORDINATION */}
          <motion.div className="glass-panel" {...reveal(0)} style={{ padding: "28px 34px", marginBottom: 20, display: "flex", alignItems: "center", gap: 36, flexWrap: "wrap" }}>
            <div className="font-display" style={{ fontSize: "clamp(56px, 7vw, 84px)", lineHeight: 0.9, color: "var(--moss)" }}>
              50
            </div>
            <div style={{ flex: "1 1 320px" }}>
              <div className="mono" style={{ fontSize: 11, fontWeight: 600, color: "var(--ink-muted)", marginBottom: 6 }}>
                03 &nbsp; WEEKLY PRIORITIZATION
              </div>
              <h3 className="font-display" style={{ margin: "0 0 8px", fontSize: "clamp(24px, 3vw, 34px)", fontWeight: 400 }}>
                A weekly outreach list sized to your team.
              </h3>
              <p style={{ margin: 0, fontSize: 14, color: "var(--ink-secondary)", lineHeight: 1.6 }}>
                Each week the fifty highest-priority unique patients are surfaced in order, matching the calls a coordination team can actually make.
              </p>
            </div>
          </motion.div>

          <div className="grid-2" style={{ gap: 20 }}>
            <motion.div className="glass-panel" {...reveal(0.05)} style={{ padding: 28 }}>
              <div className="mono" style={{ fontSize: 11, fontWeight: 600, color: "var(--ink-muted)", marginBottom: 10 }}>
                04 &nbsp; FAIRNESS MONITORING
              </div>
              <h3 className="font-display" style={{ margin: "0 0 10px", fontSize: 28, fontWeight: 400, lineHeight: 1.1 }}>
                Performance checked across the people it serves.
              </h3>
              <p style={{ margin: "0 0 18px", fontSize: 13.5, color: "var(--ink-secondary)", lineHeight: 1.6 }}>
                Model behaviour is evaluated across age, sex and payer groups so gaps are seen rather than assumed away.
              </p>
              <ScrollFairnessBars />
            </motion.div>

            <motion.div className="glass-panel" {...reveal(0.1)} style={{ padding: 28 }}>
              <div className="mono" style={{ fontSize: 11, fontWeight: 600, color: "var(--ink-muted)", marginBottom: 10 }}>
                05 &nbsp; CARE COORDINATION
              </div>
              <h3 className="font-display" style={{ margin: "0 0 10px", fontSize: 28, fontWeight: 400, lineHeight: 1.1 }}>
                Insight that supports people, never replaces them.
              </h3>
              <p style={{ margin: "0 0 18px", fontSize: 13.5, color: "var(--ink-secondary)", lineHeight: 1.6 }}>
                Predictions inform human-reviewed follow-up planning. Clinicians decide what happens next.
              </p>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 10 }}>
                {[
                  { icon: Lightbulb, label: "Insight" },
                  { icon: UserCheck, label: "Human review" },
                  { icon: PhoneCall, label: "Follow-up" },
                ].map((s) => {
                  const Icon = s.icon;
                  return (
                    <div key={s.label} className="glass-subtle" style={{ padding: "14px 10px", textAlign: "center" }}>
                      <Icon size={16} style={{ color: "var(--moss)", marginBottom: 6 }} />
                      <div style={{ fontSize: 12.5, fontWeight: 600 }}>{s.label}</div>
                    </div>
                  );
                })}
              </div>
            </motion.div>
          </div>
        </div>
      </section>

      {/* SCREEN 5: PLATFORM PATHWAY */}
      <section id="platform" style={{ padding: "88px 28px", position: "relative", zIndex: 2 }}>
        <div className="botanical-container">
          <motion.div {...reveal(0)} style={{ textAlign: "center", marginBottom: 36 }}>
            <div className="mono" style={{ fontSize: 11, fontWeight: 600, letterSpacing: "0.12em", color: "var(--ink-muted)", marginBottom: 10 }}>
              PLATFORM
            </div>
            <h2 className="font-display" style={{ margin: "0 0 12px", fontSize: "clamp(36px, 4.4vw, 54px)", fontWeight: 400, lineHeight: 1.04 }}>
              A calm workspace for a{" "}
              <span style={{ fontStyle: "italic", color: "var(--moss)" }}>careful decision.</span>
            </h2>
            <p style={{ margin: "0 auto", fontSize: 14.5, color: "var(--ink-secondary)", maxWidth: 540, lineHeight: 1.6 }}>
              The dashboard keeps to what a coordination team needs: who is at risk, why, and who to review first.
            </p>
          </motion.div>

          <div ref={pathwayRef}>
            <motion.div className="glass-panel" style={{ padding: 24, scale: pathwayScale, y: pathwayY }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 18, flexWrap: "wrap", gap: 10 }}>
                <span className="mono" style={{ fontSize: 11, fontWeight: 600, color: "var(--ink-muted)", letterSpacing: "0.08em" }}>
                  DISCHARGE-TO-30-DAY CARE PATHWAY
                </span>
                <span className="badge badge-neutral mono" style={{ fontSize: 10 }}>CLINICAL WORKFLOW</span>
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: 12 }}>
                {[
                  { tag: "DAY 0", title: "Hospital Discharge", desc: "Labs, diagnoses & stay history captured" },
                  { tag: "SCORE", title: "Risk Estimate", desc: "Calibrated 30-day unplanned probability" },
                  { tag: "TOP 50", title: "Weekly Call List", desc: "Prioritized within team outreach capacity" },
                  { tag: "DAYS 1–30", title: "Clinician Outreach", desc: "Staff-approved follow-up & review" },
                ].map((step) => (
                  <div key={step.tag} className="glass-subtle" style={{ padding: 18, background: "rgba(255, 255, 255, 0.72)" }}>
                    <div className="mono" style={{ fontSize: 10.5, fontWeight: 600, color: "var(--moss)", marginBottom: 6 }}>
                      {step.tag}
                    </div>
                    <div style={{ fontSize: 15.5, fontWeight: 600, color: "var(--soot)" }}>{step.title}</div>
                    <p style={{ margin: "6px 0 0", fontSize: 12.5, color: "var(--ink-secondary)", lineHeight: 1.5 }}>{step.desc}</p>
                  </div>
                ))}
              </div>
            </motion.div>
          </div>
        </div>
      </section>

      {/* SCREEN 6: CONNECTED CARE (PLANNED) */}
      <section id="connected-care" style={{ padding: "80px 28px", position: "relative", zIndex: 2 }}>
        <div className="botanical-container">
          <div className="grid-2" style={{ gap: 40, alignItems: "center" }}>
            <motion.div {...reveal(0)}>
              <div className="chapter-tag" style={{ textTransform: "none", letterSpacing: "0.01em", fontFamily: "var(--font-sans)" }}>
                <span style={{ width: 6, height: 6, borderRadius: 99, background: "var(--moss)" }} />
                Planned integration — Coming in a future phase
              </div>
              <h2 className="font-display" style={{ margin: "0 0 14px", fontSize: "clamp(34px, 4.2vw, 50px)", fontWeight: 400, lineHeight: 1.04 }}>
                Beyond discharge.
                <br />
                <span style={{ fontStyle: "italic", color: "var(--moss)" }}>Connected care.</span>
              </h2>
              <p style={{ margin: "0 0 24px", fontSize: 14.5, color: "var(--ink-secondary)", lineHeight: 1.65 }}>
                Today, Lumera scores readmission risk strictly from verified hospital discharge records. In a future phase, we plan to support optional post-discharge smartwatch and mobile health signals as a separate monitoring module—never mixed into the discharge-time model without clinical validation.
              </p>

              <div className="grid-2" style={{ gap: 12 }}>
                {[
                  { icon: HeartPulse, title: "Heart rate monitoring", desc: "Resting and recovery trend signals" },
                  { icon: Activity, title: "Blood pressure readings", desc: "Where supported by patient devices" },
                  { icon: Watch, title: "Activity & movement trends", desc: "Early mobility changes after discharge" },
                  { icon: Bell, title: "Follow-up alerts", desc: "Clinician-reviewed coordination prompts" },
                ].map((c) => {
                  const Icon = c.icon;
                  return (
                    <div key={c.title} className="glass-panel" style={{ padding: 14 }}>
                      <Icon size={16} style={{ color: "var(--moss)", marginBottom: 6 }} />
                      <div style={{ fontSize: 13.5, fontWeight: 600 }}>{c.title}</div>
                      <div style={{ fontSize: 12, color: "var(--ink-muted)", marginTop: 2 }}>{c.desc}</div>
                    </div>
                  );
                })}
              </div>
            </motion.div>

            <motion.div className="glass-panel" {...reveal(0.1)} style={{ padding: 26 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20, flexWrap: "wrap", gap: 8 }}>
                <span style={{ fontSize: 14, fontWeight: 600 }}>Future Post-Discharge Architecture</span>
                <span className="badge badge-neutral mono" style={{ fontSize: 10 }}>NOT YET IMPLEMENTED</span>
              </div>

              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, marginBottom: 18 }}>
                <div className="glass-subtle" style={{ flex: 1, padding: 14, textAlign: "center" }}>
                  <Watch size={17} style={{ color: "var(--soot)", marginBottom: 4 }} />
                  <div style={{ fontSize: 13, fontWeight: 600 }}>Wearable</div>
                  <div style={{ fontSize: 11.5, color: "var(--ink-muted)" }}>Optional opt-in</div>
                </div>
                <div style={{ textAlign: "center", color: "var(--ink-muted)" }}>
                  <Smartphone size={15} />
                  <div className="mono" style={{ fontSize: 9.5, marginTop: 2 }}>MOBILE SYNC</div>
                </div>
                <div className="glass-subtle" style={{ flex: 1, padding: 14, textAlign: "center" }}>
                  <UserCheck size={17} style={{ color: "var(--moss)", marginBottom: 4 }} />
                  <div style={{ fontSize: 13, fontWeight: 600 }}>Care Team</div>
                  <div style={{ fontSize: 11.5, color: "var(--ink-muted)" }}>Human review</div>
                </div>
              </div>

              <div className="glass-subtle" style={{ padding: 14, fontSize: 12.5, color: "var(--ink-secondary)", lineHeight: 1.55 }}>
                <strong>Important scope boundary:</strong> Hardware integration is <strong>not active</strong> in this release. No simulated wearable streams or live device connections are shown, and the current 30-day risk model uses hospital discharge data only.
              </div>
            </motion.div>
          </div>
        </div>
      </section>

      {/* SCREEN 7: FINAL CTA & FOOTER */}
      <section style={{ padding: "48px 28px 64px", position: "relative", zIndex: 2 }}>
        <div className="botanical-container" style={{ maxWidth: 960 }}>
          <motion.div className="glass-accent" {...reveal(0)} style={{ padding: "56px 32px", textAlign: "center" }}>
            <h2 className="font-display" style={{ margin: "0 0 16px", fontSize: "clamp(36px, 4.8vw, 58px)", fontWeight: 400, lineHeight: 1.02 }}>
              Turn discharge insight into
              <br />
              <span style={{ fontStyle: "italic", color: "var(--moss)" }}>thoughtful follow-up.</span>
            </h2>
            <p style={{ margin: "0 auto 28px", fontSize: 14.5, color: "var(--ink-secondary)", maxWidth: 520, lineHeight: 1.6 }}>
              Explore real encounter predictions, weekly top-50 call prioritization, subgroup fairness audits, and frozen model transparency inside the dashboard.
            </p>
            <button type="button" className="btn btn-primary" style={{ padding: "13px 28px", fontSize: 14.5 }} onClick={handleEnterDashboard} disabled={loading}>
              {loading ? "Opening Lumera..." : "Enter Lumera"} <ArrowRight size={15} />
            </button>
          </motion.div>
        </div>
      </section>

      <footer style={{ borderTop: "1px solid var(--hairline)", padding: "24px 28px", fontSize: 12, color: "var(--ink-muted)", position: "relative", zIndex: 2 }}>
        <div className="botanical-container" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 14 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <BrandLogo size={22} />
            <span className="mono" style={{ fontWeight: 600, letterSpacing: "0.18em", color: "var(--soot)" }}>LUMERA</span>
          </div>
          <div style={{ maxWidth: 540, textAlign: "right" }}>
            Lumera is a clinician-assisting decision-support prototype. It does not diagnose patients or make autonomous medical decisions; every prediction requires staff review.
          </div>
        </div>
      </footer>
    </div>
  );
};
