"""실행기 · 리스크 가드 · 엔진 리밸런스."""

from __future__ import annotations

from decimal import Decimal

from btcbot.execution.engine import Engine
from btcbot.ledger.db import Fill
from btcbot.strategies.base import Signal

from .conftest import base_cfg


def _live_book(ledger, alloc=200_000, sid="trend4h"):
    return ledger.ensure_book(sid, "live", alloc, 100_000_000.0)


# ---------------------------------------------------------------- 모의
async def test_paper_buy_and_sell(ledger, executor):
    ledger.ensure_book("trend4h", "paper", 1_000_000, 100_000_000.0)
    r = await executor.submit(book_id="trend4h:paper", side="bid", krw=Decimal("500000"), reason="t")
    assert r.ok
    b = ledger.get_book("trend4h:paper")
    assert b.btc == Decimal("0.005")
    r = await executor.submit(book_id="trend4h:paper", side="ask", volume=b.btc, reason="t")
    assert r.ok
    assert ledger.get_book("trend4h:paper").btc == 0


async def test_paper_keeps_running_while_live_halted(ledger, executor, guard):
    ledger.ensure_book("trend4h", "paper", 1_000_000, 100_000_000.0)
    await guard.halt("test", auto=False)
    r = await executor.submit(book_id="trend4h:paper", side="bid", krw=Decimal("100000"), reason="t")
    assert r.ok


# ---------------------------------------------------------------- 실전: 정상 · 장애
async def test_live_buy_normal(ledger, executor, upbit):
    _live_book(ledger)
    r = await executor.submit(book_id="trend4h:live", side="bid", krw=Decimal("100000"), reason="t")
    assert r.ok and r.order.status == "FILLED"
    assert upbit.create_calls == 1
    b = ledger.get_book("trend4h:live")
    assert b.btc == Decimal("0.001") and b.cash == Decimal("200000") - Decimal("100000") - Decimal("50")


async def test_live_timeout_but_accepted_does_not_double_order(ledger, executor, upbit):
    _live_book(ledger)
    upbit.behavior = "timeout_accepted"
    r = await executor.submit(book_id="trend4h:live", side="bid", krw=Decimal("100000"), reason="t")
    assert r.ok and r.order.status == "FILLED"
    assert upbit.create_calls == 1  # 조회로 찾았으므로 재전송 없음
    assert len(upbit.orders) == 1


async def test_live_timeout_lost_resends_once_with_same_identifier(ledger, executor, upbit):
    _live_book(ledger)
    upbit.behavior = "timeout_lost"
    r = await executor.submit(book_id="trend4h:live", side="bid", krw=Decimal("100000"), reason="t")
    assert r.ok
    assert upbit.create_calls == 2
    assert len(upbit.orders) == 1
    assert list(upbit.by_ident) == [r.order.identifier]


async def test_live_definitive_error_fails_without_resend(ledger, executor, upbit, notifier):
    _live_book(ledger)
    upbit.behavior = "definitive"
    r = await executor.submit(book_id="trend4h:live", side="bid", krw=Decimal("100000"), reason="t")
    assert not r.ok and r.order.status == "FAILED"
    assert upbit.create_calls == 1
    assert ledger.get_book("trend4h:live").btc == 0
    assert any("주문 실패" in t for t in notifier.texts())


async def test_open_order_blocks_new_order(ledger, executor, upbit):
    _live_book(ledger)
    ledger.insert_pending_order(identifier="stuck", book_id="trend4h:live", side="bid", krw_amount=Decimal("10000"), volume=None, reason="t")
    r = await executor.submit(book_id="trend4h:live", side="bid", krw=Decimal("10000"), reason="t")
    assert not r.ok and "미확정" in r.message
    assert upbit.create_calls == 0


async def test_reconcile_on_startup_finds_accepted_order(ledger, executor, upbit):
    _live_book(ledger)
    ledger.insert_pending_order(identifier="crash-1", book_id="trend4h:live", side="bid", krw_amount=Decimal("50000"), volume=None, reason="t")
    upbit._accept("crash-1", "bid", 50000, None)  # 봇이 죽기 직전에 거래소엔 들어갔던 주문
    await executor.reconcile_open_orders()
    assert ledger.get_order("crash-1").status == "FILLED"
    assert upbit.create_calls == 0


# ---------------------------------------------------------------- 리스크 가드
async def test_cannot_sell_more_than_book_even_if_account_has_more(ledger, executor, upbit):
    """일일 모으기로 쌓인 BTC(계정 1 BTC)가 있어도 봇은 장부 수량만 판다."""
    _live_book(ledger)
    r = await executor.submit(book_id="trend4h:live", side="ask", volume=Decimal("0.5"), reason="t")
    assert not r.ok and "장부 보유량" in r.message
    assert upbit.create_calls == 0


async def test_buy_limited_to_book_cash(ledger, executor, upbit):
    _live_book(ledger, alloc=100_000)
    r = await executor.submit(book_id="trend4h:live", side="bid", krw=Decimal("100000"), reason="t")
    assert not r.ok and "장부 현금 부족" in r.message


async def test_halt_blocks_live_orders(ledger, executor, guard, upbit):
    _live_book(ledger)
    await guard.halt("수동", auto=False)
    r = await executor.submit(book_id="trend4h:live", side="bid", krw=Decimal("10000"), reason="t")
    assert not r.ok and "중지" in r.message
    guard.resume()
    r = await executor.submit(book_id="trend4h:live", side="bid", krw=Decimal("10000"), reason="t")
    assert r.ok


async def test_kill_file_blocks(ledger, executor, guard, upbit):
    _live_book(ledger)
    guard.kill_file.write_text("x")
    r = await executor.submit(book_id="trend4h:live", side="bid", krw=Decimal("10000"), reason="t")
    assert not r.ok and "킬 파일" in r.message


async def test_stale_price_blocks(ledger, executor, mono):
    _live_book(ledger)
    mono.t += 120
    r = await executor.submit(book_id="trend4h:live", side="bid", krw=Decimal("10000"), reason="t")
    assert not r.ok and "낡았" in r.message


async def test_price_deviation_blocks(ledger, executor, upbit):
    _live_book(ledger)
    upbit.price = 103_000_000.0
    r = await executor.submit(book_id="trend4h:live", side="bid", krw=Decimal("10000"), reason="t")
    assert not r.ok and "불일치" in r.message


async def test_three_api_errors_auto_halt(ledger, executor, guard, upbit):
    _live_book(ledger, alloc=300_000)
    for _ in range(3):
        upbit.behavior = "definitive"
        await executor.submit(book_id="trend4h:live", side="bid", krw=Decimal("10000"), reason="t")
    assert guard.halted


async def test_daily_loss_halts_buys_but_allows_sells(ledger, executor, guard, clock, state, upbit):
    b = _live_book(ledger)
    ledger.insert_pending_order(identifier="b0", book_id="trend4h:live", side="bid", krw_amount=Decimal("150000"), volume=None, reason="t")
    ledger.apply_fill("b0", Fill(Decimal("0.0015"), Decimal("150000"), Decimal("0")), "u")
    ledger.add_equity_point("trend4h:live", clock.local_day_start_utc(), Decimal("1"), Decimal("200000"), 100_000_000.0)
    state.update(90_000_000.0, "ws")  # 15만원어치가 10% 하락 → 장부 -7.5%
    upbit.price = 90_000_000.0
    await guard.check_daily_loss(ledger.get_book("trend4h:live"), 90_000_000.0)
    b = ledger.get_book("trend4h:live")
    assert guard.buy_halted(b)
    r = await executor.submit(book_id="trend4h:live", side="bid", krw=Decimal("10000"), reason="t")
    assert not r.ok and "손실 한도" in r.message
    r = await executor.submit(book_id="trend4h:live", side="ask", volume=b.btc, reason="t")
    assert r.ok


# ---------------------------------------------------------------- 엔진 리밸런스
def _engine(ledger, executor, guard, state, clock):
    cfg = base_cfg()
    return Engine(cfg=cfg, strategies=[], ledger=ledger, executor=executor, guard=guard, state=state, candles=None, clock=clock)  # type: ignore[arg-type]


async def test_rebalance_full_buy_then_full_sell(ledger, executor, guard, state, clock):
    eng = _engine(ledger, executor, guard, state, clock)
    ledger.ensure_book("trend4h", "paper", 1_000_000, 100_000_000.0)
    await eng.rebalance(ledger.get_book("trend4h:paper"), Signal(1.0, "보유", "x"), 100_000_000.0)
    b = ledger.get_book("trend4h:paper")
    assert b.btc > 0 and b.cash < 1000
    await eng.rebalance(b, Signal(0.0, "대기", "x"), 100_000_000.0)
    assert ledger.get_book("trend4h:paper").btc == 0


async def test_rebalance_none_holds_and_small_diff_skips(ledger, executor, guard, state, clock):
    eng = _engine(ledger, executor, guard, state, clock)
    ledger.ensure_book("channel", "paper", 1_000_000, 100_000_000.0)
    await eng.rebalance(ledger.get_book("channel:paper"), Signal(0.4, "보유", "x"), 100_000_000.0)
    b = ledger.get_book("channel:paper")
    v = b.btc
    await eng.rebalance(b, Signal(None, "데이터 대기", "x"), 100_000_000.0)
    await eng.rebalance(ledger.get_book("channel:paper"), Signal(0.41, "보유", "x"), 100_000_000.0)  # 1%p 차이 < 2%
    assert ledger.get_book("channel:paper").btc == v


async def test_repeated_rejection_notifies_once(ledger, executor, notifier, upbit):
    _live_book(ledger, alloc=100_000)
    for _ in range(5):
        await executor.submit(book_id="trend4h:live", side="bid", krw=Decimal("100000"), reason="t")
    assert sum("주문 거부" in t for t in notifier.texts()) == 1
