// 숫자 · 시간 표시

/** 1234567 → "1,234,567원" */
export function krw(n: number | null | undefined, opts: { sign?: boolean } = {}): string {
  if (n == null || !isFinite(n)) return "-";
  const r = Math.round(n);
  const s = Math.abs(r).toLocaleString("ko-KR");
  const sign = r < 0 ? "-" : opts.sign && r > 0 ? "+" : "";
  return `${sign}${s}원`;
}

/** 1억 이상은 "1.23억", 만 이상은 "123.4만" (좁은 칸용) */
export function krwShort(n: number | null | undefined): string {
  if (n == null || !isFinite(n)) return "-";
  const a = Math.abs(n);
  const sign = n < 0 ? "-" : "";
  if (a >= 1e8) return `${sign}${(a / 1e8).toFixed(2).replace(/\.?0+$/, "")}억`;
  if (a >= 1e4) return `${sign}${(a / 1e4).toFixed(1).replace(/\.0$/, "")}만`;
  return `${sign}${Math.round(a).toLocaleString("ko-KR")}`;
}

/** 1.234 → "+1.23%" */
export function pct(n: number | null | undefined, digits = 2, opts: { sign?: boolean } = { sign: true }): string {
  if (n == null || !isFinite(n)) return "-";
  const v = Number(n.toFixed(digits));
  const sign = opts.sign && v > 0 ? "+" : "";
  return `${sign}${v.toFixed(digits)}%`;
}

/** 0.00123000 → "0.00123" */
export function btc(n: number | null | undefined): string {
  if (n == null || !isFinite(n)) return "-";
  if (n === 0) return "0";
  return n.toFixed(8).replace(/\.?0+$/, "");
}

/** 오르면 빨강, 내리면 파랑 (한국 시세 관례) */
export function tone(n: number | null | undefined): string {
  if (n == null || !isFinite(n) || Math.abs(n) < 1e-9) return "text-c-sub";
  return n > 0 ? "text-c-up" : "text-c-down";
}

export function indicatorValue(value: number | string | null, unit: string): string {
  if (value == null) return "-";
  if (typeof value === "string") return value;
  if (unit === "원") return krw(value);
  if (unit === "%") return pct(value);
  return Number.isInteger(value) ? value.toLocaleString("ko-KR") : value.toLocaleString("ko-KR", { maximumFractionDigits: 3 });
}

/** 초 → "12초 전", "3분 전", "2시간 전" */
export function ago(sec: number | null | undefined): string {
  if (sec == null || !isFinite(sec)) return "-";
  if (sec < 60) return `${Math.max(0, Math.round(sec))}초 전`;
  if (sec < 3600) return `${Math.floor(sec / 60)}분 전`;
  if (sec < 86400) return `${Math.floor(sec / 3600)}시간 전`;
  return `${Math.floor(sec / 86400)}일 전`;
}

/** ISO → "12/7 14:05" (한국 시간) */
export function shortTime(iso: string | Date): string {
  const d = typeof iso === "string" ? new Date(iso) : iso;
  const k = new Date(d.getTime() + 9 * 3600 * 1000);
  const mm = k.getUTCMonth() + 1;
  const dd = k.getUTCDate();
  const hh = String(k.getUTCHours()).padStart(2, "0");
  const mi = String(k.getUTCMinutes()).padStart(2, "0");
  return `${mm}/${dd} ${hh}:${mi}`;
}
