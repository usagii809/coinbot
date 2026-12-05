"""전략 인터페이스.

전략은 '지금 장부의 몇 %를 BTC로 들고 있어야 하는가(exposure, 0~1)'만 정한다.
주문 금액 계산 · 한도 · 실제 주문은 엔진과 실행기가 맡는다.
→ 같은 전략 코드가 실시간 엔진과 백테스트에서 그대로 쓰인다.

전략의 기억(예: 오늘 이미 진입했는지)은 state 딕셔너리에 담는다.
실시간에선 원장(kv)에 JSON으로 저장되고, 백테스트에선 매번 새 딕셔너리를 쓴다.
같은 전략의 모의 · 실전 장부는 같은 신호(state)를 공유한다.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

from ..market.candles import MarketData


@dataclass(frozen=True)
class Indicator:
    key: str
    label: str
    value: float | str | None
    unit: str = ""  # '원', '%', '' 등
    hint: str = ""  # 앱에 작게 보이는 설명


@dataclass(frozen=True)
class Trigger:
    """앱에 '매수 기준까지 +1.2%'처럼 보여줄 가격선."""

    label: str
    side: str  # 'buy' | 'sell'
    price: float


@dataclass(frozen=True)
class Signal:
    # 0~1. None이면 '판단 보류': 데이터가 모자라거나 이상할 때 지금 비중을 그대로 둔다.
    # (데이터가 잠깐 끊겼다고 보유분을 파는 일이 없게)
    exposure: float | None
    state: str  # 짧은 상태 이름: '대기', '보유', '손절 후 대기' ...
    reason: str  # 왜 이 비중인지 한 줄
    indicators: list[Indicator] = field(default_factory=list)
    triggers: list[Trigger] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class Strategy(Protocol):
    id: str
    name: str
    description: str

    def evaluate(self, md: MarketData, state: dict[str, Any]) -> Signal: ...


def waiting(reason: str) -> Signal:
    return Signal(exposure=None, state="데이터 대기", reason=reason)
