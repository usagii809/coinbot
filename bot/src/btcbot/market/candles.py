"""캔들 자료형과 변환.

- 모든 캔들 목록은 시간 오름차순(과거 → 최신)으로 다룬다. 업비트 응답은 최신이 앞이므로 뒤집는다.
- 일봉 세션은 KST 09:00 ~ 다음 날 09:00 (업비트 일봉 기준).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

KST = timezone(timedelta(hours=9))
SESSION_OFFSET = timedelta(hours=9)  # KST 09:00 = UTC 00:00 → 업비트 일봉은 UTC 자정 기준과 같다


@dataclass(frozen=True)
class Candle:
    ts: datetime  # 캔들 시작 시각 (UTC, aware)
    open: float
    high: float
    low: float
    close: float
    volume: float


def parse_upbit_candles(rows: list[dict[str, Any]]) -> list[Candle]:
    out = [
        Candle(
            ts=datetime.fromisoformat(r["candle_date_time_utc"]).replace(tzinfo=timezone.utc),
            open=float(r["opening_price"]),
            high=float(r["high_price"]),
            low=float(r["low_price"]),
            close=float(r["trade_price"]),
            volume=float(r.get("candle_acc_trade_volume", 0.0)),
        )
        for r in rows
    ]
    out.sort(key=lambda c: c.ts)
    # 페이지를 이어 붙일 때 생기는 중복 제거
    dedup: list[Candle] = []
    for c in out:
        if dedup and dedup[-1].ts == c.ts:
            dedup[-1] = c
        else:
            dedup.append(c)
    return dedup


def session_start(ts: datetime) -> datetime:
    """ts가 속한 업비트 일봉 세션의 시작 (UTC 자정 = KST 09:00)."""
    u = ts.astimezone(timezone.utc)
    return u.replace(hour=0, minute=0, second=0, microsecond=0)


def aggregate_daily(hourly: list[Candle]) -> list[Candle]:
    """1시간봉을 업비트 일봉 세션 단위로 묶는다 (백테스트용)."""
    days: list[Candle] = []
    for c in hourly:
        s = session_start(c.ts)
        if days and days[-1].ts == s:
            d = days[-1]
            days[-1] = Candle(s, d.open, max(d.high, c.high), min(d.low, c.low), c.close, d.volume + c.volume)
        else:
            days.append(Candle(s, c.open, c.high, c.low, c.close, c.volume))
    return days


def bar_start(ts: datetime, hours: int) -> datetime:
    """ts가 속한 N시간봉의 시작 (UTC 0시 기준: 4시간봉이면 00 · 04 · 08 · 12 · 16 · 20시)."""
    u = ts.astimezone(timezone.utc)
    return u.replace(hour=u.hour - u.hour % hours, minute=0, second=0, microsecond=0)


def aggregate_bars(hourly: list[Candle], hours: int, now: datetime | None = None) -> list[Candle]:
    """1시간봉을 N시간봉으로 묶는다. now를 주면 아직 안 끝난 마지막 봉은 뺀다."""
    out: list[Candle] = []
    for c in hourly:
        s = bar_start(c.ts, hours)
        if out and out[-1].ts == s:
            b = out[-1]
            out[-1] = Candle(s, b.open, max(b.high, c.high), min(b.low, c.low), c.close, b.volume + c.volume)
        else:
            out.append(Candle(s, c.open, c.high, c.low, c.close, c.volume))
    if now is not None:
        out = [b for b in out if b.ts + timedelta(hours=hours) <= now]
    return out


@dataclass(frozen=True)
class MarketData:
    """전략이 판단할 때 보는 데이터 한 묶음.

    hourly: 완성된 1시간봉만 (진행 중인 봉 제외)
    bars4h: 완성된 4시간봉만
    daily: 일봉. 마지막 원소는 진행 중인 오늘 세션 (시가는 확정, 고가·저가·종가는 지금까지)
    price: 지금 가격
    """

    now: datetime
    price: float
    hourly: list[Candle]
    daily: list[Candle]
    bars4h: list[Candle] = field(default_factory=list)  # 완성된 4시간봉만

    @property
    def completed_days(self) -> list[Candle]:
        """어제까지 확정된 일봉 (오늘 진행 중인 세션 제외)."""
        return self.daily[:-1]
