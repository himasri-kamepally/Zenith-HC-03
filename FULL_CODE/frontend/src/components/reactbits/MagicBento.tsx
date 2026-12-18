import React, { useEffect, useMemo, useRef, useState } from 'react';
import { HugeiconsIcon } from '@hugeicons/react';
import {
  Activity01Icon,
  Analytics01Icon,
  DashboardSquare01Icon,
  SecurityCheckIcon,
  SparklesIcon,
  UserGroupIcon
} from '@hugeicons/core-free-icons';
import './MagicBento.css';

export type MagicBentoVisualType =
  | 'analytics'
  | 'dashboard'
  | 'collaboration'
  | 'automation'
  | 'integration'
  | 'security';

export interface MagicBentoItem {
  id?: string;
  label?: string;
  title?: string;
  description?: string;
  icon?: React.ReactNode;
  image?: string;
  visual?: React.ReactNode | MagicBentoVisualType;
  content?: React.ReactNode;
  href?: string;
  onClick?: () => void;
  colSpan?: number;
  rowSpan?: number;
}

export interface MagicBentoProps {
  items?: MagicBentoItem[];
  columns?: number;
  rowHeight?: number;
  gap?: number;
  radius?: number;
  theme?: 'dark' | 'light';
  glowColor?: string;
  enableBorderGlow?: boolean;
  enableSpotlight?: boolean;
  spotlightRadius?: number;
  enableTilt?: boolean;
  enableMagnetism?: boolean;
  clickEffect?: boolean;
  textAutoHide?: boolean;
  intro?: boolean;
  disableAnimations?: boolean;
  onItemClick?: (item: MagicBentoItem, index: number) => void;
  className?: string;
  style?: React.CSSProperties;
}

const THEMES: Record<'dark' | 'light', Record<string, string | number>> = {
  dark: {
    '--mb-surface': 'linear-gradient(180deg, #1a1820 0%, #121116 100%)',
    '--mb-edge': 'rgba(255, 255, 255, 0.07)',
    '--mb-shadow': '0 24px 48px -28px rgba(0, 0, 0, 0.85), 0 8px 18px -12px rgba(0, 0, 0, 0.6)',
    '--mb-tile': 'linear-gradient(180deg, #3a3644 0%, #27242f 100%)',
    '--mb-tile-edge': 'rgba(255, 255, 255, 0.07)',
    '--mb-tile-shadow': '0 4px 10px -4px rgba(0, 0, 0, 0.7)',
    '--mb-well': 'rgba(255, 255, 255, 0.03)',
    '--mb-well-edge': 'rgba(255, 255, 255, 0.06)',
    '--mb-ink': '#f4f4f5',
    '--mb-muted': 'rgba(244, 244, 245, 0.6)',
    '--mb-focus': 'rgba(244, 244, 245, 0.5)',
    '--mb-glow-alpha': 0.85,
    '--mb-spot-alpha': 0.07
  },
  light: {
    '--mb-surface': 'linear-gradient(180deg, rgba(255, 255, 255, 0.86) 0%, rgba(242, 239, 226, 0.78) 100%)',
    '--mb-edge': 'rgba(45, 53, 54, 0.1)',
    '--mb-shadow': '0 20px 42px -28px rgba(45, 53, 54, 0.22), 0 6px 16px -12px rgba(45, 53, 54, 0.1)',
    '--mb-tile': 'linear-gradient(180deg, #ffffff 0%, #f2efe2 100%)',
    '--mb-tile-edge': 'rgba(45, 53, 54, 0.1)',
    '--mb-tile-shadow': '0 4px 10px -5px rgba(45, 53, 54, 0.16)',
    '--mb-well': 'rgba(179, 201, 214, 0.14)',
    '--mb-well-edge': 'rgba(45, 53, 54, 0.08)',
    '--mb-ink': '#2d3536',
    '--mb-muted': 'rgba(45, 53, 54, 0.68)',
    '--mb-focus': 'rgba(105, 124, 112, 0.5)',
    '--mb-glow-alpha': 0.55,
    '--mb-spot-alpha': 0.055
  }
};

const DEFAULT_RGB: Record<'dark' | 'light', [number, number, number]> = {
  dark: [244, 244, 245],
  light: [105, 124, 112]
};

const clamp = (value: number, min: number, max: number) => Math.min(max, Math.max(min, value));

const parseRgb = (value?: string): [number, number, number] | null => {
  if (!value) return null;
  const text = String(value).trim();
  const hex = /^#?([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(text);
  if (hex) {
    const full = hex[1].length === 3 ? hex[1].replace(/./g, (d) => d + d) : hex[1];
    return [
      parseInt(full.slice(0, 2), 16),
      parseInt(full.slice(2, 4), 16),
      parseInt(full.slice(4, 6), 16)
    ];
  }
  const numbers = text.match(/[\d.]+/g);
  if (numbers && numbers.length >= 3) {
    return [
      clamp(Math.round(parseFloat(numbers[0])), 0, 255),
      clamp(Math.round(parseFloat(numbers[1])), 0, 255),
      clamp(Math.round(parseFloat(numbers[2])), 0, 255)
    ];
  }
  return null;
};

const DEFAULT_ITEMS: MagicBentoItem[] = [
  { title: 'Analytics', description: 'Track cohort risk trends', visual: 'analytics' },
  { title: 'Dashboard', description: 'Centralized clinical view', visual: 'dashboard' },
  { title: 'Collaboration', description: 'Coordinated care review', visual: 'collaboration', colSpan: 2, rowSpan: 2 },
  { title: 'Automation', description: 'Weekly triage ranking', visual: 'automation', colSpan: 2, rowSpan: 2 },
  { title: 'Integration', description: 'Planned wearable streams', visual: 'integration' },
  { title: 'Security', description: 'Human-in-the-loop governance', visual: 'security' }
];

function BuiltInVisual({ kind }: { kind: MagicBentoVisualType }) {
  if (kind === 'analytics') {
    return (
      <div className="mb-viz-well">
        <svg className="mb-viz-svg" viewBox="0 0 180 64" preserveAspectRatio="none" aria-hidden="true">
          <path
            d="M4,54 C30,48 48,34 74,38 C100,42 122,18 148,20 C162,21 170,12 176,8"
            fill="none"
            stroke="rgb(var(--mb-glow-rgb))"
            strokeWidth="2.5"
            strokeLinecap="round"
          />
          <path
            d="M4,54 C30,48 48,34 74,38 C100,42 122,18 148,20 C162,21 170,12 176,8 L176,64 L4,64 Z"
            fill="rgba(var(--mb-glow-rgb), 0.14)"
          />
        </svg>
      </div>
    );
  }
  if (kind === 'dashboard') {
    return (
      <div className="mb-viz-well" style={{ justifyContent: 'center', gap: 6 }}>
        <div style={{ display: 'flex', gap: 6, height: '100%', alignItems: 'flex-end' }}>
          {[42, 68, 55, 86, 62, 92, 74].map((h, i) => (
            <div
              key={i}
              style={{
                flex: 1,
                height: `${h}%`,
                borderRadius: 5,
                background: `rgba(var(--mb-glow-rgb), ${i === 5 ? 0.85 : 0.25 + i * 0.05})`
              }}
            />
          ))}
        </div>
      </div>
    );
  }
  return (
    <div className="mb-viz-well" style={{ justifyContent: 'center', alignItems: 'center' }}>
      <div
        style={{
          width: 44,
          height: 44,
          borderRadius: 999,
          border: '1px solid rgba(var(--mb-glow-rgb), 0.35)',
          display: 'grid',
          placeItems: 'center',
          background: 'rgba(var(--mb-glow-rgb), 0.09)'
        }}
      >
        <div
          style={{
            width: 14,
            height: 14,
            borderRadius: 999,
            background: 'rgb(var(--mb-glow-rgb))'
          }}
        />
      </div>
    </div>
  );
}

function defaultIconFor(visual?: React.ReactNode | MagicBentoVisualType) {
  if (visual === 'analytics') return <HugeiconsIcon icon={Analytics01Icon} size={16} />;
  if (visual === 'dashboard') return <HugeiconsIcon icon={DashboardSquare01Icon} size={16} />;
  if (visual === 'collaboration') return <HugeiconsIcon icon={UserGroupIcon} size={16} />;
  if (visual === 'automation') return <HugeiconsIcon icon={SparklesIcon} size={16} />;
  if (visual === 'security') return <HugeiconsIcon icon={SecurityCheckIcon} size={16} />;
  return <HugeiconsIcon icon={Activity01Icon} size={16} />;
}

export const MagicBento: React.FC<MagicBentoProps> = ({
  items = DEFAULT_ITEMS,
  columns = 4,
  rowHeight = 200,
  gap = 12,
  radius = 20,
  theme = 'light',
  glowColor,
  enableBorderGlow = true,
  enableSpotlight = true,
  spotlightRadius = 300,
  enableTilt = false,
  enableMagnetism = false,
  clickEffect = true,
  textAutoHide = false,
  intro = true,
  disableAnimations = false,
  onItemClick,
  className = '',
  style
}) => {
  const gridRef = useRef<HTMLDivElement | null>(null);
  const [visible, setVisible] = useState(!intro);
  const [ripples, setRipples] = useState<Array<{ id: number; index: number; x: number; y: number }>>([]);
  const [reducedMotion, setReducedMotion] = useState(false);

  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return;
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    setReducedMotion(mq.matches);
    const onChange = (e: MediaQueryListEvent) => setReducedMotion(e.matches);
    mq.addEventListener?.('change', onChange);
    return () => mq.removeEventListener?.('change', onChange);
  }, []);

  useEffect(() => {
    if (!intro || disableAnimations || reducedMotion) {
      setVisible(true);
      return;
    }
    if (typeof IntersectionObserver === 'undefined') {
      setVisible(true);
      return;
    }
    const el = gridRef.current;
    if (!el) return;
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setVisible(true);
          io.disconnect();
        }
      },
      { threshold: 0.1 }
    );
    io.observe(el);
    return () => io.disconnect();
  }, [intro, disableAnimations, reducedMotion]);

  const rgb = useMemo(() => parseRgb(glowColor) ?? DEFAULT_RGB[theme], [glowColor, theme]);
  const themeVars = THEMES[theme];
  const noMotion = disableAnimations || reducedMotion;

  const gridStyle = useMemo(
    () =>
      ({
        ...themeVars,
        '--mb-cols': columns,
        '--mb-row-h': `${rowHeight}px`,
        '--mb-gap': `${gap}px`,
        '--mb-radius': `${radius}px`,
        '--mb-spot-r': `${spotlightRadius}px`,
        '--mb-glow-rgb': `${rgb[0]}, ${rgb[1]}, ${rgb[2]}`,
        ...style
      }) as React.CSSProperties,
    [themeVars, columns, rowHeight, gap, radius, spotlightRadius, rgb, style]
  );

  const handleCardMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (noMotion) return;
    const card = e.currentTarget;
    const rect = card.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    card.style.setProperty('--mb-mx', `${x}px`);
    card.style.setProperty('--mb-my', `${y}px`);
    card.style.setProperty('--mb-border-glow', enableBorderGlow ? '1' : '0');
    card.style.setProperty('--mb-spot-on', enableSpotlight ? '1' : '0');

    if (enableTilt || enableMagnetism) {
      const px = rect.width ? (x / rect.width - 0.5) * 2 : 0;
      const py = rect.height ? (y / rect.height - 0.5) * 2 : 0;
      const tx = enableMagnetism ? px * 5 : 0;
      const ty = enableMagnetism ? py * 5 : 0;
      const rx = enableTilt ? -py * 4 : 0;
      const ry = enableTilt ? px * 4 : 0;
      card.style.transform = `translate3d(${tx}px, ${ty}px, 0) rotateX(${rx}deg) rotateY(${ry}deg)`;
    }
  };

  const handleCardLeave = (e: React.MouseEvent<HTMLDivElement>) => {
    const card = e.currentTarget;
    card.style.setProperty('--mb-border-glow', '0');
    card.style.setProperty('--mb-spot-on', '0');
    card.style.transform = '';
  };

  const handleCardClick = (item: MagicBentoItem, index: number, e: React.MouseEvent<HTMLDivElement>) => {
    if (clickEffect && !noMotion) {
      const rect = e.currentTarget.getBoundingClientRect();
      const id = Date.now() + Math.random();
      setRipples((prev) => [...prev.slice(-4), { id, index, x: e.clientX - rect.left, y: e.clientY - rect.top }]);
      window.setTimeout(() => {
        setRipples((prev) => prev.filter((r) => r.id !== id));
      }, 750);
    }
    item.onClick?.();
    onItemClick?.(item, index);
  };

  return (
    <div ref={gridRef} className={`mb-grid ${className}`.trim()} style={gridStyle}>
      {items.map((item, index) => {
        const clickable = Boolean(item.onClick || onItemClick || item.href);
        const colSpan = item.colSpan ? clamp(item.colSpan, 1, columns) : 1;
        const rowSpan = item.rowSpan ? clamp(item.rowSpan, 1, 4) : 1;
        const isBuiltinVisual = typeof item.visual === 'string';
        const introClass = noMotion ? '' : visible ? 'mb-intro-visible' : 'mb-intro-hidden';

        return (
          <div
            key={item.id ?? `${item.title ?? 'card'}-${index}`}
            role={clickable ? 'button' : undefined}
            tabIndex={clickable ? 0 : undefined}
            className={`mb-card ${clickable ? 'mb-card-clickable' : ''} ${textAutoHide ? 'mb-clamp' : ''} ${introClass}`.trim()}
            style={{
              gridColumn: `span ${colSpan}`,
              gridRow: `span ${rowSpan}`,
              transitionDelay: visible && !noMotion ? `${index * 65}ms` : '0ms'
            }}
            onMouseMove={handleCardMove}
            onMouseLeave={handleCardLeave}
            onClick={(e) => handleCardClick(item, index, e)}
            onKeyDown={(e) => {
              if (clickable && (e.key === 'Enter' || e.key === ' ')) {
                e.preventDefault();
                item.onClick?.();
                onItemClick?.(item, index);
              }
            }}
          >
            <div className="mb-card-spotlight" aria-hidden="true" />
            {ripples
              .filter((r) => r.index === index)
              .map((r) => (
                <span key={r.id} className="mb-wave-ring" style={{ left: r.x, top: r.y }} aria-hidden="true" />
              ))}

            {item.content ? (
              <div className="mb-card-inner">{item.content}</div>
            ) : (
              <div className="mb-card-inner">
                <div className="mb-card-head">
                  <span className="mb-card-label">{item.label ?? 'Intelligence'}</span>
                  <span className="mb-card-icon">{item.icon ?? defaultIconFor(item.visual)}</span>
                </div>

                {item.visual ? (
                  <div className="mb-card-visual">
                    {isBuiltinVisual ? (
                      <BuiltInVisual kind={item.visual as MagicBentoVisualType} />
                    ) : (
                      item.visual
                    )}
                  </div>
                ) : null}

                {(item.title || item.description) && (
                  <div className="mb-card-foot">
                    {item.title && <h3 className="mb-card-title">{item.title}</h3>}
                    {item.description && <p className="mb-card-desc">{item.description}</p>}
                  </div>
                )}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
};

export default MagicBento;
