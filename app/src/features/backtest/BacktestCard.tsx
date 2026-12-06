// 백테스트: 전체 기간 요약 · 연도별 수익률 (매일 09:10에 다시 계산)
import { useState } from "react";
import { millis } from "../../lib/calc";
import { ago, pct, tone } from "../../lib/format";
import { SHORT_NAME } from "../../lib/periods";
import type { BacktestDoc } from "../../lib/types";
import { Card, LineChart, Segmented } from "../../ui/parts";

type View = "sum" | "year";

export function BacktestCard({ bt, now, order }: { bt: BacktestDoc | null; now: number; order: string[] }) {
  const [view, setView] = useState<View>("sum");
  if (!bt) {
    return (
      <Card>
        <span className="text-sm font-bold">백테스트</span>
        <p className="text-sm text-c-muted mt-2">봇이 처음 켜지면 몇 분 안에 계산해서 올려요</p>
      </Card>
    );
  }
  const ran = millis(bt.ranAt);
  const years = (Date.parse(bt.to) - Date.parse(bt.from)) / (365.25 * 864e5);
  const rows = [...bt.results].sort((a, b) => order.indexOf(a.id) - order.indexOf(b.id));
  const yearKeys = Array.from(new Set([...rows.flatMap((r) => Object.keys(r.yearly ?? {})), ...Object.keys(bt.buyHold.yearly ?? {})])).sort().reverse();
  return (
    <Card>
      <div className="flex items-center justify-between">
        <span className="text-sm font-bold">백테스트 · {years >= 1.5 ? `${years.toFixed(1)}년` : `${Math.round(years * 365)}일`}</span>
        {ran && <span className="text-[11px] text-c-muted">{ago((now - ran) / 1000)} 계산</span>}
      </div>
      <div className="mt-3">
        <Segmented size="sm" value={view} onChange={setView} options={[{ key: "sum", label: "요약" }, { key: "year", label: "연도별" }]} />
      </div>
      {view === "sum" ? (
        <table className="w-full mt-2 text-[12px]">
          <thead>
            <tr className="text-c-muted">
              <th className="text-left font-semibold pb-1.5">전략</th>
              <th className="text-right font-semibold pb-1.5">연평균</th>
              <th className="text-right font-semibold pb-1.5">최대 낙폭</th>
              <th className="text-right font-semibold pb-1.5">보유 시간</th>
              <th className="text-right font-semibold pb-1.5 w-14">흐름</th>
            </tr>
          </thead>
          <tbody className="num">
            {rows.map((r) => (
              <tr key={r.id} className={`border-t border-c-border/70 ${r.id === order[0] ? "font-extrabold" : ""}`}>
                <td className="py-2 font-bold text-c-text">{r.name}</td>
                <td className={`py-2 text-right font-bold ${tone(r.cagrPct ?? r.returnPct)}`}>{pct(r.cagrPct ?? r.returnPct, 1)}</td>
                <td className="py-2 text-right text-c-down font-semibold">{pct(r.mddPct, 1)}</td>
                <td className="py-2 text-right text-c-sub">{r.exposurePct.toFixed(0)}%</td>
                <td className="py-2 pl-2"><LineChart values={r.curve.nav} height={22} base={1} empty="" /></td>
              </tr>
            ))}
            <tr className="border-t border-c-border/70 text-c-sub">
              <td className="py-2 font-semibold">사서 보유만</td>
              <td className={`py-2 text-right font-bold ${tone(bt.buyHold.cagrPct ?? bt.buyHold.returnPct)}`}>{pct(bt.buyHold.cagrPct ?? bt.buyHold.returnPct, 1)}</td>
              <td className="py-2 text-right font-semibold">{pct(bt.buyHold.mddPct, 1)}</td>
              <td className="py-2 text-right">100%</td>
              <td className="py-2 pl-2"><LineChart values={bt.buyHold.curve.nav} height={22} base={1} empty="" /></td>
            </tr>
          </tbody>
        </table>
      ) : (
        <div className="overflow-x-auto -mx-1 px-1">
          <table className="w-full mt-2 text-[11px]">
            <thead>
              <tr className="text-c-muted">
                <th className="text-left font-semibold pb-1.5">연도</th>
                {rows.map((r) => <th key={r.id} className="text-right font-semibold pb-1.5">{SHORT_NAME[r.id] ?? r.name}</th>)}
                <th className="text-right font-semibold pb-1.5">보유</th>
              </tr>
            </thead>
            <tbody className="num">
              {yearKeys.map((y) => (
                <tr key={y} className="border-t border-c-border/70">
                  <td className="py-1.5 font-bold">{y}</td>
                  {rows.map((r) => {
                    const v = r.yearly?.[y];
                    return <td key={r.id} className={`py-1.5 text-right font-semibold ${tone(v == null ? v : Math.round(v))}`}>{v == null ? "-" : pct(v, 0)}</td>;
                  })}
                  <td className={`py-1.5 text-right font-semibold ${tone(bt.buyHold.yearly?.[y] == null ? null : Math.round(bt.buyHold.yearly[y]))}`}>{pct(bt.buyHold.yearly?.[y], 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="text-[11px] text-c-muted mt-2 leading-snug">
        {bt.note} 슬리피지 {bt.slippagePct}% · 수수료 0.05% 반영. 1분봉 정밀 검증에선 종합 전략이 2023년부터 연 42.6%, 최대 낙폭 -19%였어요. 앞으로는 연 30~50%, 낙폭 -20~-30% 정도를 현실적인 기대치로 봐요.
      </p>
    </Card>
  );
}
