"""전략 · 지표 · 성과 계산 · 백테스트."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from btcbot.backtest.engine import run_backtest
from btcbot.config import GridConfig, TrendFollowingConfig, VolatilityBreakoutConfig
from btcbot.market.candles import MarketData, aggregate_daily
from btcbot.perf.metrics import max_drawdown, period_returns
from btcbot.strategies.breakout import VolatilityBreakout
from btcbot.strategies.grid import Grid
from btcbot.strategies.indicators import atr, ema, rsi, sma
from btcbot.strategies.trend import TrendFollowing

from .conftest import base_cfg, candle, make_hourly

UTC = timezone.utc


def _days(n: int, close: float = 100.0, start: datetime | None = None):
    start = start or datetime(2026, 11, 1, tzinfo=UTC)
    return [candle(start + timedelta(days=i), close, close * 1.05, close * 0.95, close) for i in range(n)]


# ---------------------------------------------------------------- 지표
def test_indicators_basic():
    assert sma([1, 2, 3, 4], 2) == 3.5
    assert sma([1], 2) is None
    assert ema([1.0] * 30, 10) == 1.0
    assert rsi([float(i) for i in range(30)]) == 100.0
    hs = make_hourly([100.0] * 20, datetime(2026, 1, 1, tzinfo=UTC))
    a = atr(hs, 14)
    assert a is not None and a > 0


# ---------------------------------------------------------------- 변동성 돌파
def test_breakout_enters_on_target_and_exits_next_session():
    s = VolatilityBreakout(VolatilityBreakoutConfig(k=0.5, ma_filter_days=0))
    days = _days(3)  # 전날 변동폭 = 105 - 95 = 10 → 기준 = 100 + 5 = 105
    st: dict = {}
    now = days[-1].ts + timedelta(hours=2)
    sig = s.evaluate(MarketData(now, 104.0, [], days), st)
    assert sig.exposure == 0 and sig.triggers[0].price == 105.0
    sig = s.evaluate(MarketData(now, 105.5, [], days), st)
    assert sig.exposure == 1.0 and sig.state == "보유"
    sig = s.evaluate(MarketData(now, 101.0, [], days), st)  # 같은 날 다시 빠져도 보유
    assert sig.exposure == 1.0
    nxt = days + [candle(days[-1].ts + timedelta(days=1), 101, 101, 101, 101)]
    sig = s.evaluate(MarketData(now + timedelta(days=1), 101.0, [], nxt), st)
    assert sig.exposure == 0.0  # 새 세션 → 매도


def test_breakout_filter_blocks_in_downtrend():
    s = VolatilityBreakout(VolatilityBreakoutConfig(k=0.5, ma_filter_days=3))
    days = _days(3, 120.0) + _days(2, 100.0, datetime(2026, 11, 4, tzinfo=UTC))
    sig = s.evaluate(MarketData(days[-1].ts, 200.0, [], days), {})
    assert sig.exposure == 0 and sig.state == "필터로 쉼"


# ---------------------------------------------------------------- 추세 추종
def test_trend_enters_uptrend_and_trailing_stop_exits():
    cfg = TrendFollowingConfig(ema_fast=5, ema_slow=10, atr_period=5, atr_mult=2.0)
    s = TrendFollowing(cfg)
    closes = [100 + i for i in range(30)]
    hs = make_hourly(closes, datetime(2026, 1, 1, tzinfo=UTC))
    st: dict = {}
    sig = s.evaluate(MarketData(hs[-1].ts, 130.0, hs, []), st)
    assert sig.exposure == 1.0
    stop = next(i.value for i in sig.indicators if i.key == "stop")
    sig = s.evaluate(MarketData(hs[-1].ts, stop - 1, hs, []), st)
    assert sig.exposure == 0.0 and sig.state == "손절 후 대기"
    sig = s.evaluate(MarketData(hs[-1].ts, 129.0, hs, []), st)  # 손절 당시 최고가 아래 → 재진입 안 함
    assert sig.exposure == 0.0
    sig = s.evaluate(MarketData(hs[-1].ts, 131.0, hs, []), st)  # 최고가 돌파 → 재진입
    assert sig.exposure == 1.0


def test_trend_waits_without_data():
    s = TrendFollowing(TrendFollowingConfig())
    sig = s.evaluate(MarketData(datetime.now(UTC), 1.0, [], []), {})
    assert sig.exposure is None


# ---------------------------------------------------------------- 그리드
def test_grid_levels_hysteresis_and_break():
    g = Grid(GridConfig(ma_days=5, width_pct=10, levels=5, break_pct=3))
    days = _days(6, 100.0)  # 평균 100 → 구간 90~110, 한 칸 4
    st: dict = {}
    md = lambda p: MarketData(days[-1].ts, p, [], days)  # noqa: E731
    assert g.evaluate(md(111.0), st).exposure == 0.0
    assert g.evaluate(md(101.0), st).exposure == 0.4  # floor((110-101)/4)=2
    assert g.evaluate(md(98.5), st).exposure == 0.4  # 경계 98 근처 흔들림(히스테리시스) → 그대로
    assert g.evaluate(md(97.0), st).exposure == 0.6  # 98 − 0.8 아래 → 다음 칸
    assert g.evaluate(md(98.5), st).exposure == 0.6  # 되돌아와도 98 + 0.8 안이면 유지
    sig = g.evaluate(md(87.0), st)  # 90 × 0.97 = 87.3 아래 → 전량 정리
    assert sig.exposure == 0.0 and sig.state == "구간 이탈로 쉼"
    assert g.evaluate(md(89.0), st).exposure == 0.0  # 아직 구간 밖
    assert g.evaluate(md(91.0), st).exposure > 0  # 구간 복귀


# ---------------------------------------------------------------- 성과
def test_period_returns_and_mdd():
    t0 = datetime(2026, 11, 1, tzinfo=UTC)
    pts = [(t0 + timedelta(days=i), Decimal(str(v))) for i, v in enumerate([1.0, 1.1, 0.99, 1.2])]
    now = t0 + timedelta(days=3, hours=1)
    r = period_returns(pts, Decimal("1.2"), now, t0 + timedelta(days=3))
    assert math.isclose(r["all"], 20.0)
    assert math.isclose(r["today"], 0.0)
    assert math.isclose(max_drawdown([1.0, 1.1, 0.99, 1.2]), -10.0)


def test_aggregate_daily_sessions():
    hs = make_hourly([float(i) for i in range(1, 49)], datetime(2026, 1, 1, tzinfo=UTC))
    d = aggregate_daily(hs)
    assert len(d) == 2 and d[0].close == 24.0 and d[1].open == 24.0


# ---------------------------------------------------------------- 백테스트
def test_backtest_runs_on_synthetic_data():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    closes = [100_000_000 * (1 + 0.2 * math.sin(i / 90)) + i * 2000 for i in range(24 * 120)]
    hs = make_hourly(closes, start)
    res = run_backtest(base_cfg(), hs, start + timedelta(days=60))
    ids = {r["id"] for r in res["results"]}
    assert ids == {"breakout", "trend", "grid"}
    for r in res["results"]:
        assert r["trades"] > 0
        assert r["mddPct"] <= 0
        assert len(r["curve"]["t"]) == len(r["curve"]["nav"]) > 50
    assert res["buyHold"]["returnPct"] is not None


def test_backtest_yearly_and_thin_curve():
    start = datetime(2024, 1, 1, tzinfo=UTC)
    closes = [100_000_000 * (1 + 0.3 * math.sin(i / 400)) for i in range(24 * 900)]
    hs = make_hourly(closes, start)
    res = run_backtest(base_cfg(), hs, start + timedelta(days=60))
    r = res["results"][0]
    assert set(r["yearly"]) == {"2024", "2025", "2026"}
    assert len(r["curve"]["nav"]) <= 800
    assert set(res["buyHold"]["yearly"]) == {"2024", "2025", "2026"}


def test_trend_reentry_resets_after_trend_break():
    """손절 뒤 고점을 못 넘어도, 추세가 한 번 꺾였다 살아나면 다시 들어간다."""
    cfg = TrendFollowingConfig(ema_fast=5, ema_slow=10, atr_period=5, atr_mult=2.0)
    s = TrendFollowing(cfg)
    st: dict = {"in_pos": False, "reentry_above": 10_000.0}  # 도달 못 할 고점
    down = make_hourly([200 - i for i in range(30)], datetime(2026, 1, 1, tzinfo=UTC))
    assert s.evaluate(MarketData(down[-1].ts, 170.0, down, []), st).exposure == 0.0
    assert "reentry_above" not in st  # 하락 추세에서 초기화
    up = make_hourly([100 + i for i in range(30)], datetime(2026, 1, 3, tzinfo=UTC))
    assert s.evaluate(MarketData(up[-1].ts, 130.0, up, []), st).exposure == 1.0
