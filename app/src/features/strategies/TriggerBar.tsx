// "매수 기준까지 +1.26%" 막대. 가까울수록 꽉 차요 (10% 이상 떨어져 있으면 빈 막대)
import { nearness } from "../../lib/calc";
import { krw, pct } from "../../lib/format";
import type { Trigger } from "../../lib/types";

export function TriggerBar({ t }: { t: Trigger }) {
  const fill = nearness(t.distancePct);
  const color = t.side === "buy" ? "bg-c-up" : "bg-c-down";
  return (
    <div>
      <div className="flex items-center justify-between text-[12px]">
        <span className="font-semibold text-c-sub">
          {t.side === "buy" ? "▲" : "▼"} {t.label} <span className="num text-c-muted font-medium">{krw(t.price)}</span>
        </span>
        <span className="num font-bold text-c-text">{pct(t.distancePct)}</span>
      </div>
      <div className="mt-1 h-1.5 rounded-full bg-c-bg overflow-hidden">
        <div className={`h-full rounded-full ${color} transition-all`} style={{ width: `${Math.max(4, fill * 100)}%`, opacity: 0.35 + fill * 0.65 }} />
      </div>
    </div>
  );
}
