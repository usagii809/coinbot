"""추세 추종 (1시간봉 EMA 교차 + ATR 추적 손절).

규칙
- 상승 추세: EMA(fast) > EMA(slow) 그리고 직전 종가 > EMA(slow)
- 상승 추세가 되면 전액 매수
- 보유 중 최고가 − atr_mult × ATR 을 추적 손절선으로 두고, 가격이 깨면 전량 매도
- 추세가 꺾여도(EMA fast < slow) 전량 매도
- 손절로 나온 뒤에는 (a) 손절 당시 최고가를 다시 넘거나 (b) 추세가 한 번 꺾였다가(EMA fast < slow) 새로 살아날 때까지
  재진입하지 않는다 (같은 자리에서 반복 손절 방지).
  (b)가 없으면 고점 근처에서 손절된 뒤 그 고점을 넘을 때까지 몇 년씩 못 들어간다 (v0.1.6에서 고침)

판단에는 완성된 1시간봉만 쓰고, 손절선 확인에만 실시간 가격을 쓴다.
"""

from __future__ import annotations

from typing import Any

from ..config import TrendFollowingConfig
from ..market.candles import MarketData
from .base import Indicator, Signal, Trigger, waiting
from .indicators import atr, ema


class TrendFollowing:
    id = "trend"
    name = "추세 추종"
    description = "1시간봉 단기 평균이 장기 평균 위로 올라오면 사고, 추적 손절선을 깨면 팔아요"

    def __init__(self, cfg: TrendFollowingConfig) -> None:
        self.cfg = cfg

    def evaluate(self, md: MarketData, state: dict[str, Any]) -> Signal:
        c = self.cfg
        need = max(c.ema_slow, c.atr_period + 1) + 1
        if len(md.hourly) < need:
            return waiting(f"1시간봉 {need}개 필요 (현재 {len(md.hourly)}개)")
        closes = [h.close for h in md.hourly]
        fast, slow, a = ema(closes, c.ema_fast), ema(closes, c.ema_slow), atr(md.hourly, c.atr_period)
        assert fast is not None and slow is not None and a is not None
        last_close = closes[-1]
        trend_up = fast > slow and last_close > slow

        in_pos = bool(state.get("in_pos", False))
        reentry_above = state.get("reentry_above")
        exit_reason = ""

        if in_pos:
            highest = max(float(state.get("highest", md.price)), md.price, last_close)
            state["highest"] = highest
            stop = highest - c.atr_mult * a
            if md.price < stop:
                in_pos = False
                state["reentry_above"] = highest
                exit_reason = f"추적 손절선 {stop:,.0f}원 이탈"
            elif not trend_up:
                in_pos = False
                state.pop("reentry_above", None)
                exit_reason = "추세 꺾임 (단기 평균 < 장기 평균)"
        else:
            if reentry_above is not None and (md.price > float(reentry_above) or fast < slow):
                state.pop("reentry_above", None)
                reentry_above = None
            if trend_up and reentry_above is None:
                in_pos = True
                state["highest"] = md.price
                state["entry_price"] = md.price

        state["in_pos"] = in_pos
        reentry_above = state.get("reentry_above")
        if not in_pos:
            state.pop("highest", None)

        indicators = [
            Indicator("ema_fast", f"단기 평균 (EMA{c.ema_fast})", fast, "원", "1시간봉"),
            Indicator("ema_slow", f"장기 평균 (EMA{c.ema_slow})", slow, "원", "1시간봉"),
            Indicator("gap", "단기 − 장기", (fast / slow - 1) * 100, "%", "양수면 상승 추세"),
            Indicator("atr", f"ATR{c.atr_period}", a, "원", "1시간 평균 변동폭"),
        ]
        triggers: list[Trigger] = []
        if in_pos:
            stop = float(state["highest"]) - c.atr_mult * a
            indicators.append(Indicator("stop", "추적 손절선", stop, "원", f"보유 중 최고가 − ATR × {c.atr_mult}"))
            indicators.append(Indicator("to_stop", "손절선까지", (stop / md.price - 1) * 100, "%"))
            triggers.append(Trigger("추적 손절선", "sell", stop))
            return Signal(1.0, "보유", f"상승 추세 유지 중, {stop:,.0f}원 아래로 내려가면 매도", indicators, triggers)

        if reentry_above is not None:
            triggers.append(Trigger("재진입 기준", "buy", float(reentry_above)))
            reason = exit_reason or f"손절 후 대기: {float(reentry_above):,.0f}원을 다시 넘으면 진입 검토"
            return Signal(0.0, "손절 후 대기", reason, indicators, triggers)
        triggers.append(Trigger("장기 평균", "buy", slow))
        return Signal(0.0, "대기", exit_reason or "단기 평균이 장기 평균 위로 올라오고 가격이 장기 평균 위면 매수", indicators, triggers)
