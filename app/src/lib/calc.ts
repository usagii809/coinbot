// 화면 계산 (순수 함수 · calc.test.ts에서 테스트)
import type { BookView, BotStatus, EquityDoc, Mode, Series, StrategyDoc } from "./types";

type TSLike = { toMillis(): number } | null | undefined;

export function millis(t: TSLike | string): number | null {
  if (t == null) return null;
  if (typeof t === "string") {
    const v = Date.parse(t);
    return isNaN(v) ? null : v;
  }
  return t.toMillis();
}

export type Health = "ok" | "stale" | "down" | "halted" | "unknown";

/** 봇 상태: 상태 문서가 90초 넘게 안 오면 '지연', 5분 넘으면 '멈춤' */
export function botHealth(s: BotStatus | null | undefined, now: number): Health {
  if (!s) return "unknown";
  const u = millis(s.updatedAt);
  if (u == null) return "unknown";
  const age = (now - u) / 1000;
  if (age > 300) return "down";
  if (age > 90) return "stale";
  if (s.halted && s.liveEnabled) return "halted";
  return "ok";
}

export const HEALTH_LABEL: Record<Health, string> = {
  ok: "정상 작동 중",
  stale: "응답 지연",
  down: "봇이 멈춘 것 같아요",
  halted: "실전 주문 중지됨",
  unknown: "연결 중"
};

export function bookOf(s: StrategyDoc, mode: Mode): BookView | null {
  return s.books?.[mode] ?? null;
}

export interface Totals {
  equity: number;
  allocation: number;
  pnl: number;
  allPct: number | null;
  todayPnl: number;
  todayPct: number | null;
  count: number;
}

/** 여러 전략 장부 합계. 오늘 손익은 각 장부의 오늘 수익률로 역산해서 더해요 */
export function totals(strategies: StrategyDoc[], mode: Mode): Totals {
  let equity = 0, allocation = 0, start = 0, count = 0;
  for (const s of strategies) {
    const b = bookOf(s, mode);
    if (!b) continue;
    count++;
    equity += b.equity;
    allocation += b.allocation;
    const r = b.returns?.today;
    start += r == null ? b.equity : b.equity / (1 + r / 100);
  }
  return {
    equity,
    allocation,
    pnl: equity - allocation,
    allPct: allocation > 0 ? (equity / allocation - 1) * 100 : null,
    todayPnl: equity - start,
    todayPct: start > 0 ? (equity / start - 1) * 100 : null,
    count
  };
}

export type Range = "1D" | "1W" | "1M" | "ALL";
export const RANGES: { key: Range; label: string }[] = [
  { key: "1D", label: "하루" },
  { key: "1W", label: "1주" },
  { key: "1M", label: "1달" },
  { key: "ALL", label: "전체" }
];

/** 수익 곡선에서 기간만큼 잘라요. 하루는 5분 간격, 나머지는 1시간 간격 */
export function pickSeries(doc: EquityDoc | null | undefined, range: Range, now: number): Series {
  const empty = { t: [], nav: [], eq: [] };
  if (!doc) return empty;
  const src = range === "1D" ? doc.recent : doc.hourly;
  if (!src?.t?.length) return empty;
  const span = range === "1D" ? 864e5 : range === "1W" ? 7 * 864e5 : range === "1M" ? 30 * 864e5 : Infinity;
  const from = now - span;
  const out: Series = { t: [], nav: [], eq: [] };
  src.t.forEach((t, i) => {
    if (Date.parse(t) >= from) {
      out.t.push(t);
      out.nav.push(src.nav[i]);
      out.eq.push(src.eq[i]);
    }
  });
  return out;
}

/** 기간 첫 점 대비 마지막 점 수익률 */
export function seriesReturn(s: { nav: number[] }): number | null {
  if (s.nav.length < 2 || !s.nav[0]) return null;
  return (s.nav[s.nav.length - 1] / s.nav[0] - 1) * 100;
}

export interface ChartGeom {
  path: string;
  area: string;
  min: number;
  max: number;
  baseY: number | null;
}

/** 값 배열 → SVG 선 · 면 경로. base(예: 1.0 = 본전)를 주면 그 높이도 돌려줘요 */
export function chartPath(values: number[], w: number, h: number, pad = 4, base?: number): ChartGeom | null {
  if (values.length < 2) return null;
  let min = Math.min(...values), max = Math.max(...values);
  if (base != null) { min = Math.min(min, base); max = Math.max(max, base); }
  if (max - min < 1e-12) { max += 1e-6; min -= 1e-6; }
  const x = (i: number) => pad + (i / (values.length - 1)) * (w - pad * 2);
  const y = (v: number) => pad + (1 - (v - min) / (max - min)) * (h - pad * 2);
  const pts = values.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`);
  const path = `M${pts.join("L")}`;
  const area = `${path}L${x(values.length - 1).toFixed(1)},${h}L${x(0).toFixed(1)},${h}Z`;
  return { path, area, min, max, baseY: base != null ? y(base) : null };
}

/** 매수·매도 기준선이 지금 가격에서 얼마나 떨어져 있는지: 막대 채움 비율(0~1). 10% 떨어지면 0 */
export function nearness(distancePct: number | null, scalePct = 10): number {
  if (distancePct == null) return 0;
  return Math.max(0, Math.min(1, 1 - Math.abs(distancePct) / scalePct));
}
