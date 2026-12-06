import { describe, expect, it } from "vitest";
import { compareRows, coveredLabel, periodCells } from "./periods";
import type { BacktestDoc, BookView } from "./types";

const now = Date.parse("2026-12-06T00:00:00Z");

describe("periodCells", () => {
  it("실제 기록 + 백테스트를 기간별로 나란히", () => {
    const book = {
      equity: 1_100_000,
      windows: {
        d1: { pct: 1, krw: 10_891, full: true, since: null },
        m3: { pct: 10, krw: 100_000, full: false, since: "2026-11-16T00:00:00Z" }
      }
    } as unknown as BookView;
    const bt = { results: [{ id: "combo", recent: { d1: 0.5, y1: 10 } }] } as unknown as BacktestDoc;
    const cells = periodCells(book, bt, "combo", now);
    expect(cells.map((c) => c.key)).toEqual(["d1", "w1", "m1", "m3", "m6", "y1"]);
    expect(cells[0]).toMatchObject({ pct: 1, full: true, btPct: 0.5 });
    expect(cells[3].full).toBe(false);
    expect(Math.round(cells[3].coveredDays ?? 0)).toBe(20);
    expect(cells[1].pct).toBeNull();
    // 1년 백테스트 +10%를 지금 110만 원에 적용하면 시작 100만 원 → 수익 10만 원
    expect(Math.round(cells[5].btKrw ?? 0)).toBe(100_000);
  });

  it("장부가 없으면 백테스트만 (100만 원 기준)", () => {
    const cells = periodCells(null, null, "combo", now);
    expect(cells.every((c) => c.pct == null && c.btPct == null)).toBe(true);
  });

  it("기록 기간 표시", () => {
    expect(coveredLabel(0.25)).toBe("6시간");
    expect(coveredLabel(12.7)).toBe("12일");
  });
});

describe("compareRows", () => {
  it("전략들 + 보유만을 실제 · 백테스트로", () => {
    const mk = (id: string, pct: number, hold: number | null) => ({
      id, name: id, books: { paper: { windows: { y1: { pct, krw: 0, full: true, since: null, holdPct: hold } } } as unknown as BookView, live: null }
    });
    const bt = { results: [{ id: "combo", recent: { y1: 5 } }], buyHold: { recent: { y1: -20 } } } as unknown as BacktestDoc;
    const rows = compareRows([mk("combo", 3, -10), mk("ma", -1, -10)], "paper", bt, "y1", "combo");
    expect(rows.map((r) => r.id)).toEqual(["combo", "ma", "hold"]);
    expect(rows[0]).toMatchObject({ actual: 3, bt: 5, main: true });
    expect(rows[2]).toMatchObject({ actual: -10, bt: -20, hold: true });
  });
});
