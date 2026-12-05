"""업비트 WebSocket 시세 수신.

- KRW-BTC ticker를 구독해 MarketState를 갱신한다.
- 끊기면 지수 백오프(1→60초, 지터 포함)로 재접속한다.
- WebSocket이 30초 넘게 조용하면 REST 폴링(10초 간격)으로 대체한다.
  둘 다 안 되면 시세가 낡아지고, 리스크 가드가 주문을 막는다 (봇이 '모르는 가격'으로 사지 않게).
"""

from __future__ import annotations

import asyncio
import json
import random
import uuid

import structlog
import websockets

from ..market.state import MarketState
from .client import UpbitClient

log = structlog.get_logger(__name__)

WS_STALE_SECONDS = 30.0
REST_POLL_SECONDS = 10.0


class TickerFeed:
    def __init__(self, *, ws_url: str, market: str, state: MarketState, rest: UpbitClient) -> None:
        self.ws_url = ws_url
        self.market = market
        self.state = state
        self.rest = rest

    async def run_ws(self) -> None:
        backoff = 1.0
        subscribe = json.dumps(
            [{"ticket": str(uuid.uuid4())}, {"type": "ticker", "codes": [self.market], "isOnlyRealtime": True}]
        )
        while True:
            try:
                async with websockets.connect(self.ws_url, ping_interval=30, ping_timeout=20, open_timeout=10) as ws:
                    await ws.send(subscribe)
                    log.info("ws_connected", market=self.market)
                    backoff = 1.0
                    async for raw in ws:
                        msg = json.loads(raw if isinstance(raw, str) else raw.decode("utf-8"))
                        if msg.get("type") == "ticker" and msg.get("code") == self.market:
                            self.state.update(float(msg["trade_price"]), "ws")
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001 - 어떤 오류든 재접속
                log.warning("ws_disconnected", error=f"{type(e).__name__}: {e}", retry_in=round(backoff, 1))
            await asyncio.sleep(backoff + random.uniform(0, backoff / 2))
            backoff = min(backoff * 2, 60.0)

    async def run_rest_fallback(self) -> None:
        """WebSocket이 조용할 때만 REST로 가격을 채운다."""
        while True:
            await asyncio.sleep(REST_POLL_SECONDS)
            age = self.state.age_seconds()
            if age is not None and age < WS_STALE_SECONDS and self.state.source == "ws":
                continue
            try:
                price = await self.rest.get_price(self.market)
                self.state.update(price, "rest")
                log.debug("price_from_rest_fallback", price=price)
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                log.warning("rest_fallback_failed", error=f"{type(e).__name__}: {e}")
