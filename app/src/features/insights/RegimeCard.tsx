// 지금 시장이 어떤 국면인지, 그 국면에서 과거에 어땠는지
import { krw, pct, tone } from "../../lib/format";
import type { Insights, MarketDoc, Regime } from "../../lib/types";
import { Card, Pill, Stat } from "../../ui/parts";

const REGIMES: Regime[] = ["상승", "횡보", "하락"];
const REGIME_TONE: Record<Regime, "red" | "gray" | "blue"> = { 상승: "red", 횡보: "gray", 하락: "blue" };
const REGIME_HINT: Record<Regime, string> = {
  상승: "100일 평균 위 + 50일 평균이 오르는 중",
  하락: "100일 평균 아래 + 50일 평균이 내리는 중",
  횡보: "둘 중 하나만 맞거나 엇갈리는 중"
};

function maRow(label: string, price: number | null | undefined, ma: number | null | undefined) {
  const gap = price != null && ma ? (price / ma - 1) * 100 : null;
  return (
    <div className="flex items-center justify-between py-1.5 border-t border-c-border/70 first:border-0">
      <span className="text-[12px] font-semibold text-c-sub">{label}</span>
      <span className="num text-[12px]">
        <span className="text-c-muted mr-2">{krw(ma)}</span>
        <span className={`font-bold ${tone(gap)}`}>{gap == null ? "-" : `${gap > 0 ? "위" : "아래"} ${pct(Math.abs(gap), 1, { sign: false })}`}</span>
      </span>
    </div>
  );
}

function volNote(p: number | null): string {
  if (p == null) return "";
  if (p >= 80) return "평소보다 크게 출렁이는 중";
  if (p <= 20) return "평소보다 잠잠한 편";
  return "평소 수준";
}

export function RegimeCard({ ins, m, mainName }: { ins: Insights | undefined; m: MarketDoc | null; mainName: string }) {
  if (!ins?.regimeNow) {
    return (
      <Card>
        <span className="text-sm font-bold">시장 국면</span>
        <p className="text-sm text-c-muted mt-2">백테스트가 끝나면 보여요</p>
      </Card>
    );
  }
  const now = ins.regimeNow;
  const price = m?.price ?? null;
  return (
    <Card>
      <div className="flex items-center justify-between">
        <span className="text-sm font-bold">시장 국면</span>
        <span className="text-[11px] text-c-muted">일봉 기준 · 하루 한 번</span>
      </div>
      <div className="flex items-center gap-2 mt-2">
        <Pill tone={REGIME_TONE[now]}>{now}장</Pill>
        <span className="text-[12px] text-c-sub">{ins.regimeDays}일째 · {REGIME_HINT[now]}</span>
      </div>

      <div className="grid grid-cols-3 gap-1.5 mt-3">
        <Stat label="최고가 대비" value={pct(ins.athDrawdownPct, 1)} className={tone(ins.athDrawdownPct)} />
        <Stat label="최고가 후" value={ins.daysSinceAth === 0 ? "오늘 경신" : `${ins.daysSinceAth}일`} />
        <Stat label="RSI 일봉" value={m?.rsi14d == null ? "-" : m.rsi14d.toFixed(0)} />
      </div>
      <div className="bg-c-bg rounded-2xl px-3.5 py-2.5 mt-1.5">
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-semibold text-c-muted">30일 변동성 (연 환산)</span>
          <span className="num text-[13px] font-bold">{pct(ins.volNow, 0, { sign: false })}</span>
        </div>
        <div className="h-1.5 rounded-full bg-c-border mt-1.5 relative">
          <div className="absolute top-0 bottom-0 left-0 rounded-full bg-c-amber" style={{ width: `${ins.volPercentile ?? 0}%` }} />
        </div>
        <div className="text-[11px] text-c-muted mt-1">과거 날의 {ins.volPercentile?.toFixed(0) ?? "-"}%보다 큼 · {volNote(ins.volPercentile)} (보통 {pct(ins.volMedian, 0, { sign: false })})</div>
      </div>

      <div className="bg-c-bg rounded-2xl px-3.5 py-1.5 mt-1.5">
        {maRow("20일 평균", price, m?.ma20)}
        {maRow("50일 평균", price, m?.ma50)}
        {maRow("100일 평균", price, m?.ma100)}
      </div>

      <div className="text-[12px] font-bold mt-3">국면별 그 뒤 30일 (과거)</div>
      <table className="w-full mt-1 text-[12px]">
        <thead>
          <tr className="text-c-muted">
            <th className="text-left font-semibold pb-1">국면</th>
            <th className="text-right font-semibold pb-1">{mainName} 평균</th>
            <th className="text-right font-semibold pb-1">손실 확률</th>
            <th className="text-right font-semibold pb-1">보유 평균</th>
            <th className="text-right font-semibold pb-1">손실 확률</th>
          </tr>
        </thead>
        <tbody className="num">
          {REGIMES.map((g) => {
            const s = ins.forwardByRegime.strategy[g];
            const h = ins.forwardByRegime.hold[g];
            return (
              <tr key={g} className={`border-t border-c-border/70 ${g === now ? "bg-c-blueLight/50" : ""}`}>
                <td className="py-1.5 font-bold">{g}{g === now && <span className="text-c-blue"> ●</span>}</td>
                <td className={`py-1.5 text-right font-bold ${tone(s?.mean)}`}>{pct(s?.mean, 1)}</td>
                <td className="py-1.5 text-right text-c-sub">{s?.negPct == null ? "-" : `${s.negPct.toFixed(0)}%`}</td>
                <td className={`py-1.5 text-right font-bold ${tone(h?.mean)}`}>{pct(h?.mean, 1)}</td>
                <td className="py-1.5 text-right text-c-sub">{h?.negPct == null ? "-" : `${h.negPct.toFixed(0)}%`}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="text-[11px] text-c-muted mt-2 leading-snug">
        '그날 시작해서 30일 뒤'를 국면별로 모은 과거 통계예요. 손실 확률은 30일 뒤 손해로 끝난 비율이에요 (현금으로 쉬어 0%면 손실로 치지 않아요). 하락장에서는 전략이 대부분 현금으로 쉬어요. 그래서 보유보다 덜 잃는 대신, 반등 초반은 놓칠 수 있어요. 일일 모으기는 국면과 상관없이 계속 사는 쪽이라 둘이 서로 보완해요.
      </p>
    </Card>
  );
}
