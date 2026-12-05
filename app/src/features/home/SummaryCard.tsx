// 맨 위: 전체 평가금 · 실시간 수익률 · 오늘 손익 · 봇 상태
import { botHealth, HEALTH_LABEL, millis, totals } from "../../lib/calc";
import { ago, krw, pct, tone } from "../../lib/format";
import type { BotStatus, Mode, StrategyDoc } from "../../lib/types";
import { Card, Pill } from "../../ui/parts";

export function SummaryCard({ mode, status, strategies, now }: { mode: Mode; status: BotStatus | null; strategies: StrategyDoc[]; now: number }) {
  const t = totals(strategies, mode);
  const health = botHealth(status, now);
  const updated = millis(status?.updatedAt);
  const dot = { ok: "bg-c-green", stale: "bg-c-amber", down: "bg-c-up", halted: "bg-c-up", unknown: "bg-c-muted" }[health];

  return (
    <Card>
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-c-sub">
          <span className={`w-2 h-2 rounded-full ${dot} ${health === "ok" ? "live-dot" : ""}`} />
          {HEALTH_LABEL[health]}
          {updated && <span className="text-c-muted font-medium">· {ago((now - updated) / 1000)}</span>}
        </div>
        {mode === "live" ? <Pill tone="red">실전</Pill> : <Pill>모의</Pill>}
      </div>

      {t.count === 0 ? (
        <div className="mt-4 text-sm text-c-sub leading-relaxed">
          {mode === "live"
            ? status && !status.liveEnabled
              ? "실전이 꺼져 있어요. 봇 설정에서 live_enabled와 전략별 live_krw를 넣으면 여기에 보여요."
              : "실전 장부가 아직 없어요."
            : "봇이 아직 장부를 올리지 않았어요."}
        </div>
      ) : (
        <>
          <div className="mt-3 text-[13px] font-semibold text-c-muted">{mode === "live" ? "실전" : "모의"} 평가금 · {t.count}개 전략</div>
          <div className="num text-[32px] leading-tight font-extrabold tracking-tight">{krw(t.equity)}</div>
          <div className={`num text-[15px] font-bold mt-0.5 ${tone(t.pnl)}`}>
            {krw(t.pnl, { sign: true })} ({pct(t.allPct)})
            <span className="text-c-muted font-semibold text-xs ml-1.5">넣은 돈 {krw(t.allocation)}</span>
          </div>
          <div className="mt-3 flex items-center justify-between bg-c-bg rounded-2xl px-3.5 py-2.5">
            <span className="text-xs font-semibold text-c-sub">오늘 (자정부터)</span>
            <span className={`num text-sm font-bold ${tone(t.todayPnl)}`}>{krw(t.todayPnl, { sign: true })} · {pct(t.todayPct)}</span>
          </div>
        </>
      )}

      {status?.halted && (
        <div className="mt-3 p-3 rounded-2xl bg-c-up/10 text-c-up text-[13px] font-semibold leading-relaxed">
          실전 주문이 멈춰 있어요{status.halt?.auto ? " (자동)" : ""}: {status.halt?.reason}
          <div className="text-xs font-medium opacity-80 mt-0.5">재개: 서버에서 docker compose run --rm bot --resume (또는 텔레그램 /resume)</div>
        </div>
      )}
      {status && (
        <div className="mt-3 text-[11px] text-c-muted num">
          BTC {krw(status.price)} · 시세 {status.priceSource === "ws" ? "실시간" : status.priceSource === "rest" ? "대체(REST)" : "-"}
          {" · "}봇 v{status.version}
        </div>
      )}
    </Card>
  );
}
