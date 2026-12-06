"""캔들 캐시.

- 1시간봉: 처음에 1,600개(약 67일)를 받아 두고, 이후 1분마다 최신 200개를 받아 이어 붙인다.
  4시간봉 추세(EMA 60 + 준비 기간)를 계산하려면 4시간봉 400개 = 1시간봉 1,600개가 필요하다.
- 일봉: 1분마다 200개.
- 전략은 market_data()로 '지금 시점의 데이터 묶음'을 받는다.

판단 보류(None)를 돌려주는 경우
- 아직 캔들을 충분히 못 받았을 때
- 새 일봉 세션(KST 09:00)이 시작됐는데 캐시가 아직 어제 세션일 때 (최대 1분)
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

import structlog

from ..upbit.client import UpbitClient
from .candles import Candle, MarketData, aggregate_bars, parse_upbit_candles, session_start

log = structlog.get_logger(__name__)

REFRESH_SECONDS = 60.0
HOURLY_KEEP = 1600
BACKFILL_PAGES = 8


class CandleCache:
    def __init__(self, *, upbit: UpbitClient, market: str) -> None:
        self.upbit = upbit
        self.market = market
        self.hourly: list[Candle] = []
        self.daily: list[Candle] = []
        self.updated_at: datetime | None = None

    def _merge_hourly(self, new: list[Candle]) -> None:
        by_ts = {c.ts: c for c in self.hourly}
        for c in new:
            by_ts[c.ts] = c  # 최신 값으로 덮어쓰기 (진행 중이던 봉이 확정되면 바뀜)
        self.hourly = sorted(by_ts.values(), key=lambda c: c.ts)[-HOURLY_KEEP:]

    async def backfill(self) -> None:
        rows: list[dict] = []
        to: str | None = None
        for _ in range(BACKFILL_PAGES):
            page = await self.upbit.get_minute_candles(self.market, unit=60, count=200, to=to)
            if not page:
                break
            rows.extend(page)
            to = min(r["candle_date_time_utc"] for r in page)
        self._merge_hourly(parse_upbit_candles(rows))
        log.info("hourly_backfilled", candles=len(self.hourly))

    async def refresh(self) -> None:
        if len(self.hourly) < HOURLY_KEEP // 2:
            await self.backfill()
        h = await self.upbit.get_minute_candles(self.market, unit=60, count=200)
        d = await self.upbit.get_day_candles(self.market, count=200)
        self._merge_hourly(parse_upbit_candles(h))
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
        return MarketData(now=now, price=price, hourly=completed, daily=self.daily, bars4h=aggregate_bars(completed, 4, now))
