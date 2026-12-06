// 앞으로의 범위: 과거 수익률을 섞어 만든 가상의 앞날 2,000개에서 나온 분포 (예측이 아니라 '과거가 반복된다면'의 통계)
import { useState } from "react";
import { krw, pct, tone } from "../../lib/format";
import type { Insights, Range5 } from "../../lib/types";
import { Card, Segmented } from "../../ui/parts";

type H = "m1" | "m3" | "y1";
const H_LABEL: Record<H, string> = { m1: "1달", m3: "3개월", y1: "1년" };

/** 5% ~ 95% 범위를 가로 막대로. 가운데 진한 칸은 25% ~ 75%, 세로선은 중앙값, 점선은 0% */
export function RangeBar({ r, lo, hi }: { r: Range5; lo: number; hi: number }) {
  const x = (v: number) => `${((Math.min(hi, Math.max(lo, v)) - lo) / (hi - lo)) * 100}%`;
  const color = r.median >= 0 ? "bg-c-up" : "bg-c-down";
  return (
    <div className="relative h-5 my-1" aria-hidden>
      <div className="absolute top-1/2 -translate-y-1/2 h-1.5 rounded-full bg-c-border" style={{ left: x(r.p5), right: `calc(100% - ${x(r.p95)})` }} />
      <div className={`absolute top-1/2 -translate-y-1/2 h-3 rounded-md ${color} opacity-30`} style={{ left: x(r.p25), right: `calc(100% - ${x(r.p75)})` }} />
      <div className={`absolute top-0 bottom-0 w-[3px] rounded-full ${color}`} style={{ left: x(r.median) }} />
      {lo < 0 && hi > 0 && <div className="absolute top-0 bottom-0 border-l border-dashed border-c-muted" style={{ left: x(0) }} />}
    </div>
  );
}

function Row({ title, r, base, lo, hi }: { title: string; r: Range5; base: number; lo: number; hi: number }) {
  return (
    <div className="bg-c-bg rounded-2xl px-3.5 py-3">
      <div className="flex items-baseline justify-between">
        <span className="text-[13px] font-bold">{title}</span>
        <span className="text-[11px] font-semibold text-c-muted">손실 확률 <span className="num text-c-text">{r.lossProb.toFixed(0)}%</span></span>
      </div>
      <RangeBar r={r} lo={lo} hi={hi} />
      <div className="grid grid-cols-3 text-center num text-[11px]">
        <div><div className="text-c-muted font-semibold">나쁠 때 (5%)</div><div className={`font-bold ${tone(r.p5)}`}>{pct(r.p5, 0)}</div><div className="text-c-muted">{krw((base * r.p5) / 100, { sign: true })}</div></div>
        <div><div className="text-c-muted font-semibold">보통 (중앙값)</div><div className={`font-bold ${tone(r.median)}`}>{pct(r.median, 0)}</div><div className="text-c-muted">{krw((base * r.median) / 100, { sign: true })}</div></div>
        <div><div className="text-c-muted font-semibold">좋을 때 (95%)</div><div className={`font-bold ${tone(r.p95)}`}>{pct(r.p95, 0)}</div><div className="text-c-muted">{krw((base * r.p95) / 100, { sign: true })}</div></div>
      </div>
    </div>
  );
}

export function OutlookCard({ ins, base, mainName }: { ins: Insights | undefined; base: number; mainName: string }) {
  const [h, setH] = useState<H>("m3");
  const o = ins?.outlook?.[h];
  const ok = o && o.strategy?.p5 != null && o.hold?.p5 != null;
  const lo = ok ? Math.min(o.strategy.p5, o.hold.p5, 0) : 0;
  const hi = ok ? Math.max(o.strategy.p95, o.hold.p95, 0) : 1;
  return (
    <Card>
      <div className="flex items-center justify-between">
        <span className="text-sm font-bold">앞으로의 범위</span>
        <span className="text-[11px] text-c-muted">{krw(base)} 기준</span>
      </div>
      <div className="mt-3">
        <Segmented size="sm" value={h} onChange={setH} options={(["m1", "m3", "y1"] as H[]).map((k) => ({ key: k, label: H_LABEL[k] }))} />
      </div>
      {!ok ? (
        <p className="text-sm text-c-muted mt-3">백테스트가 끝나면 보여요</p>
      ) : (
        <div className="space-y-2 mt-3">
          <Row title={mainName} r={o.strategy} base={base} lo={lo} hi={hi} />
          <Row title="사서 보유만" r={o.hold} base={base} lo={lo} hi={hi} />
        </div>
      )}
      <p className="text-[11px] text-c-muted mt-2 leading-snug">
        예측이 아니에요. 과거 하루 수익률을 30일 덩어리로 섞어 앞날 2,000가지를 만들어 본 결과예요. 과거에 없던 일(거래소 사고, 규제 등)은 들어 있지 않아요.
        전략 쪽 범위가 좁고 손실 확률이 낮으면 '덜 벌어도 덜 잃는' 성격이라는 뜻이에요.
      </p>
    </Card>
  );
}
