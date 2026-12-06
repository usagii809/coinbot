"""주문 실행기 — 봇에서 유일하게 거래소에 주문을 넣는 곳.

흐름
  submit(book_id, side, krw | volume, reason)
    1) 이 장부에 결과 미확정 주문이 있으면 새 주문을 내지 않는다
    2) 리스크 가드 검사 (모의: 시세 신선도만 / 실전: 전체)
    3) 고유 identifier를 만들어 원장에 PENDING으로 선기록
    4) 모의: 현재가로 가상 체결 / 실전: 시장가 주문
    5) 실전 응답이 불확실하면 identifier로 조회해 실제 상태를 확인 (_resolve_by_identifier)
    6) 체결을 주문 · 장부에 한 트랜잭션으로 반영하고 알림

중복 주문 방지는 두 겹이다.
- 로컬: identifier는 주문 의도마다 한 번 만들어 DB에 먼저 저장. 재전송도 같은 identifier를 쓴다.
- 거래소: 업비트는 같은 identifier의 두 번째 주문을 받지 않는다.
  → 응답이 끊겨 같은 identifier로 다시 보내도, 첫 주문이 들어갔다면 두 번째는 거부된다.
  (identifier 고유성은 업비트 문서 기준. 실주문 전에 최신 문서로 확인할 것)

주문은 asyncio.Lock으로 한 번에 하나씩만 처리한다.
"""

from __future__ import annotations

import asyncio
import secrets
from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal

import structlog

from ..clock import Clock
from ..config import UPBIT_FEE_RATE
from ..ledger.db import Book, Fill, Ledger, OrderRow
from ..market.state import MarketState
from ..notify.base import Notifier
from ..risk.guard import RiskGuard
from ..upbit.client import UpbitClient
from ..upbit.errors import (
    OrderOutcomeUnknown,
    UpbitAPIError,
    UpbitBanned,
    UpbitError,
    UpbitNotFound,
    UpbitRateLimited,
    is_definitive_order_error,
)

log = structlog.get_logger(__name__)

FEE = Decimal(str(UPBIT_FEE_RATE))
SAT = Decimal("0.00000001")
TRACK_TIMEOUT_SECONDS = 20.0
TRACK_POLL_SECONDS = 1.0
RECONCILE_WAIT_SECONDS = 3.0
FINAL_STATES = {"done", "cancel"}
REJECT_NOTIFY_SECONDS = 30 * 60

STRATEGY_NAMES = {"combo": "종합", "trend4h": "추세 4시간봉", "channel": "돌파 채널", "ma": "50일 평균", "breakout": "변동성 돌파"}


@dataclass(frozen=True)
class SubmitResult:
    ok: bool
    order: OrderRow | None
    message: str


def book_label(book_id: str) -> str:
    sid, mode = book_id.split(":")
    return f"{STRATEGY_NAMES.get(sid, sid)} {'실전' if mode == 'live' else '모의'}"


class Executor:
    def __init__(
        self,
        *,
        market: str,
        ledger: Ledger,
        guard: RiskGuard,
        state: MarketState,
        clock: Clock,
        notifier: Notifier,
        upbit: UpbitClient | None,
        on_fill=None,
        sleep=asyncio.sleep,
    ) -> None:
        self.market = market
        self.ledger = ledger
        self.guard = guard
        self.state = state
        self.clock = clock
        self.notifier = notifier
        self.upbit = upbit
        self._on_fill = on_fill  # 체결 콜백 (Firestore에 매매 기록 올리기 등)
        self._sleep = sleep
        self._lock = asyncio.Lock()
        # 같은 장부 · 같은 사유의 거부는 엔진이 10초마다 다시 시도하므로, 알림 · 기록은 30분에 한 번만
        self._last_reject: dict[tuple[str, str, str], float] = {}

    def _new_identifier(self, book_id: str, side: str) -> str:
        # 시각 + 무작위 6자리: 같은 밀리초에 두 주문이 생겨도 겹치지 않게
        ms = int(self.clock.now_utc().timestamp() * 1000)
        return f"cb-{book_id.replace(':', '-')}-{side}-{ms}-{secrets.token_hex(3)}"

    # ------------------------------------------------------------------ 공개 API
    async def submit(
        self, *, book_id: str, side: str, reason: str, krw: Decimal | None = None, volume: Decimal | None = None
    ) -> SubmitResult:
        if (side == "bid") != (krw is not None) or (side == "ask") != (volume is not None):
            raise ValueError("매수는 krw, 매도는 volume만 지정")
        async with self._lock:
            if self.ledger.open_orders(book_id):
                return SubmitResult(False, None, "결과 미확정 주문이 있어 대기")
            book = self.ledger.get_book(book_id)
            assert book is not None
            if side == "bid":
                krw = krw.quantize(Decimal("1"), rounding=ROUND_DOWN)  # type: ignore[union-attr]
            else:
                volume = volume.quantize(SAT, rounding=ROUND_DOWN)  # type: ignore[union-attr]

            if book.mode == "paper":
                decision = self.guard.check_paper()
            else:
                decision = await self.guard.check_live(book, side, krw=krw, volume=volume)
            if not decision.allowed:
                key = (book_id, side, decision.reason.split(" (")[0])
                now = self.clock.now_utc().timestamp()
                if now - self._last_reject.get(key, 0.0) >= REJECT_NOTIFY_SECONDS:
                    self._last_reject[key] = now
                    self.ledger.event("order_rejected", book=book_id, side=side, krw=krw, volume=volume, reason=decision.reason)
                    log.info("order_rejected", book=book_id, side=side, reason=decision.reason)
                    if book.mode == "live":
                        await self.notifier.send(f"[주문 거부] {book_label(book_id)} {'매수' if side == 'bid' else '매도'}\n사유: {decision.reason}")
                return SubmitResult(False, None, decision.reason)

            identifier = self._new_identifier(book_id, side)
            order = self.ledger.insert_pending_order(identifier=identifier, book_id=book_id, side=side, krw_amount=krw, volume=volume, reason=reason)
            log.info("order_pending", identifier=identifier, book=book_id, side=side, krw=str(krw), volume=str(volume))
            if book.mode == "paper":
                return await self._paper_fill(order, book)
            return await self._live_submit(order)

    async def reconcile_open_orders(self) -> None:
        """기동 시: 결과가 확정되지 않은 주문을 거래소 기록과 맞춘다. 새 주문은 넣지 않는다."""
        for o in self.ledger.open_orders():
            log.info("reconcile_open_order", identifier=o.identifier, status=o.status)
            if o.book_id.endswith(":paper"):
                self.ledger.update_order(o.identifier, status="FAILED", error="재시작 시 미완료 (모의)")
                continue
            if self.upbit is None:
                continue  # 실전 키 없이 기동: 미확정 주문은 그대로 두고 새 실전 주문도 막힌다
            async with self._lock:
                await self._resolve_by_identifier(o, allow_resend=False)

    # ------------------------------------------------------------------ paper
    async def _paper_fill(self, order: OrderRow, book: Book) -> SubmitResult:
        price = Decimal(str(self.state.last_price))
        if order.side == "bid":
            funds = min(order.krw_amount, (book.cash / (1 + FEE)).quantize(Decimal("1"), rounding=ROUND_DOWN))  # type: ignore[type-var]
            volume = (funds / price).quantize(SAT, rounding=ROUND_DOWN)
        else:
            volume = min(order.volume, book.btc)  # type: ignore[type-var]
            funds = (volume * price).quantize(Decimal("0.01"))
        if volume <= 0 or funds <= 0:
            self.ledger.update_order(order.identifier, status="FAILED", error="모의 체결 수량 0")
            return SubmitResult(False, self.ledger.get_order(order.identifier), "모의 체결 수량 0")
        fee = (funds * FEE).quantize(Decimal("0.01"))
        filled = self.ledger.apply_fill(order.identifier, Fill(volume, funds, fee), f"paper-{order.identifier}")
        await self._after_fill(filled)
        return SubmitResult(True, filled, "모의 체결")

    # ------------------------------------------------------------------ live
    async def _send(self, order: OrderRow) -> dict:
        assert self.upbit is not None
        if order.side == "bid":
            return await self.upbit.create_market_buy(market=self.market, krw_amount=int(order.krw_amount), identifier=order.identifier)  # type: ignore[arg-type]
        return await self.upbit.create_market_sell(market=self.market, volume=order.volume, identifier=order.identifier)  # type: ignore[arg-type]

    async def _live_submit(self, order: OrderRow) -> SubmitResult:
        try:
            resp = await self._send(order)
        except UpbitBanned as e:
            await self.guard.halt(f"업비트 418 (IP 일시 차단): {e.message}", auto=True)
            return await self._after_error(order, e, definitive=False)
        except UpbitRateLimited as e:
            await self.guard.record_api_error(f"429 {e.name}")
            return await self._after_error(order, e, definitive=False)
        except UpbitAPIError as e:
            await self.guard.record_api_error(f"{e.status} {e.name}")
            return await self._after_error(order, e, definitive=is_definitive_order_error(e))
        except OrderOutcomeUnknown as e:
            await self.guard.record_api_error(str(e))
            return await self._after_error(order, e, definitive=False)

        self.guard.record_api_success()
        uuid = str(resp.get("uuid", ""))
        self.ledger.update_order(order.identifier, status="SUBMITTED", exchange_uuid=uuid)
        log.info("order_submitted", identifier=order.identifier, uuid=uuid)
        return await self._track(order.identifier, uuid)

    async def _after_error(self, order: OrderRow, err: Exception, *, definitive: bool) -> SubmitResult:
        """주문 요청 실패. 확정 거부라도 한 번은 identifier로 조회해 실제로 없는지 확인한다.

        (예: 응답이 끊겨 같은 identifier로 재전송했는데 '중복' 오류가 온 경우, 첫 주문은 실제로 들어가 있다.)
        """
        self.ledger.update_order(order.identifier, status="UNKNOWN", error=f"{type(err).__name__}: {err}")
        return await self._resolve_by_identifier(order, allow_resend=not definitive, definitive_error=err if definitive else None)

    async def _resolve_by_identifier(
        self, order: OrderRow, *, allow_resend: bool, definitive_error: Exception | None = None
    ) -> SubmitResult:
        assert self.upbit is not None
        await self._sleep(RECONCILE_WAIT_SECONDS)
        try:
            remote = await self.upbit.get_order(identifier=order.identifier)
        except UpbitNotFound:
            remote = None
        except UpbitError as e:
            msg = f"주문 결과 확인 불가 ({order.identifier}): {type(e).__name__}"
            await self.guard.halt(msg, auto=True)
            return SubmitResult(False, self.ledger.get_order(order.identifier), msg)

        if remote is not None:
            uuid = str(remote.get("uuid", ""))
            self.ledger.update_order(order.identifier, status="SUBMITTED", exchange_uuid=uuid, error=None)
            log.info("order_found_by_identifier", identifier=order.identifier, uuid=uuid)
            if remote.get("state") in FINAL_STATES:
                return await self._apply_remote(order.identifier, remote)
            return await self._track(order.identifier, uuid)

        if definitive_error is not None or not allow_resend:
            reason = str(definitive_error) if definitive_error else "거래소에 주문 기록 없음"
            self.ledger.update_order(order.identifier, status="FAILED", error=reason)
            await self.notifier.send(f"[주문 실패] {book_label(order.book_id)}\n사유: {reason}")
            return SubmitResult(False, self.ledger.get_order(order.identifier), reason)

        log.warning("order_resend_same_identifier", identifier=order.identifier)
        self.ledger.event("order_resend", identifier=order.identifier)
        try:
            resp = await self._send(order)
        except (UpbitAPIError, OrderOutcomeUnknown) as e:
            if isinstance(e, UpbitBanned):
                await self.guard.halt(f"업비트 418 (IP 일시 차단): {e.message}", auto=True)
            self.ledger.update_order(order.identifier, status="UNKNOWN", error=f"재전송 실패 {type(e).__name__}: {e}")
            return await self._resolve_by_identifier(order, allow_resend=False)
        self.guard.record_api_success()
        uuid = str(resp.get("uuid", ""))
        self.ledger.update_order(order.identifier, status="SUBMITTED", exchange_uuid=uuid, error=None)
        return await self._track(order.identifier, uuid)

    async def _track(self, identifier: str, uuid: str) -> SubmitResult:
        assert self.upbit is not None
        waited = 0.0
        while waited < TRACK_TIMEOUT_SECONDS:
            try:
                remote = await self.upbit.get_order(uuid=uuid)
                if remote.get("state") in FINAL_STATES:
                    return await self._apply_remote(identifier, remote)
            except UpbitError as e:
                log.warning("order_track_error", identifier=identifier, error=str(e))
            await self._sleep(TRACK_POLL_SECONDS)
            waited += TRACK_POLL_SECONDS
        msg = f"주문 {identifier}이 {int(TRACK_TIMEOUT_SECONDS)}초 안에 확정되지 않았습니다. 업비트 앱에서 확인해 주세요."
        await self.notifier.send(f"[확인 필요] {msg}")
        return SubmitResult(False, self.ledger.get_order(identifier), msg)

    async def _apply_remote(self, identifier: str, remote: dict) -> SubmitResult:
        volume = Decimal(str(remote.get("executed_volume") or "0"))
        fee = Decimal(str(remote.get("paid_fee") or "0"))
        funds = sum((Decimal(str(t.get("funds", "0"))) for t in remote.get("trades") or []), Decimal("0"))
        if funds == 0 and remote.get("executed_funds") is not None:
            funds = Decimal(str(remote["executed_funds"]))
        # 업비트 시장가 매수는 잔여 금액 때문에 state가 'cancel'로 끝나는 경우가 흔하다. 체결 수량 > 0이면 정상.
        if volume > 0 and funds > 0:
            filled = self.ledger.apply_fill(identifier, Fill(volume, funds, fee), str(remote.get("uuid") or "") or None)
            await self._after_fill(filled)
            return SubmitResult(True, filled, "체결")
        self.ledger.update_order(identifier, status="FAILED", error=f"체결 수량 0 (state={remote.get('state')})")
        await self.notifier.send(f"[주문 실패] {identifier}: 체결되지 않고 종료됨")
        return SubmitResult(False, self.ledger.get_order(identifier), "미체결 종료")

    # ------------------------------------------------------------------ 알림
    async def _after_fill(self, o: OrderRow) -> None:
        log.info("order_filled", identifier=o.identifier, side=o.side, volume=str(o.executed_volume), avg=str(o.avg_price), pnl=str(o.realized_pnl))
        if self._on_fill is not None:
            try:
                await self._on_fill(o)
            except Exception as e:  # noqa: BLE001 - 알림 실패가 매매를 막지 않게
                log.warning("on_fill_callback_failed", error=str(e))
        if o.book_id.endswith(":live"):
            side = "매수" if o.side == "bid" else "매도"
            pnl = f" · 손익 {o.realized_pnl:+,.0f}원" if o.realized_pnl is not None else ""
            await self.notifier.send(
                f"[체결] {book_label(o.book_id)} {side}\n{o.executed_volume} BTC · {o.avg_price:,.0f}원 · {o.executed_funds:,.0f}원{pnl}"
            )
