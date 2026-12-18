import React, { useEffect, useRef, useState } from "react";
import { motion, useMotionValue, useSpring } from "framer-motion";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import Lenis from "lenis";

if (typeof window !== "undefined" && typeof window.matchMedia === "function") {
  gsap.registerPlugin(ScrollTrigger);
}

export function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || !window.matchMedia) return false;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * Synchronizes Lenis smooth scrolling with GSAP ScrollTrigger on a single RAF loop.
 */
export function useLenisGsapSync(enabled = true): void {
  useEffect(() => {
    if (!enabled || prefersReducedMotion() || typeof window === "undefined" || typeof window.matchMedia !== "function") return;

    const lenis = new Lenis({
      duration: 1.15,
      easing: (t) => Math.min(1, 1.001 - Math.pow(2, -10 * t)),
      smoothWheel: true,
    });

    lenis.on("scroll", ScrollTrigger.update);

    const tick = (time: number) => {
      lenis.raf(time * 1000);
    };
    gsap.ticker.add(tick);
    gsap.ticker.lagSmoothing(0);

    return () => {
      gsap.ticker.remove(tick);
      lenis.destroy();
    };
  }, [enabled]);
}

/**
 * Word-by-word masked editorial reveal using Framer Motion.
 */
export const SplitTextReveal: React.FC<{
  text: string;
  className?: string;
  style?: React.CSSProperties;
  delay?: number;
  stagger?: number;
}> = ({ text, className, style, delay = 0, stagger = 0.045 }) => {
  const reduced = prefersReducedMotion();
  const words = text.split(" ");

  if (reduced) {
    return (
      <span className={className} style={style}>
        {text}
      </span>
    );
  }

  return (
    <span className={className} style={style} aria-label={text}>
      {words.map((word, idx) => (
        <span key={`${word}-${idx}`} className="split-word-mask" aria-hidden="true" style={{ marginRight: "0.26em" }}>
          <motion.span
            className="split-word-inner"
            initial={{ y: "110%", opacity: 0 }}
            animate={{ y: "0%", opacity: 1 }}
            transition={{
              duration: 0.72,
              delay: delay + idx * stagger,
              ease: [0.22, 1, 0.36, 1],
            }}
          >
            {word}
          </motion.span>
        </span>
      ))}
    </span>
  );
};

/**
 * Magnetic interactive wrapper for primary CTAs.
 */
export const MagneticWrapper: React.FC<{
  children: React.ReactNode;
  strength?: number;
}> = ({ children, strength = 0.22 }) => {
  const ref = useRef<HTMLDivElement>(null);
  const x = useMotionValue(0);
  const y = useMotionValue(0);
  const sx = useSpring(x, { stiffness: 260, damping: 20 });
  const sy = useSpring(y, { stiffness: 260, damping: 20 });

  const handleMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (prefersReducedMotion() || !ref.current) return;
    const rect = ref.current.getBoundingClientRect();
    const dx = e.clientX - (rect.left + rect.width / 2);
    const dy = e.clientY - (rect.top + rect.height / 2);
    x.set(dx * strength);
    y.set(dy * strength);
  };

  const handleLeave = () => {
    x.set(0);
    y.set(0);
  };

  return (
    <motion.div
      ref={ref}
      onMouseMove={handleMove}
      onMouseLeave={handleLeave}
      style={{ display: "inline-block", x: sx, y: sy }}
    >
      {children}
    </motion.div>
  );
};

/**
 * Ambient pointer-responsive particle network canvas for hero depth.
 */
export const DataParticlesCanvas: React.FC<{ density?: number }> = ({ density = 34 }) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    if (prefersReducedMotion() || typeof window === "undefined" || typeof window.matchMedia !== "function") return;
    const canvas = canvasRef.current;
    if (!canvas) return;
    let ctx: CanvasRenderingContext2D | null = null;
    try {
      ctx = canvas.getContext("2d");
    } catch {
      return;
    }
    if (!ctx) return;

    let raf = 0;
    let w = (canvas.width = canvas.offsetWidth);
    let h = (canvas.height = canvas.offsetHeight);
    const pointer = { x: w * 0.5, y: h * 0.5, active: false };

    const particles = Array.from({ length: density }, () => ({
      x: Math.random() * w,
      y: Math.random() * h,
      vx: (Math.random() - 0.5) * 0.35,
      vy: (Math.random() - 0.5) * 0.35,
      r: 1.2 + Math.random() * 1.8,
    }));

    const onResize = () => {
      if (!canvas) return;
      w = canvas.width = canvas.offsetWidth;
      h = canvas.height = canvas.offsetHeight;
    };
    const onMove = (e: MouseEvent) => {
      const rect = canvas.getBoundingClientRect();
      pointer.x = e.clientX - rect.left;
      pointer.y = e.clientY - rect.top;
      pointer.active = true;
    };

    window.addEventListener("resize", onResize);
    window.addEventListener("mousemove", onMove, { passive: true });

    const render = () => {
      ctx.clearRect(0, 0, w, h);
      for (let i = 0; i < particles.length; i++) {
        const p = particles[i];
        p.x += p.vx;
        p.y += p.vy;
        if (p.x < 0 || p.x > w) p.vx *= -1;
        if (p.y < 0 || p.y > h) p.vy *= -1;

        if (pointer.active) {
          const dx = pointer.x - p.x;
          const dy = pointer.y - p.y;
          const dist = Math.hypot(dx, dy);
          if (dist < 160 && dist > 1) {
            p.x -= (dx / dist) * 0.25;
            p.y -= (dy / dist) * 0.25;
          }
        }

        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(105, 124, 112, 0.28)";
        ctx.fill();

        for (let j = i + 1; j < particles.length; j++) {
          const q = particles[j];
          const d = Math.hypot(p.x - q.x, p.y - q.y);
          if (d < 130) {
            ctx.beginPath();
            ctx.moveTo(p.x, p.y);
            ctx.lineTo(q.x, q.y);
            ctx.strokeStyle = `rgba(179, 201, 214, ${(1 - d / 130) * 0.28})`;
            ctx.lineWidth = 1;
            ctx.stroke();
          }
        }
      }
      raf = requestAnimationFrame(render);
    };
    raf = requestAnimationFrame(render);

    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", onResize);
      window.removeEventListener("mousemove", onMove);
    };
  }, [density]);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      style={{
        position: "absolute",
        inset: 0,
        width: "100%",
        height: "100%",
        pointerEvents: "none",
        zIndex: 1,
      }}
    />
  );
};

/**
 * Smoothly animates numeric KPIs on mount/change.
 */
export const CountUp: React.FC<{
  to: number;
  decimals?: number;
  durationMs?: number;
  suffix?: string;
  prefix?: string;
}> = ({ to, decimals = 0, durationMs = 750, suffix = "", prefix = "" }) => {
  const [val, setVal] = useState<number>(prefersReducedMotion() ? to : 0);

  useEffect(() => {
    if (prefersReducedMotion()) {
      setVal(to);
      return;
    }
    let raf = 0;
    const start = performance.now();
    const from = 0;
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / durationMs);
      const eased = 1 - Math.pow(1 - t, 3);
      setVal(from + (to - from) * eased);
      if (t < 1) {
        raf = requestAnimationFrame(step);
      } else {
        setVal(to);
      }
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [to, durationMs]);

  return (
    <span className="num">
      {prefix}
      {val.toFixed(decimals)}
      {suffix}
    </span>
  );
};

/**
 * Scroll-triggered CountUp: starts counting when scrolled into view.
 */
export const ScrollCountUp: React.FC<{
  to: number;
  decimals?: number;
  durationMs?: number;
  suffix?: string;
  prefix?: string;
}> = ({ to, decimals = 0, durationMs = 900, suffix = "", prefix = "" }) => {
  const ref = useRef<HTMLSpanElement>(null);
  const [started, setStarted] = useState<boolean>(prefersReducedMotion());

  useEffect(() => {
    if (started || !ref.current || typeof IntersectionObserver === "undefined") {
      setStarted(true);
      return;
    }
    const obs = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setStarted(true);
          obs.disconnect();
        }
      },
      { threshold: 0.2 }
    );
    obs.observe(ref.current);
    return () => obs.disconnect();
  }, [started]);

  return (
    <span ref={ref}>
      {started ? <CountUp to={to} decimals={decimals} durationMs={durationMs} suffix={suffix} prefix={prefix} /> : `${prefix}${(0).toFixed(decimals)}${suffix}`}
    </span>
  );
};

/**
 * Cursor-tracking subtle teal spotlight card.
 */
export const SpotlightCard: React.FC<{
  children: React.ReactNode;
  className?: string;
  style?: React.CSSProperties;
  spotlightColor?: string;
}> = ({
  children,
  className = "panel",
  style,
  spotlightColor = "rgba(152, 170, 157, 0.14)",
}) => {
  const ref = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState({ x: 0, y: 0, active: false });

  const handleMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (prefersReducedMotion() || !ref.current) return;
    const rect = ref.current.getBoundingClientRect();
    setPos({ x: e.clientX - rect.left, y: e.clientY - rect.top, active: true });
  };

  return (
    <div
      ref={ref}
      className={className}
      onMouseMove={handleMove}
      onMouseLeave={() => setPos((p) => ({ ...p, active: false }))}
      style={{
        position: "relative",
        overflow: "hidden",
        transition: "border-color 0.25s ease, box-shadow 0.25s ease, transform 0.25s ease",
        ...style,
      }}
    >
      <div
        aria-hidden="true"
        style={{
          pointerEvents: "none",
          position: "absolute",
          inset: 0,
          opacity: pos.active ? 1 : 0,
          transition: "opacity 0.28s ease",
          background: `radial-gradient(460px circle at ${pos.x}px ${pos.y}px, ${spotlightColor}, transparent 68%)`,
        }}
      />
      <div style={{ position: "relative", zIndex: 1 }}>{children}</div>
    </div>
  );
};

export const BlurReveal: React.FC<{
  children: React.ReactNode;
  delayMs?: number;
  className?: string;
  style?: React.CSSProperties;
}> = ({ children, delayMs = 0, className, style }) => {
  return (
    <div
      className={className}
      style={{
        animation: prefersReducedMotion() ? "none" : `hc03BlurIn 0.55s cubic-bezier(0.22, 1, 0.36, 1) ${delayMs}ms both`,
        ...style,
      }}
    >
      {children}
    </div>
  );
};

export const ScrollReveal: React.FC<{
  children: React.ReactNode;
  delayMs?: number;
  yOffset?: number;
  className?: string;
  style?: React.CSSProperties;
}> = ({ children, delayMs = 0, yOffset = 24, className, style }) => {
  const ref = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState<boolean>(prefersReducedMotion());

  useEffect(() => {
    if (visible || !ref.current || typeof IntersectionObserver === "undefined") {
      setVisible(true);
      return;
    }
    const obs = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setVisible(true);
          obs.disconnect();
        }
      },
      { threshold: 0.12, rootMargin: "0px 0px -40px 0px" }
    );
    obs.observe(ref.current);
    return () => obs.disconnect();
  }, [visible]);

  return (
    <div
      ref={ref}
      className={className}
      style={{
        opacity: visible ? 1 : 0,
        transform: visible ? "translate3d(0, 0, 0)" : `translate3d(0, ${yOffset}px, 0)`,
        transition: prefersReducedMotion()
          ? "none"
          : `opacity 0.65s cubic-bezier(0.22, 1, 0.36, 1) ${delayMs}ms, transform 0.65s cubic-bezier(0.22, 1, 0.36, 1) ${delayMs}ms`,
        ...style,
      }}
    >
      {children}
    </div>
  );
};

export const SkeletonPanel: React.FC<{ lines?: number; height?: number }> = ({ lines = 3, height }) => (
  <div className="panel" style={{ display: "flex", flexDirection: "column", gap: 12, minHeight: height }}>
    <div className="skeleton" style={{ width: "38%", height: 18 }} />
    {Array.from({ length: lines }).map((_, idx) => (
      <div key={idx} className="skeleton" style={{ width: `${92 - idx * 14}%`, height: 13 }} />
    ))}
  </div>
);
