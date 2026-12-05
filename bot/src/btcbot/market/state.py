"""현재 시세 상태 (메모리).

- 최신가와 수신 시각(단조 시계 기준)을 들고 있다. 리스크 가드가 '시세가 신선한가'를 여기서 판단한다.
- 급락 감지를 위해 최근 가격 이력을 링버퍼로 보관한다. 5초에 1개만 샘플링해 메모리를 일정하게 유지.
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class PricePoint:
    mono: float  # time.monotonic()
    price: float


class MarketState:
    SAMPLE_INTERVAL = 5.0

    def __init__(self, history_seconds: float = 3 * 3600, mono=time.monotonic) -> None:
        self._mono = mono
        self.last_price: float | None = None
        self.last_mono: float | None = None
        self.source: str = "none"
        self._history: deque[PricePoint] = deque()
        self._history_seconds = history_seconds

    def update(self, price: float, source: str) -> None:
        if price <= 0:
            return
        now = self._mono()
        self.last_price = price
        self.last_mono = now
        self.source = source
        if not self._history or now - self._history[-1].mono >= self.SAMPLE_INTERVAL:
            self._history.append(PricePoint(now, price))
        cutoff = now - self._history_seconds
        while self._history and self._history[0].mono < cutoff:
            self._history.popleft()

    def age_seconds(self) -> float | None:
        if self.last_mono is None:
            return None
        return self._mono() - self.last_mono

    def max_in_window(self, seconds: float) -> float | None:
        if not self._history:
            return None
        cutoff = self._mono() - seconds
        vals = [p.price for p in self._history if p.mono >= cutoff]
        if self.last_price is not None:
            vals.append(self.last_price)
        return max(vals) if vals else None

    def history_span_seconds(self) -> float:
        if not self._history:
            return 0.0
        return self._mono() - self._history[0].mono
