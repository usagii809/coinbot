// 전략 한 장: 지금 상태 · 수익률 · 다음 매수/매도 기준까지 거리
import { bookOf } from "../../lib/calc";
import { krw, pct, tone } from "../../lib/format";
import type { Mode, StrategyDoc } from "../../lib/types";
import { Card, Pill } from "../../ui/parts";
import { TriggerBar } from "./TriggerBar";

const STATE_TONE: Record<string, "blue" | "red" | "amber" | "gray"> = {
  보유: "red",
  "전부 보유": "red",
  "절반 보유": "red",
  대기: "gray",
  "손절 후 대기": "amber",
  "필터로 쉼": "amber",
  "구간 이탈로 쉼": "amber",
  "데이터 대기": "gray"
};

export function StrategyCard({ s, mode, onOpen, main = false }: { s: StrategyDoc; mode: Mode; onOpen: () => void; main?: boolean }) {
  const b = bookOf(s, mode);
  const sig = s.signal;
  return (
    <Card onClick={onOpen}>
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <h3 className="text-[16px] font-bold">{s.name}</h3>
          {sig && b && <Pill tone={STATE_TONE[sig.state] ?? "gray"}>{sig.state}</Pill>}
          {main ? <Pill tone="blue">메인</Pill> : <span className="text-[11px] font-semibold text-c-muted">비교용</span>}
        </div>
        <span className="text-c-muted text-lg leading-none">›</span>
      </div>

      {b ? (
        <div className="mt-2 flex items-end justify-between">
          <div>
            <div className="num text-[22px] font-extrabold tracking-tight">{krw(b.equity)}</div>
            <div className="text-[11px] text-c-muted font-semibold mt-0.5">
              BTC 비중 {Math.round(b.exposurePct)}%{b.buyHaltedUntil ? " · 오늘 매수 정지" : ""}
            </div>
          </div>
          <div className="text-right">
            <div className={`num text-[17px] font-bold ${tone(b.returns.all)}`}>{pct(b.returns.all)}</div>
            <div className={`num text-[11px] font-semibold ${tone(b.returns.today)}`}>오늘 {pct(b.returns.today)}</div>
          </div>
        </div>
      ) : (
        <div className="mt-2 text-sm text-c-muted">{mode === "live" ? "실전 장부 없음 (모의만 운영 중)" : "장부 없음"}</div>
      )}

      {sig && (
        <div className="mt-3 space-y-2">
          <p className="text-[13px] text-c-sub leading-snug">{sig.reason}</p>
          {sig.triggers.slice(0, 2).map((t) => <TriggerBar key={t.label} t={t} />)}
        </div>
      )}
    </Card>
  );
}
