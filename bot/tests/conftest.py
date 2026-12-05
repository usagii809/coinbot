from __future__ import annotations

import sys
import uuid as uuidlib
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from btcbot.clock import FakeClock  # noqa: E402
from btcbot.config import AppConfig, RiskConfig  # noqa: E402
from btcbot.execution.executor import Executor  # noqa: E402
from btcbot.ledger.db import Ledger  # noqa: E402
from btcbot.market.candles import Candle  # noqa: E402
from btcbot.market.state import MarketState  # noqa: E402
from btcbot.notify.base import RecordingNotifier  # noqa: E402
from btcbot.risk.guard import RiskGuard  # noqa: E402
from btcbot.upbit.errors import OrderOutcomeUnknown, UpbitAPIError, UpbitNotFound  # noqa: E402

KST = timezone(timedelta(hours=9))


class Mono:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


class FakeUpbit:
    """업비트 흉내. behavior로 주문 요청 때의 장애를 재현한다.

    behavior
      ok                 : 정상 접수
      timeout_accepted   : 거래소는 접수했지만 응답이 끊김
      timeout_lost       : 요청이 거래소에 닿지 않고 끊김 (다음 요청부터 ok)
      definitive         : 잔고 부족으로 거부
    """

    def __init__(self, price: float = 100_000_000.0) -> None:
        self.price = price
        self.krw = Decimal("10000000")
        self.btc = Decimal("1")
        self.orders: dict[str, dict] = {}
        self.by_ident: dict[str, str] = {}
        self.create_calls = 0
        self.behavior = "ok"

    async def get_price(self, market: str) -> float:
        return self.price

    async def get_balance(self, currency: str) -> Decimal:
        return self.krw if currency == "KRW" else self.btc

    async def get_accounts(self) -> list[dict]:
        return [{"currency": "KRW", "balance": str(self.krw), "locked": "0"}, {"currency": "BTC", "balance": str(self.btc), "locked": "0"}]

    def _accept(self, identifier: str, side: str, krw: int | None, volume: Decimal | None) -> dict:
        u = str(uuidlib.uuid4())
        p = Decimal(str(self.price))
        if side == "bid":
            funds = Decimal(krw)
            vol = (funds / p).quantize(Decimal("0.00000001"))
        else:
            vol = volume
            funds = (vol * p).quantize(Decimal("0.01"))
        fee = (funds * Decimal("0.0005")).quantize(Decimal("0.01"))
        o = {"uuid": u, "identifier": identifier, "state": "cancel" if side == "bid" else "done", "executed_volume": str(vol),
             "paid_fee": str(fee), "trades": [{"funds": str(funds), "volume": str(vol), "price": str(p)}]}
        self.orders[u] = o
        self.by_ident[identifier] = u
        return o

    async def _create(self, identifier: str, side: str, krw=None, volume=None) -> dict:
        self.create_calls += 1
        if identifier in self.by_ident:
            raise UpbitAPIError(400, "validation_error", "duplicate identifier")
        b = self.behavior
        if b == "definitive":
            raise UpbitAPIError(400, "insufficient_funds_bid", "잔고 부족")
        if b == "timeout_lost":
            self.behavior = "ok"
            raise OrderOutcomeUnknown("timeout")
        o = self._accept(identifier, side, krw, volume)
        if b == "timeout_accepted":
            self.behavior = "ok"
            raise OrderOutcomeUnknown("timeout")
        return {"uuid": o["uuid"], "state": "wait"}

    async def create_market_buy(self, *, market: str, krw_amount: int, identifier: str) -> dict:
        return await self._create(identifier, "bid", krw=krw_amount)

    async def create_market_sell(self, *, market: str, volume: Decimal, identifier: str) -> dict:
        return await self._create(identifier, "ask", volume=volume)

    async def get_order(self, *, uuid: str | None = None, identifier: str | None = None) -> dict:
        if identifier is not None:
            uuid = self.by_ident.get(identifier)
        if uuid is None or uuid not in self.orders:
            raise UpbitNotFound(404, "order_not_found", "없음")
        return self.orders[uuid]


async def no_sleep(_s: float) -> None:
    return None


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(datetime(2026, 12, 7, 10, 0, tzinfo=KST))


@pytest.fixture
def mono() -> Mono:
    return Mono()


@pytest.fixture
def state(mono: Mono) -> MarketState:
    s = MarketState(mono=mono)
    s.update(100_000_000.0, "ws")
    return s


@pytest.fixture
def ledger(tmp_path, clock) -> Ledger:
    return Ledger(tmp_path / "ledger.db", clock)


@pytest.fixture
def notifier() -> RecordingNotifier:
    return RecordingNotifier()


@pytest.fixture
def upbit() -> FakeUpbit:
    return FakeUpbit()


@pytest.fixture
def guard(ledger, state, clock, notifier, upbit, tmp_path) -> RiskGuard:
    return RiskGuard(cfg=RiskConfig(), market="KRW-BTC", ledger=ledger, state=state, clock=clock, notifier=notifier,
                     upbit=upbit, kill_file=tmp_path / "KILL")


@pytest.fixture
def executor(ledger, guard, state, clock, notifier, upbit) -> Executor:
    return Executor(market="KRW-BTC", ledger=ledger, guard=guard, state=state, clock=clock, notifier=notifier,
                    upbit=upbit, sleep=no_sleep)


def base_cfg(**over) -> AppConfig:
    raw = {"telegram": {"enabled": False}, "firebase": {"enabled": False}}
    raw.update(over)
    return AppConfig.model_validate(raw)


def candle(ts: datetime, o: float, h: float, low: float, c: float) -> Candle:
    return Candle(ts.astimezone(timezone.utc), o, h, low, c, 1.0)


def make_hourly(closes: list[float], start: datetime) -> list[Candle]:
    out = []
    prev = closes[0]
    for i, c in enumerate(closes):
        o = prev
        out.append(candle(start + timedelta(hours=i), o, max(o, c) * 1.002, min(o, c) * 0.998, c))
        prev = c
    return out
