// 공통 부품: 카드 · 탭 버튼 · 시트 · 선 그래프
import { useEffect, useId, type ReactNode } from "react";
import { chartPath } from "../lib/calc";

export function Card({ children, className = "", onClick }: { children: ReactNode; className?: string; onClick?: () => void }) {
  const base = "bg-c-card rounded-3xl p-5 shadow-sm border border-c-border/60";
  if (onClick) {
    return (
      <button type="button" onClick={onClick} className={`${base} w-full text-left active:scale-[0.99] transition ${className}`}>
        {children}
      </button>
    );
  }
  return <section className={`${base} ${className}`}>{children}</section>;
}

export function Segmented<T extends string>({ value, options, onChange, size = "md" }: {
  value: T;
  options: { key: T; label: ReactNode }[];
  onChange: (v: T) => void;
  size?: "sm" | "md";
}) {
  return (
    <div className="flex bg-c-bg rounded-xl p-1 gap-1" role="tablist">
      {options.map((o) => (
        <button key={o.key} type="button" role="tab" aria-selected={value === o.key} onClick={() => onChange(o.key)}
          className={`flex-1 rounded-lg font-semibold transition ${size === "sm" ? "py-1 text-xs" : "py-1.5 text-sm"} ${
            value === o.key ? "bg-c-card text-c-text shadow-sm" : "text-c-muted"}`}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Pill({ children, tone = "gray" }: { children: ReactNode; tone?: "gray" | "blue" | "red" | "amber" | "green" }) {
  const t = {
    gray: "bg-c-bg text-c-sub",
    blue: "bg-c-blueLight text-c-blue",
    red: "bg-c-up/10 text-c-up",
    amber: "bg-c-amber/15 text-c-amber",
    green: "bg-c-green/15 text-c-green"
  }[tone];
  return <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-bold ${t}`}>{children}</span>;
}

/** 아래에서 올라오는 창. 바깥 탭 · ESC · ✕로 닫기 */
export function Sheet({ title, subtitle, onClose, children }: { title: ReactNode; subtitle?: ReactNode; onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { window.removeEventListener("keydown", onKey); document.body.style.overflow = prev; };
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-40 flex items-end justify-center" role="dialog" aria-modal="true">
      <div className="absolute inset-0 bg-black/40" onClick={onClose} />
      <div className="sheet-enter relative w-full max-w-lg max-h-[92vh] bg-c-bg rounded-t-3xl flex flex-col"
        style={{ paddingBottom: "env(safe-area-inset-bottom)" }}>
        <div className="flex items-start justify-between px-5 pt-5 pb-3">
          <div>
            <h2 className="text-lg font-bold text-c-text">{title}</h2>
            {subtitle && <p className="text-xs text-c-muted mt-0.5">{subtitle}</p>}
          </div>
          <button type="button" onClick={onClose} aria-label="닫기" className="w-8 h-8 rounded-full bg-c-card text-c-sub font-bold">✕</button>
        </div>
        <div className="overflow-y-auto px-4 pb-6 space-y-3">{children}</div>
      </div>
    </div>
  );
}

/** 선 그래프. base를 주면 본전선(점선)을 그려요. 끝점이 base보다 위면 빨강, 아래면 파랑 */
export function LineChart({ values, height = 120, base, empty = "아직 기록이 없어요" }: {
  values: number[];
  height?: number;
  base?: number;
  empty?: string;
}) {
  const id = useId().replace(/:/g, "");
  const W = 320;
  const g = chartPath(values, W, height, 4, base);
  if (!g) return <div className="flex items-center justify-center text-xs text-c-muted" style={{ height }}>{empty}</div>;
  const last = values[values.length - 1];
  const ref = base ?? values[0];
  const color = last >= ref ? "rgb(var(--c-up))" : "rgb(var(--c-down))";
  return (
    <svg viewBox={`0 0 ${W} ${height}`} className="w-full" style={{ height }} preserveAspectRatio="none" role="img" aria-label="수익 곡선">
      <defs>
        <linearGradient id={`g${id}`} x1="0" x2="0" y1="0" y2="1">
          <stop offset="0%" stopColor={color} stopOpacity="0.18" />
          <stop offset="100%" stopColor={color} stopOpacity="0" />
        </linearGradient>
      </defs>
      {g.baseY != null && <line x1="0" x2={W} y1={g.baseY} y2={g.baseY} stroke="rgb(var(--c-muted))" strokeWidth="1" strokeDasharray="3 4" vectorEffect="non-scaling-stroke" />}
      <path d={g.area} fill={`url(#g${id})`} />
      <path d={g.path} fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

export function Stat({ label, value, className = "" }: { label: string; value: ReactNode; className?: string }) {
  return (
    <div className="bg-c-bg rounded-2xl px-3 py-2.5">
      <div className="text-[11px] font-semibold text-c-muted">{label}</div>
      <div className={`num text-[15px] font-bold mt-0.5 ${className}`}>{value}</div>
    </div>
  );
}
