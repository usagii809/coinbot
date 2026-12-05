// 백테스트 비교 (과거 180일, 매일 09:10에 다시 계산)
import { millis } from "../../lib/calc";
import { ago, pct, tone } from "../../lib/format";
import type { BacktestDoc } from "../../lib/types";
import { Card, LineChart } from "../../ui/parts";

export function BacktestCard({ bt, now }: { bt: BacktestDoc | null; now: number }) {
  if (!bt) {
    return (
      <Card>
        <span className="text-sm font-bold">백테스트</span>
        <p className="text-sm text-c-muted mt-2">봇이 처음 켜지면 몇 분 안에 계산해서 올려요</p>
      </Card>
    );
  }
  const ran = millis(bt.ranAt);
  const days = Math.round((Date.parse(bt.to) - Date.parse(bt.from)) / 864e5);
  const rows = [...bt.results].sort((a, b) => b.returnPct - a.returnPct);
  return (
    <Card>
      <div className="flex items-center justify-between">
        <span className="text-sm font-bold">백테스트 · 최근 {days}일</span>
        {ran && <span className="text-[11px] text-c-muted">{ago((now - ran) / 1000)} 계산</span>}
      </div>
      <table className="w-full mt-3 text-[12px]">
        <thead>
          <tr className="text-c-muted">
            <th className="text-left font-semibold pb-1.5">전략</th>
            <th className="text-right font-semibold pb-1.5">수익률</th>
            <th className="text-right font-semibold pb-1.5">최대 낙폭</th>
            <th className="text-right font-semibold pb-1.5">거래</th>
            <th className="text-right font-semibold pb-1.5 w-16">흐름</th>
          </tr>
        </thead>
        <tbody className="num">
          {rows.map((r) => (
            <tr key={r.id} className="border-t border-c-border/70">
              <td className="py-2 font-bold text-c-text">{r.name}</td>
              <td className={`py-2 text-right font-bold ${tone(r.returnPct)}`}>{pct(r.returnPct, 1)}</td>
              <td className="py-2 text-right text-c-down font-semibold">{pct(r.mddPct, 1)}</td>
              <td className="py-2 text-right text-c-sub">{r.trades}</td>
              <td className="py-2 pl-2"><LineChart values={r.curve.nav} height={22} base={1} empty="" /></td>
            </tr>
          ))}
          <tr className="border-t border-c-border/70 text-c-sub">
            <td className="py-2 font-semibold">사서 보유만</td>
            <td className={`py-2 text-right font-bold ${tone(bt.buyHold.returnPct)}`}>{pct(bt.buyHold.returnPct, 1)}</td>
            <td className="py-2 text-right font-semibold">{pct(bt.buyHold.mddPct, 1)}</td>
            <td className="py-2 text-right">-</td>
            <td className="py-2 pl-2"><LineChart values={bt.buyHold.curve.nav} height={22} base={1} empty="" /></td>
          </tr>
        </tbody>
      </table>
      <p className="text-[11px] text-c-muted mt-2 leading-snug">{bt.note} 슬리피지 {bt.slippagePct}% · 수수료 0.05% 반영.</p>
    </Card>
  );
}
