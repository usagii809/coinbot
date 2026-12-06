from __future__ import annotations

from ..config import AppConfig
from .base import Indicator, Signal, Strategy, Trigger
from .breakout import VolatilityBreakout
from .channel import Channel
from .combo import Combo
from .ma import MaFilter
from .trend4h import Trend4h

__all__ = ["Indicator", "Signal", "Strategy", "Trigger", "build_strategies"]


def build_strategies(cfg: AppConfig) -> list[Strategy]:
    """설정에서 켜진 전략을 만든다. 같은 이름의 전략이라도 장부마다 새 객체 (지표 캐시가 섞이지 않게)."""
    s = cfg.strategies
    out: list[Strategy] = []
    if s.combo.enabled:
        out.append(Combo(s.trend4h, s.channel))
    if s.trend4h.enabled:
        out.append(Trend4h(s.trend4h))
    if s.channel.enabled:
        out.append(Channel(s.channel))
    if s.ma.enabled:
        out.append(MaFilter(s.ma))
    if s.breakout.enabled:
        out.append(VolatilityBreakout(s.breakout))
    return out
