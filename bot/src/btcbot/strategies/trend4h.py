"""추세 4시간봉 (1분봉 9년 연구의 '추세 4h + 100일 필터', 고친 설계).

규칙 (모두 '완성된 봉' 기준이라 10초마다 확인해도 오락가락하지 않는다)
- 상승: EMA(fast) > EMA(slow) 그리고 마지막 4시간봉 종가 > EMA(slow) 그리고 어제 종가 > N일 평균
- 상승이면 전액 보유
- 추적 손절선 = 보유 중 가장 높았던 4시간봉 종가 − ATR × 배수. 4시간봉 종가가 이 아래로 끝나면 매도
  (실시간 가격으로 손절하면 장중 꼬리에 털려 연 60% → 44%로 떨어졌다)
- 추세가 꺾이면(조건이 깨지면) 매도
- 손절 뒤에는 (a) 손절 당시 최고 종가를 넘거나 (b) EMA fast < slow로 추세가 한 번 꺾였다 살아날 때까지 재진입 안 함
"""

from __future__ import annotations

from typing import Any

from ..config import Trend4hConfig
from ..market.candles import MarketData
from .base import Indicator, Signal, Trigger, waiting
from .indicators import atr, ema, sma


class Trend4h:
    id = "trend4h"
    name = "추세 4시간봉"
    description = "4시간봉 평균선이 위를 향하고 큰 흐름(100일 평균)도 위일 때 보유, 추적 손절선을 4시간봉 종가로 깨면 팔아요"

    def __init__(self, cfg: Trend4hConfig) -> None:
        self.cfg = cfg
        self._memo_key: Any = None
        self._memo: tuple[float, float, float] | None = None

    def _indicators(self, md: MarketData) -> tuple[float, float, float] | None:
        bars = md.bars4h
        key = (bars[-1].ts, len(bars)) if bars else None
        if key != self._memo_key:
            closes = [b.close for b in bars]
            f, s, a = ema(closes, self.cfg.ema_fast), ema(closes, self.cfg.ema_slow), atr(bars, self.cfg.atr_period)
            self._memo = None if f is None or s is None or a is None else (f, s, a)
            self._memo_key = key
        return self._memo

    def regime(self, md: MarketData) -> tuple[bool, float | None] | None:
        n = self.cfg.regime_days
        if n == 0:
            return True, None
        days = md.completed_days
        if len(days) < n:
            return None
        ma = sma([d.close for d in days], n)
        return days[-1].close > ma, ma

    def evaluate(self, md: MarketData, state: dict[str, Any]) -> Signal:
        c = self.cfg
        need = c.ema_slow + c.atr_period + 1
        if len(md.bars4h) < need:
            return waiting(f"4시간봉 {need}개 필요 (현재 {len(md.bars4h)}개)")
        ind = self._indicators(md)
        reg = self.regime(md)
        if ind is None or reg is None:
            return waiting("지표 계산에 필요한 데이터 부족")
        f, s, a = ind
        reg_ok, reg_ma = reg
        lc = md.bars4h[-1].close
        up = f > s and lc > s and reg_ok

        in_pos = bool(state.get("in_pos", False))
        reentry = state.get("reentry")
        note = ""
        if in_pos:
            highest = max(float(state.get("highest", lc)), lc)
            stop = highest - c.atr_mult * a
            if lc < stop:
                in_pos, reentry, note = False, highest, f"4시간봉 종가가 손절선 {stop:,.0f}원 아래로 마감"
            elif not up:
                in_pos, reentry, note = False, None, "추세 조건이 깨짐"
            else:
                state["highest"] = highest
        else:
            if reentry is not None and (lc > float(reentry) or f < s):
                reentry = None
            if up and reentry is None:
                in_pos = True
                state["highest"] = lc
        state["in_pos"] = in_pos
        state["reentry"] = reentry
        if not in_pos:
            state.pop("highest", None)

        indicators = [
            Indicator("ema_fast", f"단기 평균 (4h EMA{c.ema_fast})", f, "원", "4시간봉 종가 기준"),
            Indicator("ema_slow", f"장기 평균 (4h EMA{c.ema_slow})", s, "원", "4시간봉 종가 기준"),
            Indicator("gap", "단기 − 장기", (f / s - 1) * 100, "%", "양수면 상승 흐름"),
            Indicator("last_close", "마지막 4시간봉 종가", lc, "원", "4시간마다 바뀌어요 (KST 1 · 5 · 9 · 13 · 17 · 21시)"),
            Indicator("atr", f"4h ATR{c.atr_period}", a, "원", "4시간봉 평균 변동폭"),
        ]
        if reg_ma is not None:
            indicators.append(Indicator("regime_ma", f"{c.regime_days}일 평균", reg_ma, "원", "어제 종가가 이 위여야 보유"))
            indicators.append(Indicator("regime", "큰 흐름 필터", "통과" if reg_ok else "막힘", ""))
        triggers: list[Trigger] = []
        if in_pos:
            stop = float(state["highest"]) - c.atr_mult * a
            indicators.append(Indicator("stop", "추적 손절선", stop, "원", f"최고 종가 − ATR × {c.atr_mult}, 4시간봉 종가로 확인"))
            triggers.append(Trigger("손절선 (4시간봉 종가)", "sell", stop))
            return Signal(1.0, "보유", f"상승 흐름 유지 중. 4시간봉 종가가 {stop:,.0f}원 아래로 끝나면 매도", indicators, triggers)
        if reentry is not None:
            triggers.append(Trigger("재진입 기준", "buy", float(reentry)))
            return Signal(0.0, "손절 후 대기", note or f"4시간봉 종가가 {float(reentry):,.0f}원을 넘거나 추세가 새로 시작되면 다시 검토", indicators, triggers)
        if not reg_ok and reg_ma is not None:
            triggers.append(Trigger(f"{c.regime_days}일 평균", "buy", reg_ma))
            return Signal(0.0, "필터로 쉼", note or f"어제 종가가 {c.regime_days}일 평균 아래라 쉬는 중", indicators, triggers)
        triggers.append(Trigger("장기 평균", "buy", s))
        return Signal(0.0, "대기", note or "단기 평균이 장기 평균 위로, 4시간봉 종가가 장기 평균 위로 올라오면 매수", indicators, triggers)
