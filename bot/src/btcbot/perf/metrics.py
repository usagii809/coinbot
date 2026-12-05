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
