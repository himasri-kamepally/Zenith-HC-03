import React, { useEffect, useRef, useState } from "react";

function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || !window.matchMedia) return false;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * ReactBits-inspired CountUp: smoothly animates numeric KPIs on mount/change.
 * Respects prefers-reduced-motion.
 */
export const CountUp: React.FC<{
  to: number;
  decimals?: number;
  durationMs?: number;
  suffix?: string;
}> = ({ to, decimals = 0, durationMs = 650, suffix = "" }) => {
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
      // Ease-out cubic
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
      {val.toFixed(decimals)}
      {suffix}
    </span>
  );
};

/**
 * ReactBits-inspired SpotlightCard: subtle cursor-tracking clinical teal sheen.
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
  spotlightColor = "rgba(11, 110, 114, 0.08)",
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
        transition: "border-color 0.2s ease, box-shadow 0.2s ease, transform 0.2s ease",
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
          transition: "opacity 0.25s ease",
          background: `radial-gradient(420px circle at ${pos.x}px ${pos.y}px, ${spotlightColor}, transparent 65%)`,
        }}
      />
      <div style={{ position: "relative", zIndex: 1 }}>{children}</div>
    </div>
  );
};

/**
 * ReactBits-inspired BlurReveal: crisp entrance transition for headlines & panels.
 */
export const BlurReveal: React.FC<{
  children: React.ReactNode;
  delayMs?: number;
}> = ({ children, delayMs = 0 }) => {
  const [visible, setVisible] = useState(prefersReducedMotion());

  useEffect(() => {
    if (prefersReducedMotion()) {
      setVisible(true);
      return;
    }
    const id = window.setTimeout(() => setVisible(true), 20 + delayMs);
    return () => window.clearTimeout(id);
  }, [delayMs]);

  return (
    <div
      style={{
        opacity: visible ? 1 : 0,
        filter: visible ? "blur(0px)" : "blur(4px)",
        transform: visible ? "translateY(0)" : "translateY(4px)",
        transition: "opacity 0.28s ease, filter 0.28s ease, transform 0.28s ease",
      }}
    >
      {children}
    </div>
  );
};
