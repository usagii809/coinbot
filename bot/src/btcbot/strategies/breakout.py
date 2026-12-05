"""변동성 돌파 (Larry Williams 방식, 일봉).

규칙
- 매수 기준 = 오늘 시가 + k × (전날 고가 − 전날 저가)
- 필터(선택): 오늘 시가가 최근 N일 종가 평균보다 위일 때만 진입 (하락장 회피)
- 가격이 매수 기준을 넘으면 전액 매수, 다음 세션 시작(KST 09:00)에 전량 매도
- 하루 최대 1회 진입

state
- session: 지금 세션 시작 시각(ISO). 바뀌면 새 날.
- entered: 이번 세션에 진입했는지
- entry_price: 진입가 (표시용)
"""

from __future__ import annotations

from typing import Any

from ..config import VolatilityBreakoutConfig
from ..market.candles import MarketData
from .base import Indicator, Signal, Trigger, waiting
from .indicators import sma


class VolatilityBreakout:
    id = "breakout"
    name = "변동성 돌파"
    description = "오늘 시가 + 전날 변동폭 × k를 넘으면 사고, 다음 날 오전 9시에 팔아요"

    def __init__(self, cfg: VolatilityBreakoutConfig) -> None:
        self.cfg = cfg

    def evaluate(self, md: MarketData, state: dict[str, Any]) -> Signal:
        need = max(2, self.cfg.ma_filter_days + 1)
        if len(md.daily) < need:
            return waiting(f"일봉 {need}개 필요 (현재 {len(md.daily)}개)")
        today, prev = md.daily[-1], md.daily[-2]
        session = today.ts.isoformat()
        if state.get("session") != session:
            state.clear()
            state.update(session=session, entered=False)

        rng = prev.high - prev.low
        target = today.open + self.cfg.k * rng
        n = self.cfg.ma_filter_days
        ma = sma([d.close for d in md.daily[:-1]], n) if n > 0 else None
        filter_ok = ma is None or today.open > ma

        if not state["entered"] and filter_ok and md.price >= target:
            state["entered"] = True
            state["entry_price"] = md.price

        dist = (target / md.price - 1) * 100
        indicators = [
            Indicator("open", "오늘 시가", today.open, "원", "업비트 일봉은 오전 9시에 시작해요"),
            Indicator("range", "전날 변동폭", rng, "원", "전날 고가 − 저가"),
            Indicator("k", "k", self.cfg.k, "", "변동폭에 곱하는 값"),
            Indicator("target", "매수 기준", target, "원", "시가 + 변동폭 × k"),
            Indicator("distance", "매수 기준까지", dist, "%", "음수면 이미 넘음"),
        ]
        if n > 0:
            indicators.append(Indicator("ma", f"{n}일 평균", ma, "원", "시가가 이보다 위여야 진입"))
            indicators.append(Indicator("filter", "하락장 필터", "통과" if filter_ok else "막힘", ""))

        if state["entered"]:
            return Signal(
                exposure=1.0,
                state="보유",
                reason=f"{state.get('entry_price', target):,.0f}원에 돌파 진입, 내일 오전 9시에 매도",
                indicators=indicators,
                triggers=[],
            )
        if not filter_ok:
            return Signal(0.0, "필터로 쉼", f"시가가 {n}일 평균 아래라 오늘은 진입하지 않아요", indicators, [])
        return Signal(0.0, "대기", f"{target:,.0f}원을 넘으면 매수", indicators, [Trigger("매수 기준", "buy", target)])
