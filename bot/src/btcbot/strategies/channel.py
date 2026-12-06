"""돌파 채널 (Donchian 20/10).

- 최근 20일(어제까지) 최고가를 실시간 가격이 넘으면 전액 매수
- 최근 10일(어제까지) 최저가를 실시간 가격이 깨면 전량 매도
- 기준선은 하루에 한 번(업비트 일봉이 바뀌는 KST 9시)만 바뀐다
"""

from __future__ import annotations

from typing import Any

from ..config import ChannelConfig
from ..market.candles import MarketData
from .base import Indicator, Signal, Trigger, waiting


class Channel:
    id = "channel"
    name = "돌파 채널"
    description = "최근 20일 최고가를 넘으면 사고, 최근 10일 최저가를 깨면 팔아요"

    def __init__(self, cfg: ChannelConfig) -> None:
        self.cfg = cfg

    def levels(self, md: MarketData) -> tuple[float, float] | None:
        days = md.completed_days
        if len(days) < self.cfg.entry_days:
            return None
        hi = max(d.high for d in days[-self.cfg.entry_days:])
        lo = min(d.low for d in days[-self.cfg.exit_days:])
        return hi, lo

    def evaluate(self, md: MarketData, state: dict[str, Any]) -> Signal:
        lv = self.levels(md)
        if lv is None:
            return waiting(f"일봉 {self.cfg.entry_days + 1}개 필요")
        hi, lo = lv
        pos = bool(state.get("pos", False))
        if not pos and md.price > hi:
            pos = True
            state["entry_price"] = md.price
        elif pos and md.price < lo:
            pos = False
        state["pos"] = pos
        indicators = [
            Indicator("high", f"{self.cfg.entry_days}일 최고가", hi, "원", "어제까지. 이 위로 올라가면 매수"),
            Indicator("low", f"{self.cfg.exit_days}일 최저가", lo, "원", "어제까지. 보유 중 이 아래로 내려가면 매도"),
            Indicator("width", "채널 폭", (hi / lo - 1) * 100, "%", "최고가와 최저가 차이"),
        ]
        if pos:
            return Signal(1.0, "보유", f"{lo:,.0f}원 아래로 내려가면 매도", indicators, [Trigger(f"{self.cfg.exit_days}일 최저가", "sell", lo)])
        return Signal(0.0, "대기", f"{hi:,.0f}원을 넘으면 매수", indicators, [Trigger(f"{self.cfg.entry_days}일 최고가", "buy", hi)])
