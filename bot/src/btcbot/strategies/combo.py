"""종합 (메인 전략): 추세 4시간봉 절반 + 돌파 채널 절반.

두 전략은 사고파는 시점이 서로 달라서, 한쪽이 털릴 때 다른 쪽이 버텨 준다.
1분봉 9년: 연 60.6%, 최대 낙폭 -19.8% (단독: 추세 57.1% / -23.4%, 채널 61.9% / -29.1%).
비중 = (추세 비중 + 채널 비중) / 2 → 0%, 50%, 100% 중 하나.
두 하위 전략은 단독 장부와 별개로 자기 기억(state)을 갖는다.
"""

from __future__ import annotations

from typing import Any

from ..config import ChannelConfig, Trend4hConfig
from ..market.candles import MarketData
from .base import Indicator, Signal, Trigger, waiting
from .channel import Channel
from .trend4h import Trend4h


class Combo:
    id = "combo"
    name = "종합"
    description = "추세 4시간봉과 돌파 채널을 반씩 섞어요. 한쪽이 털릴 때 다른 쪽이 버텨 줘요"

    def __init__(self, trend_cfg: Trend4hConfig, channel_cfg: ChannelConfig) -> None:
        self.trend = Trend4h(trend_cfg)
        self.channel = Channel(channel_cfg)

    def evaluate(self, md: MarketData, state: dict[str, Any]) -> Signal:
        ts = state.setdefault("trend", {})
        cs = state.setdefault("channel", {})
        t = self.trend.evaluate(md, ts)
        c = self.channel.evaluate(md, cs)
        if t.exposure is None or c.exposure is None:
            return waiting(t.reason if t.exposure is None else c.reason)
        exp = (t.exposure + c.exposure) / 2
        parts = [("추세", t), ("채널", c)]
        indicators = [Indicator(f"{lab}_state", f"{lab} 절반", f"{sig.state} ({int(sig.exposure * 100)}%)", "", sig.reason) for lab, sig in parts]
        for lab, sig in parts:
            indicators += [Indicator(f"{lab}_{i.key}", f"[{lab}] {i.label}", i.value, i.unit, i.hint) for i in sig.indicators]
        triggers = [Trigger(f"{lab} · {tr.label}", tr.side, tr.price) for lab, sig in parts for tr in sig.triggers]
        state_name = {0.0: "대기", 0.5: "절반 보유", 1.0: "전부 보유"}.get(exp, "보유")
        reason = f"추세 {t.state}, 채널 {c.state} → BTC 비중 {int(exp * 100)}%"
        return Signal(exp, state_name, reason, indicators, triggers)
