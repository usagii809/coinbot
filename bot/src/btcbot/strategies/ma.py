"""N일 평균 (비교용): 어제 종가가 N일 평균 위면 오늘 하루 보유, 아니면 현금. 하루 한 번만 바뀐다."""

from __future__ import annotations

from typing import Any

from ..config import MaFilterConfig
from ..market.candles import MarketData
from .base import Indicator, Signal, Trigger, waiting
from .indicators import sma


class MaFilter:
    id = "ma"
    name = "50일 평균"
    description = "어제 종가가 50일 평균 위면 보유하고, 아래면 현금으로 있어요"

    def __init__(self, cfg: MaFilterConfig) -> None:
        self.cfg = cfg
        self.name = f"{cfg.days}일 평균"
        self.description = f"어제 종가가 {cfg.days}일 평균 위면 보유하고, 아래면 현금으로 있어요"

    def evaluate(self, md: MarketData, state: dict[str, Any]) -> Signal:
        days = md.completed_days
        n = self.cfg.days
        if len(days) < n:
            return waiting(f"일봉 {n + 1}개 필요")
        ma = sma([d.close for d in days], n)
        y = days[-1].close
        up = y > ma
        ind = [
            Indicator("ma", f"{n}일 평균", ma, "원", "어제까지 종가 평균"),
            Indicator("yesterday", "어제 종가", y, "원", ""),
            Indicator("gap", "평균과 거리", (y / ma - 1) * 100, "%", "양수면 평균 위"),
        ]
        if up:
            return Signal(1.0, "보유", f"어제 종가가 {n}일 평균 위 (내일 9시에 다시 판단)", ind, [Trigger(f"{n}일 평균", "sell", ma)])
        return Signal(0.0, "대기", f"어제 종가가 {n}일 평균 아래 (내일 9시에 다시 판단)", ind, [Trigger(f"{n}일 평균", "buy", ma)])
