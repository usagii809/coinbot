"""캔들 캐시.

1시간봉 200개와 일봉 200개를 1분마다 업비트에서 새로 받아 둔다 (분당 2회 호출, 한도 대비 여유 큼).
전략은 market_data()로 '지금 시점의 데이터 묶음'을 받는다.

판단 보류(None)를 돌려주는 경우
- 아직 캔들을 못 받았을 때
- 새 일봉 세션(KST 09:00)이 시작됐는데 캐시가 아직 어제 세션일 때 (최대 1분)
  → 어제 시가로 오늘 매수 기준을 계산하는 실수를 막는다.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

import structlog

from ..upbit.client import UpbitClient
from .candles import Candle, MarketData, parse_upbit_candles, session_start

log = structlog.get_logger(__name__)

REFRESH_SECONDS = 60.0


class CandleCache:
    def __init__(self, *, upbit: UpbitClient, market: str) -> None:
        self.upbit = upbit
        self.market = market
        self.hourly: list[Candle] = []
        self.daily: list[Candle] = []
        self.updated_at: datetime | None = None

    async def refresh(self) -> None:
        h = await self.upbit.get_minute_candles(self.market, unit=60, count=200)
        d = await self.upbit.get_day_candles(self.market, count=200)
        self.hourly = parse_upbit_candles(h)
        self.daily = parse_upbit_candles(d)

    async def run(self, clock) -> None:
        while True:
            try:
                await self.refresh()
                self.updated_at = clock.now_utc()
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                log.warning("candle_refresh_failed", error=f"{type(e).__name__}: {e}")
            await asyncio.sleep(REFRESH_SECONDS)

    def market_data(self, now: datetime, price: float) -> MarketData | None:
        if not self.hourly or not self.daily:
            return None
        if self.daily[-1].ts < session_start(now):
            return None
        completed = [c for c in self.hourly if c.ts + timedelta(hours=1) <= now]
        return MarketData(now=now, price=price, hourly=completed, daily=self.daily)
