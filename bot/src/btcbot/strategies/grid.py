"""그리드 (구간 분할 매매).

규칙
- 기준선 = 최근 ma_days일 종가 평균 (오늘 제외)
- 구간 = 기준선 × (1 ± width_pct%)를 levels칸으로 나눈다
- 가격이 위 칸에 있을수록 적게, 아래 칸에 있을수록 많이 보유한다 (칸 번호 / levels = 비중)
  → 내려가면 한 칸씩 사고, 올라가면 한 칸씩 판다
- 칸 경계에서 오락가락하며 주문이 반복되지 않게, 경계를 칸 너비의 20%만큼 더 넘어야 칸이 바뀐다
- 구간 하단보다 break_pct% 더 빠지면 전량 정리하고, 가격이 구간 안으로 돌아올 때까지 쉰다
  (계속 빠지는 장에서 끝까지 물리는 것을 막는 안전장치. 바닥 근처에서 손절이 될 수 있다는 단점이 있다)
"""

from __future__ import annotations

import math
from typing import Any

from ..config import GridConfig
from ..market.candles import MarketData
from .base import Indicator, Signal, Trigger, waiting
from .indicators import sma

HYSTERESIS = 0.2


class Grid:
    id = "grid"
    name = "그리드"
    description = "평균 주변 구간을 칸으로 나눠 내려가면 조금씩 사고 올라가면 조금씩 팔아요"

    def __init__(self, cfg: GridConfig) -> None:
        self.cfg = cfg

    def evaluate(self, md: MarketData, state: dict[str, Any]) -> Signal:
        c = self.cfg
        closes = [d.close for d in md.daily[:-1]]  # 오늘(진행 중) 제외
        center = sma(closes, c.ma_days)
        if center is None:
            return waiting(f"일봉 {c.ma_days + 1}개 필요 (현재 {len(md.daily)}개)")
        lower = center * (1 - c.width_pct / 100)
        upper = center * (1 + c.width_pct / 100)
        step = (upper - lower) / c.levels
        p = md.price

        broken = bool(state.get("broken", False))
        if p < lower * (1 - c.break_pct / 100):
            broken = True
        elif broken and p >= lower:
            broken = False
        state["broken"] = broken

        raw_idx = min(max(math.floor((upper - p) / step), 0), c.levels)
        prev_idx = state.get("idx")
        idx = raw_idx
        if prev_idx is not None and raw_idx != prev_idx:
            # 이전 칸의 경계를 HYSTERESIS × step 이상 넘었을 때만 칸을 바꾼다
            prev_idx = int(prev_idx)
            top_of_prev = upper - prev_idx * step  # 이 위로 올라가면 칸 번호가 줄어듦
            bottom_of_prev = upper - (prev_idx + 1) * step  # 이 아래로 내려가면 칸 번호가 늘어남
            if bottom_of_prev - HYSTERESIS * step < p <= top_of_prev + HYSTERESIS * step:
                idx = prev_idx
        state["idx"] = idx

        exposure = 0.0 if broken else idx / c.levels
        indicators = [
            Indicator("center", f"{c.ma_days}일 평균", center, "원", "구간의 가운데"),
            Indicator("upper", "구간 상단", upper, "원", "이 위에선 보유 0%"),
            Indicator("lower", "구간 하단", lower, "원", "이 아래에선 보유 100%"),
            Indicator("level", "지금 칸", f"{idx} / {c.levels}", "", "아래 칸일수록 많이 보유"),
            Indicator("break", "정리 기준", lower * (1 - c.break_pct / 100), "원", f"하단보다 {c.break_pct}% 더 빠지면 전량 정리"),
        ]
        triggers: list[Trigger] = []
        if broken:
            triggers.append(Trigger("구간 복귀", "buy", lower))
            return Signal(0.0, "구간 이탈로 쉼", f"가격이 {lower:,.0f}원 위로 돌아오면 다시 시작", indicators, triggers)
        if idx < c.levels:
            triggers.append(Trigger("다음 매수 칸", "buy", upper - (idx + 1) * step - HYSTERESIS * step))
        if idx > 0:
            triggers.append(Trigger("다음 매도 칸", "sell", upper - idx * step + HYSTERESIS * step))
        state_name = "보유" if idx > 0 else "대기"
        return Signal(exposure, state_name, f"{c.levels}칸 중 {idx}칸 보유 (비중 {exposure * 100:.0f}%)", indicators, triggers)
