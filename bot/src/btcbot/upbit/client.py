"""업비트 REST 클라이언트.

이 봇이 쓰는 엔드포인트만 구현한다.
- 시세(인증 없음): /v1/ticker, /v1/candles/days
- 계좌·주문(인증): /v1/accounts, /v1/orders(POST), /v1/order(GET)

재시도 정책
- GET: 429·5xx·네트워크 오류에 지수 백오프로 재시도 (조회는 몇 번 해도 안전).
- POST /v1/orders: 자동 재시도하지 않는다. 결과를 모르면 OrderOutcomeUnknown을 올리고,
  실행기가 identifier로 조회해서 판단한다. (여기서 재시도하면 중복 주문 위험)
- 418: 즉시 UpbitBanned. 재시도하지 않는다.
"""

from __future__ import annotations

import asyncio
import random
from decimal import Decimal
from typing import Any

import httpx
import structlog
from pydantic import SecretStr

from .auth import make_token
from .errors import (
    OrderOutcomeUnknown,
    UpbitAPIError,
    UpbitBanned,
    UpbitError,
    UpbitNotFound,
    UpbitRateLimited,
)
from .ratelimit import RateLimiter

log = structlog.get_logger(__name__)

_GET_MAX_ATTEMPTS = 4


class UpbitClient:
    def __init__(
        self,
        *,
        base_url: str,
        access_key: SecretStr | None,
        secret_key: SecretStr | None,
        timeout: float = 10.0,
        limiter: RateLimiter | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._ak = access_key
        self._sk = secret_key
        self._limiter = limiter or RateLimiter()
        self._http = httpx.AsyncClient(
            base_url=base_url,
            timeout=httpx.Timeout(timeout, connect=5.0),
            headers={"Accept": "application/json", "User-Agent": "btc-accumulator/1.0"},
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    # ------------------------------------------------------------------ 내부
    def _auth_headers(self, params: dict[str, Any] | None) -> dict[str, str]:
        if self._ak is None or self._sk is None:
            raise UpbitError("업비트 키가 없어 인증 요청을 보낼 수 없습니다 (모의 모드에서는 정상)")
        return {"Authorization": f"Bearer {make_token(self._ak, self._sk, params)}"}

    @staticmethod
    def _raise_for(resp: httpx.Response) -> None:
        if resp.status_code < 400:
            return
        name, message = "unknown", resp.text[:300]
        try:
            body = resp.json()
            err = body.get("error", {}) if isinstance(body, dict) else {}
            name = str(err.get("name", name))
            message = str(err.get("message", message))
        except ValueError:
            pass
        cls: type[UpbitAPIError]
        if resp.status_code == 429:
            cls = UpbitRateLimited
        elif resp.status_code == 418:
            cls = UpbitBanned
        elif resp.status_code == 404:
            cls = UpbitNotFound
        else:
            cls = UpbitAPIError
        raise cls(resp.status_code, name, message)

    async def _get(self, path: str, params: dict[str, Any] | None, *, group: str, auth: bool) -> Any:
        delay = 0.5
        for attempt in range(1, _GET_MAX_ATTEMPTS + 1):
            await self._limiter.acquire(group)
            try:
                headers = self._auth_headers(params) if auth else {}
                resp = await self._http.get(path, params=params, headers=headers)
                self._limiter.observe(group, resp.headers.get("Remaining-Req"))
                self._raise_for(resp)
                return resp.json()
            except UpbitRateLimited:
                self._limiter.penalize(group, delay * 2)
                if attempt == _GET_MAX_ATTEMPTS:
                    raise
            except UpbitBanned:
                raise
            except UpbitAPIError as e:
                if e.status < 500 or attempt == _GET_MAX_ATTEMPTS:
                    raise
            except (httpx.TransportError, httpx.TimeoutException) as e:
                if attempt == _GET_MAX_ATTEMPTS:
                    raise UpbitError(f"네트워크 오류: {type(e).__name__}") from e
            sleep_for = delay + random.uniform(0, delay / 2)
            log.warning("upbit_get_retry", path=path, attempt=attempt, sleep=round(sleep_for, 2))
            await asyncio.sleep(sleep_for)
            delay = min(delay * 2, 8.0)
        raise AssertionError("unreachable")

    # ------------------------------------------------------------------ 시세
    async def get_ticker(self, markets: list[str]) -> list[dict[str, Any]]:
        data = await self._get("/v1/ticker", {"markets": ",".join(markets)}, group="quotation", auth=False)
        return list(data)

    async def get_price(self, market: str) -> float:
        rows = await self.get_ticker([market])
        return float(rows[0]["trade_price"])

    async def get_day_candles(self, market: str, count: int) -> list[dict[str, Any]]:
        """일봉 (최신이 앞). 업비트 일봉은 KST 09:00에 시작한다."""
        data = await self._get("/v1/candles/days", {"market": market, "count": min(count, 200)}, group="quotation", auth=False)
        return list(data)

    async def get_minute_candles(self, market: str, unit: int = 60, count: int = 200, to: str | None = None) -> list[dict[str, Any]]:
        """분봉 (최신이 앞). to = 이 시각(UTC, 'YYYY-MM-DDTHH:MM:SS') 이전 캔들."""
        params: dict[str, Any] = {"market": market, "count": min(count, 200)}
        if to:
            params["to"] = to
        data = await self._get(f"/v1/candles/minutes/{unit}", params, group="quotation", auth=False)
        return list(data)

    # ------------------------------------------------------------------ 계좌
    async def get_accounts(self) -> list[dict[str, Any]]:
        data = await self._get("/v1/accounts", None, group="exchange", auth=True)
        return list(data)

    async def get_balance(self, currency: str) -> Decimal:
        """주문 가능 잔고 (locked 제외)."""
        for row in await self.get_accounts():
            if row.get("currency") == currency:
                return Decimal(str(row.get("balance", "0")))
        return Decimal("0")

    # ------------------------------------------------------------------ 주문
    async def get_order(self, *, uuid: str | None = None, identifier: str | None = None) -> dict[str, Any]:
        if (uuid is None) == (identifier is None):
            raise ValueError("uuid와 identifier 중 하나만 지정")
        params = {"uuid": uuid} if uuid else {"identifier": identifier}
        return await self._get("/v1/order", params, group="exchange", auth=True)

    async def create_market_buy(self, *, market: str, krw_amount: int, identifier: str) -> dict[str, Any]:
        """원화 금액만큼 시장가 매수 (ord_type=price)."""
        return await self._post_order(
            {"market": market, "side": "bid", "ord_type": "price", "price": str(int(krw_amount)), "identifier": identifier}
        )

    async def create_market_sell(self, *, market: str, volume: Decimal, identifier: str) -> dict[str, Any]:
        """수량만큼 시장가 매도 (ord_type=market). 수량은 소수 8자리 이하로 내림해서 넘길 것."""
        return await self._post_order(
            {"market": market, "side": "ask", "ord_type": "market", "volume": format(volume, "f"), "identifier": identifier}
        )

    async def _post_order(self, body: dict[str, str]) -> dict[str, Any]:
        """주문 요청. 재시도하지 않는다. 실패 유형:
        - UpbitAPIError(4xx): 거래소가 응답한 거부. 확정 여부는 errors.is_definitive_order_error로 판단.
        - UpbitRateLimited / UpbitBanned: 주문이 접수되지 않음.
        - OrderOutcomeUnknown: 타임아웃 · 연결 오류 · 5xx. 접수됐을 수도 있다.
        """
        await self._limiter.acquire("order")
        try:
            resp = await self._http.post("/v1/orders", json=body, headers=self._auth_headers(body))
        except (httpx.TransportError, httpx.TimeoutException) as e:
            raise OrderOutcomeUnknown(f"주문 요청 중 {type(e).__name__}") from e
        self._limiter.observe("order", resp.headers.get("Remaining-Req"))
        if resp.status_code >= 500:
            raise OrderOutcomeUnknown(f"주문 요청에 {resp.status_code} 응답")
        if resp.status_code == 429:
            self._limiter.penalize("order", 1.0)
        self._raise_for(resp)
        return resp.json()
