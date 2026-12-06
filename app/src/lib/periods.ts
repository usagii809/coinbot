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
      btKrw: btPct == null ? null : (base / (1 + btPct / 100)) * (btPct / 100)
    };
  });
}

/** 0.4일 → "10시간", 12.3일 → "12일" */
export function coveredLabel(days: number): string {
  if (days < 1) return `${Math.max(1, Math.round(days * 24))}시간`;
  return `${Math.floor(days)}일`;
}
