// 메인 전략(종합)의 최근 기간 수익. 긴 기간을 위에 크게, 칸을 누르면 그 기간의 전략 · 보유 비교가 펼쳐져요
import { useState } from "react";
import { bookOf } from "../../lib/calc";
import { krw, pct, tone } from "../../lib/format";
import { compareRows, coveredLabel, LONG_KEYS, periodCells, SHORT_KEYS, WINDOWS, type PeriodCell } from "../../lib/periods";
import type { BacktestDoc, Mode, StrategyDoc, WindowKey } from "../../lib/types";
import { Card, Pill } from "../../ui/parts";

function Cell({ c, big, selected, onClick }: { c: PeriodCell; big: boolean; selected: boolean; onClick: () => void }) {
  const actual = c.pct != null;
  const v = actual ? c.pct : c.btPct;
  const hold = actual ? c.holdPct : c.btHoldPct;
  return (
    <button type="button" onClick={onClick} aria-pressed={selected}
      className={`rounded-2xl text-left min-w-0 transition border ${big ? "px-3 py-3" : "px-2.5 py-2"} ${
        selected ? "bg-c-blueLight border-c-blue/50" : "bg-c-bg border-transparent active:scale-[0.98]"}`}>
      <div className="flex items-center justify-between gap-1">
        <span className="text-[11px] font-semibold text-c-muted">{c.label}</span>
        {actual && !c.full && c.coveredDays != null && <span className="text-[10px] font-semibold text-c-amber">{coveredLabel(c.coveredDays)}치</span>}
        {!actual && v != null && <span className="text-[10px] font-semibold text-c-muted">백테스트</span>}
      </div>
      <div className={`num font-bold mt-0.5 ${big ? "text-[18px]" : "text-[14px]"} ${tone(v)}`}>{v == null ? "-" : pct(v, 1)}</div>
      {big && actual && <div className={`num text-[11px] font-semibold truncate ${tone(c.krw)}`}>{krw(c.krw, { sign: true })}</div>}
      <div className="num text-[10px] text-c-muted mt-0.5 truncate">보유 <span className={tone(hold)}>{pct(hold, 1)}</span></div>
    </button>
  );
}

function Compare({ list, mode, bt, k, mainId, base }: { list: StrategyDoc[]; mode: Mode; bt: BacktestDoc | null; k: WindowKey; mainId: string; base: number }) {
  const rows = compareRows(list, mode, bt, k, mainId);
  const label = WINDOWS.find((w) => w.key === k)?.label ?? "";
  const main = rows.find((r) => r.main);
  const hold = rows.find((r) => r.hold);
  const useActual = main?.actual != null && hold?.actual != null;
  const a = useActual ? main?.actual : main?.bt;
  const b = useActual ? hold?.actual : hold?.bt;
  const diff = a != null && b != null ? a - b : null;
  const vals = rows.flatMap((r) => [r.actual, r.bt]).filter((x): x is number => x != null);
  const span = Math.max(1, ...vals.map(Math.abs));
  const bar = (v: number | null) => (v == null ? null : (
    <span className="relative block h-1.5 mt-1 bg-c-border/60 rounded-full">
      <span className={`absolute top-0 bottom-0 rounded-full ${v >= 0 ? "bg-c-up left-1/2" : "bg-c-down right-1/2"}`} style={{ width: `${(Math.abs(v) / span) * 50}%` }} />
    </span>
  ));
  return (
    <div className="mt-3 bg-c-bg rounded-2xl p-3.5">
      <div className="text-[13px] font-bold">최근 {label} 비교</div>
      {diff != null && (
        <div className="text-[12px] text-c-sub mt-1 leading-relaxed">
          {useActual ? (main?.actualFull ? "실제 기록" : "실제 기록(기간보다 짧음)") : "백테스트"} 기준, {main?.name}이 그냥 들고 있을 때보다{" "}
          <b className={tone(diff)}>{diff >= 0 ? `${diff.toFixed(1)}%p 나았어요` : `${Math.abs(diff).toFixed(1)}%p 못했어요`}</b>
          {useActual && <span className="text-c-muted"> ({krw((base * diff) / 100, { sign: true })})</span>}
        </div>
      )}
      <table className="w-full mt-2 text-[12px]">
        <thead>
          <tr className="text-c-muted">
            <th className="text-left font-semibold pb-1">전략</th>
            <th className="text-right font-semibold pb-1 w-[30%]">실제 ({mode === "live" ? "실전" : "모의"})</th>
            <th className="text-right font-semibold pb-1 w-[30%]">백테스트</th>
          </tr>
        </thead>
        <tbody className="num">
          {rows.map((r) => (
            <tr key={r.id} className={`border-t border-c-border/70 ${r.hold ? "text-c-sub" : ""}`}>
              <td className={`py-1.5 pr-2 ${r.main ? "font-extrabold" : "font-semibold"}`}>{r.name}{r.main && <span className="text-c-blue"> ●</span>}</td>
              <td className="py-1.5 text-right">
                <span className={`font-bold ${tone(r.actual)}`}>{pct(r.actual, 1)}</span>
                {r.actual != null && !r.actualFull && <span className="text-c-amber">*</span>}
                {bar(r.actual)}
              </td>
              <td className="py-1.5 text-right pl-2">
                <span className={`font-bold ${tone(r.bt)}`}>{pct(r.bt, 1)}</span>
                {bar(r.bt)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-[10px] text-c-muted mt-2 leading-snug">
        * 기록이 기간보다 짧아 첫 기록부터 계산. 실제 보유만은 메인 장부를 처음 기록한 때의 시세부터 계산해요. 백테스트는 매일 오전 9시 10분 기준이에요.
      </p>
    </div>
  );
}

export function PeriodCard({ list, main, mode, bt, now }: { list: StrategyDoc[]; main: StrategyDoc | null; mode: Mode; bt: BacktestDoc | null; now: number }) {
  const [sel, setSel] = useState<WindowKey | null>("y1");
  const book = main ? bookOf(main, mode) : null;
  const cells = periodCells(book, bt, main?.id ?? "combo", now);
  const by = (k: WindowKey) => cells.find((c) => c.key === k)!;
  const toggle = (k: WindowKey) => setSel((s) => (s === k ? null : k));

  return (
    <Card>
      <div className="flex items-center justify-between">
        <span className="text-sm font-bold">기간별 수익 · {main?.name ?? "종합"}</span>
        {mode === "live" ? <Pill tone="red">실전</Pill> : <Pill>모의</Pill>}
      </div>
      <div className="grid grid-cols-3 gap-1.5 mt-3">
        {LONG_KEYS.map((k) => <Cell key={k} c={by(k)} big selected={sel === k} onClick={() => toggle(k)} />)}
      </div>
      <div className="text-[11px] font-semibold text-c-muted mt-3 mb-1 px-0.5">짧은 기간 · 전략 성적보다 그때 시세 영향이 커요</div>
      <div className="grid grid-cols-3 gap-1.5">
        {SHORT_KEYS.map((k) => <Cell key={k} c={by(k)} big={false} selected={sel === k} onClick={() => toggle(k)} />)}
      </div>
      {sel ? (
        <Compare list={list} mode={mode} bt={bt} k={sel} mainId={main?.id ?? "combo"} base={book?.equity ?? 1_000_000} />
      ) : (
        <p className="text-[11px] text-c-muted mt-2">칸을 누르면 그 기간의 전략별 · 보유만 비교가 나와요</p>
      )}
    </Card>
  );
}
