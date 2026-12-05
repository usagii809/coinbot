"""외부 공개 시세 (바이낸스).

김프·펀딩비 알람에만 쓰인다. 지역 차단·장애가 나도 None을 돌려줄 뿐 예외를 밖으로 던지지 않는다.
→ 이 모듈의 장애는 알람 한두 개가 빠지는 것으로 끝나고, 매수 기능에는 영향이 없다.
"""

from __future__ import annotations

import httpx
import structlog

log = structlog.get_logger(__name__)


class BinancePublic:
    def __init__(self, *, spot_base: str, futures_base: str, symbol: str, timeout: float = 10.0,
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.symbol = symbol
        self._spot = httpx.AsyncClient(base_url=spot_base, timeout=timeout, transport=transport)
        self._fut = httpx.AsyncClient(base_url=futures_base, timeout=timeout, transport=transport)

    async def aclose(self) -> None:
        await self._spot.aclose()
        await self._fut.aclose()

    async def spot_price(self) -> float | None:
        try:
            r = await self._spot.get("/api/v3/ticker/price", params={"symbol": self.symbol})
            r.raise_for_status()
            return float(r.json()["price"])
        except Exception as e:  # noqa: BLE001
            log.warning("binance_spot_failed", error=f"{type(e).__name__}: {e}")
            return None

    async def funding_rate(self) -> float | None:
        """최근 확정 펀딩비 (비율, 예: 0.0001 = 0.01%)."""
        try:
            r = await self._fut.get("/fapi/v1/premiumIndex", params={"symbol": self.symbol})
            r.raise_for_status()
            return float(r.json()["lastFundingRate"])
        except Exception as e:  # noqa: BLE001
            log.warning("binance_funding_failed", error=f"{type(e).__name__}: {e}")
            return None
