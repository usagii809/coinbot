// 시장 지표 (참고용 · 매매 판단에는 안 써요)
import { millis } from "../../lib/calc";
import { ago, krw, pct, tone } from "../../lib/format";
import type { MarketDoc } from "../../lib/types";
import { Card, Stat } from "../../ui/parts";

function rsiNote(v: number | null): string {
  if (v == null) return "";
  if (v >= 70) return " 과열";
  if (v <= 30) return " 침체";
  return "";
}

export function MarketCard({ m, now }: { m: MarketDoc | null; now: number }) {
  const upd = millis(m?.updatedAt);
  return (
    <Card>
      <div className="flex items-center justify-between">
        <span className="text-sm font-bold">시장</span>
        {upd && <span className="text-[11px] text-c-muted">{ago((now - upd) / 1000)}</span>}
      </div>
      {!m ? (
        <p className="text-sm text-c-muted mt-2">아직 데이터가 없어요</p>
      ) : (
        <>
          <div className="flex items-baseline gap-2 mt-1">
            <span className="num text-[22px] font-extrabold">{krw(m.price)}</span>
            <span className={`num text-sm font-bold ${tone(m.change24hPct)}`}>{pct(m.change24hPct)}</span>
          </div>
          <div className="num text-[11px] text-c-muted">24시간 고가 {krw(m.high24h)} · 저가 {krw(m.low24h)}</div>
          <div className="grid grid-cols-3 gap-1.5 mt-3">
            <Stat label="김치 프리미엄" value={pct(m.kimpPct)} className={tone(m.kimpPct)} />
            <Stat label="펀딩비 (8시간)" value={pct(m.fundingPct, 4)} className={tone(m.fundingPct)} />
            <Stat label="RSI 1시간" value={m.rsi14h == null ? "-" : `${m.rsi14h.toFixed(0)}${rsiNote(m.rsi14h)}`} />
          </div>
          <p className="text-[11px] text-c-muted mt-2 leading-snug">김프는 테더 원화가로 계산해서 실제보다 조금 낮게 나올 수 있어요. 바이낸스가 막히면 김프 · 펀딩비는 비어 보여요.</p>
        </>
      )}
    </Card>
  );
}
