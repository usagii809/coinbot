"""앱에 보여줄 문서 만들기 + 주기적으로 올리기.

Firestore 문서 구조 (앱 `app/src/lib/types.ts`와 맞춘다)
  bot/status              봇 상태 (30초마다)
  strategies/{id}         전략별 신호 · 지표 · 장부 성과 (60초마다)
  equity/{id}_{mode}      수익 곡선: 최근 48시간 5분 간격 + 120일 1시간 간격 (5분마다)
  trades/{identifier}     체결 한 건 (체결 때마다)
  market/now              시장 지표 (60초마다)
  backtest/latest         백테스트 결과 (하루 한 번)
  control/state           앱 → 봇: 긴급 중지 요청 (봇이 15초마다 읽음)

하루 쓰기 양은 약 1만 건으로 Firestore 무료 한도(하루 2만)의 절반 정도.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

from ..clock import Clock
from ..config import AppConfig
from ..ledger.db import Book, Ledger, OrderRow
from ..perf.metrics import downsample_hourly, max_drawdown, period_returns, window_stats
from ..strategies.base import Signal, Strategy


def signal_view(sig: Signal | None, price: float | None) -> dict[str, Any] | None:
    if sig is None:
        return None
    d = sig.to_dict()
    for t in d["triggers"]:
        t["distancePct"] = (t["price"] / price - 1) * 100 if price else None
    return d


def book_view(ledger: Ledger, book: Book, price: float, clock: Clock, live_active: bool) -> dict[str, Any]:
    p = Decimal(str(price))
    eq = book.equity(p)
    nav = book.nav(p)
    pts3 = ledger.equity_points(book.id)
    pts = [(t, n) for t, n, _ in pts3]
    rets = period_returns(pts, nav, clock.now_utc(), clock.local_day_start_utc())
    windows = window_stats(pts3, nav, clock.now_utc(), ledger.price_points(book.id), price)
    navs = [n for _, n in pts] + [nav]
    sells, wins = ledger.sell_stats(book.id)
    unreal = (book.btc * p - book.cost) if book.btc > 0 else Decimal("0")
    return {
        "id": book.id,
        "mode": book.mode,
        "allocation": book.allocation,
        "equity": eq,
        "cash": book.cash,
        "btc": book.btc,
        "avgCost": book.avg_cost,
        "unrealizedPnl": unreal,
        "realizedPnl": book.realized,
        "fees": book.fees,
        "nav": nav,
        "exposurePct": float(book.btc * p / eq * 100) if eq > 0 else 0.0,
        "returns": rets,
        "windows": windows,
        "startedAt": pts3[0][0].isoformat() if pts3 else None,
        "mddPct": max_drawdown(navs),
        "trades": ledger.count_filled(book.id),
        "sells": sells,
        "winRatePct": (wins / sells * 100) if sells else None,
        "buyHaltedUntil": book.buy_halted_until,
        "liveActive": live_active,
    }


def strategy_doc(cfg: AppConfig, strat: Strategy, sig: Signal | None, ledger: Ledger, price: float, clock: Clock, live_enabled: bool) -> dict[str, Any]:
    sc = dict(cfg.strategy_items())[strat.id]
    books: dict[str, Any] = {"paper": None, "live": None}
    for mode in ("paper", "live"):
        b = ledger.get_book(f"{strat.id}:{mode}")
        if b is not None:
            books[mode] = book_view(ledger, b, price, clock, live_active=(mode == "live" and live_enabled and sc.live_krw > 0))
    params = sc.model_dump(exclude={"enabled", "paper_krw", "live_krw"})
    if strat.id == "combo":  # 종합은 두 하위 전략의 설정을 그대로 쓴다
        drop = {"enabled", "paper_krw", "live_krw", "rebalance_min_pct"}
        params.update({f"추세_{k}": v for k, v in cfg.strategies.trend4h.model_dump(exclude=drop).items()})
        params.update({f"채널_{k}": v for k, v in cfg.strategies.channel.model_dump(exclude=drop).items()})
    return {
        "id": strat.id,
        "name": strat.name,
        "description": strat.description,
        "params": params,
        "signal": signal_view(sig, price),
        "books": books,
        "updatedAt": clock.now_utc(),
    }


def equity_doc(ledger: Ledger, book_id: str, clock: Clock) -> dict[str, Any]:
    now = clock.now_utc()
    recent = ledger.equity_points(book_id, since=now - timedelta(hours=48))
    hourly = downsample_hourly(ledger.equity_points(book_id, since=now - timedelta(days=120)))

    def pack(pts):
        return {"t": [t.isoformat() for t, _, _ in pts], "nav": [round(float(n), 6) for _, n, _ in pts], "eq": [round(float(e)) for _, _, e in pts]}

    return {"bookId": book_id, "updatedAt": now, "recent": pack(recent), "hourly": pack(hourly)}


def trade_doc(o: OrderRow) -> dict[str, Any]:
    sid, mode = o.book_id.split(":")
    return {
        "identifier": o.identifier,
        "strategy": sid,
        "mode": mode,
        "side": "buy" if o.side == "bid" else "sell",
        "volume": o.executed_volume,
        "price": o.avg_price,
        "funds": o.executed_funds,
        "fee": o.paid_fee,
        "pnl": o.realized_pnl,
        "reason": o.reason,
        "ts": o.updated_at,
    }
