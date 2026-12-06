// 메인 전략(종합)의 최근 기간 수익: 하루 · 1주 · 1달 · 3개월 · 6개월 · 1년
import { bookOf } from "../../lib/calc";
import { krw, pct, tone } from "../../lib/format";
import { coveredLabel, periodCells } from "../../lib/periods";
import type { BacktestDoc, Mode, StrategyDoc } from "../../lib/types";
import { Card, Pill } from "../../ui/parts";

export function PeriodCard({ main, mode, bt, now }: { main: StrategyDoc | null; mode: Mode; bt: BacktestDoc | null; now: number }) {
  const book = main ? bookOf(main, mode) : null;
  const cells = periodCells(book, bt, main?.id ?? "combo", now);
  const hasActual = cells.some((c) => c.pct != null);
  const partial = cells.some((c) => c.pct != null && !c.full);

  return (
    <Card>
      <div className="flex items-center justify-between">
        <span className="text-sm font-bold">기간별 수익 · {main?.name ?? "종합"}</span>
        {mode === "live" ? <Pill tone="red">실전</Pill> : <Pill>모의</Pill>}
      </div>
      <div className="grid grid-cols-3 gap-1.5 mt-3">
        {cells.map((c) => (
          <div key={c.key} className="bg-c-bg rounded-2xl px-2.5 py-2.5 min-w-0">
            <div className="flex items-center justify-between gap-1">
              <span className="text-[11px] font-semibold text-c-muted">{c.label}</span>
              {c.pct != null && !c.full && c.coveredDays != null && (
                <span className="text-[10px] font-semibold text-c-amber">{coveredLabel(c.coveredDays)}치</span>
              )}
            </div>
            {c.pct != null ? (
              <>
                <div className={`num text-[15px] font-bold mt-0.5 ${tone(c.pct)}`}>{pct(c.pct, 1)}</div>
                <div className={`num text-[11px] font-semibold truncate ${tone(c.krw)}`}>{krw(c.krw, { sign: true })}</div>
              </>
            ) : (
              <div className="text-[13px] font-semibold text-c-muted mt-1">기록 없음</div>
            )}
            <div className="num text-[10px] text-c-muted mt-1 truncate" title="같은 기간 백테스트">
              백테스트 <span className={tone(c.btPct)}>{pct(c.btPct, 1)}</span>
            </div>
          </div>
        ))}
      </div>
      <p className="text-[11px] text-c-muted mt-2 leading-snug">
        {!hasActual
          ? "아직 장부 기록이 없어서 백테스트 값만 보여요. "
          : partial
            ? "봇이 돌아간 기간보다 긴 칸은 첫 기록부터 계산했어요 (노란 글씨). "
            : ""}
        수익금은 기간 시작 평가금 기준이고, 넣거나 뺀 돈은 수익으로 치지 않아요. 백테스트는 같은 기간을 이 전략으로 돌렸을 때의 수익률이에요.
      </p>
    </Card>
  );
}
