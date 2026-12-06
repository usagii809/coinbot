"""시장 국면 판단과 통계 (순수 함수, 일봉 종가만 사용).

국면 (그날까지의 정보만으로):
- 상승: 종가 > 100일 평균 그리고 50일 평균이 20일 전보다 높음
- 하락: 종가 < 100일 평균 그리고 50일 평균이 20일 전보다 낮음
- 횡보: 그 밖
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence

REGIMES = ("상승", "횡보", "하락")


def regime_series(closes: Sequence[float]) -> list[str | None]:
    out: list[str | None] = []
    for i in range(len(closes)):
        if i < 120:
            out.append(None)
            continue
        ma100 = sum(closes[i - 99 : i + 1]) / 100
        ma50 = sum(closes[i - 49 : i + 1]) / 50
        ma50_prev = sum(closes[i - 69 : i - 19]) / 50
        c = closes[i]
        if c > ma100 and ma50 > ma50_prev:
            out.append("상승")
        elif c < ma100 and ma50 < ma50_prev:
            out.append("하락")
        else:
            out.append("횡보")
    return out


def realized_vol(closes: Sequence[float], window: int = 30) -> list[float | None]:
    """연환산 실현 변동성 (%), 일수익 표준편차 × √365."""
    rets = [closes[i] / closes[i - 1] - 1 for i in range(1, len(closes))]
    out: list[float | None] = [None] * len(closes)
    for i in range(window, len(rets) + 1):
        w = rets[i - window : i]
        m = sum(w) / window
        sd = math.sqrt(sum((x - m) ** 2 for x in w) / (window - 1))
        out[i] = sd * math.sqrt(365) * 100
    return out


def percentile_rank(values: Sequence[float], x: float) -> float:
    v = [a for a in values if a is not None]
    return sum(1 for a in v if a <= x) / len(v) * 100 if v else float("nan")


def block_bootstrap(daily_returns: Sequence[float], horizon: int, paths: int = 2000, block: int = 30, seed: int = 7) -> dict[str, float]:
    """일수익을 block일 덩어리로 섞어 horizon일 경로를 만들고 결과 분포를 요약한다."""
    rng = random.Random(seed)
    r = list(daily_returns)
    n = len(r)
    if n < block * 2:
        return {}
    finals = []
    for _ in range(paths):
        v, got = 1.0, 0
        while got < horizon:
            s = rng.randrange(0, n - block)
            for x in r[s : s + min(block, horizon - got)]:
                v *= 1 + x
            got += block
        finals.append(v - 1)
    finals.sort()
    q = lambda p: finals[min(len(finals) - 1, int(p * len(finals)))]  # noqa: E731
    return {
        "p5": q(0.05) * 100, "p25": q(0.25) * 100, "median": q(0.5) * 100, "p75": q(0.75) * 100, "p95": q(0.95) * 100,
        "lossProb": sum(1 for f in finals if f < 0) / len(finals) * 100,
    }


def forward_by_regime(regimes: Sequence[str | None], navs: Sequence[float], horizon: int = 30) -> dict[str, dict[str, float]]:
    """국면별로 '그날 시작해서 horizon일 뒤' 수익률의 평균 · 중앙값 · 플러스 비율."""
    buckets: dict[str, list[float]] = {k: [] for k in REGIMES}
    for i in range(len(navs) - horizon):
        g = regimes[i]
        if g is None or not navs[i]:
            continue
        buckets[g].append(navs[i + horizon] / navs[i] - 1)
    out = {}
    for g, xs in buckets.items():
        if not xs:
            continue
        xs_sorted = sorted(xs)
        out[g] = {"days": len(xs), "mean": sum(xs) / len(xs) * 100, "median": xs_sorted[len(xs) // 2] * 100,
                  "posPct": sum(1 for x in xs if x > 0) / len(xs) * 100,
                  "negPct": sum(1 for x in xs if x < 0) / len(xs) * 100}
    return out
