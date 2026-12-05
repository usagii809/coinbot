"""매매 엔진: 전략 신호(목표 비중)를 장부별 주문으로 바꾼다.

매 틱(기본 10초)마다
  1) 전략마다 evaluate() → 목표 비중 (0~1, None이면 판단 보류)
  2) 그 전략의 장부(모의, 실전)마다 목표 비중과 현재 비중의 차이를 계산
  3) 차이가 '최소 주문금액'과 '장부 평가금 × rebalance_min_pct' 둘 다 넘을 때만 주문
     (목표 0%로 전량 정리할 때는 비율 기준 없이 판다)

한 전략이 오류를 내도 다른 전략은 계속 돈다.
"""

from __future__ import annotations

from decimal import ROUND_DOWN, Decimal

import structlog

from ..clock import Clock
from ..config import UPBIT_FEE_RATE, UPBIT_MIN_ORDER_KRW, AppConfig
from ..ledger.db import Book, Ledger
from ..market.data import CandleCache
from ..market.state import MarketState
from ..risk.guard import RiskGuard
from ..strategies.base import Signal, Strategy
from .executor import Executor

log = structlog.get_logger(__name__)

FEE = Decimal(str(UPBIT_FEE_RATE))
MIN_ORDER = Decimal(UPBIT_MIN_ORDER_KRW)


def state_key(sid: str) -> str:
    return f"strategy_state:{sid}"


class Engine:
    def __init__(
        self,
        *,
        cfg: AppConfig,
        strategies: list[Strategy],
        ledger: Ledger,
        executor: Executor,
        guard: RiskGuard,
        state: MarketState,
        candles: CandleCache,
        clock: Clock,
    ) -> None:
        self.cfg = cfg
        self.strategies = strategies
        self.ledger = ledger
        self.executor = executor
        self.guard = guard
        self.state = state
        self.candles = candles
        self.clock = clock
        self.signals: dict[str, Signal] = {}
        self._rebalance_pct = {sid: Decimal(str(sc.rebalance_min_pct)) for sid, sc in cfg.strategy_items()}

    def book_ids(self, sid: str) -> list[str]:
        sc = dict(self.cfg.strategy_items())[sid]
        ids = [f"{sid}:paper"]
        if self.cfg.live_enabled and sc.live_krw > 0:
            ids.append(f"{sid}:live")
        return ids

    def ensure_books(self) -> None:
        price = self.state.last_price
        for sid, sc in self.cfg.strategy_items():
            if not sc.enabled:
                continue
            self.ledger.ensure_book(sid, "paper", sc.paper_krw, price)
            if self.cfg.live_enabled and sc.live_krw > 0:
                self.ledger.ensure_book(sid, "live", sc.live_krw, price)

    async def tick(self) -> None:
        price = self.state.last_price
        if price is None:
            return
        md = self.candles.market_data(self.clock.now_utc(), price)
        if md is None:
            return
        for strat in self.strategies:
            st = self.ledger.kv_get_json(state_key(strat.id))
            try:
                sig = strat.evaluate(md, st)
            except Exception as e:  # noqa: BLE001
                log.exception("strategy_error", strategy=strat.id, error=str(e))
                continue
            self.ledger.kv_set_json(state_key(strat.id), st)
            prev = self.signals.get(strat.id)
            if prev is None or prev.exposure != sig.exposure or prev.state != sig.state:
                log.info("signal", strategy=strat.id, exposure=sig.exposure, state=sig.state, reason=sig.reason)
            self.signals[strat.id] = sig
            for bid in self.book_ids(strat.id):
                book = self.ledger.get_book(bid)
                if book is None:
                    continue
                if book.mode == "live":
                    if self.guard.halted:
                        continue  # 실전 중지 중: 주문 시도 자체를 하지 않는다 (불필요한 잔고 조회 · 알림 방지)
                    await self.guard.check_daily_loss(book, price)
                    book = self.ledger.get_book(bid) or book
                try:
                    await self.rebalance(book, sig, price)
                except Exception as e:  # noqa: BLE001
                    log.exception("rebalance_error", book=bid, error=str(e))

    async def rebalance(self, book: Book, sig: Signal, price: float) -> None:
        if sig.exposure is None:
            return
        p = Decimal(str(price))
        equity = book.equity(p)
        if equity <= 0:
            return
        cur_val = book.btc * p
        target_val = equity * Decimal(str(sig.exposure))
        diff = target_val - cur_val
        threshold = max(MIN_ORDER * Decimal("1.01"), equity * self._rebalance_pct[book.strategy] / 100)
        reason = f"{sig.state}: {sig.reason}"

        if sig.exposure == 0:
            if book.btc > 0 and cur_val >= MIN_ORDER:
                await self.executor.submit(book_id=book.id, side="ask", volume=book.btc, reason=reason)
            return
        if abs(diff) < threshold:
            return
        if diff > 0:
            max_krw = (book.cash / (1 + FEE)).quantize(Decimal("1"), rounding=ROUND_DOWN)
            krw = min(diff, max_krw)
            if krw >= MIN_ORDER:
                await self.executor.submit(book_id=book.id, side="bid", krw=krw, reason=reason)
        else:
            volume = min(-diff / p, book.btc)
            if volume * p >= MIN_ORDER:
                await self.executor.submit(book_id=book.id, side="ask", volume=volume, reason=reason)
