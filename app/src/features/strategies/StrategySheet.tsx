// 전략 상세: 구간별 수익률 · 수익 곡선 · 지금 보고 있는 지표 · 장부 · 매매 내역
import { useState } from "react";
import { useDoc } from "../../data/hooks";
import { WINDOWS } from "../../lib/periods";
import { bookOf, pickSeries, RANGES, seriesReturn, type Range } from "../../lib/calc";
import { btc, indicatorValue, krw, pct, shortTime, tone } from "../../lib/format";
import type { EquityDoc, Mode, StrategyDoc, TradeDoc } from "../../lib/types";
import { Card, LineChart, Pill, Segmented, Sheet, Stat } from "../../ui/parts";
import { TriggerBar } from "./TriggerBar";

const PARAM_LABEL: Record<string, string> = {
  k: "k", ma_filter_days: "하락장 필터(일)", ema_fast: "단기 EMA", ema_slow: "장기 EMA", atr_period: "ATR 기간",
  atr_mult: "손절 ATR 배수", ma_days: "기준 평균(일)", width_pct: "구간 폭(±%)", levels: "칸 수", break_pct: "정리 기준(%)",
  rebalance_min_pct: "최소 조정 폭(%)"
};

export function StrategySheet({ s, mode, trades, now, onClose }: { s: StrategyDoc; mode: Mode; trades: TradeDoc[]; now: number; onClose: () => void }) {
  const [range, setRange] = useState<Range>("1W");
  const b = bookOf(s, mode);
  const eq = useDoc<EquityDoc>(b ? `equity/${s.id}_${mode}` : null);
  const ser = pickSeries(eq.data, range, now);
  const rangeRet = seriesReturn(ser);
  const mine = trades.filter((t) => t.strategy === s.id && t.mode === mode).slice(0, 30);
  const sig = s.signal;

  return (
    <Sheet title={s.name} subtitle={s.description} onClose={onClose}>
      {b ? (
        <>
          <Card>
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-c-muted">{mode === "live" ? "실전" : "모의"} 평가금</span>
              {mode === "live" ? <Pill tone="red">실전</Pill> : <Pill>모의</Pill>}
            </div>
            <div className="num text-[28px] font-extrabold tracking-tight mt-1">{krw(b.equity)}</div>
            <div className={`num text-sm font-bold ${tone(b.equity - b.allocation)}`}>
              {krw(b.equity - b.allocation, { sign: true })} ({pct(b.returns.all)})
            </div>
            <div className="grid grid-cols-3 gap-1.5 mt-4">
              {WINDOWS.map((w) => {
                const ws = b.windows?.[w.key];
                return (
                  <div key={w.key} className="bg-c-bg rounded-xl py-2 text-center">
                    <div className="text-[11px] font-semibold text-c-muted">{w.label}{ws && !ws.full ? <span className="text-c-amber">*</span> : null}</div>
                    <div className={`num text-[13px] font-bold ${tone(ws?.pct)}`}>{pct(ws?.pct)}</div>
                    <div className={`num text-[10px] font-semibold ${tone(ws?.krw)}`}>{krw(ws?.krw, { sign: true })}</div>
                  </div>
                );
              })}
            </div>
            {WINDOWS.some((w) => b.windows?.[w.key] && !b.windows[w.key]?.full) && (
              <p className="text-[10px] text-c-muted mt-1.5">* 기록이 기간보다 짧아서 첫 기록부터 계산했어요</p>
            )}
          </Card>

          <Card>
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm font-bold">수익 곡선</span>
              <span className={`num text-xs font-bold ${tone(rangeRet)}`}>{rangeRet == null ? "" : `이 기간 ${pct(rangeRet)}`}</span>
            </div>
            <LineChart values={ser.nav} base={1} height={140} empty={eq.loading ? "불러오는 중" : "아직 기록이 없어요 (5분마다 쌓여요)"} />
            <div className="mt-3"><Segmented size="sm" value={range} options={RANGES} onChange={setRange} /></div>
          </Card>
        </>
      ) : (
        <Card><p className="text-sm text-c-sub">이 전략은 {mode === "live" ? "실전 장부가 없어요. 모의 탭에서 성적을 확인해 보세요." : "장부가 없어요."}</p></Card>
      )}

      {sig && (
        <Card>
          <div className="flex items-center justify-between">
            <span className="text-sm font-bold">지금 보고 있는 것</span>
            <span className="text-xs font-semibold text-c-muted">목표 비중 {sig.exposure == null ? "보류" : `${Math.round(sig.exposure * 100)}%`}</span>
          </div>
          <p className="text-[13px] text-c-sub mt-1.5 leading-snug">{sig.reason}</p>
          {sig.triggers.length > 0 && <div className="mt-3 space-y-2.5">{sig.triggers.map((t) => <TriggerBar key={t.label} t={t} />)}</div>}
          <dl className="mt-4 divide-y divide-c-border/70">
            {sig.indicators.map((i) => (
              <div key={i.key} className="flex items-start justify-between py-2 gap-3">
                <dt className="text-[13px] text-c-sub">
                  {i.label}
                  {i.hint && <div className="text-[11px] text-c-muted leading-snug">{i.hint}</div>}
                </dt>
                <dd className="num text-[13px] font-bold text-right whitespace-nowrap">{indicatorValue(i.value, i.unit)}</dd>
              </div>
            ))}
          </dl>
        </Card>
      )}

      {b && (
        <Card>
          <span className="text-sm font-bold">장부</span>
          <div className="grid grid-cols-2 gap-1.5 mt-3">
            <Stat label="현금" value={krw(b.cash)} />
            <Stat label="보유 BTC" value={btc(b.btc)} />
            <Stat label="평균 매수가" value={krw(b.avgCost)} />
            <Stat label="평가손익" value={krw(b.unrealizedPnl, { sign: true })} className={tone(b.unrealizedPnl)} />
            <Stat label="실현손익" value={krw(b.realizedPnl, { sign: true })} className={tone(b.realizedPnl)} />
            <Stat label="낸 수수료" value={krw(b.fees)} />
            <Stat label="최대 낙폭" value={pct(b.mddPct)} className="text-c-down" />
            <Stat label="매도 승률" value={b.winRatePct == null ? "-" : `${b.winRatePct.toFixed(0)}% (${b.sells}회)`} />
          </div>
          <p className="text-[11px] text-c-muted mt-2">체결 {b.trades}회 · 넣은 돈 {krw(b.allocation)}</p>
        </Card>
      )}

      <Card>
        <span className="text-sm font-bold">매매 내역</span>
        {mine.length === 0 ? (
          <p className="text-sm text-c-muted mt-2">아직 체결이 없어요</p>
        ) : (
          <ul className="mt-2 divide-y divide-c-border/70">
            {mine.map((t) => (
              <li key={t.identifier} className="py-2.5">
                <div className="flex items-center justify-between">
                  <span className={`text-[13px] font-bold ${t.side === "buy" ? "text-c-up" : "text-c-down"}`}>
                    {t.side === "buy" ? "매수" : "매도"} <span className="num text-c-text">{krw(t.funds)}</span>
                  </span>
                  <span className="num text-[12px] text-c-muted">{shortTime(t.ts)}</span>
                </div>
                <div className="flex items-center justify-between mt-0.5">
                  <span className="num text-[11px] text-c-muted">{btc(t.volume)} BTC · {krw(t.price)}</span>
                  {t.pnl != null && <span className={`num text-[12px] font-bold ${tone(t.pnl)}`}>{krw(t.pnl, { sign: true })}</span>}
                </div>
                {t.reason && <div className="text-[11px] text-c-muted mt-0.5 leading-snug">{t.reason}</div>}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card>
        <span className="text-sm font-bold">설정값</span>
        <div className="flex flex-wrap gap-1.5 mt-2">
          {Object.entries(s.params).map(([k, v]) => (
            <span key={k} className="text-[11px] font-semibold bg-c-bg text-c-sub rounded-lg px-2 py-1">{PARAM_LABEL[k] ?? k} {String(v)}</span>
          ))}
        </div>
        <p className="text-[11px] text-c-muted mt-2">바꾸려면 서버의 config.yaml을 고치고 봇을 다시 시작해요.</p>
      </Card>
    </Sheet>
  );
}
