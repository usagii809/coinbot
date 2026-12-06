"""전략 · 지표 · 성과 계산 · 백테스트."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from btcbot.backtest.engine import run_backtest
from btcbot.config import ChannelConfig, MaFilterConfig, Trend4hConfig, VolatilityBreakoutConfig
from btcbot.market.candles import MarketData, aggregate_bars, aggregate_daily
from btcbot.perf.metrics import max_drawdown, period_returns, window_stats
from btcbot.perf.regime import block_bootstrap, forward_by_regime, regime_series
from btcbot.strategies.breakout import VolatilityBreakout
from btcbot.strategies.channel import Channel
from btcbot.strategies.combo import Combo
from btcbot.strategies.indicators import atr, ema, rsi, sma
from btcbot.strategies.ma import MaFilter
from btcbot.strategies.trend4h import Trend4h

from .conftest import base_cfg, candle, make_hourly

UTC = timezone.utc


def _days(n: int, close: float = 100.0, start: datetime | None = None, rng: float = 0.05):
    start = start or datetime(2026, 1, 1, tzinfo=UTC)
    return [candle(start + timedelta(days=i), close, close * (1 + rng), close * (1 - rng), close) for i in range(n)]


def _bars4h(closes, start=datetime(2026, 1, 1, tzinfo=UTC)):
    return [candle(start + timedelta(hours=4 * i), c, c * 1.002, c * 0.998, c) for i, c in enumerate(closes)]


# ---------------------------------------------------------------- 지표 · 묶기
def test_indicators_basic():
    assert sma([1, 2, 3, 4], 2) == 3.5
    assert sma([1], 2) is None
    assert ema([1.0] * 30, 10) == 1.0
    assert rsi([float(i) for i in range(30)]) == 100.0
    hs = make_hourly([100.0] * 20, datetime(2026, 1, 1, tzinfo=UTC))
    assert atr(hs, 14) > 0


def test_aggregate_bars_4h_drops_unfinished():
    hs = make_hourly([float(i) for i in range(1, 11)], datetime(2026, 1, 1, tzinfo=UTC))  # 00~09시
    bars = aggregate_bars(hs, 4, now=datetime(2026, 1, 1, 10, tzinfo=UTC))
    assert [b.ts.hour for b in bars] == [0, 4]  # 08시 봉은 아직 진행 중
    assert bars[0].close == 4.0 and bars[1].open == 4.0


def test_aggregate_daily_sessions():
    hs = make_hourly([float(i) for i in range(1, 49)], datetime(2026, 1, 1, tzinfo=UTC))
    d = aggregate_daily(hs)
    assert len(d) == 2 and d[0].close == 24.0 and d[1].open == 24.0


# ---------------------------------------------------------------- 추세 4시간봉
def _trend_md(closes4h, price=None, days=None):
    bars = _bars4h(closes4h)
    days = days if days is not None else _days(130, 50.0)  # 어제 종가(50)가 100일 평균(50)과 같으면 필터 막힘 → 기본은 상승
    return MarketData(bars[-1].ts + timedelta(hours=4), price or closes4h[-1], [], days, bars)


def test_trend4h_enters_and_stops_on_bar_close_only():
    cfg = Trend4hConfig(ema_fast=5, ema_slow=10, atr_period=5, atr_mult=2.0, regime_days=0)
    s = Trend4h(cfg)
    up = [100 + i for i in range(40)]
    st: dict = {}
    sig = s.evaluate(_trend_md(up), st)
    assert sig.exposure == 1.0 and st["highest"] == 139
    stop = next(i.value for i in sig.indicators if i.key == "stop")
    # 실시간 가격이 손절선 아래로 내려가도, 4시간봉 종가가 그대로면 팔지 않는다
    assert s.evaluate(_trend_md(up, price=stop - 10), st).exposure == 1.0
    # 다음 4시간봉 종가가 손절선 아래로 마감하면 판다
    down = up + [stop - 15]  # 큰 하락은 ATR도 키우므로 넉넉히 아래로
    sig = s.evaluate(_trend_md(down), st)
    assert sig.exposure == 0.0 and sig.state == "손절 후 대기" and st["reentry"] == 139
    # 같은 봉에서 여러 번 평가해도 상태가 그대로 (10초마다 확인해도 안전)
    assert s.evaluate(_trend_md(down), st).exposure == 0.0


def test_trend4h_regime_filter_blocks():
    cfg = Trend4hConfig(ema_fast=5, ema_slow=10, atr_period=5, regime_days=100)
    falling_days = [candle(datetime(2025, 9, 1, tzinfo=UTC) + timedelta(days=i), 200 - i, 201 - i, 199 - i, 200 - i) for i in range(130)]
    sig = Trend4h(cfg).evaluate(_trend_md([100 + i for i in range(40)], days=falling_days), {})
    assert sig.exposure == 0.0 and sig.state == "필터로 쉼"


def test_trend4h_waits_without_data():
    sig = Trend4h(Trend4hConfig()).evaluate(MarketData(datetime.now(UTC), 1.0, [], [], []), {})
    assert sig.exposure is None


# ---------------------------------------------------------------- 채널 · 평균 · 종합
def test_channel_breakout_and_exit():
    days = _days(25, 100.0) + [candle(datetime(2026, 2, 1, tzinfo=UTC), 100, 100, 100, 100)]  # 오늘(진행 중)
    s, st = Channel(ChannelConfig()), {}
    assert s.evaluate(MarketData(days[-1].ts, 104.0, [], days), st).exposure == 0.0  # 20일 최고가 105 아래
    assert s.evaluate(MarketData(days[-1].ts, 106.0, [], days), st).exposure == 1.0
    assert s.evaluate(MarketData(days[-1].ts, 96.0, [], days), st).exposure == 1.0  # 10일 최저가 95 위 → 유지
    assert s.evaluate(MarketData(days[-1].ts, 94.0, [], days), st).exposure == 0.0


def test_ma_filter_uses_yesterday_close():
    days = _days(60, 100.0) + [candle(datetime(2026, 3, 2, tzinfo=UTC), 120, 120, 120, 120), candle(datetime(2026, 3, 3, tzinfo=UTC), 1, 1, 1, 1)]
    sig = MaFilter(MaFilterConfig(days=50)).evaluate(MarketData(days[-1].ts, 1.0, [], days), {})
    assert sig.exposure == 1.0  # 오늘 가격(1원)이 아니라 어제 종가(120)로 판단


def test_combo_averages_halves():
    combo = Combo(Trend4hConfig(ema_fast=5, ema_slow=10, atr_period=5, regime_days=0), ChannelConfig())
    days = _days(130, 100.0) + [candle(datetime(2026, 6, 1, tzinfo=UTC), 100, 100, 100, 100)]
    bars = _bars4h([100 + i for i in range(40)])
    md = MarketData(bars[-1].ts + timedelta(hours=4), 104.0, [], days, bars)
    st: dict = {}
    sig = combo.evaluate(md, st)
    assert sig.exposure == 0.5 and sig.state == "절반 보유"  # 추세 보유 + 채널 대기
    md2 = MarketData(md.now, 106.0, [], days, bars)
    assert combo.evaluate(md2, st).exposure == 1.0
    assert set(st) == {"trend", "channel"}


def test_breakout_k07_enters_and_exits_next_session():
    s = VolatilityBreakout(VolatilityBreakoutConfig(ma_filter_days=0))
    days = _days(3, rng=0.05)  # 변동폭 10 → 기준 100 + 7 = 107
    st: dict = {}
    now = days[-1].ts + timedelta(hours=2)
    assert s.evaluate(MarketData(now, 106.0, [], days), st).exposure == 0
    assert s.evaluate(MarketData(now, 107.5, [], days), st).exposure == 1.0
    nxt = days + [candle(days[-1].ts + timedelta(days=1), 101, 101, 101, 101)]
    assert s.evaluate(MarketData(now + timedelta(days=1), 101.0, [], nxt), st).exposure == 0.0


# ---------------------------------------------------------------- 성과 · 국면
def test_period_returns_and_mdd():
    t0 = datetime(2026, 11, 1, tzinfo=UTC)
    pts = [(t0 + timedelta(days=i), Decimal(str(v))) for i, v in enumerate([1.0, 1.1, 0.99, 1.2])]
    r = period_returns(pts, Decimal("1.2"), t0 + timedelta(days=3, hours=1), t0 + timedelta(days=3))
    assert math.isclose(r["all"], 20.0) and math.isclose(r["today"], 0.0)
    assert math.isclose(max_drawdown([1.0, 1.1, 0.99, 1.2]), -10.0)


def test_window_stats_amounts_and_partial():
    t0 = datetime(2026, 1, 1, tzinfo=UTC)
    pts = [(t0 + timedelta(days=i), Decimal("1") + Decimal(i) / 100, Decimal(1_000_000) * (1 + Decimal(i) / 100)) for i in range(40)]
    now = t0 + timedelta(days=39)
    w = window_stats(pts, Decimal("1.39"), now)
    assert w["d1"]["full"] and math.isclose(w["d1"]["pct"], (1.39 / 1.38 - 1) * 100)
    assert math.isclose(w["d1"]["krw"], 10_000, rel_tol=1e-6)
    assert w["m1"]["full"] and not w["m3"]["full"] and w["m3"]["since"].startswith("2026-01-01")
    assert math.isclose(w["y1"]["pct"], 39.0) and w["y1"]["holdPct"] is None
    prices = [(t, 100.0 + i) for i, (t, _, _) in enumerate(pts)]
    w2 = window_stats(pts, Decimal("1.39"), now, prices, 139.0)
    assert math.isclose(w2["y1"]["holdPct"], 39.0) and math.isclose(w2["d1"]["holdPct"], (139 / 138 - 1) * 100)


def test_regime_and_bootstrap_helpers():
    up = [100 * 1.01 ** i for i in range(200)]
    down = [100 * 0.99 ** i for i in range(200)]
    assert regime_series(up)[-1] == "상승" and regime_series(down)[-1] == "하락" and regime_series(up)[0] is None
    b = block_bootstrap([0.001] * 400, 30)
    assert b["lossProb"] == 0 and b["median"] > 0
    f = forward_by_regime(regime_series(up), up, 30)
    assert f["상승"]["posPct"] == 100


# ---------------------------------------------------------------- 백테스트
def test_backtest_new_strategies_recent_yearly_insights():
    start = datetime(2024, 1, 1, tzinfo=UTC)
    closes = [100_000_000 * (1 + 0.3 * math.sin(i / 400)) * (1 + 0.02 * math.sin(i / 7)) for i in range(24 * 500)]
    hs = make_hourly(closes, start)
    res = run_backtest(base_cfg(), hs, start + timedelta(days=110))
    ids = {r["id"] for r in res["results"]}
    assert ids == {"combo", "trend4h", "channel", "ma", "breakout"}
    by = {r["id"]: r for r in res["results"]}
    assert by["trend4h"]["trades"] > 0 and by["channel"]["trades"] > 0
    assert set(by["combo"]["recent"]) == {"d1", "w1", "m1", "m3", "m6", "y1"}
    assert by["combo"]["recent"]["y1"] is not None
    assert "2025" in by["combo"]["yearly"]
    ins = res["insights"]
    assert ins["mainStrategy"] == "combo" and ins["regimeNow"] in ("상승", "횡보", "하락")
    assert set(ins["outlook"]) == {"m1", "m3", "y1"} and "lossProb" in ins["outlook"]["y1"]["strategy"]
    assert res["buyHold"]["recent"]["m1"] is not None
