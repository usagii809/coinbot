from __future__ import annotations

from ..config import AppConfig
from .base import Indicator, Signal, Strategy, Trigger
from .breakout import VolatilityBreakout
from .grid import Grid
from .trend import TrendFollowing

__all__ = ["Indicator", "Signal", "Strategy", "Trigger", "build_strategies"]


def build_strategies(cfg: AppConfig) -> list[Strategy]:
    s = cfg.strategies
    out: list[Strategy] = []
    if s.breakout.enabled:
        out.append(VolatilityBreakout(s.breakout))
    if s.trend.enabled:
        out.append(TrendFollowing(s.trend))
    if s.grid.enabled:
        out.append(Grid(s.grid))
    return out
