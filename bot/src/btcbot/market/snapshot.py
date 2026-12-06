"""시장 지표 한 묶음 (앱의 '시장' 카드용). 매매 판단에는 쓰지 않는다.

- 24시간 변동률 · 고가 · 저가: 업비트 ticker
- 김치 프리미엄: 업비트 BTC 원화가 / (바이낸스 BTCUSDT × 업비트 USDT 원화가) − 1
  테더(USDT) 원화가를 환율로 쓰므로, 테더 자체에 프리미엄이 붙으면 실제 김프보다 낮게 나온다.
- 펀딩비: 바이낸스 BTCUSDT 무기한 선물의 최근 펀딩비 (8시간 기준)
- RSI(14): 업비트 1시간봉
하나가 실패해도 나머지는 채운다 (실패한 칸은 None).
"""

from __future__ import annotations

from typing import Any

import structlog

from ..strategies.indicators import rsi
from ..upbit.client import UpbitClient
from .data import CandleCache
from .feeds import BinancePublic

log = structlog.get_logger(__name__)


async def build_market_snapshot(*, upbit: UpbitClient, binance: BinancePublic | None, candles: CandleCache, market: str, usdt_market: str) -> dict[str, Any]:
    out: dict[str, Any] = {
        "price": None, "change24hPct": None, "high24h": None, "low24h": None,
        "kimpPct": None, "usdtKrw": None, "binanceUsd": None, "fundingPct": None, "rsi14h": None,
        "ma20": None, "ma50": None, "ma100": None, "rsi14d": None,
    }
    try:
        rows = {r["market"]: r for r in await upbit.get_ticker([market, usdt_market])}
        t = rows.get(market)
        if t:
            out["price"] = float(t["trade_price"])
            out["change24hPct"] = float(t.get("signed_change_rate", 0)) * 100
            out["high24h"] = float(t.get("high_price", 0)) or None
            out["low24h"] = float(t.get("low_price", 0)) or None
        u = rows.get(usdt_market)
        if u:
            out["usdtKrw"] = float(u["trade_price"])
    except Exception as e:  # noqa: BLE001
        log.warning("snapshot_upbit_failed", error=type(e).__name__)

    if binance is not None:
        out["binanceUsd"] = await binance.spot_price()
        fr = await binance.funding_rate()
        out["fundingPct"] = fr * 100 if fr is not None else None
    if out["price"] and out["binanceUsd"] and out["usdtKrw"]:
        out["kimpPct"] = (out["price"] / (out["binanceUsd"] * out["usdtKrw"]) - 1) * 100

    closes = [c.close for c in candles.hourly]
    out["rsi14h"] = rsi(closes, 14) if len(closes) > 15 else None
    days = [d.close for d in candles.daily[:-1]]  # 어제까지 확정
    for n in (20, 50, 100):
        out[f"ma{n}"] = sum(days[-n:]) / n if len(days) >= n else None
    out["rsi14d"] = rsi(days, 14) if len(days) > 15 else None
    return out
