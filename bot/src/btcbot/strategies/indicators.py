"""지표 계산 (순수 함수, 외부 라이브러리 없음).

입력은 오름차순 리스트. 값이 모자라면 None을 돌려준다 (전략이 '데이터 부족'으로 대기하게).
"""

from __future__ import annotations

from collections.abc import Sequence

from ..market.candles import Candle


def sma(values: Sequence[float], n: int) -> float | None:
    if n <= 0 or len(values) < n:
        return None
    return sum(values[-n:]) / n


def ema_series(values: Sequence[float], n: int) -> list[float]:
    """첫 n개의 단순평균으로 시작하는 EMA. 길이 = len(values) - n + 1."""
    if len(values) < n:
        return []
    k = 2 / (n + 1)
    out = [sum(values[:n]) / n]
    for v in values[n:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def ema(values: Sequence[float], n: int) -> float | None:
    s = ema_series(values, n)
    return s[-1] if s else None


def atr(candles: Sequence[Candle], n: int) -> float | None:
    """Wilder ATR."""
    if len(candles) < n + 1:
        return None
    trs = []
    for prev, c in zip(candles[:-1], candles[1:]):
        trs.append(max(c.high - c.low, abs(c.high - prev.close), abs(c.low - prev.close)))
    a = sum(trs[:n]) / n
    for tr in trs[n:]:
        a = (a * (n - 1) + tr) / n
    return a


def rsi(values: Sequence[float], n: int = 14) -> float | None:
    """Wilder RSI (0~100)."""
    if len(values) < n + 1:
        return None
    gains = losses = 0.0
    for a, b in zip(values[:n], values[1 : n + 1]):
        d = b - a
        gains += max(d, 0)
        losses += max(-d, 0)
    avg_g, avg_l = gains / n, losses / n
    for a, b in zip(values[n:-1], values[n + 1 :]):
        d = b - a
        avg_g = (avg_g * (n - 1) + max(d, 0)) / n
        avg_l = (avg_l * (n - 1) + max(-d, 0)) / n
    if avg_l == 0:
        return 100.0
    rs = avg_g / avg_l
    return 100 - 100 / (1 + rs)
