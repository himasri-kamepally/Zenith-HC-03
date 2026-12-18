import React, { useEffect, useRef } from "react";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { prefersReducedMotion } from "./reactbits/MotionPrimitives";

if (typeof window !== "undefined" && typeof window.matchMedia === "function") {
  gsap.registerPlugin(ScrollTrigger);
}

/**
 * Architectural diagonal flowing lines in the Holst palette that grow across
 * the upper narrative chapters and fade cleanly before lower tables.
 */
export const PersistentEmblem: React.FC = () => {
  const wrapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (
      prefersReducedMotion() ||
      !wrapRef.current ||
      typeof window === "undefined" ||
      typeof window.matchMedia !== "function"
    ) {
      return;
    }

    const ctx = gsap.context(() => {
      const wrap = wrapRef.current!;
      const paths = gsap.utils.toArray<SVGPathElement>(".diag-grow-line", wrap);
      const dots = gsap.utils.toArray<SVGCircleElement>(".diag-node", wrap);

      paths.forEach((p) => {
        const len = p.getTotalLength ? p.getTotalLength() : 1800;
        gsap.set(p, { strokeDasharray: len, strokeDashoffset: len * 0.72 });
      });
      gsap.set(dots, { scale: 0.4, opacity: 0.25, transformOrigin: "center" });
      gsap.set(wrap, { opacity: 0.55 });

      const ch1 = document.getElementById("chapter-1");
      if (ch1) {
        gsap.to(paths, {
          strokeDashoffset: 0,
          stagger: 0.08,
          ease: "none",
          scrollTrigger: {
            trigger: ch1,
            start: "top 85%",
            end: "bottom 20%",
            scrub: 1,
          },
        });
        gsap.to(dots, {
          scale: 1,
          opacity: 0.75,
          stagger: 0.1,
          ease: "power1.out",
          scrollTrigger: {
            trigger: ch1,
            start: "top 75%",
            end: "bottom 30%",
            scrub: 1,
          },
        });
      }

      const ch2 = document.getElementById("chapter-2");
      if (ch2) {
        gsap.to(wrap, {
          opacity: 0.36,
          ease: "none",
          scrollTrigger: {
            trigger: ch2,
            start: "top 75%",
            end: "bottom 40%",
            scrub: 1,
          },
        });
      }

      const ch3 = document.getElementById("chapter-3");
      if (ch3) {
        gsap.to(wrap, {
          opacity: 0,
          ease: "power1.out",
          scrollTrigger: {
            trigger: ch3,
            start: "top 85%",
            end: "top 30%",
            scrub: 1,
          },
        });
      }
    }, wrapRef);

    return () => ctx.revert();
  }, []);

  return (
    <div
      ref={wrapRef}
      aria-hidden="true"
      style={{
        position: "fixed",
        inset: 0,
        pointerEvents: "none",
        zIndex: 1,
        willChange: "opacity",
      }}
    >
      <svg viewBox="0 0 1440 900" preserveAspectRatio="none" style={{ width: "100%", height: "100%", display: "block" }} fill="none">
        <defs>
          <linearGradient id="diagLine1" x1="0%" y1="100%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="#D4C4A8" stopOpacity="0.18" />
            <stop offset="45%" stopColor="#415A77" stopOpacity="0.58" />
            <stop offset="100%" stopColor="#0D1B2A" stopOpacity="0.68" />
          </linearGradient>
          <linearGradient id="diagLine2" x1="0%" y1="100%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="#778D7A" stopOpacity="0.18" />
            <stop offset="50%" stopColor="#778D7A" stopOpacity="0.5" />
            <stop offset="100%" stopColor="#1B263B" stopOpacity="0.58" />
          </linearGradient>
        </defs>

        <path
          className="diag-grow-line"
          d="M -60 940 C 260 720, 520 560, 780 390 C 1020 230, 1240 120, 1500 -40"
          stroke="url(#diagLine1)"
          strokeWidth="2.1"
          strokeLinecap="round"
        />
        <path
          className="diag-grow-line"
          d="M -40 980 C 310 770, 580 590, 840 430 C 1080 280, 1280 150, 1520 10"
          stroke="url(#diagLine2)"
          strokeWidth="1.5"
          strokeLinecap="round"
        />
        <path
          className="diag-grow-line"
          d="M -90 880 C 210 660, 460 510, 720 350 C 970 195, 1190 95, 1470 -70"
          stroke="rgba(65, 90, 119, 0.32)"
          strokeWidth="1.2"
          strokeDasharray="8 10"
          strokeLinecap="round"
        />

        <circle className="diag-node" cx="380" cy="645" r="5" fill="#415A77" />
        <circle className="diag-node" cx="765" cy="400" r="6.5" fill="#778D7A" />
        <circle className="diag-node" cx="1115" cy="195" r="5" fill="#1B263B" />
      </svg>
    </div>
  );
};
