// 최근 기간 수익 (하루 · 1주 · 1달 · 3개월 · 6개월 · 1년)
import type { BacktestDoc, BookView, WindowKey } from "./types";

export const WINDOWS: { key: WindowKey; label: string; days: number }[] = [
  { key: "d1", label: "하루", days: 1 },
  { key: "w1", label: "1주", days: 7 },
  { key: "m1", label: "1달", days: 30 },
  { key: "m3", label: "3개월", days: 91 },
  { key: "m6", label: "6개월", days: 182 },
  { key: "y1", label: "1년", days: 365 }
];

export const SHORT_NAME: Record<string, string> = {
  combo: "종합", trend4h: "추세", channel: "채널", ma: "평균선", breakout: "돌파"
};

export interface PeriodCell {
  key: WindowKey;
  label: string;
  pct: number | null;
  krw: number | null;
  /** 실제 기록이 기간을 다 채웠는지 */
  full: boolean;
  /** 기록이 짧을 때 실제로 계산된 일수 */
  coveredDays: number | null;
  /** 같은 기간 백테스트 수익률 (%) */
  btPct: number | null;
  /** 백테스트 수익률을 지금 평가금에 적용한 금액 */
  btKrw: number | null;
  /** 같은 시작 시점부터 그냥 들고 있었을 때 (실제 시세) */
  holdPct: number | null;
  /** 같은 기간 백테스트의 '사서 보유만' */
  btHoldPct: number | null;
}

/** 위에 크게 보일 긴 기간 → 아래 작은 짧은 기간 */
export const LONG_KEYS: WindowKey[] = ["y1", "m6", "m3"];
export const SHORT_KEYS: WindowKey[] = ["m1", "w1", "d1"];

export interface CompareRow {
  id: string;
  name: string;
  actual: number | null;
  actualFull: boolean;
  bt: number | null;
  main: boolean;
  hold: boolean;
}

/** 한 기간에서 전략들 · 보유만을 실제(장부)와 백테스트로 나란히 */
export function compareRows(
  strategies: { id: string; name: string; books: { paper: BookView | null; live: BookView | null } }[],
  mode: "paper" | "live",
  bt: BacktestDoc | null,
  key: WindowKey,
  mainId: string
): CompareRow[] {
  const rows: CompareRow[] = strategies.map((s) => {
    const ws = s.books?.[mode]?.windows?.[key];
    return {
      id: s.id,
      name: s.name,
      actual: ws?.pct ?? null,
      actualFull: ws?.full ?? false,
      bt: bt?.results.find((r) => r.id === s.id)?.recent?.[key] ?? null,
      main: s.id === mainId,
      hold: false
    };
  });
  const mainWs = strategies.find((s) => s.id === mainId)?.books?.[mode]?.windows?.[key];
  rows.push({
    id: "hold", name: "사서 보유만", actual: mainWs?.holdPct ?? null, actualFull: mainWs?.full ?? false,
    bt: bt?.buyHold?.recent?.[key] ?? null, main: false, hold: true
  });
  return rows;
}

/** 장부의 실제 기록과 백테스트를 기간별로 나란히 */
export function periodCells(book: BookView | null, bt: BacktestDoc | null, strategyId: string, now: number): PeriodCell[] {
  const recent = bt?.results.find((r) => r.id === strategyId)?.recent ?? {};
  const base = book?.equity ?? 1_000_000;
  return WINDOWS.map((w) => {
    const ws = book?.windows?.[w.key];
    const btPct = recent[w.key] ?? null;
    const since = ws && !ws.full && ws.since ? Date.parse(ws.since) : null;
    return {
      key: w.key,
      label: w.label,
      pct: ws?.pct ?? null,
      krw: ws?.krw ?? null,
      full: ws?.full ?? false,
      coveredDays: since != null ? Math.max(0, (now - since) / 864e5) : null,
      btPct,
      // 기간 시작 금액 = 지금 금액 / (1 + 수익률)
      btKrw: btPct == null ? null : (base / (1 + btPct / 100)) * (btPct / 100),
      holdPct: ws?.holdPct ?? null,
      btHoldPct: bt?.buyHold?.recent?.[w.key] ?? null
    };
  });
}

/** 0.4일 → "10시간", 12.3일 → "12일" */
export function coveredLabel(days: number): string {
  if (days < 1) return `${Math.max(1, Math.round(days * 24))}시간`;
  return `${Math.floor(days)}일`;
}
