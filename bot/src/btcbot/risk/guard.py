"""리스크 가드와 킬스위치.

실전(live) 주문은 모두 check_live()를 통과해야 나간다. 모의(paper) 주문은 시세 신선도만 본다.

실전 검사 항목 (가장 싼 검사부터)
1. 킬스위치 (DB 플래그, /data/KILL 파일, 앱의 긴급 중지)  → 매수 · 매도 모두 막음
2. 장부의 매수 정지 (그날 손실 한도 도달)               → 매수만 막음 (손절 매도는 허용)
3. 최소 주문금액 5,000원
4. 장부 한도: 매수는 장부 현금 안에서만, 매도는 장부가 산 수량까지만
   → 업비트 계정에 일일 모으기로 쌓인 BTC가 있어도 봇은 자기 장부 수량 이상 팔 수 없다
5. 시간당 주문 수 (실전 전체)
6. 시세 신선도와 REST 현재가 괴리
7. 거래소 잔고: 매수는 원화 잔고, 매도는 BTC 잔고

킬스위치는 새 주문만 막는다. 보유 BTC를 자동으로 팔지 않는다.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import structlog

from ..clock import Clock, to_iso
from ..config import UPBIT_FEE_RATE, UPBIT_MIN_ORDER_KRW, RiskConfig
from ..ledger.db import Book, Ledger
from ..market.state import MarketState
from ..notify.base import Notifier
from ..upbit.client import UpbitClient

log = structlog.get_logger(__name__)

KV_HALT = "halt"


@dataclass(frozen=True)
class RiskDecision:
    allowed: bool
    reason: str = ""


class RiskGuard:
    def __init__(
        self,
        *,
        cfg: RiskConfig,
        market: str,
        ledger: Ledger,
        state: MarketState,
        clock: Clock,
        notifier: Notifier,
        upbit: UpbitClient | None,
        kill_file: Path,
    ) -> None:
        self.cfg = cfg
        self.market = market
        self.ledger = ledger
        self.state = state
        self.clock = clock
        self.notifier = notifier
        self.upbit = upbit
        self.kill_file = kill_file
        self._consecutive_errors = 0

    # ------------------------------------------------------------------ 킬스위치
    def halt_reason(self) -> str | None:
        if self.kill_file.exists():
            return f"킬 파일 존재 ({self.kill_file})"
        raw = self.ledger.kv_get(KV_HALT)
        if raw:
            return json.loads(raw).get("reason", "중단됨")
        return None

    def halt_info(self) -> dict | None:
        if self.kill_file.exists():
            return {"reason": f"킬 파일 존재 ({self.kill_file})", "auto": False, "at": None}
        raw = self.ledger.kv_get(KV_HALT)
        return json.loads(raw) if raw else None

    @property
    def halted(self) -> bool:
        return self.halt_reason() is not None

    async def halt(self, reason: str, *, auto: bool, source: str = "bot") -> None:
        if self.ledger.kv_get(KV_HALT):
            return
        info = {"reason": reason, "auto": auto, "source": source, "at": to_iso(self.clock.now_utc())}
        self.ledger.kv_set(KV_HALT, json.dumps(info, ensure_ascii=False))
        self.ledger.event("halt", **info)
        log.error("live_trading_halted", reason=reason, auto=auto, source=source)
        prefix = "[자동 중지]" if auto else "[중지]"
        await self.notifier.send(
            f"{prefix} 실전 주문을 멈췄습니다 (모의는 계속).\n사유: {reason}\n"
            "보유 BTC는 그대로입니다. 원인을 확인한 뒤 재개하세요 (서버: docker compose run --rm bot --resume / 텔레그램: /resume)."
        )

    def resume(self) -> None:
        self.ledger.kv_delete(KV_HALT)
        self._consecutive_errors = 0
        self.ledger.event("resume")
        log.info("live_trading_resumed")

    # ------------------------------------------------------------------ 오류 집계
    async def record_api_error(self, detail: str) -> None:
        if self._consecutive_errors >= self.cfg.max_consecutive_errors and not self.ledger.kv_get(KV_HALT):
            self._consecutive_errors = 0  # 서버 명령(--resume)으로 재개된 뒤: 오류 횟수를 새로 센다
        self._consecutive_errors += 1
        log.warning("order_api_error", count=self._consecutive_errors, detail=detail)
        if self._consecutive_errors >= self.cfg.max_consecutive_errors:
            await self.halt(f"주문 API 연속 오류 {self._consecutive_errors}회 (마지막: {detail})", auto=True)

    def record_api_success(self) -> None:
        self._consecutive_errors = 0

    # ------------------------------------------------------------------ 하루 손실 한도
    def _next_local_midnight_utc(self) -> datetime:
        return self.clock.local_day_start_utc() + timedelta(days=1)

    def buy_halted(self, book: Book) -> bool:
        if not book.buy_halted_until:
            return False
        return datetime.fromisoformat(book.buy_halted_until) > self.clock.now_utc()

    async def check_daily_loss(self, book: Book, price: float) -> None:
        """실전 장부가 오늘(KST) 시작 대비 한도 이상 잃었으면 오늘 남은 시간 매수를 막는다."""
        if book.mode != "live" or self.buy_halted(book):
            return
        pts = self.ledger.equity_points(book.id, since=self.clock.local_day_start_utc())
        if not pts:
            return
        start_nav = pts[0][1]
        now_nav = book.nav(price)
        change = (now_nav / start_nav - 1) * 100
        if change <= -Decimal(str(self.cfg.daily_loss_limit_pct)):
            until = self._next_local_midnight_utc()
            self.ledger.set_buy_halt(book.id, to_iso(until))
            self.ledger.event("daily_loss_halt", book=book.id, change_pct=f"{change:.2f}")
            await self.notifier.send(
                f"[매수 정지] {book.id} 오늘 {change:.2f}% (한도 -{self.cfg.daily_loss_limit_pct}%).\n"
                "자정까지 새 매수를 막습니다. 매도(손절)는 계속 가능합니다."
            )

    # ------------------------------------------------------------------ 검사
    def check_paper(self) -> RiskDecision:
        age = self.state.age_seconds()
        if self.state.last_price is None or age is None or age > self.cfg.max_price_staleness_seconds:
            return RiskDecision(False, "시세가 낡았거나 없음")
        return RiskDecision(True)

    async def check_live(self, book: Book, side: str, *, krw: Decimal | None = None, volume: Decimal | None = None) -> RiskDecision:
        c = self.cfg
        reason = self.halt_reason()
        if reason:
            return RiskDecision(False, f"실전 중지 상태: {reason}")

        price = self.state.last_price
        age = self.state.age_seconds()
        if price is None or age is None or age > c.max_price_staleness_seconds:
            return RiskDecision(False, f"시세가 낡았거나 없음 (마지막 수신 {age if age is None else round(age)}초 전)")

        if side == "bid":
            assert krw is not None
            if self.buy_halted(book):
                return RiskDecision(False, "오늘 손실 한도 도달로 매수 정지 중")
            if krw < UPBIT_MIN_ORDER_KRW:
                return RiskDecision(False, f"최소 주문금액 {UPBIT_MIN_ORDER_KRW:,}원 미만")
            need = krw * (1 + Decimal(str(UPBIT_FEE_RATE)))
            if need > book.cash:
                return RiskDecision(False, f"장부 현금 부족 (현금 {book.cash:,.0f}원, 필요 {need:,.0f}원)")
        else:
            assert volume is not None
            if volume <= 0:
                return RiskDecision(False, "매도 수량 0")
            if volume > book.btc:
                return RiskDecision(False, f"장부 보유량({book.btc} BTC)보다 많이 팔 수 없음")
            if volume * Decimal(str(price)) < UPBIT_MIN_ORDER_KRW:
                return RiskDecision(False, f"매도 금액이 최소 주문금액 {UPBIT_MIN_ORDER_KRW:,}원 미만")

        hour_ago = self.clock.now_utc() - timedelta(hours=1)
        if self.ledger.count_live_orders_since(hour_ago) >= c.max_orders_per_hour:
            return RiskDecision(False, f"실전 시간당 주문 수 {c.max_orders_per_hour}건 도달")

        assert self.upbit is not None
        try:
            rest_price = await self.upbit.get_price(self.market)
        except Exception as e:  # noqa: BLE001
            return RiskDecision(False, f"현재가 확인 실패: {type(e).__name__}")
        dev = abs(rest_price / price - 1) * 100
        if dev > c.max_ws_rest_deviation_pct:
            return RiskDecision(False, f"시세 불일치 {dev:.2f}% (수신 {price:,.0f} / 현재 {rest_price:,.0f})")

        try:
            if side == "bid":
                bal = await self.upbit.get_balance("KRW")
                need = krw * Decimal("1.001")  # type: ignore[operator]
                if bal < need:
                    return RiskDecision(False, f"업비트 원화 잔고 부족 (보유 {bal:,.0f}원, 필요 {need:,.0f}원)")
            else:
                bal = await self.upbit.get_balance(self.market.split("-")[1])
                if bal < volume:  # type: ignore[operator]
                    return RiskDecision(False, f"업비트 BTC 주문 가능 잔고 부족 (보유 {bal}, 필요 {volume})")
        except Exception as e:  # noqa: BLE001
            return RiskDecision(False, f"잔고 확인 실패: {type(e).__name__}")

        return RiskDecision(True)
