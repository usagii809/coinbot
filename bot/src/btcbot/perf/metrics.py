"""성과 계산 (순수 함수).

수익률은 기준가(NAV) 비율로 계산한다: 기간 수익률 = 지금 NAV / 기간 시작 NAV − 1.
기간 시작 시점의 NAV는 '그 시각 이전의 마지막 기록'을 쓰고, 장부가 그보다 젊으면 첫 기록을 쓴다.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta
from decimal import Decimal


def nav_at(points: Sequence[tuple[datetime, Decimal]], at: datetime) -> Decimal | None:
    base = None
    for ts, nav in points:
        if ts <= at:
            base = nav
        else:
            break
    if base is None and points:
        base = points[0][1]
    return base


def pct(a: Decimal | None, b: Decimal | None) -> float | None:
    if a is None or b is None or b == 0:
        return None
    return float((a / b - 1) * 100)


def period_returns(
    points: Sequence[tuple[datetime, Decimal]], now_nav: Decimal, now: datetime, local_day_start: datetime
) -> dict[str, float | None]:
    return {
        "today": pct(now_nav, nav_at(points, local_day_start)),
        "w1": pct(now_nav, nav_at(points, now - timedelta(days=7))),
        "m1": pct(now_nav, nav_at(points, now - timedelta(days=30))),
        "all": pct(now_nav, Decimal("1")),
    }


def max_drawdown(navs: Sequence[Decimal | float]) -> float:
    """최대 낙폭 (%, 0 또는 음수)."""
    peak = None
    mdd = 0.0
    for v in navs:
        f = float(v)
        if peak is None or f > peak:
            peak = f
        if peak and peak > 0:
            mdd = min(mdd, (f / peak - 1) * 100)
    return mdd


def downsample_hourly(points: Sequence[tuple[datetime, Decimal, Decimal]]) -> list[tuple[datetime, Decimal, Decimal]]:
    """시간마다 마지막 점만 남긴다."""
    out: list[tuple[datetime, Decimal, Decimal]] = []
    for p in points:
        key = p[0].replace(minute=0, second=0, microsecond=0)
        if out and out[-1][0].replace(minute=0, second=0, microsecond=0) == key:
            out[-1] = p
        else:
            out.append(p)
    return out


WINDOWS = (("d1", timedelta(days=1)), ("w1", timedelta(days=7)), ("m1", timedelta(days=30)),
           ("m3", timedelta(days=91)), ("m6", timedelta(days=182)), ("y1", timedelta(days=365)))


def window_stats(points: Sequence[tuple[datetime, Decimal, Decimal]], now_nav: Decimal, now: datetime,
                 prices: Sequence[tuple[datetime, float]] | None = None, now_price: float | None = None) -> dict[str, dict]:
    """최근 1일 · 1주 · 1달 · 3개월 · 6개월 · 1년 수익률(%)과 수익금(원).

    수익금 = 기간 시작 평가금 × 기준가 변화율 (중간에 넣거나 뺀 돈은 수익으로 치지 않음).
    장부가 기간보다 젊으면 첫 기록부터 계산하고 full=False, since=첫 기록 시각.
    holdPct = 같은 시작 시점부터 BTC를 그냥 들고 있었을 때 수익률 (prices를 주면).
    """
    price_at = dict(prices or [])
    out: dict[str, dict] = {}
    if not points:
        return out
    first_ts = points[0][0]
    for key, span in WINDOWS:
        at = now - span
        base = None
        for ts, nav, eq in points:
            if ts <= at:
                base = (ts, nav, eq)
            else:
                break
        full = base is not None
        if base is None:
            base = points[0]
        ts0, nav0, eq0 = base
        pct = float((now_nav / nav0 - 1) * 100) if nav0 else None
        krw = float(eq0 * (now_nav / nav0 - 1)) if nav0 else None
        p0 = price_at.get(ts0)
        hold = (now_price / p0 - 1) * 100 if p0 and now_price else None
        out[key] = {"pct": pct, "krw": krw, "full": full, "since": None if full else first_ts.isoformat(), "holdPct": hold}
    return out
