import { describe, expect, it } from "vitest";
import { botHealth, chartPath, nearness, pickSeries, seriesReturn, totals } from "./calc";
import { btc, krw, krwShort, pct } from "./format";
import type { BookView, BotStatus, EquityDoc, StrategyDoc } from "./types";

const ts = (ms: number) => ({ toMillis: () => ms }) as unknown as BotStatus["updatedAt"];

function book(equity: number, allocation: number, today: number | null): BookView {
  return {
    id: "x", mode: "paper", allocation, equity, cash: 0, btc: 0, avgCost: null, unrealizedPnl: 0, realizedPnl: 0, fees: 0,
    nav: equity / allocation, exposurePct: 0, returns: { today, w1: null, m1: null, all: null }, mddPct: 0, trades: 0,
    sells: 0, winRatePct: null, buyHaltedUntil: null, liveActive: false
  };
}

function strat(paper: BookView | null, live: BookView | null = null): StrategyDoc {
  return { id: "s", name: "s", description: "", params: {}, signal: null, books: { paper, live }, updatedAt: null };
}

describe("format", () => {
  it("원 · 퍼센트 · BTC", () => {
    expect(krw(1234567)).toBe("1,234,567원");
    expect(krw(-500, { sign: true })).toBe("-500원");
    expect(krw(500, { sign: true })).toBe("+500원");
    expect(krwShort(123456789)).toBe("1.23억");
    expect(krwShort(15000)).toBe("1.5만");
    expect(pct(1.234)).toBe("+1.23%");
    expect(pct(-0.5)).toBe("-0.50%");
    expect(btc(0.0012)).toBe("0.0012");
  });
});

describe("botHealth", () => {
  const base = { halted: false, liveEnabled: true } as BotStatus;
  it("시간과 중지 상태로 판단", () => {
    const now = 1_000_000;
    expect(botHealth(null, now)).toBe("unknown");
    expect(botHealth({ ...base, updatedAt: ts(now - 10_000) }, now)).toBe("ok");
    expect(botHealth({ ...base, updatedAt: ts(now - 120_000) }, now)).toBe("stale");
    expect(botHealth({ ...base, updatedAt: ts(now - 400_000) }, now)).toBe("down");
    expect(botHealth({ ...base, halted: true, updatedAt: ts(now - 10_000) }, now)).toBe("halted");
    expect(botHealth({ ...base, halted: true, liveEnabled: false, updatedAt: ts(now - 10_000) }, now)).toBe("ok");
  });
});

describe("totals", () => {
  it("장부 합계와 오늘 손익", () => {
    const t = totals([strat(book(1_100_000, 1_000_000, 10)), strat(book(900_000, 1_000_000, 0)), strat(null)], "paper");
    expect(t.count).toBe(2);
    expect(t.equity).toBe(2_000_000);
    expect(t.allPct).toBeCloseTo(0);
    expect(t.todayPnl).toBeCloseTo(100_000);
    expect(totals([strat(book(1, 1, 0))], "live").count).toBe(0);
  });
});

describe("pickSeries · chartPath", () => {
  const now = Date.parse("2026-12-07T00:00:00Z");
  const doc: EquityDoc = {
    bookId: "x", updatedAt: null,
    recent: { t: ["2026-12-05T00:00:00Z", "2026-12-06T12:00:00Z", "2026-12-06T23:55:00Z"], nav: [1, 1.01, 1.02], eq: [1, 2, 3] },
    hourly: { t: ["2026-11-01T00:00:00Z", "2026-12-01T00:00:00Z", "2026-12-06T23:00:00Z"], nav: [1, 1.1, 1.2], eq: [1, 2, 3] }
  };
  it("기간별로 자르기", () => {
    expect(pickSeries(doc, "1D", now).nav).toEqual([1.01, 1.02]);
    expect(pickSeries(doc, "1W", now).nav).toEqual([1.1, 1.2]);
    expect(pickSeries(doc, "ALL", now).nav).toEqual([1, 1.1, 1.2]);
    expect(seriesReturn({ nav: [1, 1.1] })).toBeCloseTo(10);
    expect(pickSeries(null, "1D", now).t).toEqual([]);
  });
  it("경로", () => {
    const g = chartPath([1, 2, 3], 100, 50, 0, 2)!;
    expect(g.path.startsWith("M0.0,50.0")).toBe(true);
    expect(g.baseY).toBeCloseTo(25);
    expect(chartPath([1], 100, 50)).toBeNull();
  });
  it("가까움", () => {
    expect(nearness(0)).toBe(1);
    expect(nearness(-5)).toBeCloseTo(0.5);
    expect(nearness(20)).toBe(0);
  });
});
