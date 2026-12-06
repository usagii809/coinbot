"""설정 · 인증 · REST 클라이언트 · 원장 회계."""

from __future__ import annotations

import hashlib
from decimal import Decimal
from urllib.parse import unquote, urlencode

import httpx
import jwt
import pytest
import respx
from pydantic import SecretStr, ValidationError

from btcbot.ledger.db import Fill
from btcbot.upbit.auth import make_token
from btcbot.upbit.client import UpbitClient
from btcbot.upbit.errors import OrderOutcomeUnknown, UpbitBanned
from btcbot.upbit.ratelimit import RateLimiter, parse_remaining_req

from .conftest import base_cfg


# ---------------------------------------------------------------- 설정
def test_default_config_is_valid_and_paper_only():
    cfg = base_cfg()
    assert cfg.live_enabled is False
    assert [sid for sid, _ in cfg.strategy_items()] == ["combo", "trend4h", "channel", "ma", "breakout"]


def test_live_total_over_cap_rejected():
    with pytest.raises(ValidationError, match="max_total_live_krw"):
        base_cfg(live_enabled=True, strategies={"combo": {"live_krw": 200_000}, "trend4h": {"live_krw": 200_000}})


def test_combo_live_too_small_rejected():
    with pytest.raises(ValidationError):
        base_cfg(strategies={"combo": {"live_krw": 10_000}})


def test_old_strategy_keys_rejected():
    with pytest.raises(ValidationError):  # 예전 config.yaml(trend · grid)은 바꿔야 한다
        base_cfg(strategies={"grid": {"levels": 5}})


def test_unknown_key_rejected():
    with pytest.raises(ValidationError):
        base_cfg(strategies={"breakout": {"kk": 0.5}})


def test_ema_order_validated():
    with pytest.raises(ValidationError, match="ema_fast"):
        base_cfg(strategies={"trend": {"ema_fast": 60, "ema_slow": 20}})


# ---------------------------------------------------------------- 인증
def test_jwt_query_hash_matches_upbit_spec():
    params = {"market": "KRW-BTC", "side": "bid", "ord_type": "price", "price": "10000", "identifier": "x-1"}
    tok = make_token(SecretStr("ak"), SecretStr("sk"), params)
    payload = jwt.decode(tok, "sk", algorithms=["HS256"])
    expected = hashlib.sha512(unquote(urlencode(list(params.items()), doseq=True)).encode()).hexdigest()
    assert payload["access_key"] == "ak"
    assert payload["query_hash"] == expected
    assert payload["query_hash_alg"] == "SHA512"


def test_remaining_req_parse():
    rr = parse_remaining_req("group=default; min=1800; sec=29")
    assert rr is not None and rr.group == "default" and rr.per_sec == 29


# ---------------------------------------------------------------- REST
def _client() -> UpbitClient:
    return UpbitClient(base_url="https://api.upbit.com", access_key=SecretStr("ak"), secret_key=SecretStr("sk"),
                       limiter=RateLimiter({"quotation": 1000, "exchange": 1000, "order": 1000}))


@respx.mock
async def test_get_retries_after_429(monkeypatch):
    monkeypatch.setattr("btcbot.upbit.client.asyncio.sleep", _instant)
    route = respx.get("https://api.upbit.com/v1/ticker").mock(
        side_effect=[httpx.Response(429, json={"error": {"name": "too_many", "message": "x"}}),
                     httpx.Response(200, json=[{"market": "KRW-BTC", "trade_price": 1.0}])]
    )
    c = _client()
    assert await c.get_price("KRW-BTC") == 1.0
    assert route.call_count == 2
    await c.aclose()


@respx.mock
async def test_418_raises_banned_without_retry():
    route = respx.get("https://api.upbit.com/v1/accounts").mock(return_value=httpx.Response(418, json={"error": {"name": "banned", "message": "x"}}))
    c = _client()
    with pytest.raises(UpbitBanned):
        await c.get_accounts()
    assert route.call_count == 1
    await c.aclose()


@respx.mock
async def test_order_timeout_is_unknown_not_retried():
    route = respx.post("https://api.upbit.com/v1/orders").mock(side_effect=httpx.ReadTimeout("t"))
    c = _client()
    with pytest.raises(OrderOutcomeUnknown):
        await c.create_market_buy(market="KRW-BTC", krw_amount=10000, identifier="i1")
    assert route.call_count == 1
    await c.aclose()


@respx.mock
async def test_order_5xx_is_unknown():
    respx.post("https://api.upbit.com/v1/orders").mock(return_value=httpx.Response(502))
    c = _client()
    with pytest.raises(OrderOutcomeUnknown):
        await c.create_market_sell(market="KRW-BTC", volume=Decimal("0.001"), identifier="i2")
    await c.aclose()


async def _instant(_s):
    return None


# ---------------------------------------------------------------- 원장
def test_buy_then_sell_accounting(ledger):
    ledger.ensure_book("trend", "paper", 1_000_000, 100.0)
    ledger.insert_pending_order(identifier="b1", book_id="trend:paper", side="bid", krw_amount=Decimal("500000"), volume=None, reason="t")
    ledger.apply_fill("b1", Fill(Decimal("5000"), Decimal("500000"), Decimal("250")), "u1")
    b = ledger.get_book("trend:paper")
    assert b.cash == Decimal("499750") and b.btc == Decimal("5000") and b.cost == Decimal("500250")

    ledger.insert_pending_order(identifier="s1", book_id="trend:paper", side="ask", krw_amount=None, volume=Decimal("2500"), reason="t")
    o = ledger.apply_fill("s1", Fill(Decimal("2500"), Decimal("300000"), Decimal("150")), "u2")
    # 원가 절반 250125 제거, 손익 = 300000 - 150 - 250125
    assert o.realized_pnl == Decimal("49725")
    b = ledger.get_book("trend:paper")
    assert b.btc == Decimal("2500") and b.cost == Decimal("250125") and b.realized == Decimal("49725")
    assert ledger.sell_stats("trend:paper") == (1, 1)


def test_apply_fill_twice_is_noop(ledger):
    ledger.ensure_book("grid", "paper", 1_000_000, 100.0)
    ledger.insert_pending_order(identifier="b1", book_id="grid:paper", side="bid", krw_amount=Decimal("100000"), volume=None, reason="t")
    f = Fill(Decimal("1000"), Decimal("100000"), Decimal("50"))
    ledger.apply_fill("b1", f, "u")
    ledger.apply_fill("b1", f, "u")
    assert ledger.get_book("grid:paper").btc == Decimal("1000")


def test_allocation_change_keeps_nav(ledger):
    ledger.ensure_book("breakout", "live", 100_000, 100.0)
    ledger.insert_pending_order(identifier="b1", book_id="breakout:live", side="bid", krw_amount=Decimal("50000"), volume=None, reason="t")
    ledger.apply_fill("b1", Fill(Decimal("500"), Decimal("50000"), Decimal("0")), "u")
    nav_before = ledger.get_book("breakout:live").nav(120.0)  # 가격 20% 상승 → NAV 1.1
    assert nav_before == Decimal("1.1")
    b = ledger.ensure_book("breakout", "live", 200_000, 120.0)  # 10만원 추가 입금
    assert b.nav(120.0).quantize(Decimal("0.000001")) == Decimal("1.100000")
    assert b.cash == Decimal("150000")


def test_allocation_cut_below_cash_refused(ledger):
    ledger.ensure_book("breakout", "live", 100_000, 100.0)
    ledger.insert_pending_order(identifier="b1", book_id="breakout:live", side="bid", krw_amount=Decimal("90000"), volume=None, reason="t")
    ledger.apply_fill("b1", Fill(Decimal("900"), Decimal("90000"), Decimal("0")), "u")
    with pytest.raises(ValueError, match="현금이 부족"):
        ledger.ensure_book("breakout", "live", 50_000, 100.0)
